using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using OnDevice;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit.Locomotion;
using Debug = UnityEngine.Debug;

/// <summary>
/// Loads a scene built by data/scenes/build_scene.py (StreamingAssets/Scenes/name/scene.json): one child
/// GameObject per object, placed with its pose, drawing the object's sparse cloud as points or, when the server takes
/// sketches (MeshPad) and the scene has them, a card with the object's sketch (Input).
///
/// Mode On Demand (default): every Check Interval the camera view is tested; objects in view that have no mesh are
/// sent to the edge server, one at a time, the one closest to the centre of the view first (Queue Order), and their
/// points are replaced by the mesh. A failed object is asked for again only if that can help (server unreachable or
/// a passing error, with a pause that doubles at every failure); objects the server gave up on (time budget) or
/// refused stay as points. A mesh that stays out of view for Release After Seconds is removed and the object goes
/// back to points; with Cache Meshes the received .glb is kept, so the object is shown again at once when it comes
/// back into view.
/// Mode Reconstruct All On Start: every object, nearest first, regardless of the view.
///
/// Works in the Editor and on Quest (Android). On the headset a status panel below the line of sight shows the
/// server state and the frame rate; the server address can be changed without a rebuild (tools/quest/quest.py).
/// With ondevice.json in persistentDataPath (quest.py ondevice push; EdgeControl: Sul visore) there is no server:
/// the headset generates the meshes itself with Sentis (Scripts/OnDevice), one at a time, still only for the objects
/// in view: MeshPad from the sketches, MeshAnything V2 from the points (the objects then show their points).
/// With "reserve" in ondevice.json (MeshInPainting) the server generates, and only when it is lost the headset goes on by
/// itself: first the object it looks at, from the pieces the server had sent; when the server is back, it is asked again
/// for the objects that follow.
/// Context menu (three dots of the component, during Play): Reconstruct all objects / Remove all meshes /
/// Retry failed objects / Print memory report.
/// </summary>
public class PointCloudScene : MonoBehaviour
{
    public enum Mode
    {
        OnDemand,              // reconstruct what enters the view, release what leaves it
        ReconstructAllOnStart, // every object, nearest first, no visibility logic
        Manual                 // nothing automatic: use the context menu
    }

    public enum QueueOrder
    {
        CenterOfView,  // the object closest to where the user is looking
        Nearest        // the object closest to the user
    }

    public enum InputMode
    {
        Auto,    // sketches when the server takes them (/health input: sketch or both) and the scene has them
        Points,  // always the point clouds
        Sketch   // always the sketches (objects without one use their points)
    }

    const double MaxRetryPauseSeconds = 300;

    [Header("Scene")]
    [Tooltip("Folder inside Assets/StreamingAssets that contains scene.json")]
    public string sceneFolder = "Scenes/demo_room";

    [Tooltip("Material of the reconstructed meshes: MeshGrey (Render Face = Both)")]
    public Material meshMaterial;

    [Header("Points (placeholder)")]
    [Tooltip("Particle material for the points. Empty = Resources/PointCloud (included in headset builds)")]
    public Material pointMaterial;

    [Tooltip("Point diameter in metres")]
    public float pointSize = 0.01f;

    public Color pointColor = new Color(0.25f, 0.8f, 1f);

    [Header("Input")]
    [Tooltip("What an object shows while it has no mesh, and sends to the edge: its points, or its sketch (a card with " +
             "the drawing; format=sketch, for MeshPad). Auto = the sketch when the server takes sketches (/health input " +
             "= sketch, MeshPad; or both, the mock) and the scene has one, the points otherwise")]
    public InputMode input = InputMode.Auto;

    [Header("Edge server")]
    [Tooltip("127.0.0.1 = this PC (or the USB tunnel on the headset). A file edge_server.txt in " +
             "persistentDataPath, written by tools/quest/quest.py, replaces it without a rebuild.")]
    public string serverUrl = "http://127.0.0.1:8000";

    public int timeoutSeconds = 600;

    [Header("Behaviour")]
    public Mode mode = Mode.OnDemand;

    [Tooltip("Which object in view is requested first: the one closest to the centre of the view (where the user " +
             "is looking) or the nearest one")]
    public QueueOrder queueOrder = QueueOrder.CenterOfView;

    [Tooltip("How often the camera view is tested, in seconds")]
    public float checkIntervalSeconds = 0.1f;

    [Tooltip("Metres added around each object when testing the view: requests start slightly earlier")]
    public float viewMargin = 0.1f;

    [Tooltip("Objects farther than this stay as points")]
    public float maxDistance = 15f;

    [Tooltip("A mesh out of view for longer than this is removed and the object goes back to points")]
    public float releaseAfterSeconds = 3f;

    [Tooltip("Keep each received .glb in memory: an object that comes back into view is shown again without a request")]
    public bool cacheMeshes = true;

    [Tooltip("Seconds before asking again for an object after a server error, doubled at every new failure (at " +
             "most 5 minutes). Objects the server gave up on (time budget, HTTP 504) or refused (HTTP 4xx, e.g. " +
             "--objects) are not asked for again: context menu > Retry failed objects")]
    public float retryAfterSeconds = 10f;

    [Tooltip("At start, load and draw a tiny mesh once (invisible): the first real mesh then does not pay glTFast's " +
             "first load and the shader preparation, which on the Quest cost 1-2 s at 50-60 fps")]
    public bool warmUpMeshLoading = true;

    [Header("Controllers")]
    [Tooltip("On the headset, turn off the thumbstick locomotion of the XR rig (move, turn, teleport): a thumbstick " +
             "that drifts would push the user around by itself. Walk and turn physically instead, as in the thesis " +
             "scenario. The rest of the controllers (and the hands) keeps working.")]
    public bool disableStickLocomotion = true;

    [Tooltip("Also in the Editor, to try this behaviour without a headset")]
    public bool disableStickLocomotionInEditor;

    [Header("Headset status panel / logging")]
    [Tooltip("Low on the left of the view: who is working (edge, headset), a tile for every object of the room, the speed (always on the headset)")]
    public bool showStatusPanel = true;

    [Tooltip("Show the panel also in the Editor (there the Console is usually enough)")]
    public bool statusPanelInEditor;

    [Tooltip("Above each object whose mesh is shown, a small label: model, triangles, time and the accuracy measured " +
             "by the server against the original mesh (F-score, precision, recall, Chamfer)")]
    public bool showObjectLabels = true;

    [Tooltip("At start, a panel in front of the user says what the app is waiting for and why: the edge server loading " +
             "its model or encoding the room's sketches, or the model loading on the headset. With the edge server no " +
             "object is asked for before it is ready (as when quest.py opened the app only then)")]
    public bool showLoadingScreen = true;

    [Tooltip("Show the loading screen also in the Editor")]
    public bool loadingScreenInEditor;

    [Tooltip("Write edge_timings.csv and ondemand_events.csv in Application.persistentDataPath")]
    public bool logToCsv = true;

    [Header("Model on the headset (no server)")]
    [Tooltip("Editor only: generate the meshes here with the package of models/export_ondevice.py instead of asking " +
             "the edge server. On the headset ondevice.json decides (quest.py ondevice push, EdgeControl: Sul visore).")]
    public bool onDeviceInEditor;

    [Tooltip("On Device In Editor: meshpad (from the sketches) or meshanything (MeshAnything V2, from the points)")]
    public string onDeviceModelInEditor = "meshpad";

    [Tooltip("Package for On Device In Editor; empty = checkpoints/ondevice/<model> of the repository")]
    public string onDevicePackageInEditor = "";

    [Tooltip("On Device In Editor: Sentis backend (gpu, cpu) and decoder weights (fp16, fp32)")]
    public string onDeviceBackendInEditor = "gpu", onDevicePrecisionInEditor = "fp16";

    readonly List<SceneObject> _objects = new List<SceneObject>();
    readonly Plane[] _planes = new Plane[6];
    SceneManifest _manifest;
    EdgeClient _client;
    readonly List<InFlightRequest> _inFlight = new List<InFlightRequest>();  // meshes being fetched or generated
    EdgeClient.Health _health;   // last /health answer: model, typical time, time budget
    OnDeviceReconstructor _onDevice;  // not null: the headset generates the meshes itself, no server
    OnDeviceReconstructor _reserve;   // not null: the headset generates when the server is lost
    bool _split;                      // the edge only encodes the sketches: the reserve generates every mesh
    bool _fetchingConditions, _wasLost;
    bool _busy;                  // ReconstructAll running
    bool _loaded;
    bool _sketchesInUse;         // what the objects currently show and send (see UseSketches)
    float _nextCheck;
    bool _cameraWarned;

    // server state, shown on the panel; requests are sent only while the server answers /health
    bool _serverOk;
    bool _checkingServer;
    int _healthFailures;      // consecutive /health misses
    int _locomotionOff = -1;  // providers turned off by DisableStickLocomotion (-1: left as they are)
    float _nextServerCheck;
    string _serverInfo = "not checked yet";
    string _lastEvent = "";
    StatusPanel _panel;
    float _nextPanelUpdate;
    float _fps;

    // the start: the app opens in a dark loading space (LoadingSpace) with the loading screen (LoadingScreen) listing
    // what is loaded on the headset and on the edge server; until the edge has its model and the room's objects encoded,
    // or the model on the headset is loaded, the room is not drawn and nothing is asked for
    LoadingSpace _space;
    LoadingScreen _loading;
    float _nextLoadingUpdate;
    bool _startupOver;            // the steps are done; the room appears a moment later (then _ready)
    bool _ready;                  // the room is shown and served (it does not come back: a server lost later is the panel's)
    int _scenePoints;             // the room as read: its points and the PNG bytes of its sketches
    long _sceneSketchBytes;
    int _healthTries;             // GET /health sent so far, and the round trip of the last answer (ms)
    double _healthRttMs = -1;
    double _startingAt;           // when the last "starting" answer came (realtimeSinceStartup)
    EdgeClient.Health _starting;  // the server's answer while it loads its model (HTTP 503 "starting"), else null
    EdgeClient.Health _lastStarting;  // the last one seen: what was loaded and for how long
    int _preparingTotal;          // objects the server encodes at start, for "k of n"
    string _sceneError;           // the room could not be read
    readonly Dictionary<string, double[]> _stepTimes = new Dictionary<string, double[]>();  // step -> start, end (s)

    public IReadOnlyList<SceneObject> Objects => _objects;
    public string EffectiveServerUrl => _client?.BaseUrl ?? serverUrl;

    /// <summary>Objects show and send their sketch rather than their points (Input; Auto follows the server; a model on
    /// the headset decides by itself: MeshPad takes sketches, MeshAnything V2 points).</summary>
    bool UseSketches => _onDevice != null ? _onDevice.Settings.InputKind == "sketch"
        : input == InputMode.Sketch || (_reserve != null && _health == null) ||
          (input == InputMode.Auto && _health != null && (_health.input == "sketch" || _health.input == "both"));

    /// <summary>Meshes can be asked for: the server answers /health, or the model on the headset is loaded.</summary>
    bool CanServe => _onDevice != null ? _onDevice.State == OnDeviceReconstructor.Status.Ready : _serverOk && !_split;

    /// <summary>Requests kept open at once: as many as the server generates together (/health max_batch, its
    /// --batch N), so that the objects in view get their meshes together; one with the model on the headset, or a
    /// server that serves one at a time.</summary>
    int MaxInFlight => _onDevice != null ? 1 : Math.Max(1, _health?.max_batch ?? 1);

    /// <summary>Seconds without anything from a server that is generating (it writes one line a second at least) after
    /// which it is lost: the sooner, the less the user waits for the headset to go on.</summary>
    const double SilenceWithReserve = 2, SilenceWithout = 10;

    /// <summary>A full edge, which makes its objects take turns, can be helped: the headset makes one by itself meanwhile.</summary>
    bool CanHelp => ReserveReady && !_split && _reserve.Settings.help && _serverOk && _health is { help: true };

    bool ReserveReady => _reserve != null && _reserve.State == OnDeviceReconstructor.Status.Ready;

    int EdgeRequests => _inFlight.Count(r => !r.OnHeadset);

    sealed class InFlightRequest
    {
        public bool OnHeadset;  // generated by the reserve: the server is lost, or full
        public SceneObject Object;
        public double Since;  // Time.realtimeSinceStartupAsDouble when its request started
    }

    void Awake()
    {
        // The XR Device Simulator is for the Editor only: on the headset it would fight the real tracking.
        // The clean fix is tagging it EditorOnly (then it is not even built); this is the safety net.
        if (!Application.isEditor)
        {
            var simulator = GameObject.Find("XR Device Simulator");
            if (simulator != null)
            {
                simulator.SetActive(false);
                Debug.LogWarning("[PointCloudScene] XR Device Simulator disabled on the device: tag it EditorOnly");
            }
        }
    }

    async void Start()
    {
        if (disableStickLocomotion && (!Application.isEditor || disableStickLocomotionInEditor))
            DisableStickLocomotion();
        _client = new EdgeClient(EdgeClient.ResolveUrl(serverUrl), timeoutSeconds);
        var onDevice = OnDeviceSettings.Load();
        if (Application.isEditor && onDeviceInEditor)
        {
            onDevice ??= new OnDeviceSettings();
            onDevice.model = onDeviceModelInEditor == "meshanything" ? "meshanything" : "meshpad";
            onDevice.package = onDevicePackageInEditor.Length > 0 ? onDevicePackageInEditor
                : System.IO.Path.GetFullPath(System.IO.Path.Combine(Application.dataPath, "..", "..", "..", "checkpoints", "ondevice", onDevice.model));
            onDevice.backend = onDeviceBackendInEditor;
            onDevice.precision = onDevicePrecisionInEditor;
        }
        if (onDevice != null && onDevice.reserve)
        {
            _reserve = new OnDeviceReconstructor(onDevice);
            _split = onDevice.split;
        }
        else if (onDevice != null)
            _onDevice = new OnDeviceReconstructor(onDevice);
        if (showStatusPanel && (statusPanelInEditor || !Application.isEditor))
        {
            var cam = CurrentCamera();
            if (cam != null)
                _panel = StatusPanel.Create(cam.transform);
        }
        if (showLoadingScreen && (loadingScreenInEditor || !Application.isEditor))
        {
            var cam = CurrentCamera();
            if (cam != null)
            {
                _space = LoadingSpace.Enter(cam, FloorHeight());
                _loading = LoadingScreen.Create(cam, LoadingSpace.Layer);
            }
        }
        if (_onDevice == null)
            _ = CheckServer();
        _loaded = await LoadSceneAsync();
        if (!_loaded || this == null)
            return;
        Debug.Log($"[PointCloudScene] mode: {mode}, queue order: {queueOrder}, " +
                  (_onDevice != null ? $"meshes generated on the headset: {_onDevice.Settings.Label}" : $"edge server: {_client.BaseUrl}"));
        if (_onDevice != null)  // the encoder (if any) and the decoder: tens of seconds, in the loading space
            _ = _onDevice.LoadAsync(_objects.Where(o => o != null).Select(o => o.DeviceInput).ToList());
        if (_reserve != null)
            _ = LoadReserveAsync();
        if (warmUpMeshLoading)
            await WarmUpMeshLoadingAsync();  // the first request takes seconds anyway: no need to hold it back
        if (this != null && mode == Mode.ReconstructAllOnStart)
            await ReconstructAll();
    }

    /// <summary>The decoder of the reserve, while the app draws. First of all the conditions, small and needed if the
    /// server is lost meanwhile: those kept from an earlier run, the others from the server.</summary>
    async Task LoadReserveAsync()
    {
        var loading = _reserve.LoadAsync(Array.Empty<ObjectInput>());  // reads the manifest before its first wait
        var kept = _split ? 0 : _objects.Count(o => o != null && _reserve.LoadCondition(o.DeviceInput));
        _ = FetchConditionsAsync();
        await loading;
        if (this != null && ReserveReady)
            Debug.Log($"[PointCloudScene] reserve on the headset ready: {_reserve.Settings.Label}, {kept} conditions kept from before");
    }

    /// <summary>Asks the server for what its encoder made of each sketch, so that the headset can go on without it.</summary>
    async Task FetchConditionsAsync()
    {
        // KnowsPackage: /health can answer while the scene is still loading, before LoadReserveAsync has opened the
        // package (it does on the headset); a condition taken then would look like another model's. LoadReserveAsync asks.
        if (_fetchingConditions || _reserve == null || !_reserve.KnowsPackage ||
            _reserve.State == OnDeviceReconstructor.Status.Failed || !_serverOk || _health == null)
            return;
        if (!_reserve.IsModelOf(_health))
        {
            // with every encoding kept from an earlier run nothing is asked below, and nothing else would tell
            if (!_inFlight.Any(r => r.OnHeadset))  // it may be finishing a mesh of the server that was there before
                GiveUpReserve($"{_health.model} {_health.weights}");
            return;
        }
        if (!_health.condition || _objects.Count == 0 ||
            (!_ready && _health.preparing > 0))  // its encoder is busy with the room: asked when ready
            return;
        _fetchingConditions = true;
        try
        {
            var got = 0;
            var bytes = 0;
            foreach (var o in _objects.ToList())
            {
                if (o == null || !o.HasSketch || !_reserve.Settings.Serves(o.objectId) || _reserve.HasCondition(o.objectId))
                    continue;
                var asked = Time.realtimeSinceStartupAsDouble;
                var (fp16, package, weights, encoderMs) = await _client.ConditionAsync(o.SketchPng, o.objectId);
                if (this == null || fp16 == null)
                    return;  // asked again after the next /health
                if (!_reserve.SetCondition(o.objectId, SafetensorsFile.HalfToFloat(fp16, fp16.Length / 2), package, weights))
                {
                    GiveUpReserve($"package {package}");
                    return;
                }
                ConditionStore.Save(_reserve.PackageId, o.SketchPng, fp16);
                OnDeviceLog.AppendLoad(_reserve.Settings, "condition", Time.realtimeSinceStartupAsDouble - asked, fp16.Length, o.objectId,
                                       FormattableString.Invariant($"encoded by the edge in {encoderMs:F0} ms"));
                got++;
                bytes += fp16.Length;
            }
            if (got > 0)
                Debug.Log($"[PointCloudScene] reserve: {got} conditions from the server ({bytes / 1024} KB)");
        }
        finally
        {
            _fetchingConditions = false;
        }
    }

    /// <summary>The headset cannot go on from this server's tokens: they are another model's.</summary>
    void GiveUpReserve(string what)
    {
        Debug.LogWarning($"[PointCloudScene] the server's model is not the headset's ({what}): no reserve");
        _reserve.Dispose();
        _reserve = null;
    }

    /// <summary>
    /// Loads a tiny mesh made by the server's own exporter (WarmUpMesh) with the mesh material and lets it be drawn
    /// for a few frames, 1 m in front of the camera but 0.1 mm wide, so nobody sees it. glTFast's first load and the
    /// GPU's preparation of the material's shader then happen here, during the app's start, instead of with the
    /// first real mesh, where on the Quest they cost 1-2 s at 50-60 fps (and a first load of ~55 ms instead of 28).
    /// </summary>
    async Task WarmUpMeshLoadingAsync()
    {
        var cam = CurrentCamera();
        if (cam == null)
            return;
        var timer = Stopwatch.StartNew();
        var go = new GameObject("WarmUpMesh");
        go.transform.SetParent(cam.transform, false);
        go.transform.localPosition = new Vector3(0f, 0f, 1f);
        go.transform.localScale = Vector3.one * 1e-4f;
        var loader = go.AddComponent<RuntimeMeshLoader>();
        loader.overrideMaterial = meshMaterial;  // the same material as the real meshes, hence the same shader
        var ok = await loader.LoadFromBytes(WarmUpMesh.Glb, "warm-up");
        if (go != null && _space != null && !_space.Leaving)  // the loading space draws only its own layer
            SetLayer(go, LoadingSpace.Layer);
        var until = Time.frameCount + 3;  // the shader is prepared when the mesh is drawn, not when it is loaded
        while (ok && go != null && Time.frameCount < until)
            await Task.Yield();
        if (go != null)
            Destroy(go);
        Debug.Log($"[PointCloudScene] mesh loading warm-up {(ok ? "done" : "FAILED")} in " +
                  $"{timer.Elapsed.TotalMilliseconds:F0} ms (first load {loader.LastLoadMs:F0} ms)");
    }

    // ------------------------------------------------------------------ scene loading
    public async Task<bool> LoadSceneAsync()
    {
        var jsonPath = $"{sceneFolder}/scene.json";
        try
        {
            _manifest = JsonUtility.FromJson<SceneManifest>(await PointCloudIO.ReadStreamingAssetTextAsync(jsonPath));
        }
        catch (Exception e)
        {
            Fail($"cannot read StreamingAssets/{jsonPath}: {e.Message}\n" +
                 "Build the scene first, from the repository root: python data/scenes/build_scene.py");
            return false;
        }
        if (this == null)
            return false;
        if (_manifest?.objects == null || _manifest.objects.Length == 0)
        {
            Fail($"StreamingAssets/{jsonPath} contains no objects");
            return false;
        }
        if (meshMaterial == null)
            Debug.LogWarning("[PointCloudScene] Mesh Material is empty: assign MeshGrey (Render Face = Both)");
        var points = ResolvePointMaterial();

        foreach (var old in _objects)
            if (old != null)
                Destroy(old.gameObject);
        _objects.Clear();

        int total = 0, sketchBytes = 0;
        foreach (var entry in _manifest.objects)
        {
            float[] cloud;
            try
            {
                cloud = PointCloudIO.ParseXyz(await PointCloudIO.ReadStreamingAssetTextAsync($"{sceneFolder}/{entry.points}"));
            }
            catch (Exception e)
            {
                Debug.LogError($"[PointCloudScene] {entry.id}: cannot read {entry.points}: {e.Message}");
                continue;
            }
            byte[] sketch = null;
            if (!string.IsNullOrEmpty(entry.sketch))
                try
                {
                    sketch = await PointCloudIO.ReadStreamingAssetBytesAsync($"{sceneFolder}/{entry.sketch}");
                }
                catch (Exception e)
                {
                    Debug.LogWarning($"[PointCloudScene] {entry.id}: cannot read {entry.sketch}: {e.Message} " +
                                     "(the object uses its points)");
                }
            if (this == null)
                return false;
            var go = new GameObject(entry.id);
            go.transform.SetParent(transform, false);
            var p = Vector3Of(entry.position, Vector3.zero);
            go.transform.localPosition = PointCloudIO.GltfToUnityPosition(p.x, p.y, p.z);
            go.transform.localRotation = entry.rotation != null && entry.rotation.Length == 4
                ? PointCloudIO.GltfToUnityRotation(entry.rotation[0], entry.rotation[1], entry.rotation[2], entry.rotation[3])
                : Quaternion.identity;
            go.transform.localScale = Vector3Of(entry.scale, Vector3.one);
            var obj = go.AddComponent<SceneObject>();
            obj.Init(entry, cloud, sketch, meshMaterial, points, pointSize, pointColor, showObjectLabels);
            _objects.Add(obj);
            total += obj.PointCount;
            sketchBytes += obj.HasSketch ? obj.SketchBytes : 0;
        }

        var t = _manifest.totals;
        (_scenePoints, _sceneSketchBytes) = (total, sketchBytes);
        Debug.Log($"[PointCloudScene] '{_manifest.name}': {_objects.Count} objects, {total} points " +
                  $"({total * 12 / 1024f:F1} KB as float32), {_objects.Count(o => o.HasSketch)} sketches " +
                  $"({sketchBytes / 1024f:F1} KB as PNG). The original meshes would be {t?.source_triangles} " +
                  $"triangles (~{(t?.source_mesh_bytes ?? 0) / 1024f:F0} KB).");
        ApplyInput(force: true);
        return _objects.Count > 0;
    }

    /// <summary>Tells every object whether to show and send its sketch or its points; called when the scene is loaded
    /// and after every /health answer (the server, hence what it takes, can change while the app runs).</summary>
    void ApplyInput(bool force = false)
    {
        var sketches = UseSketches;
        if (!force && sketches == _sketchesInUse)
            return;
        var changed = sketches != _sketchesInUse;
        _sketchesInUse = sketches;
        foreach (var o in _objects)
            if (o != null)
            {
                if (changed)
                    o.ForgetCachedMesh();  // a mesh made from the other representation (or by another model)
                o.UseSketch(sketches);
            }
        if (_objects.Count > 0)
            Debug.Log($"[PointCloudScene] objects shown and sent as {(sketches ? "sketches" : "points")} " +
                      $"(Input {input}, server input '{_health?.input}')");
    }

    Material ResolvePointMaterial()
    {
        if (pointMaterial != null)
            return pointMaterial;
        // Assets/Resources/PointCloud.mat: anything in Resources is always included in the build, shader too
        var material = Resources.Load<Material>("PointCloud");
        if (material != null)
            return material;
        var shader = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Sprites/Default");
        if (shader == null)
        {
            Debug.LogError("[PointCloudScene] no particle shader found: assign Point Material");
            return null;
        }
        // the particle colour (Point Color) multiplies the material colour, which stays white
        return new Material(shader) { name = "PointCloud (runtime)" };
    }

    /// <summary>
    /// Turns off every locomotion provider of the XR Interaction Toolkit (continuous move, snap/continuous turn,
    /// teleport, grab move, climb). They all read the thumbsticks or the hands to move the rig; head tracking, which
    /// is what moves the camera when the user walks or turns, does not depend on them.
    /// </summary>
    void DisableStickLocomotion()
    {
        var providers = FindObjectsByType<LocomotionProvider>(FindObjectsInactive.Include, FindObjectsSortMode.None);
        foreach (var p in providers)
            p.enabled = false;
        _locomotionOff = providers.Length;
        Debug.Log($"[PointCloudScene] thumbstick locomotion off ({providers.Length} providers disabled): " +
                  "the rig only moves with the head");
    }

    void Fail(string message)
    {
        _sceneError = message.Split('\n')[0];  // only the scene's loading fails like this: the loading screen shows it
        Debug.LogError("[PointCloudScene] " + message);
        _lastEvent = "<color=#ff6060>" + message.Split('\n')[0] + "</color>";
    }

    // ------------------------------------------------------------------ server state
    async Task CheckServer()
    {
        if (_checkingServer || _client == null)
            return;
        _checkingServer = true;
        try
        {
            _healthTries++;
            var roundTrip = Stopwatch.StartNew();
            var (ok, info, health) = await _client.HealthAsync();
            if (this == null)
                return;
            if (ok || health != null)
                _healthRttMs = roundTrip.Elapsed.TotalMilliseconds;
            if (!ok && health != null && health.status == "starting")
            {
                _startingAt = Time.realtimeSinceStartupAsDouble;
                // the server process runs but is loading its model (edge/startup.py): not reachable for meshes yet
                if (_serverOk)
                    Debug.LogWarning($"[PointCloudScene] edge server at {_client.BaseUrl} restarted: loading its model");
                else if (_starting == null)
                    Debug.Log($"[PointCloudScene] edge server at {_client.BaseUrl} is starting: {health.phase} {health.detail}");
                _starting = _lastStarting = health;
                _serverOk = false;
                _healthFailures = 0;
                _serverInfo = $"starting ({health.elapsed_s:F0} s): {health.detail}";
            }
            else if (ok && _wasLost && _reserve != null && health != null && health.preparing > 0)
            {
                // just started again and busy encoding the scene's objects: its answers would be slow enough to look lost
                _serverInfo = $"starting again, {health.preparing} objects to go";
            }
            else if (ok)
            {
                _starting = null;
                if (health != null)
                    _preparingTotal = Math.Max(_preparingTotal, Math.Max(health.preparing_total, health.preparing));
                _wasLost = false;
                if (!_serverOk)
                    Debug.Log($"[PointCloudScene] edge server reachable at {_client.BaseUrl} ({info})");
                _serverOk = true;
                _serverInfo = info;
                _healthFailures = 0;
                if (health != null)
                {
                    _health = health;
                    ApplyInput();
                }
                _ = FetchConditionsAsync();
            }
            else
            {
                _starting = null;
                _healthFailures++;
                // Once it has been reachable, one miss is not enough (a busy server may answer late): two in a row.
                if (!_serverOk || _healthFailures >= 2)
                {
                    if (_serverOk || _serverInfo == "not checked yet")
                        Debug.LogWarning($"[PointCloudScene] edge server NOT reachable at {_client.BaseUrl}: {info}");
                    _serverOk = false;
                    _serverInfo = info;
                }
            }
        }
        finally
        {
            _checkingServer = false;
            // while all is well, a light check every 5 s; right after a miss, look again soon; when down, every 3 s;
            // at start and while the server loads, every second (the loading screen follows it)
            _nextServerCheck = Time.unscaledTime + (!_ready || _starting != null ? 1f
                : _serverOk ? (_healthFailures > 0 ? 1f : 5f) : 3f);
        }
    }

    // ------------------------------------------------------------------ per frame
    void Update()
    {
        var dt = Time.unscaledDeltaTime;
        if (dt > 0f)
            _fps = _fps <= 0f ? 1f / dt : Mathf.Lerp(_fps, 1f / dt, 0.05f);
        // Poll /health all the time, not only when the server is down: otherwise a server that disappears is noticed
        // only by the next request, which may never come (nothing in view needs a mesh). Not while a request is
        // running: its failure would tell us anyway, and a busy server could answer /health late.
        if (_onDevice == null && Time.unscaledTime >= _nextServerCheck && EdgeRequests == 0 && !_busy)
            _ = CheckServer();
        if (!_startupOver && StartupDone)
            EndStartup();
        if (_loading != null && !_startupOver && Time.unscaledTime >= _nextLoadingUpdate)
        {
            _nextLoadingUpdate = Time.unscaledTime + 0.25f;
            _loading.Show("Startup", StartupSubtitle(), Time.realtimeSinceStartupAsDouble, StartupSections());
        }
        if (_panel != null)
        {
            var showPanel = _loading == null;  // the loading screen says it all meanwhile
            if (_panel.gameObject.activeSelf != showPanel)
                _panel.gameObject.SetActive(showPanel);
            if (showPanel && Time.unscaledTime >= _nextPanelUpdate)
            {
                _nextPanelUpdate = Time.unscaledTime + 0.25f;
                if (_loaded)
                    _panel.SetRoom(_objects);
                _panel.Show(PanelStatus(), Progress);
            }
        }
        // Nothing is asked for (and no wait is counted) before the room is shown, with the edge as with the model on the
        // headset: the start is over then
        if (mode == Mode.OnDemand && _loaded && _ready && Time.unscaledTime >= _nextCheck)
        {
            _nextCheck = Time.unscaledTime + checkIntervalSeconds;
            OnDemandStep();
        }
    }

    /// <summary>What generates the meshes on the headset: the model alone, or the split's, which makes every mesh from
    /// what the edge encoded; null when the edge makes them (the reserve only finishes those it lost).</summary>
    OnDeviceReconstructor Generator => _onDevice ?? (_split ? _reserve : null);

    /// <summary>ondevice.json all_objects: every object counts as in view, so the headset generates them all one after
    /// the other wherever it looks (a measured run nobody watches; the visible-to-mesh times then start when the room
    /// opens): with the model on the headset alone, and in the split.</summary>
    bool AllObjects => Generator != null && Generator.Settings.all_objects;

    void OnDemandStep()
    {
        var cam = CurrentCamera();
        if (cam == null)
            return;

        GeometryUtility.CalculateFrustumPlanes(cam, _planes);
        var camPos = cam.transform.position;
        var now = Time.realtimeSinceStartupAsDouble;
        var everyObject = AllObjects ? Generator.Settings : null;
        foreach (var o in _objects)
        {
            if (o == null)
                continue;
            var b = o.WorldBounds;
            b.Expand(2f * viewMargin);
            var visible = (everyObject != null && everyObject.Serves(o.objectId)) ||  // not the objects left out
                          (Vector3.Distance(camPos, b.center) <= maxDistance && GeometryUtility.TestPlanesAABB(_planes, b));
            if (visible)
            {
                // A waiting period starts when the object enters the view with none pending, or after it was away
                // for a while. Turning the camera away and back for a moment must not restart the clock, or the
                // measured wait would be shorter than what the user really experienced; nor must looking away while
                // its request is running (with a real model that takes minutes, the user does look around).
                var requestRunning = o.state == SceneObject.State.Requesting;
                if (!o.inView && (o.VisibleSince < 0 || (!requestRunning && now - o.LastSeen > releaseAfterSeconds)))
                    o.VisibleSince = now;
                o.LastSeen = now;
            }
            o.inView = visible;
            if (!visible && o.state == SceneObject.State.MeshReady && now - o.LastSeen > releaseAfterSeconds)
            {
                o.RemoveMesh();
                o.VisibleSince = -1;
                Debug.Log($"[PointCloudScene] {o.objectId}: out of view for {releaseAfterSeconds:F0} s, mesh removed " +
                          $"(back to points){(o.HasCachedMesh ? ", glb kept in cache" : "")}");
            }
        }

        // A mesh already in memory needs no network: show it at once, even while a request is running.
        if (cacheMeshes)
            foreach (var o in _objects)
                if (o != null && o.inView && o.state == SceneObject.State.PointsOnly && o.HasCachedMesh)
                    _ = ServeFromCache(o);  // sets the state synchronously, so it is not picked up twice

        // Only objects in view are asked for; with a server that generates several together, up to that many at once.
        while (EdgeRequests < MaxInFlight && !_busy && CanServe)
        {
            var next = PickNext(cam.transform, now);
            if (next == null)
                break;
            _ = Serve(next);  // adds it to _inFlight and marks it Requesting before returning
        }
        // The server is lost, or only encodes: the headset generates, one object at a time.
        if (_onDevice == null && (_split || !_serverOk) && ReserveReady && !_busy && _inFlight.Count == 0)
        {
            var next = PickNext(cam.transform, now, onReserve: true);
            if (next != null)
                _ = ServeOnReserve(next);
        }
        // The server is full: the headset makes one of the objects that wait for their turn, the last asked for, which is the
        // one the server would come back to last.
        if (CanHelp && !_busy && !_inFlight.Any(r => r.OnHeadset))
        {
            var next = _inFlight.LastOrDefault(r => r.Object != null && r.Object.StillSince >= 0 && !r.Object.ReserveFailed &&
                                                    _reserve.HasCondition(r.Object.objectId) && _reserve.Settings.Serves(r.Object.objectId));
            if (next != null)
                _ = Help(next.Object);
        }
    }

    Camera CurrentCamera()
    {
        var cam = Camera.main;
        if (cam == null)
            cam = FindFirstObjectByType<Camera>();
        if (cam == null && !_cameraWarned)
        {
            Debug.LogWarning("[PointCloudScene] no camera found: on-demand needs a camera tagged MainCamera");
            _cameraWarned = true;
        }
        return cam;
    }

    /// <summary>
    /// The object in view to ask for next: the one closest to the centre of the view or, with Queue Order = Nearest,
    /// the nearest one. A failed object competes again only when asking can help and its pause is over: otherwise a
    /// near object that the server cannot finish would be asked for forever and the others would never get a turn.
    /// onReserve: for the headset, with the server lost: at once, if it has what it needs of the object.
    /// </summary>
    SceneObject PickNext(Transform cam, double now, bool onReserve = false)
    {
        SceneObject best = null;
        var bestScore = float.MaxValue;
        foreach (var o in _objects)
        {
            if (o == null || !o.inView || _inFlight.Any(r => r.Object == o))
                continue;
            if (onReserve && (o.ReserveFailed || !_reserve.HasCondition(o.objectId) || !_reserve.Settings.Serves(o.objectId)))
                continue;
            var needsMesh = o.state == SceneObject.State.PointsOnly ||
                            (o.state == SceneObject.State.Failed && o.WillRetry &&
                             (now - o.FailedAt > RetryPause(o) || (onReserve && o.LastFailure == SceneObject.Failure.Connection)));
            if (!needsMesh)
                continue;
            var toObject = o.WorldBounds.center - cam.position;
            var score = onReserve && o.InterruptedAtTheEnd ? -1  // ready at once: it must not wait for the others
                : queueOrder == QueueOrder.CenterOfView ? Vector3.Angle(cam.forward, toObject) : toObject.magnitude;
            if (score < bestScore)
            {
                bestScore = score;
                best = o;
            }
        }
        return best;
    }

    /// <summary>Seconds to wait before asking again for a failed object (meaningful only when it WillRetry).</summary>
    double RetryPause(SceneObject o) =>
        o.LastFailure == SceneObject.Failure.Connection
            ? retryAfterSeconds  // requests were paused until /health answered: the server is back, ask again
            : Math.Min(retryAfterSeconds * Math.Pow(2, Math.Max(0, o.FailedAttempts - 1)), MaxRetryPauseSeconds);

    void OnDestroy()
    {
        _onDevice?.Dispose();  // frees the model's memory (GPU buffers) at once
        _reserve?.Dispose();
    }

    /// <summary>Asks the edge for the object's mesh (or generates it on the headset). Up to MaxInFlight at once: the
    /// others wait for their turn.</summary>
    async Task Serve(SceneObject o)
    {
        var request = new InFlightRequest { Object = o, Since = Time.realtimeSinceStartupAsDouble };
        _inFlight.Add(request);
        // "[Progress]" lines: quest.py session prints them in the PC's console (requested / done / failed)
        Debug.Log($"[Progress] {o.objectId}: requested {(_onDevice != null ? "on the headset" : "to the Edge")}");
        var durationKey = DurationKey(o);  // fixed now: the server's model cannot change during the request
        try
        {
            var waitedMs = WaitedMs(o);
            if (_onDevice != null)
            {
                await ServeOnDevice(o, durationKey, waitedMs);
                return;
            }
            var row = await o.ReconstructAsync(_client, "on-demand", cacheMeshes, _health?.stream ?? false,
                                               _reserve != null ? SilenceWithReserve : SilenceWithout);
            if (this == null || o == null)
                return;
            if (row == null && o.FinishedByHelp)
                return;  // Help has told of it
            if (row == null)
            {
                if (o.LastFailure == SceneObject.Failure.Connection)
                {
                    _serverOk = false;  // stop sending until /health answers again
                    _wasLost = true;
                    _serverInfo = o.LastError.Split('\n')[0];
                    _nextServerCheck = Time.unscaledTime + 1f;
                }
                if (o.NotServedByChoice)
                    return;  // the server serves only some objects (--objects): counted as "not served", no alarm
                var next = o.LastFailure == SceneObject.Failure.Connection && _reserve != null &&
                           _reserve.State != OnDeviceReconstructor.Status.Failed ? "the headset goes on"
                    : o.WillRetry ? $"retry in {RetryPause(o):F0} s" : $"{o.LastFailure}, not retried";
                Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: failed after {(Time.realtimeSinceStartupAsDouble - request.Since):F1} s, ") +
                          $"{o.LastError.Split('\n')[0]} ({next})");
                _lastEvent = $"<color=#ff6060>{o.objectId}: {o.LastError.Split('\n')[0]}</color> ({next})";
                return;
            }
            if (durationKey != null && !o.WasShared)  // the estimate for the next time this object is asked to this model
            {
                PlayerPrefs.SetFloat(durationKey, (float)(row.Value.TotalMs / 1000.0));
                PlayerPrefs.Save();
            }
            LogOnDemand(o, row, waitedMs);
        }
        finally
        {
            _inFlight.Remove(request);
        }
    }

    /// <summary>The server is full and the object waits for its turn: the headset goes on with it. Its request stays open.</summary>
    async Task Help(SceneObject o)
    {
        var request = new InFlightRequest { Object = o, Since = Time.realtimeSinceStartupAsDouble, OnHeadset = true };
        _inFlight.Add(request);
        var edgeTokens = o.StreamedTokens;
        var stillMs = (request.Since - o.StillSince) * 1e3;
        var first = double.NaN;
        Debug.Log($"[Progress] {o.objectId}: the edge is full, the headset goes on after {edgeTokens} tokens");
        try
        {
            var waitedMs = WaitedMs(o);
            var r = await o.HelpAsync(_reserve, _client, cacheMeshes, () => first = Time.realtimeSinceStartupAsDouble);
            if (this == null || o == null || r == null)
                return;
            var seconds = Time.realtimeSinceStartupAsDouble - request.Since;
            if (!r.Ok)
            {
                Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: left to the edge after {seconds:F1} s on the headset ({(string.IsNullOrEmpty(r.Error) ? "overtaken" : r.Error)})"));
                return;
            }
            var g = r.Last;
            var made = g.Tokens.Count - g.Resumed;
            var restartMs = double.IsNaN(first) ? seconds * 1e3 : (first - request.Since) * 1e3;
            if (logToCsv)
                EdgeTimingLog.AppendReserve(o.objectId, edgeTokens, made, stillMs, 0, restartMs, seconds * 1e3 - restartMs,
                                            g.StepPercentile(0.5), g.HeldMs, g.LongestHoldMs, "full");
            LogEvent(o, "help", r.TotalMs, g.PrefillMs + g.ResumeMs + g.DecodeMs, 0, waitedMs, true,
                     $"finished on the headset, the edge was full: {edgeTokens} tokens from the edge, {made} here, " +
                     $"resumed after {restartMs:F0} ms, {g.StepPercentile(0.5):F0} ms per pass",
                     $"{o.objectId}: {{0:F1}} s, finished on the headset",
                     $", {g.Tokens.Count} tokens, {edgeTokens} from the edge");
        }
        finally
        {
            _inFlight.Remove(request);
        }
    }

    /// <summary>The server is lost: the headset generates the object, from the pieces the server had sent of it.</summary>
    async Task ServeOnReserve(SceneObject o)
    {
        var request = new InFlightRequest { Object = o, Since = Time.realtimeSinceStartupAsDouble, OnHeadset = true };
        _inFlight.Add(request);
        var edgeTokens = o.StreamedTokens;
        var (silentMs, turnMs) = o.Interrupted ? (o.SilentMs, (request.Since - o.FailedAt) * 1e3) : (0, 0);
        var first = double.NaN;
        Debug.Log($"[Progress] {o.objectId}: requested on the headset, " +
                  (edgeTokens > 0 ? $"the edge was lost after {edgeTokens} tokens" : _split ? "encoded by the edge" : "the edge is not there"));
        try
        {
            var waitedMs = WaitedMs(o);
            var r = await o.ReconstructOnReserveAsync(_reserve, cacheMeshes, () =>
            {
                first = Time.realtimeSinceStartupAsDouble;
                Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: resumed on the headset after {first - request.Since:F2} s"));
            });
            if (this == null || o == null || r == null)
                return;
            var seconds = Time.realtimeSinceStartupAsDouble - request.Since;
            if (!r.Ok)
            {
                Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: failed after {seconds:F1} s, {r.Error} (on the headset)"));
                _lastEvent = $"<color=#ff6060>{o.objectId}: {r.Error}</color> (on the headset)";
                return;
            }
            var g = r.Last;
            var made = g.Tokens.Count - g.Resumed;
            if (g.Resumed == 0)  // a whole mesh: the estimate for the next time
            {
                PlayerPrefs.SetFloat(HeadsetKey(_reserve.Settings, o), (float)seconds);
                PlayerPrefs.Save();
            }
            if (r.Attempts > 1)
                edgeTokens = 0;  // the edge's sequence did not decode in the end: this mesh is another one
            var restartMs = double.IsNaN(first) ? seconds * 1e3 : (first - request.Since) * 1e3;
            if (logToCsv)
                EdgeTimingLog.AppendReserve(o.objectId, edgeTokens, made, silentMs, turnMs, restartMs,
                                            seconds * 1e3 - restartMs, g.StepPercentile(0.5), g.HeldMs, g.LongestHoldMs,
                                            _split ? "split" : "lost");
            LogEvent(o, "reserve", r.TotalMs, g.PrefillMs + g.ResumeMs + g.DecodeMs, 0, waitedMs, true,
                     $"generated on the headset, {(_split ? "encoded by the edge" : "edge lost")}: {edgeTokens} tokens from the edge, {made} here, " +
                     $"resumed after {restartMs:F0} ms, {g.StepPercentile(0.5):F0} ms per pass",
                     $"{o.objectId}: {{0:F1}} s, {(edgeTokens > 0 ? "finished" : "made")} on the headset",
                     $", {g.Tokens.Count} tokens, {edgeTokens} from the edge");
        }
        finally
        {
            _inFlight.Remove(request);
        }
    }

    /// <summary>Generates the object's mesh on the headset (no server), as Serve does with the edge.</summary>
    async Task ServeOnDevice(SceneObject o, string durationKey, double waitedMs)
    {
        // an object without the model's input (MeshPad: no sketch) fails at once ("no sketch encoded"): Refused, not asked again
        var r = await o.ReconstructOnDeviceAsync(_onDevice, cacheMeshes);
        if (this == null || o == null || r == null)
            return;
        var g = r.Last;
        if (!r.Ok)
        {
            if (o.NotServedByChoice)
                return;  // not one of ondevice.json's objects: counted as "not served", no alarm
            Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: failed after {r.TotalMs / 1000:F1} s, ") + $"{r.Error} " +
                      $"({o.LastFailure}{(o.WillRetry ? $", retry in {RetryPause(o):F0} s" : ", not retried")})");
            _lastEvent = $"<color=#ff6060>{o.objectId}: {r.Error}</color> ({o.LastFailure}" +
                         $"{(o.WillRetry ? $", retry in {RetryPause(o):F0} s" : ", not retried")})";
            return;
        }
        PlayerPrefs.SetFloat(durationKey, (float)(r.TotalMs / 1000.0));
        PlayerPrefs.Save();
        var how = $"generated on the headset ({_onDevice.Settings.Label}): {g.Tokens.Count} tokens in {g.Steps} steps, " +
                  $"{g.TokensPerSecond:F1} tokens/s, prefill {g.PrefillMs:F0} ms, attempt {r.Attempts}, " +
                  $"{o.MeshTriangles} triangles, mesh built in {o.LastLoadMs:F1} ms";
        LogEvent(o, "device", r.TotalMs, g.PrefillMs + g.DecodeMs, 0, waitedMs, true, how,
                 $"{o.objectId}: {r.TotalMs / 1000:F1} s on the headset ({g.Tokens.Count} tokens, {g.TokensPerSecond:F0}/s)",
                 $", {g.Tokens.Count} tokens, {g.Steps} steps");
    }

    /// <summary>Shows a mesh kept in memory: no network, so it does not wait for the edge request in flight.</summary>
    async Task ServeFromCache(SceneObject o)
    {
        var waitedMs = WaitedMs(o);
        if (!await o.ShowCachedMeshAsync())
            return;
        if (this == null || o == null)
            return;
        LogOnDemand(o, null, waitedMs);
    }

    /// <summary>Time since the object started waiting for a mesh (in view without one).</summary>
    static double WaitedMs(SceneObject o) =>
        o.VisibleSince >= 0 ? (Time.realtimeSinceStartupAsDouble - o.VisibleSince) * 1e3 : 0;

    /// <summary>Console line, panel line and CSV rows for one object that has just got its mesh (row == null: cache).</summary>
    void LogOnDemand(SceneObject o, EdgeTimingLog.Row? row, double waitedMs)
    {
        var fromCache = row == null;
        if (!fromCache && logToCsv)
            EdgeTimingLog.Append(row.Value);
        var streamed = !fromCache && row.Value.FirstMs < row.Value.TotalMs;
        LogEvent(o, fromCache ? "cache" : "edge", row?.RoundTripMs ?? 0, row?.ServerMs ?? 0, row?.BytesDown ?? 0, waitedMs,
                 streamed,
                 fromCache ? "from the cache, no request" : EdgeTimingLog.Describe(row.Value),
                 fromCache ? null : $"{o.objectId}: {{0:F2}} s (round trip {row.Value.RoundTripMs:F0} ms, network {row.Value.NetworkMs:F0} ms)");
    }

    /// <summary>The on-demand event of an object that has just got its mesh: Console, panel and ondemand_events.csv.
    /// source: edge, reserve (by the headset because the edge was lost), help (because it was full), device (generated on the headset) or cache;
    /// inPieces: the mesh was shown piece by piece; panelLine null = "<id>: N ms (cache)", {0} = seconds.</summary>
    void LogEvent(SceneObject o, string source, double roundTripMs, double serverMs, int bytesDown, double waitedMs,
                  bool inPieces, string how, string panelLine, string progressExtra = "")
    {
        var visibleToMeshMs = o.VisibleSince >= 0 ? (Time.realtimeSinceStartupAsDouble - o.VisibleSince) * 1e3 : 0;
        var visibleToFirstMs = inPieces && o.FirstPieceAt >= 0 && o.VisibleSince >= 0
            ? Math.Max(0, (o.FirstPieceAt - o.VisibleSince) * 1e3) : visibleToMeshMs;
        o.VisibleSince = -1;  // served: the next waiting period starts the next time it needs a mesh
        var inView = _objects.Count(x => x != null && x.inView);
        var shown = _objects.Count(x => x != null && x.state == SceneObject.State.MeshReady);
        if (source != "cache")
            Debug.Log(FormattableString.Invariant($"[Progress] {o.objectId}: done in {roundTripMs / 1000:F1} s, {o.MeshTriangles} triangles{progressExtra} (in view -> mesh {visibleToMeshMs / 1000:F1} s)"));
        Debug.Log($"[PointCloudScene] {o.objectId}: in view -> mesh shown in {visibleToMeshMs:F0} ms " +
                  $"(waited {waitedMs:F0} ms before its request) | {how} | meshes shown {shown}/{_objects.Count}");
        _lastEvent = panelLine == null ? $"{o.objectId}: {visibleToMeshMs:F0} ms (cache)"
                                       : string.Format(panelLine, visibleToMeshMs / 1000);
        if (!logToCsv)
            return;
        EdgeTimingLog.AppendOnDemand(new EdgeTimingLog.OnDemandEvent
        {
            ObjectId = o.objectId, Source = source,
            VisibleToMeshMs = visibleToMeshMs, WaitedMs = waitedMs,
            VisibleToFirstMs = visibleToFirstMs,
            RoundTripMs = roundTripMs, ServerMs = serverMs, LoadMs = o.LastLoadMs,
            Triangles = o.MeshTriangles, BytesDown = bytesDown,
            ObjectsInView = inView, MeshesShown = shown
        });
    }

    // ------------------------------------------------------------------ start (loading space and screen)
    /// <summary>The edge answers and has encoded the room's objects (/health preparing 0).</summary>
    bool EdgePrepared => _serverOk && (_health == null || _health.preparing <= 0);

    /// <summary>The start is over: the objects can be served. With the edge: it has its model and the room's sketches
    /// (in split mode also the decoder on the headset is loaded); with an edge that does not answer at all (not even
    /// "starting") the reserve, once ready, goes on by itself as when the edge is lost later, if it has the encoder's
    /// output of some object from an earlier session (without it the room would stay empty: the edge is waited for). On
    /// the headset alone: its model is loaded (or failed: the status panel says why).</summary>
    bool StartupDone
    {
        get
        {
            if (!_loaded)
                return false;
            if (_onDevice != null)
                return _onDevice.State != OnDeviceReconstructor.Status.Loading;
            if (EdgePrepared)
                return !(_split && _reserve != null && _reserve.State == OnDeviceReconstructor.Status.Loading);
            return ReserveReady && ReserveObjects > 0 && _starting == null && !_serverOk && _healthFailures >= 5;
        }
    }

    /// <summary>The objects the reserve can make without the edge: it has the encoder's output of their sketch.</summary>
    int ReserveObjects => _reserve == null ? 0 : _objects.Count(o => o != null && _reserve.HasCondition(o.objectId));

    /// <summary>The start is over: the loading screen shows its last state for a moment, then the loading space fades
    /// out into the room (EnterRoom). Without a loading space (the editor) the room is there already.</summary>
    void EndStartup()
    {
        _startupOver = true;
        var now = Time.realtimeSinceStartupAsDouble;
        foreach (var t in _stepTimes.Values)
            if (t[1] < 0)
                t[1] = now;
        var sections = StartupSections();
        Debug.Log($"[PointCloudScene] start over after {now:F1} s: " + string.Join(" | ", sections
            .SelectMany(s => s.Lines).Select(l => l.Seconds >= 0 ? FormattableString.Invariant($"{l.Text} {l.Seconds:F1} s") : l.Text)));
        string title;
        var warning = true;
        var hold = 1.2f;
        if (_onDevice != null && _onDevice.State == OnDeviceReconstructor.Status.Failed)
            (title, hold) = ("Model not loaded on the headset", 8f);  // its line says why
        else if (_onDevice == null && !EdgePrepared)
            (title, hold) = ($"Edge server not reachable · reserve on the headset: {ReserveObjects}/{_objects.Count} objects", 3f);
        else
            (title, warning) = ($"Ready · {LoadingScreen.Seconds(now)}", false);
        if (_loading != null)
            _loading.Finish(title, StartupSubtitle(), sections, warning);
        StartCoroutine(EnterRoomAfter(_space != null ? hold : 0f));
    }

    IEnumerator EnterRoomAfter(float seconds)
    {
        if (seconds > 0f)
            yield return new WaitForSecondsRealtime(seconds);
        if (_space != null)
            _space.Leave(EnterRoom);
        else
            EnterRoom();
    }

    /// <summary>The room is drawn: from now the objects in view are served.</summary>
    void EnterRoom()
    {
        _ready = true;
        if (_loading != null)
        {
            _loading.Close();
            _loading = null;
        }
        Debug.Log($"[PointCloudScene] in the room after {Time.realtimeSinceStartupAsDouble:F1} s: objects served from now");
        _ = FetchConditionsAsync();  // held back while the edge's encoder was busy with the room
    }

    /// <summary>The room's floor, for the loading space's grid.</summary>
    static float FloorHeight()
    {
        var floor = GameObject.Find("Plane");
        return floor != null ? floor.transform.position.y : 0f;
    }

    static void SetLayer(GameObject go, int layer)
    {
        go.layer = layer;
        foreach (Transform child in go.transform)
            SetLayer(child.gameObject, layer);
    }

    /// <summary>When a step started and ended (realtimeSinceStartup), from what Update saw: started is the first time
    /// it was in progress, ended the first time it was done.</summary>
    double StepSeconds(string key, LoadingScreen.StepState state)
    {
        var now = Time.realtimeSinceStartupAsDouble;
        if (!_stepTimes.TryGetValue(key, out var t))
        {
            if (state == LoadingScreen.StepState.Pending)
                return -1;
            _stepTimes[key] = t = new[] { now, -1.0 };
        }
        if (state == LoadingScreen.StepState.Done && t[1] < 0)
            t[1] = now;
        return state == LoadingScreen.StepState.Done ? t[1] - t[0] : now - t[0];
    }

    static readonly CultureInfo En = CultureInfo.InvariantCulture;

    /// <summary>What this start is: where the meshes are made, with which model and settings.</summary>
    string StartupSubtitle()
    {
        var parts = new List<string>();
        if (_onDevice != null)
        {
            var s = _onDevice.Settings;
            parts.Add($"on the headset · {s.Display} · {s.backend.ToUpperInvariant()} {s.precision}");
            if (s.encoder == "start")
                parts.Add(s.InputKind == "points" ? "point clouds encoded at start" : "sketches encoded at start");
            if (s.all_objects)
                parts.Add("all objects");
            return string.Join(" · ", parts);
        }
        parts.Add($"edge {EffectiveServerUrl}");
        var label = !string.IsNullOrEmpty(_health?.label) ? _health.label : _lastStarting?.label;
        if (!string.IsNullOrEmpty(label))
            parts.Add(label);
        if (_health != null && _health.max_batch > 1)
            parts.Add($"batch {_health.max_batch}");
        if (_reserve != null)
            parts.Add($"{(_split ? "split: decoder" : "reserve")} on the headset " +
                      $"{_reserve.Settings.backend.ToUpperInvariant()} {_reserve.Settings.precision}");
        if (AllObjects)
            parts.Add("all objects");
        return string.Join(" · ", parts);
    }

    /// <summary>The start as the loading screen shows it: what the headset loads, and what the edge server loads.</summary>
    List<LoadingScreen.Section> StartupSections()
    {
        var headset = new List<LoadingScreen.Line> { SceneLine() };
        var sections = new List<LoadingScreen.Section>
        {
            new LoadingScreen.Section { Title = $"HEADSET  {SystemInfo.deviceModel}", Lines = headset }
        };
        if (_onDevice != null)
        {
            headset.AddRange(DeviceLines(_onDevice, ""));
            return sections;
        }
        headset.Add(ConnectionLine());
        if (_reserve != null)
            headset.AddRange(DeviceLines(_reserve, _split ? "decoder · " : "reserve · "));
        if (_reserve != null && !_split && _reserve.KnowsPackage)
            headset.Add(new LoadingScreen.Line
            {
                Text = $"reserve · encoder output on disk: {ReserveObjects}/{_objects.Count(o => o != null && o.HasSketch)} sketches (fp16)",
                State = ReserveObjects > 0 ? LoadingScreen.StepState.Done : LoadingScreen.StepState.Pending, Seconds = -1
            });
        sections.Add(new LoadingScreen.Section { Title = $"EDGE SERVER  {EffectiveServerUrl}", Lines = ServerLines() });
        return sections;
    }

    LoadingScreen.Line SceneLine()
    {
        if (_sceneError != null)
            return new LoadingScreen.Line
            {
                Text = $"scene.json {sceneFolder}", State = LoadingScreen.StepState.Failed, Note = _sceneError,
                Seconds = StepSeconds("scene", LoadingScreen.StepState.Failed)
            };
        if (!_loaded)
            return new LoadingScreen.Line
            {
                Text = $"scene.json {sceneFolder} · objects, point clouds, sketches", State = LoadingScreen.StepState.Current,
                Seconds = StepSeconds("scene", LoadingScreen.StepState.Current)
            };
        return new LoadingScreen.Line
        {
            Text = $"scene.json {_manifest?.name} · {_objects.Count} objects · {_scenePoints.ToString("N0", En)} points " +
                   $"({LoadingScreen.Size(_scenePoints * 12L)}) · {_objects.Count(o => o != null && o.HasSketch)} sketches " +
                   $"({LoadingScreen.Size(_sceneSketchBytes)})",
            State = LoadingScreen.StepState.Done, Seconds = StepSeconds("scene", LoadingScreen.StepState.Done)
        };
    }

    /// <summary>GET /health: the first answer (503 while the server loads, 200 when it is up) and its round trip.</summary>
    LoadingScreen.Line ConnectionLine()
    {
        var answered = _serverOk || _starting != null || _lastStarting != null || _health != null;
        var rtt = _healthRttMs >= 0 ? $" · RTT {_healthRttMs.ToString("0", En)} ms" : "";
        if (answered)
            return new LoadingScreen.Line
            {
                Text = $"GET /health · HTTP {(_serverOk ? "200 OK" : _starting != null ? "503 starting" : "no answer now")}{rtt}",
                State = LoadingScreen.StepState.Done, Seconds = StepSeconds("reach", LoadingScreen.StepState.Done)
            };
        return new LoadingScreen.Line
        {
            Text = $"GET {EffectiveServerUrl}/health", State = LoadingScreen.StepState.Current,
            Seconds = StepSeconds("reach", LoadingScreen.StepState.Current),
            Note = _healthTries > 0 ? $"no answer ({_serverInfo}) · attempt {_healthTries}" : ""
        };
    }

    /// <summary>The server's steps: those it finished (each with its own time), the one in progress (counted when it
    /// can be: decoder layers, CUDA graphs), then the room's objects it encodes once it answers.</summary>
    List<LoadingScreen.Line> ServerLines()
    {
        var lines = new List<LoadingScreen.Line>();
        var steps = _starting?.steps ?? (_health?.steps != null && _health.steps.Length > 0 ? _health.steps : _lastStarting?.steps);
        if (steps != null)
            foreach (var step in steps)
                lines.Add(new LoadingScreen.Line { Text = step.text, State = LoadingScreen.StepState.Done, Seconds = step.s });
        if (_starting != null)
            lines.Add(new LoadingScreen.Line
            {
                Text = !string.IsNullOrEmpty(_starting.detail) ? _starting.detail : $"process up · {_starting.phase}",
                State = LoadingScreen.StepState.Current, Done = _starting.done, Total = _starting.total,
                Seconds = _starting.phase_s + (Time.realtimeSinceStartupAsDouble - _startingAt)  // ticks between answers
            });
        if (_serverOk && (_preparingTotal > 0 || (_health != null && _health.preparing > 0)))
        {
            var total = Math.Max(_preparingTotal, _health?.preparing ?? 0);
            var left = _health?.preparing ?? total;
            var state = EdgePrepared ? LoadingScreen.StepState.Done : LoadingScreen.StepState.Current;
            lines.Add(new LoadingScreen.Line
            {
                Text = !string.IsNullOrEmpty(_health?.preparing_text) ? _health.preparing_text
                    : $"prefetch · {total} sketches · encode (cpu) + prefill of each start",  // an older server: MeshInPainting's
                State = state, Seconds = StepSeconds("prefetch", state), Done = total - left, Total = total,
                Note = _health != null && _health.encode_mean_s > 0 ? $"{_health.encode_mean_s.ToString(_health.encode_mean_s < 1 ? "0.00" : "0.0", En)} s each" : ""
            });
        }
        if (lines.Count == 0)
            lines.Add(new LoadingScreen.Line { Text = "no answer yet", State = LoadingScreen.StepState.Pending, Seconds = -1 });
        return lines;
    }

    /// <summary>A model on the headset (alone, or the edge's reserve): its finished steps, the one in progress.</summary>
    static List<LoadingScreen.Line> DeviceLines(OnDeviceReconstructor r, string prefix)
    {
        var lines = new List<LoadingScreen.Line>();
        foreach (var step in r.LoadSteps)
            lines.Add(new LoadingScreen.Line { Text = prefix + step.Text, State = LoadingScreen.StepState.Done, Seconds = step.Seconds });
        if (r.State == OnDeviceReconstructor.Status.Failed)
            lines.Add(new LoadingScreen.Line
            {
                Text = prefix + (r.StepText.Length > 0 ? r.StepText : $"package {System.IO.Path.GetFileName(r.Settings.package)}"),
                State = LoadingScreen.StepState.Failed, Seconds = -1, Note = r.Info
            });
        else if (r.StepText.Length > 0)
            lines.Add(new LoadingScreen.Line
            {
                Text = prefix + r.StepText, State = LoadingScreen.StepState.Current, Seconds = r.StepSeconds,
                Done = r.StepDone, Total = r.StepTotal
            });
        else if (r.State == OnDeviceReconstructor.Status.Loading && r.LoadSteps.Count == 0)
            lines.Add(new LoadingScreen.Line
            {
                Text = prefix + $"package {System.IO.Path.GetFileName(r.Settings.package)} · after the scene", State = LoadingScreen.StepState.Pending,
                Seconds = -1
            });
        return lines;
    }

    // ------------------------------------------------------------------ the status panel
    const string Warn = "<color=#ffb545>", Bad = "<color=#ff6b63>", End = "</color>";
    string _alertEvent = "";
    float _alertUntil;

    /// <summary>Who is working now, how the server is, the numbers. In the split the edge works too, for every mesh the headset
    /// makes from its encodings.</summary>
    StatusPanel.Status PanelStatus()
    {
        int onEdge = _onDevice == null ? EdgeRequests : 0, here = _inFlight.Count - onEdge;
        var model = _onDevice ?? (_split || (!_serverOk && here > 0) ? _reserve : null);
        return new StatusPanel.Status
        {
            Edge = _onDevice != null ? StatusPanel.Edge.NotUsed : _starting != null ? StatusPanel.Edge.Starting
                : _serverOk ? StatusPanel.Edge.Online : StatusPanel.Edge.Offline,
            EdgeWorks = onEdge > 0 || _fetchingConditions || (_split && _serverOk && here > 0),
            HeadsetWorks = here > 0,
            Coming = _serverOk && (onEdge > 0 || _fetchingConditions),
            Model = model != null ? model.Settings.Display : _health?.label ?? "",
            Fps = _fps, Temperature = HeadsetPower.Temperature(),
            Alert = Alert(),
            Busy = _inFlight.Count > 0
        };
    }

    /// <summary>Of an object being made: 0-1 and the seconds left, from how long it took the last time; negative when
    /// nobody knows, or when it takes longer than that.</summary>
    (float part, int seconds) Progress(SceneObject o)
    {
        foreach (var request in _inFlight)
        {
            if (request.Object != o)
                continue;
            var estimate = EstimateSeconds(o, request.OnHeadset);
            var elapsed = Time.realtimeSinceStartupAsDouble - request.Since;
            return estimate <= 0 ? (-1f, -1) : (Mathf.Min(0.96f, (float)(elapsed / estimate)),
                                                estimate > elapsed ? (int)Math.Ceiling(estimate - elapsed) : -1);
        }
        return (-1f, -1);
    }

    /// <summary>What the user must know and the line on top does not say, or "": a model that did not load, for a while the
    /// last failure.</summary>
    string Alert()
    {
        if (_onDevice != null && _onDevice.State != OnDeviceReconstructor.Status.Ready)
            return _onDevice.State == OnDeviceReconstructor.Status.Failed ? $"{Bad}model not loaded{End}  {_onDevice.Info}" : $"{Warn}loading{End}  {_onDevice.Info}";
        if (_split && _reserve == null)
            return $"{Bad}the Edge's model is not the headset's{End}";
        if (_lastEvent != _alertEvent)
        {
            _alertEvent = _lastEvent;
            _alertUntil = _lastEvent.StartsWith("<color=#ff6060>") ? Time.unscaledTime + 12f : 0f;
        }
        return Time.unscaledTime < _alertUntil ? _lastEvent : "";
    }

    /// <summary>Seconds this object should take, 0 when nobody knows; onReserve: made by the headset in the server's place.</summary>
    double EstimateSeconds(SceneObject o, bool onReserve)
    {
        var key = onReserve ? ReserveKey(o) : DurationKey(o);
        if (key != null && PlayerPrefs.HasKey(key))
            return PlayerPrefs.GetFloat(key);
        return _onDevice == null && !onReserve && _health != null ? _health.typical_s : 0;
    }

    static string HeadsetKey(OnDeviceSettings s, SceneObject o) =>
        $"ondevice_seconds/{s.model}/{s.backend}/{s.precision}/{s.encoder}/{(s.speculator ? "spec" : "nospec")}/{o.objectId}";

    /// <summary>As DurationKey, for a whole mesh made by the reserve (null when it goes on from the edge's pieces: how much is
    /// left is not known).</summary>
    string ReserveKey(SceneObject o) => _reserve == null || (!_split && o.StreamedTokens > 0) ? null : HeadsetKey(_reserve.Settings, o);

    /// <summary>PlayerPrefs key of how long this object took with the server's current model (null: model unknown),
    /// or with the model on the headset and its settings.</summary>
    string DurationKey(SceneObject o) => _onDevice != null ? HeadsetKey(_onDevice.Settings, o)
        : _health == null || _health.model.Length == 0 ? null : $"edge_seconds/{_health.backend}/{_health.model}/{o.objectId}";

    // ------------------------------------------------------------------ manual / reconstruct-all
    [ContextMenu("Reconstruct all objects")]
    void ReconstructAllFromMenu() => _ = ReconstructAll();

    [ContextMenu("Remove all meshes")]
    void RemoveAllMeshes()
    {
        foreach (var o in _objects)
            if (o != null)
                o.RemoveMesh();
    }

    [ContextMenu("Retry failed objects")]
    void RetryFailedObjects()
    {
        var n = 0;
        foreach (var o in _objects)
            if (o != null && o.state == SceneObject.State.Failed)
            {
                o.ResetFailure();
                n++;
            }
        Debug.Log($"[PointCloudScene] {n} failed objects will be asked for again");
    }

    [ContextMenu("Print memory report")]
    public void PrintMemoryReport()
    {
        int inView = 0, meshes = 0, triangles = 0, vertices = 0, points = 0;
        long cache = 0;
        foreach (var o in _objects)
        {
            if (o == null)
                continue;
            points += o.PointCount;
            cache += o.CachedBytes;
            if (o.inView)
                inView++;
            if (o.state != SceneObject.State.MeshReady)
                continue;
            meshes++;
            triangles += o.MeshTriangles;
            vertices += o.MeshVertices;
        }
        Debug.Log($"[PointCloudScene] memory: {_objects.Count} objects, {inView} in view, {meshes} meshes shown " +
                  $"({triangles} triangles ~{(vertices * 12 + triangles * 12) / 1024f:F1} KB) | points " +
                  $"{points * 12 / 1024f:F1} KB | glb cache {cache / 1024f:F1} KB");
    }

    /// <summary>Requests every object without a mesh, nearest to the camera first, one at a time.</summary>
    public async Task ReconstructAll()
    {
        if (_busy || _inFlight.Count > 0)
        {
            Debug.LogWarning("[PointCloudScene] a reconstruction is already running");
            return;
        }
        _busy = true;
        try
        {
            var cam = CurrentCamera();
            var from = cam != null ? cam.transform.position : transform.position;
            var order = _objects.Where(o => o != null && o.state != SceneObject.State.MeshReady)
                                .OrderBy(o => Vector3.Distance(from, o.transform.position)).ToList();
            var timer = Stopwatch.StartNew();
            var done = 0;
            foreach (var obj in order)
            {
                if (this == null || obj == null)
                    return;
                if (_onDevice != null)
                {
                    if ((obj.HasSketch || _onDevice.Settings.InputKind == "points") &&
                        (await obj.ReconstructOnDeviceAsync(_onDevice, cacheMeshes))?.Ok == true)
                        done++;
                    continue;
                }
                var row = await obj.ReconstructAsync(_client, "scene", cacheMeshes, _health?.stream ?? false);
                if (row == null)
                    continue;
                if (obj != null)  // in On Demand mode an object out of view is released only after the usual delay
                    obj.LastSeen = Time.realtimeSinceStartupAsDouble;
                done++;
                Debug.Log("[PointCloudScene] " + EdgeTimingLog.Describe(row.Value));
                if (logToCsv)
                    EdgeTimingLog.Append(row.Value);
            }
            Debug.Log($"[PointCloudScene] reconstructed {done}/{order.Count} objects in {timer.Elapsed.TotalSeconds:F1} s");
            PrintMemoryReport();
        }
        finally
        {
            _busy = false;
        }
    }

    static Vector3 Vector3Of(float[] a, Vector3 fallback) =>
        a != null && a.Length == 3 ? new Vector3(a[0], a[1], a[2]) : fallback;
}
