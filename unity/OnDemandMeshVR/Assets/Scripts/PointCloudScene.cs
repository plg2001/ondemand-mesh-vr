using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text;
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
    [Tooltip("Text panel below the line of sight with server state, objects and frame rate (always on the headset)")]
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
    HeadsetStatusPanel _panel;
    float _nextPanelUpdate;
    float _fps;

    // the start (LoadingScreen): until the edge has its model and the room's sketches ready, or the model on the headset
    // is loaded, nothing is asked for and the loading screen says what is going on
    LoadingScreen _loading;
    float _nextLoadingUpdate;
    bool _ready;                  // the start is over (it does not come back: a server lost later is the panel's)
    EdgeClient.Health _starting;  // the server's answer while it loads its model (HTTP 503 "starting"), else null
    EdgeClient.Health _lastStarting;  // the last one seen: what was loaded and for how long
    int _preparingTotal;          // sketches the server prepares at start, for "k of n"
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

    bool ReserveReady => _reserve != null && _reserve.State == OnDeviceReconstructor.Status.Ready;

    int EdgeRequests => _inFlight.Count(r => !r.OnHeadset);

    sealed class InFlightRequest
    {
        public bool OnHeadset;  // generated by the reserve: the server is lost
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
                _panel = HeadsetStatusPanel.Create(cam.transform);
        }
        if (showLoadingScreen && (loadingScreenInEditor || !Application.isEditor))
        {
            var cam = CurrentCamera();
            if (cam != null)
                _loading = LoadingScreen.Create(cam);
        }
        if (_onDevice == null)
            _ = CheckServer();
        _loaded = await LoadSceneAsync();
        if (!_loaded || this == null)
            return;
        Debug.Log($"[PointCloudScene] mode: {mode}, queue order: {queueOrder}, " +
                  (_onDevice != null ? $"meshes generated on the headset: {_onDevice.Settings.Label}" : $"edge server: {_client.BaseUrl}"));
        if (_onDevice != null)  // the encoder (if any) and the decoder: tens of seconds, the scene is already visible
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
            _reserve.State == OnDeviceReconstructor.Status.Failed || !_serverOk || _health?.condition != true ||
            _objects.Count == 0 || (!_ready && _health.preparing > 0))  // its encoder is busy with the room: asked when ready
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
                var (fp16, package, encoderMs) = await _client.ConditionAsync(o.SketchPng, o.objectId);
                if (this == null || fp16 == null)
                    return;  // asked again after the next /health
                if (!_reserve.SetCondition(o.objectId, SafetensorsFile.HalfToFloat(fp16, fp16.Length / 2), package))
                {
                    Debug.LogWarning($"[PointCloudScene] the server's model is not the headset's ({package}): no reserve");
                    _reserve.Dispose();
                    _reserve = null;
                    return;
                }
                ConditionStore.Save(package, o.SketchPng, fp16);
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
            var (ok, info, health) = await _client.HealthAsync();
            if (this == null)
                return;
            if (!ok && health != null && health.status == "starting")
            {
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
                // just started again and busy encoding the scene's sketches: its answers would be slow enough to look lost
                _serverInfo = $"starting again, {health.preparing} sketches to go";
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
        if (!_ready && StartupDone)
            MarkReady();
        if (_loading != null && !_ready && Time.unscaledTime >= _nextLoadingUpdate)
        {
            _nextLoadingUpdate = Time.unscaledTime + 0.25f;
            _loading.Show(LoadingTitle, Time.realtimeSinceStartupAsDouble, StartupSteps(), LoadingFooter());
        }
        if (_panel != null)
        {
            var showPanel = _loading == null;  // the loading screen says it all meanwhile
            if (_panel.gameObject.activeSelf != showPanel)
                _panel.gameObject.SetActive(showPanel);
            if (showPanel && Time.unscaledTime >= _nextPanelUpdate)
            {
                _nextPanelUpdate = Time.unscaledTime + 0.25f;
                _panel.SetText(StatusText());
            }
        }
        // With the edge server nothing is asked for (and no wait is counted) before the start is over; the model on the
        // headset keeps its old behaviour: objects in view wait for it, their wait counted from when they came into view
        if (mode == Mode.OnDemand && _loaded && (_ready || _onDevice != null) && Time.unscaledTime >= _nextCheck)
        {
            _nextCheck = Time.unscaledTime + checkIntervalSeconds;
            OnDemandStep();
        }
    }

    /// <summary>ondevice.json all_objects: every object counts as in view, so the headset generates them all one after
    /// the other wherever it looks (a measured run nobody watches; the visible-to-mesh times then mean nothing).</summary>
    bool AllObjects => _onDevice != null && _onDevice.Settings.all_objects;

    void OnDemandStep()
    {
        var cam = CurrentCamera();
        if (cam == null)
            return;

        GeometryUtility.CalculateFrustumPlanes(cam, _planes);
        var camPos = cam.transform.position;
        var now = Time.realtimeSinceStartupAsDouble;
        foreach (var o in _objects)
        {
            if (o == null)
                continue;
            var b = o.WorldBounds;
            b.Expand(2f * viewMargin);
            var visible = (AllObjects && _onDevice.Settings.Serves(o.objectId)) ||  // not the objects left out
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
            if (durationKey != null)  // the estimate for the next time this object is asked to this model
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
            var restartMs = double.IsNaN(first) ? seconds * 1e3 : (first - request.Since) * 1e3;
            if (logToCsv)
                EdgeTimingLog.AppendReserve(o.objectId, edgeTokens, g.Tokens.Count - edgeTokens, silentMs, turnMs, restartMs,
                                            seconds * 1e3 - restartMs, g.StepPercentile(0.5), g.HeldMs, g.LongestHoldMs);
            LogEvent(o, "reserve", r.TotalMs, g.PrefillMs + g.ResumeMs + g.DecodeMs, 0, waitedMs, true,
                     $"generated on the headset, {(_split ? "encoded by the edge" : "edge lost")}: {edgeTokens} tokens from the edge, {g.Tokens.Count - edgeTokens} here, " +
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
        LogEvent(o, "device", r.TotalMs, g.PrefillMs + g.DecodeMs, 0, waitedMs, _onDevice.Settings.InputKind == "sketch", how,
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
    /// source: edge, reserve (by the headset because the edge was lost), device (generated on the headset) or cache;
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

    // ------------------------------------------------------------------ start (loading screen)
    /// <summary>The edge answers and has prepared the room's sketches (/health preparing 0).</summary>
    bool EdgePrepared => _serverOk && (_health == null || _health.preparing <= 0);

    /// <summary>The start is over: the objects can be served. With the edge: it has its model and the room's sketches
    /// (in split mode also the decoder on the headset is loaded); with an edge that does not answer at all (not even
    /// "starting") the reserve, once ready, goes on by itself as when the edge is lost later. On the headset alone: its
    /// model is loaded (or failed: the status panel says why).</summary>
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
            return ReserveReady && _starting == null && !_serverOk && _healthFailures >= 5;
        }
    }

    void MarkReady()
    {
        _ready = true;
        var now = Time.realtimeSinceStartupAsDouble;
        foreach (var t in _stepTimes.Values)
            if (t[1] < 0)
                t[1] = now;
        var steps = StartupSteps();
        Debug.Log($"[PointCloudScene] ready after {now:F1} s from the app's start: " + string.Join(", ",
            steps.Select(st => FormattableString.Invariant($"{st.Title} {st.Seconds:F1} s"))));
        if (_loading != null)
        {
            if (_onDevice != null && _onDevice.State == OnDeviceReconstructor.Status.Failed)
                _loading.Finish("Il modello sul visore non è partito", steps, 8f);
            else if (_onDevice == null && !EdgePrepared)
                _loading.Finish("Il server Edge non risponde: le mesh le genera il visore", steps, 3f);
            else
                _loading.Finish("Pronto: guarda gli oggetti della stanza", steps);
        }
        _ = FetchConditionsAsync();  // held back while the edge's encoder was busy with the room
    }

    string LoadingTitle => _onDevice != null ? "Preparazione del modello sul visore" : "Preparazione della scena";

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

    LoadingScreen.Step MakeStep(string key, string title, LoadingScreen.StepState state, string detail = "",
                                string why = "", float progress = -1f, string note = "")
    {
        return new LoadingScreen.Step
        {
            Title = title, State = state, Detail = detail, Why = why, Progress = progress, Note = note,
            Seconds = StepSeconds(key, state)
        };
    }

    static LoadingScreen.StepState StateOf(bool done, bool current) =>
        done ? LoadingScreen.StepState.Done : current ? LoadingScreen.StepState.Current : LoadingScreen.StepState.Pending;

    /// <summary>OnDeviceReconstructor.Info, in the loading screen's words.</summary>
    static string Italian(string info)
    {
        if (string.IsNullOrEmpty(info) || info == "loading")
            return "apertura del pacchetto del modello";
        if (info == "loading the encoder")
            return "lettura dei pesi dell'encoder nella memoria del visore";
        if (info == "loading the decoder")
            return "lettura dei pesi del decoder nella memoria del visore";
        if (info.StartsWith("encoding the sketch of "))
            return "encoding dello schizzo di " + info.Substring("encoding the sketch of ".Length);
        if (info.StartsWith("encoding the points of "))
            return "encoding dei punti di " + info.Substring("encoding the points of ".Length);
        return info;
    }

    /// <summary>The steps of the start, as the loading screen shows them.</summary>
    List<LoadingScreen.Step> StartupSteps()
    {
        var steps = new List<LoadingScreen.Step>
        {
            MakeStep("scene", "Stanza letta sul visore",
                     _sceneError != null ? LoadingScreen.StepState.Failed : StateOf(_loaded, true),
                     _sceneError ?? "oggetti, punti e schizzi della stanza")
        };
        if (_onDevice != null)
        {
            var s = _onDevice.Settings;
            var failed = _onDevice.State == OnDeviceReconstructor.Status.Failed;
            var step = MakeStep("device", $"{s.Display} caricato sul visore",
                failed ? LoadingScreen.StepState.Failed
                    : StateOf(_onDevice.State == OnDeviceReconstructor.Status.Ready, _loaded),
                failed ? _onDevice.Info : Italian(_onDevice.Info),
                "Senza server Edge il visore genera le mesh da solo: prima legge i pesi del modello " +
                $"({s.backend.ToUpperInvariant()} {s.precision}) dalla sua memoria, una volta sola.");
            steps.Add(step);
            return steps;
        }

        var answered = _serverOk || _starting != null || _lastStarting != null || _health != null;
        var label = !string.IsNullOrEmpty(_health?.label) ? _health.label
            : !string.IsNullOrEmpty(_lastStarting?.label) ? _lastStarting.label : "Modello";
        steps.Add(MakeStep("reach", "Collegamento al server Edge", StateOf(answered, true),
            $"nessuna risposta da {EffectiveServerUrl}" + (_healthFailures > 0 ? $" ({_serverInfo})" : ""),
            "Il server si sta avviando sul PC (pochi secondi), oppure il visore e il PC non sono sulla stessa rete."));

        // the model: only seen loading when the app was there before the server was ready
        var modelDone = _serverOk || (_health != null && _starting == null);
        var device = (!string.IsNullOrEmpty(_starting?.device) ? _starting.device : _health?.device) ?? "";
        var on = device.StartsWith("cuda") ? "sulla GPU" : device == "cpu" ? "sulla CPU" : "";
        string detail = "", why = "";
        if (_starting != null)
            switch (_starting.phase)
            {
                case "writing_package":
                    detail = "prima volta su questo PC: il server scrive il pacchetto del modello";
                    why = "Lo scrive una volta sola (circa un minuto): dalle prossime volte parte subito.";
                    break;
                case "references":
                    detail = "lettura delle nuvole di riferimento della stanza";
                    why = "Servono a misurare l'accuratezza di ogni mesh generata.";
                    break;
                case "starting_api":
                    detail = "apertura del servizio";
                    break;
                default:
                    detail = $"lettura dei pesi e copia {on}".TrimEnd();
                    why = "Succede una volta sola, all'avvio del server: poi ogni oggetto trova il modello già in memoria.";
                    break;
            }
        var modelStep = MakeStep("model", $"{label} caricato sul server Edge", StateOf(modelDone, answered && !modelDone),
                                 detail, why, -1f, _starting?.detail ?? "");
        if (_starting != null)
            modelStep.Seconds = _starting.elapsed_s;  // the server's own clock: it may have started before the app
        else if (modelDone && _lastStarting != null)
            modelStep.Seconds = _lastStarting.elapsed_s;  // as last seen while it loaded
        if (modelDone && _lastStarting == null)
            modelStep.Seconds = -1;  // it was ready before the app asked
        steps.Add(modelStep);

        // the room's sketches, prepared once on the edge (MeshInPainting with --batch)
        if (_preparingTotal > 0 || (_health != null && _health.preparing > 0))
        {
            var total = Math.Max(_preparingTotal, _health?.preparing ?? 0);
            var left = _health?.preparing ?? total;
            var done = total - left;
            steps.Add(MakeStep("sketches", "Schizzi della stanza preparati sul server", StateOf(EdgePrepared, modelDone),
                $"{done} di {total}: ogni schizzo passa nell'encoder di immagini e il modello ne prepara l'inizio",
                "Fatto ora, ogni oggetto che guardi comincia a comparire subito, senza aspettare l'encoder.",
                total > 0 ? (float)done / total : -1f));
        }

        if (_split && _reserve != null)
        {
            var failed = _reserve.State == OnDeviceReconstructor.Status.Failed;
            steps.Add(MakeStep("decoder", $"Decoder sul visore ({_reserve.Settings.Display})",
                failed ? LoadingScreen.StepState.Failed
                    : StateOf(_reserve.State == OnDeviceReconstructor.Status.Ready, _loaded),
                failed ? _reserve.Info : Italian(_reserve.Info),
                "In questa modalità il server Edge fa solo l'encoding degli schizzi: le mesh le genera il visore."));
        }
        return steps;
    }

    /// <summary>A line under the steps: what the headset does meanwhile, when it is not a step of its own.</summary>
    string LoadingFooter()
    {
        if (_onDevice != null || _split || _reserve == null)
            return "";
        return _reserve.State switch
        {
            OnDeviceReconstructor.Status.Ready => "Riserva sul visore pronta: se il server Edge si perde, il visore continua da solo.",
            OnDeviceReconstructor.Status.Loading => $"Intanto il visore carica la sua riserva ({Italian(_reserve.Info)}).",
            _ => ""
        };
    }

    string StatusText()
    {
        var sb = new StringBuilder();
        sb.Append($"<b>On-demand mesh</b>   {_fps:F0} fps   mode {mode}   input {(_sketchesInUse ? "sketch" : "points")}   " +
                  $"sticks {(_locomotionOff >= 0 ? "off" : "on")}{(AllObjects ? "   all objects" : "")}\n");
        if (_onDevice != null)
            sb.Append(_onDevice.State switch
            {
                OnDeviceReconstructor.Status.Ready =>
                    $"On the headset <color=#70ff70>READY</color> {_onDevice.Settings.Label} (in {_onDevice.ReadySeconds:F0} s, " +
                    $"weights {_onDevice.WeightBytes / 1048576.0:F0} MB)\n",
                OnDeviceReconstructor.Status.Loading =>
                    $"On the headset <color=#ffd760>LOADING</color> {_onDevice.Settings.Label}: {_onDevice.Info} " +
                    $"({Time.realtimeSinceStartup:F0} s)\n",
                _ => $"On the headset <color=#ff6060>FAILED</color> {_onDevice.Settings.Label}\n<size=80%>{_onDevice.Info}</size>\n"
            });
        else if (_starting != null)
            sb.Append($"Edge <color=#ffd760>STARTING</color> {EffectiveServerUrl} ({_starting.elapsed_s:F0} s)\n" +
                      $"<size=80%>{_starting.detail}</size>\n");
        else
            sb.Append(_serverOk
                ? $"Edge <color=#70ff70>OK</color> {EffectiveServerUrl} ({_serverInfo})\n" + (!_split ? "" :
                  _reserve == null ? "<color=#ff6060>The edge's model is not the headset's</color>\n" :
                  $"The edge encodes, the headset generates: {(ReserveReady ? "ready" : _reserve.Info)}\n")
                : $"Edge <color=#ff6060>NOT REACHABLE</color> {EffectiveServerUrl}\n<size=80%>{_serverInfo}</size>\n" +
                  (ReserveReady ? "<color=#ffd760>The headset goes on by itself</color>\n" : _reserve != null &&
                      _reserve.State == OnDeviceReconstructor.Status.Loading ? "<color=#ffd760>The headset is about to go on by itself</color>\n" : ""));
        if (_loaded)
        {
            var inView = _objects.Count(o => o != null && o.inView);
            var shown = _objects.Count(o => o != null && o.state == SceneObject.State.MeshReady);
            var givenUp = _objects.Count(o => o != null && o.state == SceneObject.State.Failed && !o.WillRetry);
            var partial = _objects.Count(o => o != null && o.ShowsPartialMesh);
            var waiting = _objects.Count(o => o != null && o.inView && o.state != SceneObject.State.MeshReady &&
                                              !(o.state == SceneObject.State.Failed && !o.WillRetry));
            sb.Append($"Objects {_objects.Count} | in view {inView} | meshes {shown} | waiting {waiting}");
            if (partial > 0)
                sb.Append($" | incomplete {partial}");
            if (givenUp > partial)
                sb.Append($" | not served {givenUp - partial}");
            sb.Append('\n');
            AppendInFlight(sb);
        }
        if (_lastEvent.Length > 0)
            sb.Append($"Last: {_lastEvent}");
        return sb.ToString();
    }

    /// <summary>
    /// The panel lines of the requests in flight: which objects, with which model, for how long, and an estimate of the
    /// time left. The estimate is how long the same object took the last time with the same model (remembered across
    /// runs) or, if never asked, the server's typical time (the median of its last meshes, or the mock's delay).
    /// Several at once (server --batch): a title line, then one short line per object.
    /// </summary>
    void AppendInFlight(StringBuilder sb)
    {
        if (_inFlight.Count == 0)
            return;
        var model = _onDevice != null || _inFlight[0].OnHeadset ? (_onDevice ?? _reserve).Settings.Label + " on the headset"
            : _health != null && _health.label.Length > 0 ? _health.label : "edge";
        var budget = _onDevice != null ? _onDevice.Settings.time_budget_s : _health?.budget_s ?? 0;
        var giveUp = budget > 0 ? $", gives up at {budget:F0} s" : "";
        if (_inFlight.Count == 1)
        {
            sb.Append($"<color=#ffd760>Reconstructing <b>{_inFlight[0].Object.objectId}</b></color> ({model}): ")
              .Append(Progress(_inFlight[0])).Append(giveUp).Append('\n');
            return;
        }
        sb.Append($"<color=#ffd760>Reconstructing {_inFlight.Count} together</color> ({model}{giveUp})\n");
        foreach (var request in _inFlight)
            sb.Append($"   <b>{request.Object.objectId}</b> ").Append(Progress(request)).Append('\n');
    }

    string Progress(InFlightRequest request)
    {
        var o = request.Object;
        var elapsed = Time.realtimeSinceStartupAsDouble - request.Since;
        var sb = new StringBuilder($"{elapsed:F0} s");
        var g = request.OnHeadset ? _reserve.Current : _onDevice?.Current;
        if (request.OnHeadset)
            return sb.Append($", {o.StreamedTokens} tokens" + (g == null ? "" : $", {g.TokensPerSecond:F1}/s")).ToString();
        if (g != null)
            sb.Append($", {g.Tokens.Count} tokens, {g.TokensPerSecond:F1}/s");
        else if (o.StreamedTokens > 0)
            sb.Append($", {o.StreamedTokens} tokens");
        var (estimate, source) = EstimateSeconds(o);
        if (estimate <= 0)
            sb.Append(", no estimate yet");
        else if (elapsed < estimate)
            sb.Append($", about {Math.Ceiling(estimate - elapsed):F0} s left ({source} {estimate:F0} s)");
        else
            sb.Append($", longer than {source} ({estimate:F0} s)");
        return sb.ToString();
    }

    (double seconds, string source) EstimateSeconds(SceneObject o)
    {
        var key = DurationKey(o);
        if (key != null && PlayerPrefs.HasKey(key))
            return (PlayerPrefs.GetFloat(key), "last time");
        if (_onDevice == null && _health != null && _health.typical_s > 0)
            return (_health.typical_s, "typical");
        return (0, "");
    }

    /// <summary>PlayerPrefs key of how long this object took with the server's current model (null: model unknown),
    /// or with the model on the headset and its settings.</summary>
    string DurationKey(SceneObject o)
    {
        if (_onDevice != null)
        {
            var s = _onDevice.Settings;
            return $"ondevice_seconds/{s.model}/{s.backend}/{s.precision}/{s.encoder}/{(s.speculator ? "spec" : "nospec")}/{o.objectId}";
        }
        return _health == null || _health.model.Length == 0 ? null : $"edge_seconds/{_health.backend}/{_health.model}/{o.objectId}";
    }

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
