using System;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;
using Debug = UnityEngine.Debug;

/// <summary>
/// One object of a point-cloud scene: it owns the object's sparse cloud (local frame) and, if the scene has one, its
/// sketch (a PNG, MeshPad-style drawing); while there is no mesh it shows one of the two as placeholder, points or a
/// card with the drawing (UseSketch, decided by PointCloudScene from what the server takes), sends that same one to
/// the edge, and shows the mesh once the edge has reconstructed it. Created at runtime by PointCloudScene. In the
/// Scene view (and in the Game view with Gizmos on) its bounding box tells the state: grey = placeholder, out of
/// view; cyan = in view, waiting; yellow = request running; green = mesh; red = failed, will be retried;
/// magenta = failed, not retried (the server gave up on it or refused it).
/// </summary>
[RequireComponent(typeof(RuntimeMeshLoader))]
public class SceneObject : MonoBehaviour
{
    public enum State { PointsOnly, Requesting, MeshReady, Failed }  // PointsOnly = no mesh: the placeholder is shown

    /// <summary>Why the last request failed: decides whether, and when, the object is asked for again.</summary>
    public enum Failure
    {
        None,
        Connection,  // the server could not be reached: requests pause until /health answers again
        Transient,   // a server error that may not happen again: retried, with a pause that grows
        TooSlow,     // the server gave up (time budget, HTTP 504): the same cloud would fail again
        Refused      // the server will not serve it (HTTP 4xx, e.g. 409 with --objects), or its mesh is unreadable
    }

    [Tooltip("Read-only: filled from scene.json")]
    public string objectId;
    public string shape;
    public State state = State.PointsOnly;

    [Tooltip("Read-only: inside the camera view (on-demand mode)")]
    public bool inView;

    /// <summary>What is known about the mesh shown: written on the label above the object.</summary>
    public struct MeshInfo
    {
        public string Model;
        public int Triangles;
        public double Seconds;                                // from the request to the mesh shown
        public int Together;                                  // generated with up to Together - 1 other objects
        public double FScore, Precision, Recall, ChamferL2;   // vs the original mesh; NaN = not measured
    }

    float[] _pointsGltf;          // exactly what is stored and sent: glTF frame, object's local frame
    byte[] _sketchPng;            // the sketch file as stored and sent with format=sketch; null if the scene has none
    RuntimeMeshLoader _loader;
    PointCloudRenderer _points;
    SketchCard _sketch;           // null if there is no sketch
    bool _useSketch;              // placeholder shown and representation sent: the sketch (if any) or the points
    ObjectLabel _label;           // null when labels are off
    MeshSequence _sequence;       // the mesh being generated, or left half-way by an edge that was lost; null otherwise
    bool _partial;                // the mesh shown is what a failed stream left (time budget): incomplete
    byte[] _cachedGlb;            // last mesh received, kept only if the scene caches meshes
    float[] _cachedTriangles;     // or the last one generated on the headset (MeshPad's frame or the object's), likewise
    bool _cachedObjectFrame;      // those triangles are in the object's frame (MeshAnything V2), not MeshPad's
    string _cachedModel = "";

    public MeshInfo Info { get; private set; }

    public bool HasSketch => _sketchPng != null && _sketch != null;
    /// <summary>The object shows its sketch and sends it (format=sketch) instead of its points.</summary>
    public bool UsesSketch => _useSketch && HasSketch;
    public int SketchBytes => _sketchPng?.Length ?? 0;
    public byte[] SketchPng => _sketchPng;

    /// <summary>What the model on the headset may take of this object: its sketch (MeshPad) and its cloud
    /// (MeshAnything V2), in the frame the server receives them.</summary>
    public OnDevice.ObjectInput DeviceInput => new OnDevice.ObjectInput(objectId, _sketchPng, _pointsGltf);

    /// <summary>The cloud in Unity's frame, local to this object.</summary>
    public Vector3[] LocalPoints { get; private set; }
    public Bounds LocalBounds { get; private set; }
    public Bounds WorldBounds { get; private set; }  // scene objects do not move: computed once
    public int PointCount => LocalPoints?.Length ?? 0;
    public int MeshTriangles => state == State.MeshReady ? Info.Triangles : 0;
    public int MeshVertices => state == State.MeshReady ? _loader.LastVertices : 0;
    public bool HasCachedMesh => _cachedGlb != null || _cachedTriangles != null;
    public int CachedBytes => (_cachedGlb?.Length ?? 0) + (_cachedTriangles?.Length ?? 0) * sizeof(float);
    public double LastLoadMs => _loader != null ? _loader.LastLoadMs : 0;

    /// <summary>What draws the mesh in the room, also while it grows; null = the placeholder is shown.</summary>
    public MeshFilter ShownMesh => _loader != null ? _loader.Shown : null;

    /// <summary>The sketch's picture (null if there is none), the side of its frame and the direction it is seen from, in
    /// the object's local frame.</summary>
    public Texture2D SketchTexture => _sketch != null ? _sketch.Texture : null;
    public float SketchSide { get; private set; }
    public Vector3 SketchFrom { get; private set; }

    /// <summary>Tokens of the mesh being generated piece by piece, 0 when none is.</summary>
    public int StreamedTokens => _sequence?.Ids.Count ?? 0;

    /// <summary>The edge was lost in the middle of this mesh: its pieces wait for the headset, or for the edge again.</summary>
    public bool Interrupted => state == State.Failed && LastFailure == Failure.Connection && StreamedTokens > 0;

    /// <summary>Interrupted when only the edge's last word was missing: all its tokens are here.</summary>
    public bool InterruptedAtTheEnd => Interrupted && _sequence.Ended;

    /// <summary>Pieces of an unfinished mesh are shown, instead of the sketch or of the points they have reached.</summary>
    bool ShowsPieces => _sequence != null && _sequence.Growing.Any;

    /// <summary>The headset could not finish this object: only the edge is asked for it.</summary>
    public bool ReserveFailed { get; private set; }

    StreamHandle _edge;               // the request to the edge under way; null = none
    int _edgeAt;                      // tokens it has sent (some may have been here already)
    CancellationTokenSource _helping; // the headset is making this mesh too; null = it is not
    int _helpAt;                      // how far it is

    /// <summary>The edge is full and this object, already begun, waits for its turn: since when, -1 = it does not. Only once per
    /// request: a headset that gave up does not try again.</summary>
    public double StillSince => state == State.Requesting && _edge != null && !_helped && !_sequence.Ended ? _edge.StillSince : -1;
    bool _helped;

    /// <summary>The headset finished the last mesh before the edge did.</summary>
    public bool FinishedByHelp { get; private set; }

    /// <summary>The last mesh from the edge had been made, or begun, for somebody else: its time says nothing of the next.</summary>
    public bool WasShared { get; private set; }

    /// <summary>When the first piece of the mesh was shown (Time.realtimeSinceStartupAsDouble), -1 if none was.</summary>
    public double FirstPieceAt { get; private set; } = -1;

    /// <summary>How long the edge had been silent when it was given up as lost, in ms.</summary>
    public double SilentMs { get; private set; }

    /// <summary>The mesh shown is incomplete: the server gave up on it in the middle.</summary>
    public bool ShowsPartialMesh => _partial;

    // timestamps (Time.realtimeSinceStartupAsDouble) used by the on-demand logic
    public double VisibleSince { get; set; } = -1;
    public double LastSeen { get; set; } = -1;
    public double FailedAt { get; set; } = -1;

    /// <summary>Error of the last failed request ("" if none), its kind and how many requests failed in a row.</summary>
    public string LastError { get; private set; } = "";
    public Failure LastFailure { get; private set; }
    public int FailedAttempts { get; private set; }

    /// <summary>Asking again can help: the server was unreachable or had a passing error.</summary>
    public bool WillRetry => LastFailure is Failure.Connection or Failure.Transient;

    /// <summary>The server serves only some objects (--objects, HTTP 409): expected, not an error.</summary>
    public bool NotServedByChoice { get; private set; }

    public void Init(SceneObjectEntry entry, float[] pointsGltf, byte[] sketchPng, Material meshMaterial,
                     Material pointMaterial, float pointSize, Color pointColor, bool showLabel)
    {
        objectId = entry.id;
        shape = entry.shape;
        _pointsGltf = pointsGltf;
        LocalPoints = PointCloudIO.GltfToUnityPoints(pointsGltf);
        var bounds = new Bounds(LocalPoints[0], Vector3.zero);
        foreach (var p in LocalPoints)
            bounds.Encapsulate(p);
        LocalBounds = bounds;
        WorldBounds = ToWorld(transform.localToWorldMatrix, bounds);

        _loader = GetComponent<RuntimeMeshLoader>();  // the mesh comes back in the object's local frame
        _loader.overrideMaterial = meshMaterial;

        var pointsGo = new GameObject("Points");
        pointsGo.transform.SetParent(transform, false);
        _points = pointsGo.AddComponent<PointCloudRenderer>();
        _points.Show(LocalPoints, pointMaterial, pointSize, pointColor);
        var radius = entry.sketch_radius > 0f ? entry.sketch_radius : 0.5f;
        SketchSide = SketchCard.SideOf(radius);
        float around = entry.sketch_azimuth * Mathf.Deg2Rad, up = entry.sketch_elevation * Mathf.Deg2Rad;
        SketchFrom = new Vector3(-Mathf.Cos(up) * Mathf.Cos(around), Mathf.Sin(up), -Mathf.Cos(up) * Mathf.Sin(around));  // sketch.py, x negated
        if (sketchPng != null)
        {
            _sketch = SketchCard.Create(transform, sketchPng, radius, objectId);
            if (_sketch != null)
                _sketchPng = sketchPng;
        }
        ShowPlaceholder();
        if (showLabel)
            _label = ObjectLabel.Create(transform, WorldBounds);
    }

    /// <summary>Show and send the sketch (true; only if the object has one) or the points (false).</summary>
    public void UseSketch(bool sketch)
    {
        _useSketch = sketch;
        if (state != State.MeshReady && !_partial && !ShowsPieces)
            ShowPlaceholder();
    }

    void ShowPlaceholder()
    {
        if (_points != null && UsesSketch)
            _points.Visible = false;
        else if (_points != null)
            _points.Restore();
        if (_sketch != null)
            _sketch.Visible = UsesSketch;
    }

    void HidePlaceholder()
    {
        if (_points != null)
            _points.Visible = false;
        if (_sketch != null)
            _sketch.Visible = false;
    }

    /// <summary>Drops the kept mesh: it was made from the other representation, or by another model.</summary>
    public void ForgetCachedMesh()
    {
        if (Interrupted)
            ForgetPieces();
        _cachedGlb = null;
        _cachedTriangles = null;
    }

    /// <summary>Generates the mesh on the headset itself (OnDevice: MeshPad from the sketch, MeshAnything V2 from the
    /// points) and shows it, piece by piece while it is generated.</summary>
    public async Task<OnDevice.DeviceResult> ReconstructOnDeviceAsync(OnDevice.OnDeviceReconstructor generator, bool keep)
    {
        state = State.Requesting;
        var total = Stopwatch.StartNew();
        var sketch = generator.Settings.InputKind == "sketch";
        OnDevice.Generation attempt = null;
        var seen = 0;
        _partial = false;
        _sequence = new MeshSequence();
        StartPieces();
        void Take(OnDevice.Generation g)
        {
            if (attempt != g)  // MeshPad samples again when a sequence does not decode: another mesh, from the beginning
            {
                if (attempt != null)
                {
                    _sequence = new MeshSequence();
                    StartPieces();
                }
                attempt = g;
                seen = 0;
                _sequence?.Place(generator.Frame(objectId));
            }
            if (_sequence != null && g.Tokens.Count > seen)
                seen = _sequence.Add(seen, g.Tokens.GetRange(seen, g.Tokens.Count - seen));
        }
        var result = await generator.ReconstructAsync(DeviceInput, Take);
        if (this == null)
            return null;
        if (!result.Ok)
        {
            ForgetPieces();
            // the seeds are fixed: the same sketch would fail the same way, so it is not asked again (unless the model
            // was not ready, which may pass)
            SetFailed(result.TimedOut ? Failure.TooSlow : generator.State == OnDevice.OnDeviceReconstructor.Status.Ready
                          ? Failure.Refused : Failure.Transient, result.Error);
            NotServedByChoice = result.NotServed;
            if (NotServedByChoice)
                Debug.Log($"[SceneObject] {objectId}: not generated on the headset (ondevice.json objects), stays " +
                          (UsesSketch ? "a sketch" : "points"));
            else
                Debug.LogWarning($"[SceneObject] {objectId}: {result.Error} ({LastFailure}{(WillRetry ? "" : ", not retried")})");
            return result;
        }
        LastError = "";
        LastFailure = Failure.None;
        FailedAttempts = 0;
        NotServedByChoice = false;
        var model = generator.Settings.Label + " on the headset";
        if (sketch)
        {
            Take(result.Last);
            var triangles = _sequence.Growing.Finished();
            if (triangles.Length > 0)
            {
                ShowFinished(triangles, new MeshInfo
                {
                    Model = model, Triangles = triangles.Length / 9, Seconds = total.Elapsed.TotalSeconds,
                    FScore = double.NaN, Precision = double.NaN, Recall = double.NaN, ChamferL2 = double.NaN
                }, keep);
                return result;
            }
        }
        _sequence = null;
        ShowDeviceMesh(result.Triangles, result.ObjectFrame, model, result.TotalMs / 1000.0, false);
        if (keep)
        {
            _cachedTriangles = result.Triangles;
            _cachedObjectFrame = result.ObjectFrame;
            _cachedModel = model;
        }
        return result;
    }

    void ForgetPieces()
    {
        _sequence = null;
        _loader.Clear();
        ShowPlaceholder();
    }

    /// <summary>The edge is lost, or only encodes: the headset generates the mesh, going on from the pieces the edge had sent
    /// (from the beginning if there are none). They stay in view meanwhile. onFirst is called with its first new tokens.</summary>
    public async Task<OnDevice.DeviceResult> ReconstructOnReserveAsync(OnDevice.OnDeviceReconstructor reserve, bool keep,
                                                                       Action onFirst)
    {
        state = State.Requesting;
        _partial = false;
        var total = Stopwatch.StartNew();
        var sequence = _sequence ??= new MeshSequence();
        var received = sequence.Ids.ToArray();
        var seen = received.Length;
        OnDevice.Generation attempt = null;
        if (seen == 0)
            StartPieces();
        void Take(OnDevice.Generation g)
        {
            if (attempt != null && attempt != g)  // MeshPad's did not decode: another one, from the beginning
            {
                sequence = _sequence = new MeshSequence();
                sequence.Begin((int)g.Seed);
                StartPieces();
                seen = 0;
            }
            attempt = g;
            var at = g.Lead + seen;  // the bos the model writes first is not one of the edge's tokens
            if (g.Tokens.Count <= at)
                return;
            onFirst?.Invoke();
            onFirst = null;
            seen = sequence.Add(seen, g.Tokens.GetRange(at, g.Tokens.Count - at));
        }
        var result = await reserve.ReconstructAsync(DeviceInput, Take, received, sequence.Seed);
        if (this == null)
            return null;
        if (!result.Ok)
        {
            // asked to the edge again when it is back; the pieces stay
            ReserveFailed = true;
            SetFailed(Failure.Connection, $"on the headset: {result.Error}");
            Debug.LogWarning($"[SceneObject] {objectId}: {result.Error} (on the headset, {received.Length} tokens from the edge)");
            return result;
        }
        Take(result.Last);
        var triangles = sequence.Growing.Finished();
        var model = reserve.Settings.Display + (received.Length > 0 ? ", finished on the headset" : " on the headset");
        ShowFinished(triangles, new MeshInfo
        {
            Model = model, Triangles = triangles.Length / 9, Seconds = total.Elapsed.TotalSeconds,
            FScore = double.NaN, Precision = double.NaN, Recall = double.NaN, ChamferL2 = double.NaN
        }, keep);
        return result;
    }

    /// <summary>The edge is full and has left this object half-way: the headset goes on with it by itself, and whoever finishes
    /// first wins. The edge, told of it, puts the object after all the others; if it goes past the headset all the same, the
    /// headset stops. The generation, not Ok when the mesh is not the headset's (Error "stopped": it was overtaken).</summary>
    public async Task<OnDevice.DeviceResult> HelpAsync(OnDevice.OnDeviceReconstructor reserve, EdgeClient client, bool keep, Action onFirst)
    {
        var (edge, sequence, total) = (_edge, _sequence, Stopwatch.StartNew());
        var asked = _askedAt;
        var received = sequence.Ids.ToArray();
        _helped = true;
        _helpAt = received.Length;
        using var helping = _helping = new CancellationTokenSource();
        _ = client.HelpAsync(edge, "on");
        void Take(OnDevice.Generation g)
        {
            var at = g.Lead + _helpAt;
            if (helping.IsCancellationRequested || g.Tokens.Count <= at)
                return;
            var ids = g.Tokens.GetRange(at, g.Tokens.Count - at);
            if (sequence != _sequence || !sequence.Agrees(_helpAt, ids))  // the edge's mesh is another one: that is the one shown
            {
                helping.Cancel();
                return;
            }
            onFirst?.Invoke();
            onFirst = null;
            _helpAt = sequence.Add(_helpAt, ids);
        }
        OnDevice.DeviceResult result;
        try
        {
            result = await reserve.ReconstructAsync(DeviceInput, Take, received, sequence.Seed, helping.Token);
            if (this == null)
                return null;
            if (result.Ok)
                Take(result.Last);
        }
        finally
        {
            _helping = null;
        }
        if (!result.Ok || helping.IsCancellationRequested || sequence != _sequence || result.Attempts > 1)
        {
            result.Ok = false;
            if (_edge == edge)
                _ = client.HelpAsync(edge, "off");
            else if (state == State.Requesting && sequence == _sequence)  // the edge was lost meanwhile
                SetFailed(Failure.Connection, $"on the headset: {result.Error}");
            return result;
        }
        var triangles = sequence.Growing.Finished();
        FinishedByHelp = true;
        ShowFinished(triangles, new MeshInfo
        {
            Model = reserve.Settings.Display + ", finished on the headset", Triangles = triangles.Length / 9,
            Seconds = Time.realtimeSinceStartupAsDouble - asked,
            FScore = double.NaN, Precision = double.NaN, Recall = double.NaN, ChamferL2 = double.NaN
        }, keep);
        if (_edge == edge)
        {
            await client.HelpAsync(edge, "done");
            edge.Stop();
        }
        return result;
    }

    /// <summary>The headset stops making this mesh when the edge has gone past it, or has finished.</summary>
    void WatchHelp()
    {
        if (_helping is { IsCancellationRequested: false } && (_sequence == null || (_edge != null && _edgeAt > _helpAt)))
            _helping.Cancel();
    }

    /// <summary>A mesh generated piece by piece is complete: its triangles in the object's frame take the pieces' place.</summary>
    void ShowFinished(float[] triangles, MeshInfo info, bool keep)
    {
        _sequence = null;
        LastError = "";
        LastFailure = Failure.None;
        FailedAttempts = 0;
        NotServedByChoice = false;
        ReserveFailed = false;
        _loader.ShowMesh(OnDevice.OnDeviceReconstructor.BuildMesh(triangles, true), objectId);
        Info = info;
        ShowMesh(false);
        if (!keep)
            return;
        _cachedTriangles = triangles;
        _cachedObjectFrame = true;
        _cachedModel = info.Model;
    }

    /// <summary>A new mesh starts: nothing of it is shown yet.</summary>
    void StartPieces()
    {
        _loader.Clear();
        ShowPlaceholder();
        FirstPieceAt = -1;
        _askedAt = Time.realtimeSinceStartupAsDouble;
    }

    void ShowDeviceMesh(float[] triangles, bool objectFrame, string model, double seconds, bool fromCache)
    {
        _loader.ShowMesh(OnDevice.OnDeviceReconstructor.BuildMesh(triangles, objectFrame), objectId);
        if (!fromCache)
            Info = new MeshInfo
            {
                Model = model, Triangles = _loader.LastTriangles, Seconds = seconds,
                FScore = double.NaN, Precision = double.NaN, Recall = double.NaN, ChamferL2 = double.NaN
            };
        ShowMesh(fromCache);
    }

    /// <summary>Sends the cloud, or the sketch, to the edge and shows the mesh that comes back. Returns the timings, or
    /// null. stream: the mesh is shown while it is generated (the server says it can in /health); silenceSeconds: without
    /// anything from the server for this long it is lost.</summary>
    public async Task<EdgeTimingLog.Row?> ReconstructAsync(EdgeClient client, string source, bool keepGlb, bool stream = false,
                                                           double silenceSeconds = 10)
    {
        state = State.Requesting;
        _partial = false;
        var total = Stopwatch.StartNew();
        var sketch = UsesSketch;
        if (stream)
            return await ReconstructStreamedAsync(client, source, sketch, keepGlb, total, silenceSeconds);
        var body = sketch ? _sketchPng : PointCloudIO.ToBytes(_pointsGltf);
        var prepareMs = total.Elapsed.TotalMilliseconds;
        var response = await (sketch ? client.ReconstructSketchAsync(body, objectId)
                                     : client.ReconstructAsync(body, objectId));
        if (this == null)  // Play mode stopped while waiting
            return null;
        if (!response.Ok)
        {
            SetFailed(Classify(response), response.Error);
            NotServedByChoice = response.StatusCode == 409;
            if (NotServedByChoice)
                Debug.Log($"[SceneObject] {objectId}: not served by this server, stays as " +
                          $"{(sketch ? "a sketch" : "points")} ({response.Error})");
            else
                Debug.LogError($"[SceneObject] {objectId}: {response.Error} ({LastFailure}" +
                               $"{(WillRetry ? "" : ", not retried")})");
            return null;
        }
        if (!await _loader.LoadFromBytes(response.Glb, objectId) || this == null)
        {
            if (this != null)
                SetFailed(Failure.Refused, "the mesh received could not be loaded");
            return null;
        }
        total.Stop();
        ShowGlb(response, total.Elapsed.TotalSeconds, keepGlb);
        // points_sent 0 = a sketch was sent (its bytes are in bytes_up)
        return EdgeTimingLog.From(objectId, source, sketch ? 0 : PointCount, response, _loader.LastTriangles,
                                  _loader.LastLoadMs, prepareMs, total.Elapsed.TotalMilliseconds);
    }

    /// <summary>The .glb just loaded is the object's mesh.</summary>
    void ShowGlb(EdgeClient.Response response, double seconds, bool keep)
    {
        _sequence = null;
        LastError = "";
        LastFailure = Failure.None;
        FailedAttempts = 0;
        NotServedByChoice = false;
        Info = new MeshInfo
        {
            Model = response.ModelLabel, Triangles = _loader.LastTriangles, Seconds = seconds,
            Together = response.BatchMax, FScore = response.FScore, Precision = response.Precision,
            Recall = response.Recall, ChamferL2 = response.ChamferL2
        };
        ShowMesh(false);
        if (keep)
            _cachedGlb = response.Glb;
    }

    /// <summary>The mesh while it is generated: the tokens the server sends after each decoder pass become triangles in
    /// GrowingMesh (Update shows them in place of the sketch, or of the points they reach), or FastMesh's vertices;
    /// at the end the same triangles in the mesh's frame, with the server's exact transform, as the finished mesh, or the
    /// .glb that comes with the last line when the mesh is not made of them. A server that gives up in the middle
    /// (time budget) leaves what it made, marked incomplete; one that is lost leaves it for the headset, or for itself
    /// when it is back (it then repeats the same tokens: the pieces shown stay).</summary>
    async Task<EdgeTimingLog.Row?> ReconstructStreamedAsync(EdgeClient client, string source, bool sketch, bool keep,
                                                            Stopwatch total, double silenceSeconds)
    {
        var asked = Time.realtimeSinceStartupAsDouble;
        if (_sequence == null)
        {
            _sequence = new MeshSequence();
            StartPieces();
        }
        var sequence = _sequence;
        var edge = _edge = new StreamHandle();
        _edgeAt = 0;  // the edge always starts from the beginning: what is already here is not shown again
        _helped = FinishedByHelp = WasShared = false;
        var response = await client.ReconstructStreamAsync(sketch ? _sketchPng : PointCloudIO.ToBytes(_pointsGltf), sketch, objectId,
            start =>
            {
                sequence.Begin(start.seed);
                sequence.Place(PiecesFrame.Of(start));
            }, ids =>
            {
                if (_edge == edge && !FinishedByHelp)
                    _edgeAt = sequence.Add(_edgeAt, ids);
            }, silenceSeconds, edge);
        if (this == null)  // Play mode stopped while waiting
            return null;
        if (_edge == edge)
            _edge = null;
        if (FinishedByHelp)  // whatever the edge says now, its mesh is the one shown
            return null;
        if (!response.Ok)
        {
            var kind = Classify(response);
            ShowPieces(double.PositiveInfinity);  // the last ones, not shown yet
            SetFailed(kind, response.Error);
            NotServedByChoice = response.StatusCode == 409;
            SilentMs = response.SilentMs;
            if (kind == Failure.Connection && _helping is { IsCancellationRequested: false })
                state = State.Requesting;  // the headset was already going on with it
            var growing = sequence.Growing;
            if (kind == Failure.TooSlow && growing.Any)
            {
                _partial = true;  // the same object would end the same way: what arrived stays, and it is not asked again
                _sequence = null;
                if (_label != null)
                    _label.Show($"<b>{objectId}</b>  incomplete\n" +
                                (growing.Frame.Vertices ? $"{growing.Vertices} vertices" : $"{growing.Triangles} triangles") +
                                "\n<color=#a0a0a0>the server gave up (time limit)</color>");
            }
            else if (kind != Failure.Connection)
                ForgetPieces();
            if (NotServedByChoice)
                Debug.Log($"[SceneObject] {objectId}: not served by this server, stays as " +
                          $"{(sketch ? "a sketch" : "points")} ({response.Error})");
            else if (kind == Failure.Connection)
                Debug.LogWarning($"[SceneObject] {objectId}: edge lost after {sequence.Ids.Count} tokens: {response.Error}");
            else
                Debug.LogError($"[SceneObject] {objectId}: {response.Error} ({LastFailure}{(WillRetry ? "" : ", not retried")})");
            return null;
        }
        var d = response.Done;
        WasShared = d.shared;
        if (response.Glb != null)  // the pieces stay while it is loaded
        {
            if (!await _loader.LoadFromBytes(response.Glb, objectId) || this == null)
            {
                if (this != null)
                {
                    ForgetPieces();
                    SetFailed(Failure.Refused, "the mesh received could not be loaded");
                }
                return null;
            }
            ShowGlb(response, total.Elapsed.TotalSeconds, keep);
        }
        else
            ShowFinished(sequence.Growing.Finished(d.raw_triangles, d.centre, d.scale), new MeshInfo
            {
                Model = response.ModelLabel, Triangles = d.triangles, Seconds = total.Elapsed.TotalSeconds,
                Together = response.BatchMax, FScore = response.FScore, Precision = response.Precision,
                Recall = response.Recall, ChamferL2 = response.ChamferL2
            }, keep);
        total.Stop();
        return EdgeTimingLog.From(objectId, source, sketch ? 0 : PointCount, response, d.triangles, _loader.LastLoadMs, 0,
                                  total.Elapsed.TotalMilliseconds,
                                  FirstPieceAt < 0 ? double.NaN : Math.Max(0, (FirstPieceAt - asked) * 1e3));
    }

    double _askedAt;  // when this mesh was asked for the first time

    void Update()
    {
        WatchHelp();
        if (state == State.Requesting && _sequence != null)
            ShowPieces(Time.realtimeSinceStartupAsDouble);
    }

    /// <summary>The new pieces, if any, in the mesh shown.</summary>
    void ShowPieces(double now)
    {
        var growing = _sequence?.Growing;
        if (growing == null || !growing.Update(now))
            return;
        if (FirstPieceAt < 0)
        {
            FirstPieceAt = Time.realtimeSinceStartupAsDouble;
            if (UsesSketch)
                HidePlaceholder();
            Debug.Log(FormattableString.Invariant($"[Progress] {objectId}: first piece after {FirstPieceAt - _askedAt:F2} s"));
        }
        if (!UsesSketch)  // a first triangle of 3 mm in place of the whole cloud looks like an object that vanished
            _points.GiveWay(growing);
        _loader.ShowGrowing(growing.Mesh, growing.Triangles);
    }

    /// <summary>Shows the mesh received (or generated) earlier again, without asking the edge.</summary>
    public async Task<bool> ShowCachedMeshAsync()
    {
        if (_cachedTriangles != null)
        {
            ShowDeviceMesh(_cachedTriangles, _cachedObjectFrame, _cachedModel, Info.Seconds, true);
            return true;
        }
        if (_cachedGlb == null)
            return false;
        state = State.Requesting;
        if (!await _loader.LoadFromBytes(_cachedGlb, objectId + " (cache)") || this == null)
        {
            if (this != null)
                SetFailed(Failure.Refused, "the cached mesh could not be loaded");
            return false;
        }
        ShowMesh(true);
        return true;
    }

    /// <summary>Forgets the failures: the object goes back to points and will be asked for again.</summary>
    public void ResetFailure()
    {
        if (state == State.Failed)
            state = State.PointsOnly;
        LastError = "";
        LastFailure = Failure.None;
        FailedAttempts = 0;
        NotServedByChoice = ReserveFailed = false;
    }

    void SetFailed(Failure kind, string error)
    {
        state = State.Failed;
        if (_points != null)
            _points.Unmark();
        LastFailure = kind;
        LastError = error;
        NotServedByChoice = false;  // set again by the caller when it is a 409
        FailedAttempts++;
        FailedAt = Time.realtimeSinceStartupAsDouble;
    }

    static Failure Classify(EdgeClient.Response r)
    {
        if (r.ConnectionFailed)
            return Failure.Connection;
        if (r.StatusCode == 504)
            return Failure.TooSlow;
        if (r.StatusCode >= 400 && r.StatusCode < 500 && r.StatusCode != 408 && r.StatusCode != 429)
            return Failure.Refused;
        return Failure.Transient;  // other 5xx, 408 / 429, or no status at all
    }

    /// <summary>Back to the placeholder: the mesh is destroyed and its memory freed (the glb cache, if any, is kept).</summary>
    public void RemoveMesh()
    {
        _loader.Clear();
        _partial = false;
        _sequence = null;
        state = State.PointsOnly;
        ShowPlaceholder();
        if (_label != null)
            _label.Hide();
    }

    void ShowMesh(bool fromCache)
    {
        state = State.MeshReady;
        HidePlaceholder();
        if (_label != null)
            _label.Show(LabelText(fromCache));
    }

    string LabelText(bool fromCache)
    {
        var i = Info;
        var with = i.Together > 1 ? $", with {i.Together - 1} other{(i.Together > 2 ? "s" : "")}" : "";
        var text = $"<b>{objectId}</b>  {i.Model}\n{i.Triangles} triangles, {i.Seconds:F1} s{with}{(fromCache ? " (cache)" : "")}\n";
        return double.IsNaN(i.FScore)
            ? text + "<color=#a0a0a0>accuracy not measured</color>"
            : text + $"F-score <b>{i.FScore:F2}</b>  Chamfer {i.ChamferL2:F4}\n" +
                     $"precision {i.Precision:F2}  recall {i.Recall:F2}";
    }

    static Bounds ToWorld(Matrix4x4 m, Bounds local)
    {
        var c = local.center;
        var e = local.extents;
        var world = new Bounds(m.MultiplyPoint3x4(c), Vector3.zero);
        for (var i = 0; i < 8; i++)
        {
            var corner = c + new Vector3((i & 1) == 0 ? -e.x : e.x, (i & 2) == 0 ? -e.y : e.y, (i & 4) == 0 ? -e.z : e.z);
            world.Encapsulate(m.MultiplyPoint3x4(corner));
        }
        return world;
    }

    void OnDrawGizmos()
    {
        if (LocalPoints == null)
            return;
        Gizmos.color = state switch
        {
            State.Requesting => Color.yellow,
            State.MeshReady => Color.green,
            State.Failed => WillRetry ? Color.red : Color.magenta,
            _ => inView ? Color.cyan : new Color(0.75f, 0.75f, 0.75f)
        };
        Gizmos.matrix = transform.localToWorldMatrix;
        Gizmos.DrawWireCube(LocalBounds.center, LocalBounds.size);
    }
}
