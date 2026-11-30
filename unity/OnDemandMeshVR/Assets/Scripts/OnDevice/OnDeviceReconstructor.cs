using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Unity.InferenceEngine;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace OnDevice
{
    /// <summary>
    /// ondevice.json in Application.persistentDataPath, written by tools/quest/quest.py ondevice push (EdgeControl:
    /// page Sul visore): when it is there the app generates the meshes by itself, with no edge server.
    /// </summary>
    [Serializable]
    public class OnDeviceSettings
    {
        public const string FileName = "ondevice.json";

        public string model = "meshpad";             // meshpad (from the sketches) | meshanything (MeshAnything V2, from the points)
        public string package = "ondevice/meshpad";  // relative to persistentDataPath, or an absolute folder (Editor)
        public string backend = "gpu";               // gpu | cpu
        public string precision = "fp16";            // decoder weights in memory: fp16 | fp32
        public string encoder = "start";             // start (all objects at load, then freed) | demand | pc
        public bool speculator = true;               // MeshPad only
        public bool sync_readback;
        public int max_new_tokens = 4000;
        public float time_budget_s = 300;
        public int attempts = 3;                     // MeshPad (sampled); MeshAnything V2 is greedy: one
        public int seed;                             // sampling (MeshPad); the server's repeated points (MeshAnything V2)
        public string scene = "demo_room";
        public string conditions = "";               // encoder pc: cond_<scene>.safetensors in the package
        public string[] objects;                     // only these object ids (empty = all), as the server's --objects

        /// <summary>The object is one of those to generate (all, if the list is empty).</summary>
        public bool Serves(string objectId) => objects == null || objects.Length == 0 || Array.IndexOf(objects, objectId) >= 0;

        public string PackageDir => Path.IsPathRooted(package) ? package : Path.Combine(Application.persistentDataPath, package);
        public BackendType Backend => backend == "cpu" ? BackendType.CPU : BackendType.GPUCompute;

        /// <summary>What the model generates from: "sketch" (MeshPad) or "points" (MeshAnything V2).</summary>
        public string InputKind => model == "meshpad" ? "sketch" : "points";

        public string Display => model == "meshanything" ? "MeshAnything V2" : "MeshPad";
        public string Label => $"{Display} {backend.ToUpperInvariant()} {precision}";

        /// <summary>The file on the headset, or null: the app then uses the edge server.</summary>
        public static OnDeviceSettings Load()
        {
            var path = Path.Combine(Application.persistentDataPath, FileName);
            try
            {
                if (!File.Exists(path))
                    return null;
                var s = JsonUtility.FromJson<OnDeviceSettings>(File.ReadAllText(path));
                Debug.Log($"[OnDevice] {path}: {s.model}, {s.backend}, {s.precision}, encoder {s.encoder}, " +
                          $"speculator {s.speculator}, at most {s.max_new_tokens} tokens / {s.time_budget_s:F0} s, " +
                          $"objects {(s.objects == null || s.objects.Length == 0 ? "all" : string.Join(", ", s.objects))}");
                return s;
            }
            catch (Exception e)
            {
                Debug.LogError($"[OnDevice] cannot read {path}: {e.Message}");
                return null;
            }
        }
    }

    /// <summary>What the scene holds of an object: its sketch (MeshPad's input) and its cloud (MeshAnything V2's:
    /// glTF frame, the object's local frame, as stored and as sent to the server).</summary>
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
        public bool ObjectFrame;           // MeshAnything V2: mapped back to the cloud's frame, as the server does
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

        readonly Dictionary<string, float[]> _conds = new Dictionary<string, float[]>();
        readonly Dictionary<string, (float[] center, double scale)> _frames = new Dictionary<string, (float[], double)>();
        readonly CancellationTokenSource _cancel = new CancellationTokenSource();
        readonly Stopwatch _sinceStart = Stopwatch.StartNew();
        MeshPadRuntime _rt;
        bool _greedy;
        int _topK = 10;
        double _topP = 0.8, _temperature = 0.5;

        public OnDeviceReconstructor(OnDeviceSettings settings) => Settings = settings;

        bool Points => Settings.InputKind == "points";

        /// <summary>The object's input as the encoder takes it: MeshPad's sketch, or MeshAnything V2's cloud.</summary>
        static bool HasInput(ObjectInput o, bool points) => points ? o.Points != null && o.Points.Length >= 9 : o.Sketch != null;

        public async Task LoadAsync(IReadOnlyList<ObjectInput> objects)
        {
            var s = Settings;
            var ct = _cancel.Token;
            var wanted = new List<ObjectInput>();  // only the objects to generate: no encoding for the others
            foreach (var o in objects)
                if (s.Serves(o.Id) && HasInput(o, Points))
                    wanted.Add(o);
            try
            {
                var dir = s.PackageDir;
                if (!File.Exists(Path.Combine(dir, "manifest.json")))
                    throw new FileNotFoundException($"no model in {dir}: EdgeControl, Sul visore, «Copia e attiva»");
                if (s.model != "meshpad" && s.model != "meshanything")
                    throw new NotSupportedException($"model '{s.model}' has no on-device version");
                _rt = new MeshPadRuntime(dir, s.Backend, s.precision == "fp32");
                if (_rt.Input != s.InputKind)
                    throw new InvalidDataException($"{dir} holds a model that takes {_rt.Input}, not {s.model}");
                ReadGeneration();
                foreach (var o in wanted)  // where MeshAnything V2's output goes back: the cloud's normalisation
                    if (Points)
                        _frames[o.Id] = PointInput.Normalisation(o.Points);
                if (s.encoder == "pc")
                {
                    var t = Stopwatch.StartNew();
                    using var f = new SafetensorsFile(Path.Combine(dir, s.conditions));
                    foreach (var o in wanted)
                        if (f.Has(o.Id))
                            _conds[o.Id] = f.ReadFloats(o.Id);
                    OnDeviceLog.AppendLoad(s, "conditions", t.Elapsed.TotalSeconds, f.DataBytes, "", $"{_conds.Count} objects");
                }
                else
                {
                    Info = "loading the encoder";
                    var t = Stopwatch.StartNew();
                    await _rt.LoadEncoderAsync(ct);
                    OnDeviceLog.AppendLoad(s, "encoder", t.Elapsed.TotalSeconds, _rt.EncoderBytes, "", "");
                    if (s.encoder == "start")
                    {
                        foreach (var o in wanted)
                        {
                            Info = Points ? $"encoding the points of {o.Id}" : $"encoding the sketch of {o.Id}";
                            var e = Stopwatch.StartNew();
                            var (cond, prepare) = await EncodeAsync(o);
                            _conds[o.Id] = cond;
                            OnDeviceLog.AppendLoad(s, "encode", e.Elapsed.TotalSeconds, 0, o.Id,
                                                   prepare == null ? "" : PrepareDetail(prepare));
                            ct.ThrowIfCancellationRequested();
                        }
                        _rt.UnloadEncoder();
                        GC.Collect();
                    }
                }
                Info = "loading the decoder";
                var d = Stopwatch.StartNew();
                await _rt.LoadDecoderAsync(ct);
                OnDeviceLog.AppendLoad(s, "decoder", d.Elapsed.TotalSeconds, _rt.DecoderBytes, "", "");
                ReadySeconds = _sinceStart.Elapsed.TotalSeconds;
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
        }

        /// <summary>The decoding of the package (manifest "generation"): MeshPad's sampling, MeshAnything V2's greedy.</summary>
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

        /// <summary>The object's condition embeddings with the encoder on the headset (and, for MeshAnything V2, the
        /// input prepared from its cloud: returned for the timings).</summary>
        async Task<(float[] cond, PointInput.Prepared prepare)> EncodeAsync(ObjectInput o)
        {
            if (!Points)
                return (await _rt.EncodeAsync(SketchImage.Strokes(o.Sketch), Settings.sync_readback), null);
            var p = PointInput.Prepare(o.Points, (ulong)Settings.seed);
            var features = PointInput.Features(p.Pc, p.Rows);
            return (await _rt.EncodePointsAsync(features, p.Rows, Settings.sync_readback), p);
        }

        /// <summary>One object's mesh; progress is called after every decoder pass.</summary>
        public async Task<DeviceResult> ReconstructAsync(ObjectInput input, Action<Generation> progress)
        {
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
                var attempts = _greedy ? 1 : Math.Max(1, s.attempts);  // greedy: the same sequence again
                for (var a = 1; a <= attempts; a++)
                {
                    var o = new GenerateOptions
                    {
                        Seed = (ulong)(s.seed + a - 1), Greedy = _greedy, MaxNewTokens = s.max_new_tokens,
                        Speculator = s.speculator, SyncReadback = s.sync_readback, TopK = _topK, TopP = _topP,
                        Temperature = _temperature,
                        TimeBudgetSeconds = Math.Max(1, s.time_budget_s - total.Elapsed.TotalSeconds)
                    };
                    Current = null;
                    var g = await _rt.GenerateAsync(cond, o, x =>
                    {
                        Current = x;
                        progress?.Invoke(x);
                    }, _cancel.Token);
                    Current = g;
                    r.Attempts = a;
                    r.Last = g;
                    float[] tri = null;
                    if (g.Triangles != null)
                        tri = Points ? PointInput.ToObject(g.Triangles, _frames[objectId].center, _frames[objectId].scale)
                                     : g.Triangles;
                    // MeshAnything V2 has no "does not decode" (adjacent_detokenize keeps the whole triangles); MeshPad does
                    var ok = tri != null && !g.TimedOut && (Points || !g.DetokenizeError);
                    var meshFile = tri != null ? OnDeviceLog.SaveObj(s, objectId, a, tri) : "";
                    r.TotalMs = total.Elapsed.TotalMilliseconds;
                    OnDeviceLog.AppendTiming(s, objectId, a, g, a == 1 ? r.PrepareMs : 0, a == 1 ? r.EncoderMs : 0, ok,
                                             r.TotalMs, meshFile);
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
            }
            r.TotalMs = total.Elapsed.TotalMilliseconds;
            return r;
        }

        /// <summary>Triangles as a Unity mesh in the object's local frame, glTF -> Unity as glTFast does (x mirrored, so
        /// the winding is flipped). MeshPad's: bounding box centred, longest side 1 (the server's canonical frame);
        /// objectFrame (MeshAnything V2's, already mapped back to the cloud's frame as the server does): as they are.</summary>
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
            var mesh = new Mesh { name = objectFrame ? "MeshAnything V2 (on device)" : "MeshPad (on device)" };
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

        static string Now => DateTime.Now.ToString("yyyy-MM-ddTHH:mm:ss.fff", Inv);

        static void Append(string file, string header, string row)
        {
            var path = Path.Combine(Application.persistentDataPath, file);
            try
            {
                if (File.Exists(path) && FirstLine(path) != header)  // written by an older app: its columns differ
                    File.Move(path, Path.Combine(Application.persistentDataPath,
                                                 $"{Path.GetFileNameWithoutExtension(file)}_{DateTime.Now:yyyyMMdd_HHmmss}_old.csv"));
                var isNew = !File.Exists(path);
                using var w = new StreamWriter(path, append: true);
                if (isNew)
                    w.WriteLine(header);
                w.WriteLine(row);
            }
            catch (IOException e)
            {
                Debug.LogWarning($"[OnDevice] cannot write {path}: {e.Message}");
            }
        }

        static string FirstLine(string path)
        {
            using var r = new StreamReader(path);
            return r.ReadLine() ?? "";
        }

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
                   "cache_positions,triangles,detokenize_error,truncated,timed_out,shown,total_ms,rss_mb,mesh_file",
                   string.Join(",", Now, objectId, s.model, s.backend, s.precision, s.encoder,
                               B(s.speculator && s.model == "meshpad"), B(s.sync_readback), attempt.ToString(Inv),
                               g.Seed.ToString(Inv), F(prepareMs), F(encoderMs), F(g.PrefillMs), F(g.DecodeMs),
                               F(g.SpeculatorMs), g.Steps.ToString(Inv), g.Tokens.Count.ToString(Inv),
                               g.MeshTokens.ToString(Inv), F(g.TokensPerSecond, "F2"), F(g.StepPercentile(0.5)),
                               F(g.StepPercentile(0.9)), g.CachePositions.ToString(Inv),
                               ((g.Triangles?.Length ?? 0) / 9).ToString(Inv), B(g.DetokenizeError), B(g.Truncated),
                               B(g.TimedOut), B(shown), F(totalMs), F(RssMb(), "F0"), meshFile));

        /// <summary>The triangles as OBJ (3 vertices per face): yyyyMMdd_HHmmss_object_aN.obj, in MeshPad's frame, or in
        /// the object's frame for MeshAnything V2 (its header line says which).</summary>
        public static string SaveObj(OnDeviceSettings s, string objectId, int attempt, float[] tri)
        {
            var dir = Path.Combine(Application.persistentDataPath, Meshes);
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
