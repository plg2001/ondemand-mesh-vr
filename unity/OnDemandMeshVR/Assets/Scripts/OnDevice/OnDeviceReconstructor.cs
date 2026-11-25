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

        public string model = "meshpad";
        public string package = "ondevice/meshpad";  // relative to persistentDataPath, or an absolute folder (Editor)
        public string backend = "gpu";               // gpu | cpu
        public string precision = "fp16";            // decoder weights in memory: fp16 | fp32
        public string encoder = "start";             // start (all sketches at load, then freed) | demand | pc
        public bool speculator = true;
        public bool sync_readback;
        public int max_new_tokens = 4000;
        public float time_budget_s = 300;
        public int attempts = 3;
        public int seed;
        public string scene = "demo_room";
        public string conditions = "";               // encoder pc: cond_<scene>.safetensors in the package
        public string[] objects;                     // only these object ids (empty = all), as the server's --objects

        /// <summary>The object is one of those to generate (all, if the list is empty).</summary>
        public bool Serves(string objectId) => objects == null || objects.Length == 0 || Array.IndexOf(objects, objectId) >= 0;

        public string PackageDir => Path.IsPathRooted(package) ? package : Path.Combine(Application.persistentDataPath, package);
        public BackendType Backend => backend == "cpu" ? BackendType.CPU : BackendType.GPUCompute;
        public string Label => $"MeshPad {backend.ToUpperInvariant()} {precision}";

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

    /// <summary>The result of one object's request on the headset.</summary>
    public sealed class DeviceResult
    {
        public bool Ok, TimedOut;
        public bool NotServed;             // not one of ondevice.json's objects: expected, not an error
        public string Error = "";
        public float[] Triangles;          // MeshPad's frame
        public Generation Last;            // the attempt shown (or the last one)
        public int Attempts;
        public double EncoderMs, TotalMs;  // encoder: only when it ran for this request (encoder "demand")
    }

    /// <summary>
    /// MeshPad running on the headset for PointCloudScene: loads what ondevice.json says (encoder first, if the
    /// sketches are encoded at start, then the decoder), serves one object at a time with the edge server's attempts
    /// (a sequence that does not decode is sampled again with the next seed), logs every attempt to
    /// ondevice_timings.csv and the loading to ondevice_load.csv, and saves each mesh in ondevice_meshes/ (OBJ, MeshPad's
    /// frame) for the accuracy, which benchmarks/quest_report.py computes on the PC as the server does.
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
        readonly CancellationTokenSource _cancel = new CancellationTokenSource();
        readonly Stopwatch _sinceStart = Stopwatch.StartNew();
        MeshPadRuntime _rt;

        public OnDeviceReconstructor(OnDeviceSettings settings) => Settings = settings;

        public async Task LoadAsync(IReadOnlyList<(string id, byte[] png)> sketches)
        {
            var s = Settings;
            var ct = _cancel.Token;
            var wanted = new List<(string id, byte[] png)>();  // only the objects to generate: no encoding for the others
            foreach (var sketch in sketches)
                if (s.Serves(sketch.id))
                    wanted.Add(sketch);
            sketches = wanted;
            try
            {
                var dir = s.PackageDir;
                if (!File.Exists(Path.Combine(dir, "manifest.json")))
                    throw new FileNotFoundException($"no model in {dir}: EdgeControl, Sul visore, «Copia e attiva»");
                if (s.model != "meshpad")
                    throw new NotSupportedException($"model '{s.model}' has no on-device version");
                _rt = new MeshPadRuntime(dir, s.Backend, s.precision == "fp32");
                if (s.encoder == "pc")
                {
                    var t = Stopwatch.StartNew();
                    using var f = new SafetensorsFile(Path.Combine(dir, s.conditions));
                    foreach (var (id, _) in sketches)
                        if (f.Has(id))
                            _conds[id] = f.ReadFloats(id);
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
                        foreach (var (id, png) in sketches)
                        {
                            Info = $"encoding the sketch of {id}";
                            var e = Stopwatch.StartNew();
                            _conds[id] = await _rt.EncodeAsync(SketchImage.Strokes(png), s.sync_readback);
                            OnDeviceLog.AppendLoad(s, "encode", e.Elapsed.TotalSeconds, 0, id, "");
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
                          $"{_conds.Count} sketches encoded, RSS {OnDeviceLog.RssMb():F0} MB");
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

        /// <summary>One object's mesh, with MeshPad's attempts; progress is called after every decoder pass.</summary>
        public async Task<DeviceResult> ReconstructAsync(string objectId, byte[] png, Action<Generation> progress)
        {
            var s = Settings;
            var r = new DeviceResult();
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
                    if (s.encoder != "demand" || png == null)
                    {
                        r.Error = $"{objectId}: no sketch encoded for it";
                        return r;
                    }
                    var e = Stopwatch.StartNew();
                    cond = await _rt.EncodeAsync(SketchImage.Strokes(png), s.sync_readback);
                    r.EncoderMs = e.Elapsed.TotalMilliseconds;
                }
                for (var a = 1; a <= Math.Max(1, s.attempts); a++)
                {
                    var o = new GenerateOptions
                    {
                        Seed = (ulong)(s.seed + a - 1), MaxNewTokens = s.max_new_tokens, Speculator = s.speculator,
                        SyncReadback = s.sync_readback, TopK = 10, TopP = 0.8, Temperature = 0.5,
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
                    var ok = g.Triangles != null && !g.DetokenizeError && !g.TimedOut;
                    var meshFile = g.Triangles != null ? OnDeviceLog.SaveObj(objectId, a, g.Triangles) : "";
                    r.TotalMs = total.Elapsed.TotalMilliseconds;
                    OnDeviceLog.AppendTiming(s, objectId, a, g, a == 1 ? r.EncoderMs : 0, ok, r.TotalMs, meshFile);
                    if (ok)
                    {
                        r.Ok = true;
                        r.Triangles = g.Triangles;
                        break;
                    }
                    if (g.TimedOut)
                    {
                        r.TimedOut = true;
                        r.Error = $"time budget of {s.time_budget_s:F0} s exceeded ({g.Tokens.Count} tokens)";
                        break;
                    }
                    r.Error = $"no mesh from this sketch ({a} attempts)";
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

        /// <summary>MeshPad's triangles as a Unity mesh in the object's local frame: bounding box centred, longest side 1
        /// (the server's canonical frame), glTF -> Unity as glTFast does (x mirrored, so the winding is flipped).</summary>
        public static Mesh BuildMesh(float[] tri)
        {
            var n = tri.Length / 3;
            Vector3 lo = new Vector3(float.MaxValue, float.MaxValue, float.MaxValue), hi = -lo;
            for (var i = 0; i < n; i++)
            {
                var v = new Vector3(tri[3 * i], tri[3 * i + 1], tri[3 * i + 2]);
                lo = Vector3.Min(lo, v);
                hi = Vector3.Max(hi, v);
            }
            var c = (lo + hi) / 2;
            var size = hi - lo;
            var scale = 1f / Mathf.Max(1e-9f, Mathf.Max(size.x, Mathf.Max(size.y, size.z)));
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
            var mesh = new Mesh { name = "MeshPad (on device)" };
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

        static string F(double v, string fmt = "F1") => double.IsNaN(v) ? "" : v.ToString(fmt, Inv);
        static string B(bool b) => b ? "1" : "0";

        public static void AppendLoad(OnDeviceSettings s, string part, double seconds, long bytes, string objectId, string detail) =>
            Append(Load, "timestamp,model,backend,precision,encoder,part,seconds,mb,object,detail",
                   string.Join(",", Now, s.model, s.backend, s.precision, s.encoder, part, F(seconds, "F2"),
                               F(bytes / 1048576.0), objectId, detail.Replace(",", ";")));

        public static void AppendTiming(OnDeviceSettings s, string objectId, int attempt, Generation g, double encoderMs,
                                        bool shown, double totalMs, string meshFile) =>
            Append(Timings,
                   "timestamp,object,model,backend,precision,encoder,speculator,sync_readback,attempt,seed,encoder_ms," +
                   "prefill_ms,decode_ms,speculator_ms,steps,tokens,mesh_tokens,tokens_per_s,step_ms_p50,step_ms_p90," +
                   "cache_positions,triangles,detokenize_error,truncated,timed_out,shown,total_ms,rss_mb,mesh_file",
                   string.Join(",", Now, objectId, s.model, s.backend, s.precision, s.encoder, B(s.speculator),
                               B(s.sync_readback), attempt.ToString(Inv), g.Seed.ToString(Inv), F(encoderMs), F(g.PrefillMs),
                               F(g.DecodeMs), F(g.SpeculatorMs), g.Steps.ToString(Inv), g.Tokens.Count.ToString(Inv),
                               g.MeshTokens.ToString(Inv), F(g.TokensPerSecond, "F2"), F(g.StepPercentile(0.5)),
                               F(g.StepPercentile(0.9)), g.CachePositions.ToString(Inv),
                               ((g.Triangles?.Length ?? 0) / 9).ToString(Inv), B(g.DetokenizeError), B(g.Truncated),
                               B(g.TimedOut), B(shown), F(totalMs), F(RssMb(), "F0"), meshFile));

        /// <summary>The triangles as OBJ (3 vertices per face, MeshPad's frame): yyyyMMdd_HHmmss_object_aN.obj.</summary>
        public static string SaveObj(string objectId, int attempt, float[] tri)
        {
            var dir = Path.Combine(Application.persistentDataPath, Meshes);
            var name = $"{DateTime.Now:yyyyMMdd_HHmmss}_{objectId}_a{attempt}.obj";
            try
            {
                Directory.CreateDirectory(dir);
                var sb = new StringBuilder($"# MeshPad on the headset: {objectId}, attempt {attempt}\n");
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
