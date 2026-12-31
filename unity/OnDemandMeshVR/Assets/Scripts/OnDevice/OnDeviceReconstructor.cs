using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Unity.InferenceEngine;
using Unity.Jobs.LowLevel.Unsafe;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace OnDevice
{
    /// <summary>
    /// ondevice.json in Application.persistentDataPath, written by tools/quest/quest.py ondevice push (EdgeControl:
    /// page Sul visore): when it is there the app generates the meshes by itself, with no edge server. With "reserve" the
    /// app uses the edge server, and the model on the headset takes over only when the server disappears.
    /// </summary>
    [Serializable]
    public class OnDeviceSettings
    {
        public const string FileName = "ondevice.json";

        public string model = "meshpad";             // meshpad | meshinpainting (from the sketches) | meshanything (MeshAnything V2) | fastmesh: from the points
        public string package = "ondevice/meshpad";  // relative to persistentDataPath, or an absolute folder (Editor)
        public string backend = "auto";              // of the decoder: gpu | cpu | auto (Choose)
        public string precision = "auto";            // decoder weights in memory: fp16 | fp32 | auto (our kernels keep fp16 whatever it says)
        public string encoder = "start";             // start (all objects at load, then freed) | demand | pc | edge (reserve: the server sends its output)
        public string encoder_backend = "";          // cpu | gpu | auto, when the encoder's is not the decoder's ("" = the same)
        public bool reserve;                         // MeshInPainting: the edge generates, the headset goes on without it when it is lost
        public bool help;                            // with reserve: an object that waits for its turn on a full edge is made here meanwhile
        public bool split;                           // with reserve: the edge only encodes, the headset generates every mesh
        public float frame_ms = 4;                   // main-thread time per frame to queue the networks (0 = a whole pass at once)
        public int encoder_workers;                  // worker threads while the encoder runs on the CPU (0 = all): 1 froze the Quest 2 (14 December)
        public bool encode_again;                    // encoder start: encode also the sketches kept from an earlier run (to measure it)
        public bool gpu_bench;                       // also the GPU's own time for a sketch and for whole passes (GpuEncoder, GpuDecoder), in ondevice_load.csv
        public bool speculator = true;               // MeshPad only
        public bool sync_readback;
        public int max_new_tokens = 4000;
        public float time_budget_s = 300;
        public int attempts = 3;                     // MeshPad (sampled); MeshAnything V2 (greedy) and FastMesh: one, as the server
        public int seed;                             // sampling (MeshPad, FastMesh); the server's repeated points (points models)
        public string scene = "demo_room";
        public string conditions = "";               // encoder pc: cond_<scene>.safetensors in the package
        public string[] objects;                     // only these object ids (empty = all), as the server's --objects
        public bool all_objects;                     // generate every object one after the other, in view or not (quest.py --all-objects)

        /// <summary>The object is one of those to generate (all, if the list is empty).</summary>
        public bool Serves(string objectId) => objects == null || objects.Length == 0 || Array.IndexOf(objects, objectId) >= 0;

        public string PackageDir => Path.IsPathRooted(package) ? package : Path.Combine(Application.persistentDataPath, package);
        public BackendType Backend => backend == "cpu" ? BackendType.CPU : BackendType.GPUCompute;
        public string EncoderOn => string.IsNullOrEmpty(encoder_backend) ? backend : encoder_backend;
        public BackendType EncoderBackend => EncoderOn == "cpu" ? BackendType.CPU : BackendType.GPUCompute;

        /// <summary>"auto" becomes gpu or cpu here, so that everything after it (logs, times kept, screens) says the real one.
        /// The GPU has our kernels for the two sketch models (GpuEncoder, GpuDecoder); with Sentis' the CPU is several times
        /// faster than it on the Quest 2 (3-4 December), so the other models stay there.</summary>
        public OnDeviceSettings Choose()
        {
            var best = InputKind == "sketch" && GpuNetwork.TexturesSupported ? "gpu" : "cpu";
            if (encoder_backend == "auto")
                encoder_backend = best;
            if (backend == "auto")
                backend = best;
            if (precision == "auto")
                precision = backend == "cpu" ? "fp32" : "fp16";
            return this;
        }

        /// <summary>What the model generates from: "sketch" (MeshPad) or "points" (MeshAnything V2, FastMesh).</summary>
        public string InputKind => model == "meshpad" || model == "meshinpainting" ? "sketch" : "points";

        public string Display => model == "meshanything" ? "MeshAnything V2" : model == "fastmesh" ? "FastMesh"
                               : model == "meshinpainting" ? "MeshInPainting" : "MeshPad";
        public string Label => $"{Display} {backend.ToUpperInvariant()} {precision}";

        /// <summary>The file on the headset, or null: the app then uses the edge server.</summary>
        public static OnDeviceSettings Load()
        {
            var path = CsvLog.PathOf(FileName);
            try
            {
                if (!File.Exists(path))
                    return null;
                var s = JsonUtility.FromJson<OnDeviceSettings>(File.ReadAllText(path)).Choose();
                Debug.Log($"[OnDevice] {path}: {s.model}, {s.backend}, {s.precision}, encoder {s.encoder}, " +
                          $"speculator {s.speculator}, at most {s.max_new_tokens} tokens / {s.time_budget_s:F0} s, " +
                          (s.split ? "the edge encodes and the headset generates, " : s.reserve ? "only when the edge server is lost, " : "") +
                          $"objects {(s.objects == null || s.objects.Length == 0 ? "all" : string.Join(", ", s.objects))}" +
                          (s.all_objects ? ", all of them one after the other, in view or not" : ""));
                return s;
            }
            catch (Exception e)
            {
                Debug.LogError($"[OnDevice] cannot read {path}: {e.Message}");
                return null;
            }
        }
    }

    /// <summary>What the scene holds of an object: its sketch (MeshPad's input) and its cloud (MeshAnything V2's and
    /// FastMesh's: glTF frame, the object's local frame, as stored and as sent to the server).</summary>
    public readonly struct ObjectInput
    {
        public readonly string Id;
        public readonly byte[] Sketch;   // PNG, or null
        public readonly float[] Points;  // points * 3, or null

        public ObjectInput(string id, byte[] sketch, float[] points)
        {
            Id = id;
            Sketch = sketch;
            Points = points;
        }
    }

    /// <summary>The result of one object's request on the headset.</summary>
    public sealed class DeviceResult
    {
        public bool Ok, TimedOut;
        public bool NotServed;             // not one of ondevice.json's objects: expected, not an error
        public string Error = "";
        public float[] Triangles;          // MeshPad's frame, or (ObjectFrame) the object's frame
        public bool ObjectFrame;           // points models: mapped back to the cloud's frame, as the server does
        public Generation Last;            // the attempt shown (or the last one)
        public int Attempts;
        public double PrepareMs, EncoderMs, TotalMs;  // only when they ran for this request (encoder "demand")
    }

    /// <summary>
    /// The model on the headset for PointCloudScene: loads what ondevice.json says (encoder first, if the objects are
    /// encoded at start, then the decoder), serves one object at a time, logs every attempt to ondevice_timings.csv and
    /// the loading to ondevice_load.csv, and saves each mesh in ondevice_meshes/ (OBJ) for the accuracy, which
    /// benchmarks/quest_report.py computes on the PC as the server does.
    ///  - MeshPad: from the object's sketch, with the edge server's attempts (a sequence that does not decode is
    ///    sampled again with the next seed); OBJ in MeshPad's frame.
    ///  - MeshAnything V2: from the object's cloud, prepared here as the server prepares it (PointInput: normals, the
    ///    server's 8192 rows, normalisation), greedy (one attempt, as the server); triangles and OBJ in the object's frame.
    ///  - FastMesh: the same input (its own normalisation), two encoders, the sampled vertex tokens (one attempt, as the
    ///    server), then its refiner, the pair logits of its face network, the triangles of the adjacency and trimesh's
    ///    clean-up (FastMeshMesh); triangles and OBJ in the object's frame.
    /// </summary>
    public sealed class OnDeviceReconstructor : IDisposable
    {
        public enum Status { Loading, Ready, Failed }

        public readonly OnDeviceSettings Settings;
        public Status State { get; private set; } = Status.Loading;
        public string Info { get; private set; } = "loading";
        public double ReadySeconds { get; private set; }
        public Generation Current { get; private set; }  // the generation in progress, for the panel
        public long WeightBytes => _rt == null ? 0 : _rt.EncoderBytes + _rt.DecoderBytes;
        public long CacheBytes => _rt?.CacheBytes ?? 0;

        /// <summary>A finished step of the load, for the loading screen: what was loaded and how long it took.</summary>
        public struct LoadStep
        {
            public string Text;     // file, size, parameters, device, precision
            public double Seconds;  // < 0: not timed (a summary line)
        }

        readonly List<LoadStep> _loadSteps = new List<LoadStep>();
        readonly Stopwatch _step = new Stopwatch();
        public IReadOnlyList<LoadStep> LoadSteps => _loadSteps;
        public string StepText { get; private set; } = "";  // the step in progress ("" = none)
        public int StepDone { get; private set; }
        public int StepTotal { get; private set; }  // 0 = not counted
        public double StepSeconds => _step.Elapsed.TotalSeconds;

        void BeginStep(string text, int total = 0)
        {
            EndStep();
            StepText = text;
            StepDone = 0;
            StepTotal = total;
            _step.Restart();
        }

        void EndStep()
        {
            if (StepText.Length > 0)
                _loadSteps.Add(new LoadStep { Text = StepText, Seconds = _step.Elapsed.TotalSeconds });
            StepText = "";
            StepTotal = 0;
        }

        string Where => $"{Settings.backend.ToUpperInvariant()} {Settings.precision}";

        readonly Dictionary<string, Conditions> _conds = new Dictionary<string, Conditions>();
        readonly Dictionary<string, (float[] center, double scale)> _frames = new Dictionary<string, (float[], double)>();
        readonly CancellationTokenSource _cancel = new CancellationTokenSource();
        readonly Stopwatch _sinceStart = Stopwatch.StartNew();
        MeshPadRuntime _rt;
        bool _greedy;
        int _topK = 10;
        double _topP = 0.8, _temperature = 0.5;

        public OnDeviceReconstructor(OnDeviceSettings settings) => Settings = settings;

        bool Points => Settings.InputKind == "points";

        /// <summary>The package's manifest has been read (LoadAsync): only now can a condition be told to be its own.</summary>
        public bool KnowsPackage => _rt != null;

        /// <summary>The object can be generated without its encoder: its output is already here.</summary>
        public bool HasCondition(string objectId) => _conds.ContainsKey(objectId);

        /// <summary>The package's id: what is kept of its conditions goes under it.</summary>
        public string PackageId => _rt?.PackageId ?? "";

        /// <summary>The encoder's output for an object's sketch, computed by the edge server (encoder "edge"); also while
        /// the decoder is still loading, so that it is here if the edge is lost meanwhile. False: other weights on the
        /// server (package: its package's id, weights: MeshPadRuntime.WeightsOf it, the same on every PC).</summary>
        public bool SetCondition(string objectId, float[] cond, string package, string weights = "")
        {
            if (_rt == null || (package != _rt.PackageId && (weights.Length == 0 || weights != _rt.WeightsId)))
                return false;
            _conds[objectId] = new Conditions { Cond = cond };
            return true;
        }

        /// <summary>The server has this package's model, with the same weights: only then its tokens can go on here. A server
        /// that does not say its weights (an older one) is judged by the name, and by the package of what it encodes.</summary>
        public bool IsModelOf(EdgeClient.Health health) => _rt != null && SameModel(Settings.model, _rt.WeightsId, health);

        public static bool SameModel(string model, string weights, EdgeClient.Health health) =>
            health.model == model && (string.IsNullOrEmpty(health.weights) || weights.Length == 0 || health.weights == weights);

        /// <summary>Takes a sketch's condition from an earlier run, if the edge sent it then.</summary>
        public bool LoadCondition(ObjectInput o)
        {
            if (_rt == null || o.Sketch == null)
                return false;
            var cond = ConditionStore.Load(_rt.PackageId, o.Sketch);
            return cond != null && SetCondition(o.Id, cond, _rt.PackageId);
        }

        /// <summary>The object's input as the encoder takes it: MeshPad's sketch, or the points models' cloud.</summary>
        static bool HasInput(ObjectInput o, bool points) => points ? o.Points != null && o.Points.Length >= 9 : o.Sketch != null;

        public async Task LoadAsync(IReadOnlyList<ObjectInput> objects)
        {
            var s = Settings;
            var ct = _cancel.Token;
            var wanted = new List<ObjectInput>();  // only the objects to generate: no encoding for the others
            foreach (var o in objects)
                if (s.Serves(o.Id) && HasInput(o, Points))
                    wanted.Add(o);
            HeadsetPower.Start();
            try
            {
                var dir = s.PackageDir;
                if (!File.Exists(Path.Combine(dir, "manifest.json")))
                    throw new FileNotFoundException($"no model in {dir}: EdgeControl, Sul visore, «Copia e attiva»");
                if (s.model != "meshpad" && s.model != "meshanything" && s.model != "fastmesh" && s.model != "meshinpainting")
                    throw new NotSupportedException($"model '{s.model}' has no on-device version");
                BeginStep($"package {Path.GetFileName(dir)} · manifest.json");
                _rt = new MeshPadRuntime(dir, s.Backend, s.precision == "fp32", s.EncoderBackend);
                if (_rt.Input != s.InputKind || _rt.Kind != s.model)
                    throw new InvalidDataException($"{dir} holds {_rt.Kind}, not {s.model}");
                var id = _rt.PackageId.Length > 8 ? _rt.PackageId.Substring(0, 8) : _rt.PackageId;
                StepText = $"package {_rt.Kind} {id} · {_rt.FilesText()}";
                EndStep();
                ReadGeneration();
                foreach (var o in wanted)  // where a points model's output goes back: the cloud's normalisation
                    if (Points)
                        _frames[o.Id] = PointInput.Normalisation(o.Points, _rt.PointsFrame);
                if (s.encoder == "pc")
                {
                    var t = Stopwatch.StartNew();
                    BeginStep($"{s.conditions} · conditions computed on the PC");
                    using var f = new SafetensorsFile(Path.Combine(dir, s.conditions));
                    foreach (var o in wanted)
                        if (f.Has(o.Id))
                            _conds[o.Id] = new Conditions
                            {
                                Cond = f.ReadFloats(o.Id),  // FastMesh: also its refiner's and face network's
                                Refine = f.Has(o.Id + ".refine") ? f.ReadFloats(o.Id + ".refine") : null,
                                Face = f.Has(o.Id + ".face") ? f.ReadFloats(o.Id + ".face") : null
                            };
                    OnDeviceLog.AppendLoad(s, "conditions", t.Elapsed.TotalSeconds, f.DataBytes, "", $"{_conds.Count} objects");
                    StepText = $"{s.conditions} {LoadingScreen.Size(f.DataBytes)} · encoder output of {_conds.Count} of {wanted.Count} objects (PC)";
                    EndStep();
                }
                else if (s.encoder == "start" && !Points && !s.encode_again && TakeKept(wanted) == wanted.Count)
                {
                    // every sketch was encoded in an earlier run: the encoder (1.2 GB) is not even loaded
                    _loadSteps.Add(new LoadStep
                    {
                        Text = $"conditions · {wanted.Count} kept from an earlier run (ondevice/conditions) · encoder not loaded",
                        Seconds = -1
                    });
                }
                else if (s.encoder != "edge")
                {
                    Info = "loading the encoder";
                    var t = Stopwatch.StartNew();
                    // always in fp16, whatever the decoder's precision (MeshPadRuntime.LoadEncoderAsync)
                    var encoderOn = $"{s.EncoderOn.ToUpperInvariant()} fp16";
                    BeginStep($"{_rt.PartsText("encoder", "encoder2")} · {encoderOn}");
                    await _rt.LoadEncoderAsync(ct);
                    OnDeviceLog.AppendLoad(s, "encoder", t.Elapsed.TotalSeconds, _rt.EncoderBytes, "", $"{s.EncoderOn} {_rt.EncoderEngine}");
                    EndStep();
                    if (s.encoder == "start")
                    {
                        var missing = 0;
                        foreach (var o in wanted)
                            if (!_conds.ContainsKey(o.Id))
                                missing++;
                        BeginStep($"encode {missing} {(Points ? "point cloud" : "sketch")}{(missing == 1 ? "" : Points ? "s" : "es")} · {encoderOn}", missing);
                        foreach (var o in wanted)
                        {
                            if (_conds.ContainsKey(o.Id))
                                continue;  // kept from an earlier run
                            Info = Points ? $"encoding the points of {o.Id}" : $"encoding the sketch of {o.Id}";
                            var e = Stopwatch.StartNew();
                            if (s.gpu_bench && _rt.EncoderEngine == "kernels")  // the GPU's own time, whole
                            {
                                await _rt.EncodeAsync(SketchImage.Strokes(o.Sketch), true, 0, true);
                                OnDeviceLog.AppendLoad(s, "bench encode", e.Elapsed.TotalSeconds, 0, o.Id, "unpaced");
                                e.Restart();
                            }
                            var (cond, prepare) = await EncodeAsync(o);
                            _conds[o.Id] = cond;
                            if (!Points)
                                ConditionStore.SaveOwn(_rt.PackageId, s.EncoderOn, o.Sketch, cond.Cond);
                            OnDeviceLog.AppendLoad(s, "encode", e.Elapsed.TotalSeconds, 0, o.Id,
                                                   prepare == null ? "" : PrepareDetail(prepare));
                            StepDone++;
                            ct.ThrowIfCancellationRequested();
                        }
                        EndStep();
                        _rt.UnloadEncoder();
                        GC.Collect();
                    }
                }
                Info = "loading the decoder";
                var d = Stopwatch.StartNew();
                BeginStep($"{_rt.PartsText("decoder", "speculator", "refine", "face")} · {Where}");  // the last two: FastMesh's
                await _rt.LoadDecoderAsync(ct);
                OnDeviceLog.AppendLoad(s, "decoder", d.Elapsed.TotalSeconds, _rt.DecoderBytes, "", $"{s.backend} {_rt.DecoderEngine}");
                EndStep();
                if (s.gpu_bench && _rt.DecoderEngine == "kernels")
                    foreach (var o in wanted)
                        if (_conds.TryGetValue(o.Id, out var c))
                        {
                            d.Restart();
                            BeginStep("GPU bench · whole passes");
                            var g = await _rt.GenerateAsync(c.Cond, new GenerateOptions
                            {
                                Greedy = true, MaxNewTokens = 90, Speculator = true, Unpaced = true
                            }, null, ct);
                            OnDeviceLog.AppendLoad(s, "bench decode", d.Elapsed.TotalSeconds, 0, o.Id, FormattableString.Invariant(
                                $"unpaced: prefill {g.PrefillMs:F1} ms, step p50 {g.StepPercentile(0.5):F2} ms, p90 {g.StepPercentile(0.9):F2} ms, {g.Steps} steps"));
                            EndStep();
                            break;
                        }
                if (s.reserve)  // the memory and the first run of every part now, not when the server has just been lost
                {
                    d.Restart();
                    BeginStep($"warm-up · 6 tokens greedy + speculator · {Where}");
                    var g = await _rt.GenerateAsync(new float[_rt.CondLength * _rt.Hidden], new GenerateOptions
                    {
                        Greedy = true, MaxNewTokens = 6, Speculator = true, FrameMs = s.frame_ms
                    }, null, ct);
                    OnDeviceLog.AppendLoad(s, "warm-up", d.Elapsed.TotalSeconds, 0, "",
                        FormattableString.Invariant($"main thread held {g.LongestHoldMs:F0} ms at most"));
                    EndStep();
                }
                ReadySeconds = _sinceStart.Elapsed.TotalSeconds;
                var rss = OnDeviceLog.RssMb();
                _loadSteps.Add(new LoadStep
                {
                    Text = $"in memory · weights {LoadingScreen.Size(WeightBytes)}" +
                           (CacheBytes > 0 ? $" · KV cache {LoadingScreen.Size(CacheBytes)}" : "") +  // made by the first mesh otherwise
                           (double.IsNaN(rss) ? "" : $" · RSS {rss:F0} MB"),
                    Seconds = -1
                });
                OnDeviceLog.AppendLoad(s, "ready", ReadySeconds, WeightBytes, "",
                                       double.IsNaN(OnDeviceLog.RssMb()) ? "" : $"rss {OnDeviceLog.RssMb():F0} MB");
                State = Status.Ready;
                Info = $"ready in {ReadySeconds:F0} s";
                Debug.Log($"[OnDevice] {s.Label} ready in {ReadySeconds:F1} s: weights {WeightBytes / 1048576.0:F0} MB, " +
                          $"{_conds.Count} objects encoded, RSS {OnDeviceLog.RssMb():F0} MB");
            }
            catch (OperationCanceledException)
            {
                State = Status.Failed;
                Info = "stopped";
            }
            catch (Exception e)
            {
                State = Status.Failed;
                Info = e.Message.Split('\n')[0];
                Debug.LogError($"[OnDevice] loading failed: {e}");
                OnDeviceLog.AppendLoad(s, "failed", _sinceStart.Elapsed.TotalSeconds, 0, "", e.Message.Split('\n')[0]);
            }
            finally
            {
                HeadsetPower.Stop();
            }
        }

        /// <summary>Takes the sketches this headset encoded in an earlier run; how many.</summary>
        int TakeKept(List<ObjectInput> wanted)
        {
            var t = Stopwatch.StartNew();
            var kept = 0;
            foreach (var o in wanted)
            {
                var cond = ConditionStore.LoadOwn(_rt.PackageId, Settings.EncoderOn, o.Sketch);
                if (cond == null)
                    continue;
                _conds[o.Id] = new Conditions { Cond = cond };
                kept++;
            }
            if (kept > 0)
                OnDeviceLog.AppendLoad(Settings, "kept", t.Elapsed.TotalSeconds, 0, "", $"{kept} of {wanted.Count} sketches encoded in an earlier run");
            Debug.Log($"[OnDevice] {kept} of {wanted.Count} sketches already encoded in an earlier run");
            return kept;
        }

        /// <summary>The decoding of the package (manifest "generation"): MeshPad's and FastMesh's sampling, MeshAnything
        /// V2's greedy.</summary>
        void ReadGeneration()
        {
            var g = _rt.Generation;
            if (g == null)
                return;
            _greedy = g["greedy"] != null && (bool)g["greedy"];
            _topK = g["top_k"] != null ? (int)g["top_k"] : _topK;
            _topP = g["top_p"] != null ? (double)g["top_p"] : _topP;
            _temperature = g["temperature"] != null ? (double)g["temperature"] : _temperature;
        }

        static string PrepareDetail(PointInput.Prepared p) =>
            $"{p.Index.Length} rows; normals {p.NormalsMs:F0} ms; input {p.TotalMs:F0} ms";

        /// <summary>The object's condition embeddings with the encoder on the headset (and, for the points models, the
        /// input prepared from its cloud: returned for the timings).</summary>
        async Task<(Conditions cond, PointInput.Prepared prepare)> EncodeAsync(ObjectInput o)
        {
            var workers = JobsUtility.JobWorkerCount;
            if (Settings.encoder_workers > 0 && Settings.EncoderBackend == BackendType.CPU)
                JobsUtility.JobWorkerCount = Math.Min(Settings.encoder_workers, workers);
            try
            {
                return await EncodeInputAsync(o);
            }
            finally
            {
                JobsUtility.JobWorkerCount = workers;
            }
        }

        async Task<(Conditions cond, PointInput.Prepared prepare)> EncodeInputAsync(ObjectInput o)
        {
            if (!Points)
                return (new Conditions { Cond = await _rt.EncodeAsync(SketchImage.Strokes(o.Sketch), Settings.sync_readback, Settings.frame_ms) },
                        null);
            var p = PointInput.Prepare(o.Points, (ulong)Settings.seed, frame: _rt.PointsFrame);
            var features = PointInput.Features(p.Pc, p.Rows);
            return (await _rt.EncodePointsAsync(features, p.Rows, Settings.sync_readback, Settings.frame_ms), p);
        }

        /// <summary>FastMesh after its decoder: the vertices of the tokens, the refiner, the pair logits, the triangles of
        /// the adjacency and trimesh's clean-up; the mesh in the object's frame (null: no mesh). Times in the generation.</summary>
        async Task<float[]> FastMeshTrianglesAsync(Generation g, Conditions c, string objectId)
        {
            var vertices = FastMeshMesh.Vertices(g.MeshTokenIds);
            g.Vertices = vertices.Length / 3;
            if (g.TimedOut || g.Vertices < 3)
                return null;
            if (c.Refine == null || c.Face == null)
                throw new InvalidDataException($"{objectId}: no refiner or face-network condition (an old cond file?)");
            var clock = Stopwatch.StartNew();
            var refined = await _rt.RefineAsync(vertices, g.Vertices, c.Refine, Settings.sync_readback);
            g.RefineMs = clock.Elapsed.TotalMilliseconds;
            clock.Restart();
            var logits = await _rt.PairLogitsAsync(refined, g.Vertices, c.Face, Settings.sync_readback);
            var cliques = FastMeshMesh.Triangles(logits, g.Vertices, _rt.FaceThreshold);
            g.Cliques = cliques.Count / 3;
            var (mv, mf) = FastMeshMesh.Clean(refined, cliques);
            g.FacesMs = clock.Elapsed.TotalMilliseconds;
            if (mf.Length == 0)
                return null;
            g.Triangles = FastMeshMesh.Soup(mv, mf);  // model frame, counted in the timings
            var f = _frames[objectId];
            return PointInput.ToObject(g.Triangles, f.center, f.scale, _rt.PointsFrame.OutputScale);
        }

        /// <summary>One object's mesh; progress is called after every decoder pass. resume: the tokens the edge server had
        /// sent of it before it was lost, from which the generation goes on; seed: the edge's for that sequence. Should it
        /// not decode in the end (MeshPad, about 1 in 70) the next seeds follow, each from the beginning. stop: the mesh is no
        /// longer wanted (error "stopped", at the end of the pass).</summary>
        public async Task<DeviceResult> ReconstructAsync(ObjectInput input, Action<Generation> progress,
                                                         IReadOnlyList<int> resume = null, int seed = 0,
                                                         CancellationToken stop = default)
        {
            using var either = CancellationTokenSource.CreateLinkedTokenSource(_cancel.Token, stop);
            var s = Settings;
            var objectId = input.Id;
            var r = new DeviceResult { ObjectFrame = Points };
            var total = Stopwatch.StartNew();
            if (!s.Serves(objectId))
            {
                r.NotServed = true;
                r.Error = "not one of the objects of ondevice.json";
                return r;
            }
            if (State != Status.Ready)
            {
                r.Error = $"the model on the headset is not ready ({Info})";
                return r;
            }
            HeadsetPower.Start();
            try
            {
                if (!_conds.TryGetValue(objectId, out var cond))
                {
                    if (s.encoder != "demand" || !HasInput(input, Points))
                    {
                        r.Error = Points ? $"{objectId}: no points encoded for it" : $"{objectId}: no sketch encoded for it";
                        return r;
                    }
                    var e = Stopwatch.StartNew();
                    var (c, prepare) = await EncodeAsync(input);
                    cond = c;
                    r.PrepareMs = prepare?.TotalMs ?? 0;
                    r.EncoderMs = e.Elapsed.TotalMilliseconds - r.PrepareMs;
                    if (Points && !_frames.ContainsKey(objectId))
                        _frames[objectId] = (prepare.Center, prepare.Scale);
                }
                if (cond.Cond.Length != _rt.CondLength * _rt.Hidden)
                    throw new InvalidDataException($"{objectId}: {cond.Cond.Length} values in its condition, {_rt.CondLength * _rt.Hidden} expected");
                // greedy: the same sequence again; FastMesh: one attempt, as the server
                var attempts = _greedy || _rt.IsFastMesh ? 1 : Math.Max(1, s.attempts);
                var firstSeed = resume != null && resume.Count > 0 ? seed : s.seed;
                for (var a = 1; a <= attempts; a++)
                {
                    var o = new GenerateOptions
                    {
                        Seed = (ulong)(firstSeed + a - 1), Greedy = _greedy,
                        MaxNewTokens = Math.Min(s.max_new_tokens, _rt.MaxNewTokens),  // the model's own limit too
                        Speculator = s.speculator, SyncReadback = s.sync_readback, TopK = _topK, TopP = _topP,
                        Temperature = _temperature, Resume = a == 1 ? resume : null, FrameMs = s.frame_ms,
                        TimeBudgetSeconds = Math.Max(1, s.time_budget_s - total.Elapsed.TotalSeconds)
                    };
                    Current = null;
                    var lastProgress = double.NegativeInfinity;
                    var g = await _rt.GenerateAsync(cond.Cond, o, x =>
                    {
                        Current = x;
                        progress?.Invoke(x);
                        // "[Progress]" lines: quest.py session turns them into events.jsonl (EdgeControl's live page)
                        var now = total.Elapsed.TotalSeconds;
                        if (now - lastProgress < 1.0)
                            return;
                        lastProgress = now;
                        Debug.Log(FormattableString.Invariant(
                            $"[Progress] {objectId}: generating {x.Tokens.Count} tokens {x.Steps} steps {now:F1} s"));
                    }, either.Token);
                    Current = g;
                    r.Attempts = a;
                    r.Last = g;
                    float[] tri = null;
                    if (_rt.IsFastMesh)
                        tri = await FastMeshTrianglesAsync(g, cond, objectId);
                    else if (g.Triangles != null)
                        tri = Points ? PointInput.ToObject(g.Triangles, _frames[objectId].center, _frames[objectId].scale,
                                                           _rt.PointsFrame.OutputScale)
                                     : g.Triangles;
                    // MeshAnything V2 has no "does not decode" (adjacent_detokenize keeps the whole triangles); MeshPad does
                    var ok = tri != null && !g.TimedOut && (Points || !g.DetokenizeError);
                    var meshFile = tri != null ? OnDeviceLog.SaveObj(s, objectId, a, tri) : "";
                    r.TotalMs = total.Elapsed.TotalMilliseconds;
                    OnDeviceLog.AppendTiming(s, objectId, a, g, a == 1 ? r.PrepareMs : 0, a == 1 ? r.EncoderMs : 0, ok,
                                             r.TotalMs, meshFile);
                    if (_rt.DecoderEngine == "kernels")
                        OnDeviceLog.AppendLoad(s, "pace", g.DecodeMs / 1000, 0, objectId, FormattableString.Invariant(
                            $"share {GpuPace.Share:F2} ms a frame, {GpuPace.Missed} frames missed since the start"));
                    if (ok)
                    {
                        r.Ok = true;
                        r.Triangles = tri;
                        break;
                    }
                    if (g.TimedOut)
                    {
                        r.TimedOut = true;
                        r.Error = $"time budget of {s.time_budget_s:F0} s exceeded ({g.Tokens.Count} tokens)";
                        break;
                    }
                    r.Error = Points ? "no mesh from these points" : $"no mesh from this sketch ({a} attempts)";
                }
            }
            catch (OperationCanceledException)
            {
                r.Error = "stopped";
            }
            catch (Exception e)
            {
                r.Error = e.Message.Split('\n')[0];
                Debug.LogError($"[OnDevice] {objectId}: {e}");
            }
            finally
            {
                Current = null;
                HeadsetPower.Stop();
            }
            r.TotalMs = total.Elapsed.TotalMilliseconds;
            return r;
        }

        /// <summary>What the tokens of this object's mesh are and where they go while it is generated: a points model's, back by
        /// the cloud's normalisation (as PointInput.ToObject does with the finished mesh).</summary>
        public PiecesFrame Frame(string objectId)
        {
            if (!Points || !_frames.TryGetValue(objectId, out var f))
                return PiecesFrame.Model;
            var scale = _rt.PointsFrame.OutputScale / f.scale;
            return new PiecesFrame
            {
                Vertices = _rt.IsFastMesh, Scale = scale,
                Centre = new[] { -f.center[0] / scale, -f.center[1] / scale, -f.center[2] / scale }
            };
        }

        /// <summary>Triangles as a Unity mesh in the object's local frame, glTF -> Unity as glTFast does (x mirrored, so
        /// the winding is flipped). MeshPad's: bounding box centred, longest side 1 (the server's canonical frame);
        /// objectFrame (the points models', already mapped back to the cloud's frame as the server does): as they are.</summary>
        public static Mesh BuildMesh(float[] tri, bool objectFrame = false)
        {
            var n = tri.Length / 3;
            var c = Vector3.zero;
            var scale = 1f;
            if (!objectFrame)
            {
                Vector3 lo = new Vector3(float.MaxValue, float.MaxValue, float.MaxValue), hi = -lo;
                for (var i = 0; i < n; i++)
                {
                    var v = new Vector3(tri[3 * i], tri[3 * i + 1], tri[3 * i + 2]);
                    lo = Vector3.Min(lo, v);
                    hi = Vector3.Max(hi, v);
                }
                c = (lo + hi) / 2;
                var size = hi - lo;
                scale = 1f / Mathf.Max(1e-9f, Mathf.Max(size.x, Mathf.Max(size.y, size.z)));
            }
            var vertices = new Vector3[n];
            var indices = new int[n];
            for (var i = 0; i < n; i++)
                vertices[i] = new Vector3(-(tri[3 * i] - c.x) * scale, (tri[3 * i + 1] - c.y) * scale, (tri[3 * i + 2] - c.z) * scale);
            for (var f = 0; f < n / 3; f++)
            {
                indices[3 * f] = 3 * f;
                indices[3 * f + 1] = 3 * f + 2;
                indices[3 * f + 2] = 3 * f + 1;
            }
            var mesh = new Mesh { name = objectFrame ? "points model (on device)" : "MeshPad (on device)" };
            if (n > 65535)
                mesh.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            mesh.vertices = vertices;
            mesh.triangles = indices;
            mesh.RecalculateNormals();
            mesh.RecalculateBounds();
            return mesh;
        }

        public void Dispose()
        {
            _cancel.Cancel();
            _rt?.Dispose();
            _rt = null;
        }
    }

    /// <summary>The CSVs and meshes of the on-device runs, in Application.persistentDataPath (quest.py pulls them).</summary>
    public static class OnDeviceLog
    {
        public const string Timings = "ondevice_timings.csv", Load = "ondevice_load.csv", Meshes = "ondevice_meshes";
        static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

        static string Now => CsvLog.Now;

        static void Append(string file, string header, string row) => CsvLog.Append(file, header, row);

        static string F(double v, string fmt = "F1") => double.IsNaN(v) ? "" : v.ToString(fmt, Inv);
        static string B(bool b) => b ? "1" : "0";

        public static void AppendLoad(OnDeviceSettings s, string part, double seconds, long bytes, string objectId, string detail) =>
            Append(Load, "timestamp,model,backend,precision,encoder,part,seconds,mb,object,detail",
                   string.Join(",", Now, s.model, s.backend, s.precision, s.encoder, part, F(seconds, "F2"),
                               F(bytes / 1048576.0), objectId, detail.Replace(",", ";")));

        public static void AppendTiming(OnDeviceSettings s, string objectId, int attempt, Generation g, double prepareMs,
                                        double encoderMs, bool shown, double totalMs, string meshFile) =>
            Append(Timings,
                   "timestamp,object,model,backend,precision,encoder,speculator,sync_readback,attempt,seed,prepare_ms," +
                   "encoder_ms,prefill_ms,decode_ms,speculator_ms,steps,tokens,mesh_tokens,tokens_per_s,step_ms_p50,step_ms_p90," +
                   "cache_positions,triangles,detokenize_error,truncated,timed_out,shown,total_ms,rss_mb,mesh_file," +
                   "vertices,refine_ms,faces_ms,resumed,resume_ms,held_ms,longest_hold_ms",
                   string.Join(",", Now, objectId, s.model, s.backend, s.precision, s.encoder,
                               B(g.SpeculatorUsed), B(s.sync_readback), attempt.ToString(Inv),
                               g.Seed.ToString(Inv), F(prepareMs), F(encoderMs), F(g.PrefillMs), F(g.DecodeMs),
                               F(g.SpeculatorMs), g.Steps.ToString(Inv), g.Tokens.Count.ToString(Inv),
                               g.MeshTokens.ToString(Inv), F(g.TokensPerSecond, "F2"), F(g.StepPercentile(0.5)),
                               F(g.StepPercentile(0.9)), g.CachePositions.ToString(Inv),
                               ((g.Triangles?.Length ?? 0) / 9).ToString(Inv), B(g.DetokenizeError), B(g.Truncated),
                               B(g.TimedOut), B(shown), F(totalMs), F(RssMb(), "F0"), meshFile,
                               g.Vertices.ToString(Inv), F(g.RefineMs), F(g.FacesMs), g.Resumed.ToString(Inv),
                               F(g.ResumeMs), F(g.HeldMs), F(g.LongestHoldMs)));

        /// <summary>The triangles as OBJ (3 vertices per face): yyyyMMdd_HHmmss_object_aN.obj, in MeshPad's frame, or in
        /// the object's frame for the points models (its header line says which).</summary>
        public static string SaveObj(OnDeviceSettings s, string objectId, int attempt, float[] tri)
        {
            var dir = CsvLog.PathOf(Meshes);
            var name = $"{DateTime.Now:yyyyMMdd_HHmmss}_{objectId}_a{attempt}.obj";
            try
            {
                Directory.CreateDirectory(dir);
                var frame = s.InputKind == "points" ? "object" : "meshpad";
                var sb = new StringBuilder($"# {s.Display} on the headset: {objectId}, attempt {attempt}, frame {frame}\n");
                for (var i = 0; i < tri.Length; i += 3)
                    sb.Append("v ").Append(tri[i].ToString("R", Inv)).Append(' ').Append(tri[i + 1].ToString("R", Inv))
                      .Append(' ').Append(tri[i + 2].ToString("R", Inv)).Append('\n');
                for (var f = 0; f < tri.Length / 9; f++)
                    sb.Append("f ").Append(3 * f + 1).Append(' ').Append(3 * f + 2).Append(' ').Append(3 * f + 3).Append('\n');
                File.WriteAllText(Path.Combine(dir, name), sb.ToString());
                return name;
            }
            catch (IOException e)
            {
                Debug.LogWarning($"[OnDevice] cannot save {name}: {e.Message}");
                return "";
            }
        }

        /// <summary>Resident memory of the app in MB (Linux/Android /proc; elsewhere the process working set).</summary>
        public static double RssMb()
        {
            try
            {
                if (File.Exists("/proc/self/status"))
                    foreach (var line in File.ReadAllLines("/proc/self/status"))
                        if (line.StartsWith("VmRSS:"))
                            return double.Parse(line.Substring(6).Trim().Split(' ')[0], Inv) / 1024.0;
                var bytes = Process.GetCurrentProcess().WorkingSet64;  // 0 in the Windows editor's Mono: not known
                return bytes > 0 ? bytes / 1048576.0 : double.NaN;
            }
            catch (Exception)
            {
                return double.NaN;
            }
        }
    }
}
