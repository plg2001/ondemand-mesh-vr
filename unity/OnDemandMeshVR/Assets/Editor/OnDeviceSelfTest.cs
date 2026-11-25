using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using OnDevice;
using Unity.InferenceEngine;
using UnityEditor;
using UnityEngine;

/// <summary>
/// Checks the on-device MeshPad (Assets/Scripts/OnDevice) on this PC against what the Python reference computed
/// (models/export_ondevice.py --fixtures, the reference itself checked against MeshPad with --check): the sketch's
/// pixels, the encoder's output, the greedy tokens with the decoder's logits at every step, the speculator's guesses,
/// the triangles, and the tokens sampled with seed 0 (SplitMix64 is the same in both).
/// Menu Tools > On-device, or in batch mode (Unity closed; exit code 0 = passed):
///   Unity.exe -batchmode -projectPath unity/OnDemandMeshVR -executeMethod OnDeviceSelfTest.RunFromCommandLine
///     -logFile selftest.log [-ondevicePackage DIR] [-ondeviceBackend gpu|cpu] [-ondevicePrecision fp16|fp32]
///     [-ondeviceParts encoder,decoder] [-ondeviceResult result.json]
/// </summary>
public static class OnDeviceSelfTest
{
    static Task<bool> _running;
    static string _resultPath;

    static string DefaultPackage => Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "..", "checkpoints", "ondevice", "meshpad"));

    [MenuItem("Tools/On-device/Self-test MeshPad (GPU)")]
    static void MenuGpu() => Start(DefaultPackage, BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshPad (CPU)")]
    static void MenuCpu() => Start(DefaultPackage, BackendType.CPU, false, "encoder,decoder", null);

    public static void RunFromCommandLine()
    {
        var args = Environment.GetCommandLineArgs();
        string Arg(string name, string fallback)
        {
            var i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
        }
        var backend = Arg("-ondeviceBackend", "gpu") == "cpu" ? BackendType.CPU : BackendType.GPUCompute;
        // batch mode: nothing resumes a task that yields, so the runtime does not yield and every readback waits:
        // the whole test runs inside this call
        MeshPadRuntime.YieldToFrames = false;
        var ok = false;
        try
        {
            _resultPath = Arg("-ondeviceResult", null);
            var task = Run(Arg("-ondevicePackage", DefaultPackage), backend, Arg("-ondevicePrecision", "fp16") == "fp32",
                           Arg("-ondeviceParts", "encoder,decoder"), false);
            if (!task.IsCompleted)
                Debug.LogError("[OnDeviceSelfTest] the test did not run synchronously");
            else if (task.Exception != null)
                Debug.LogError($"[OnDeviceSelfTest] {task.Exception.InnerException}");
            else
                ok = task.Result;
        }
        finally
        {
            MeshPadRuntime.YieldToFrames = true;
            Debug.Log($"[OnDeviceSelfTest] SELFTEST {(ok ? "PASSED" : "FAILED")}");
            EditorApplication.Exit(ok ? 0 : 1);
        }
    }

    static void Start(string package, BackendType backend, bool fp32, string parts, string resultPath)
    {
        if (_running != null && !_running.IsCompleted)
        {
            Debug.LogWarning("[OnDeviceSelfTest] already running");
            return;
        }
        _resultPath = resultPath;
        _running = Run(package, backend, fp32, parts, true);
        void Poll()
        {
            if (!_running.IsCompleted)
                return;
            EditorApplication.update -= Poll;
            var ok = _running.Status == TaskStatus.RanToCompletion && _running.Result;
            if (_running.Exception != null)
                Debug.LogError($"[OnDeviceSelfTest] {_running.Exception.InnerException}");
            Debug.Log($"[OnDeviceSelfTest] SELFTEST {(ok ? "PASSED" : "FAILED")}");
        }
        EditorApplication.update += Poll;
    }

    /// <summary>
    /// The app's whole path without Play mode: OnDeviceReconstructor loads the package as on the headset (here
    /// encoder at start, then freed), generates the given objects of the Unity scene from their StreamingAssets
    /// sketches with the app's sampling and attempts, and writes ondevice_timings.csv, ondevice_load.csv and the OBJ
    /// meshes in Application.persistentDataPath (printed), for benchmarks/quest_report.py's accuracy.
    ///   -executeMethod OnDeviceSelfTest.ReconstructFromCommandLine [-ondeviceObjects box_01,lamp_01]
    ///   [-ondeviceBackend gpu|cpu] [-ondevicePrecision fp16|fp32] [-ondeviceEncoder start|demand|pc]
    ///   [-ondeviceOnly box_01] (ondevice.json's objects: the others must come back "not served")
    /// </summary>
    public static void ReconstructFromCommandLine()
    {
        var args = Environment.GetCommandLineArgs();
        string Arg(string name, string fallback)
        {
            var i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
        }
        MeshPadRuntime.YieldToFrames = false;
        var ok = false;
        try
        {
            var settings = new OnDeviceSettings
            {
                package = Arg("-ondevicePackage", DefaultPackage), backend = Arg("-ondeviceBackend", "gpu"),
                precision = Arg("-ondevicePrecision", "fp16"), encoder = Arg("-ondeviceEncoder", "start"),
                conditions = "cond_demo_room.safetensors", sync_readback = true,
                max_new_tokens = int.Parse(Arg("-ondeviceMaxTokens", "4000"), CultureInfo.InvariantCulture),
                time_budget_s = float.Parse(Arg("-ondeviceBudget", "300"), CultureInfo.InvariantCulture),
                objects = Arg("-ondeviceOnly", "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries)
            };
            var scene = Path.Combine(Application.streamingAssetsPath, "Scenes", "demo_room");
            var ids = Arg("-ondeviceObjects", "box_01,lamp_01").Split(',');
            var sketches = ids.Select(id => (id, File.ReadAllBytes(Path.Combine(scene, id + "_sketch.png")))).ToList();
            using var generator = new OnDeviceReconstructor(settings);
            var load = generator.LoadAsync(sketches);
            if (!load.IsCompleted)
                throw new InvalidOperationException("loading did not run synchronously");
            Debug.Log($"[OnDeviceSelfTest] {settings.Label}: {generator.State}, {generator.Info}");
            ok = generator.State == OnDeviceReconstructor.Status.Ready;
            foreach (var (id, png) in sketches)
            {
                var task = generator.ReconstructAsync(id, png, null);
                if (!task.IsCompleted)
                    throw new InvalidOperationException("generation did not run synchronously");
                var r = task.Result;
                if (!settings.Serves(id))
                {
                    Debug.Log($"[OnDeviceSelfTest] {id}: {(r.NotServed ? "not served, as expected" : "SERVED BY MISTAKE")}");
                    ok &= r.NotServed && !r.Ok;
                    continue;
                }
                var g = r.Last;
                Debug.Log($"[OnDeviceSelfTest] {id}: {(r.Ok ? "mesh" : "FAILED " + r.Error)}, {r.Attempts} attempts, " +
                          $"{g?.Tokens.Count} tokens, {g?.Steps} steps, {g?.TokensPerSecond:F1} tokens/s, " +
                          $"{(r.Triangles?.Length ?? 0) / 9} triangles, {r.TotalMs / 1000:F1} s");
                if (r.Ok)
                {
                    var mesh = OnDeviceReconstructor.BuildMesh(r.Triangles);
                    Debug.Log($"[OnDeviceSelfTest] {id}: Unity mesh {mesh.vertexCount} vertices, bounds {mesh.bounds.size}");
                    UnityEngine.Object.DestroyImmediate(mesh);
                }
                ok &= r.Ok;
            }
            Debug.Log($"[OnDeviceSelfTest] results in {Application.persistentDataPath}");
        }
        catch (Exception e)
        {
            Debug.LogError($"[OnDeviceSelfTest] {e}");
        }
        finally
        {
            MeshPadRuntime.YieldToFrames = true;
            Debug.Log($"[OnDeviceSelfTest] RECONSTRUCT {(ok ? "PASSED" : "FAILED")}");
            EditorApplication.Exit(ok ? 0 : 1);
        }
    }

    static readonly StringBuilder Report = new StringBuilder();

    static void Line(string text)
    {
        Debug.Log("[OnDeviceSelfTest] " + text);
        Report.AppendLine(text);
    }

    /// <param name="asyncReadback">the seed-0 run reads the GPU back asynchronously (Awaitable), as the app does</param>
    static async Task<bool> Run(string package, BackendType backend, bool fp32, string parts, bool asyncReadback)
    {
        Report.Clear();
        var inv = CultureInfo.InvariantCulture;
        var expectedPath = Path.Combine(package, "selftest", "expected.safetensors");
        if (!File.Exists(expectedPath))
        {
            Line($"no fixtures in {expectedPath}: python models/export_ondevice.py --fixtures");
            return false;
        }
        Line($"package {package}, backend {backend}, precision {(fp32 ? "fp32" : "fp16")}, device {SystemInfo.graphicsDeviceName}");
        var ok = true;
        using var expected = new SafetensorsFile(expectedPath);
        var runtime = new MeshPadRuntime(package, backend, fp32);
        try
        {
            // ---- sketch pixels
            var strokes = SketchImage.Strokes(File.ReadAllBytes(Path.Combine(package, "selftest", "sketch.png")));
            var image = expected.ReadFloats("image");
            var wrongPixels = 0;
            for (var i = 0; i < image.Length; i++)
                if ((image[i] < 0.5f) != strokes[i])
                    wrongPixels++;
            Line($"sketch: {strokes.Count(s => s)} stroke pixels, {wrongPixels} different from Python");
            ok &= wrongPixels == 0;

            var cond = expected.ReadFloats("cond");
            if (parts.Contains("encoder"))
            {
                var t0 = DateTime.Now;
                await runtime.LoadEncoderAsync();
                var loadS = (DateTime.Now - t0).TotalSeconds;
                await runtime.EncodeAsync(strokes, true);  // first run: shaders, allocations
                var t1 = DateTime.Now;
                var mine = await runtime.EncodeAsync(strokes, true);
                var encS = (DateTime.Now - t1).TotalSeconds;
                double maxDiff = 0, maxRef = 0;
                for (var i = 0; i < cond.Length; i++)
                {
                    maxDiff = Math.Max(maxDiff, Math.Abs(mine[i] - cond[i]));
                    maxRef = Math.Max(maxRef, Math.Abs(cond[i]));
                }
                Line($"encoder: loaded in {loadS:F1} s ({runtime.EncoderBytes / 1048576.0:F0} MB), encoded in {encS:F2} s, " +
                     $"max |diff| {maxDiff.ToString("E2", inv)} (relative {(maxDiff / maxRef).ToString("E2", inv)})");
                ok &= maxDiff / maxRef < 2e-3;
                runtime.UnloadEncoder();
            }

            if (parts.Contains("decoder"))
            {
                var maxNew = expected.MetaInt("max_new_tokens");
                var t0 = DateTime.Now;
                await runtime.LoadDecoderAsync();
                Line($"decoder + speculator: loaded in {(DateTime.Now - t0).TotalSeconds:F1} s ({runtime.DecoderBytes / 1048576.0:F0} MB)");
                var o = new GenerateOptions
                {
                    Greedy = true, MaxNewTokens = maxNew, Speculator = true, SyncReadback = true, KeepLogits = true,
                    TopK = 10, TopP = 0.8, Temperature = 0.5
                };
                var g = await runtime.GenerateAsync(cond, o);
                var tokens = expected.ReadInts("greedy_tokens");
                var logits = expected.ReadFloats("greedy_logits");
                var spec = expected.ReadInts("greedy_spec");
                var firstDiff = -1;
                for (var i = 0; i < Math.Min(tokens.Length, g.Tokens.Count) && firstDiff < 0; i++)
                    if (tokens[i] != g.Tokens[i])
                        firstDiff = i;
                var sameTokens = firstDiff < 0 && tokens.Length == g.Tokens.Count;
                int vocab = MeshPadSampling.Vocab, steps = Math.Min(g.Logits.Count, logits.Length / vocab);
                double maxLogit = 0;
                var specDiff = 0;
                for (var s = 0; s < steps; s++)
                {
                    for (var v = 0; v < vocab; v++)
                        maxLogit = Math.Max(maxLogit, Math.Abs(g.Logits[s][v] - logits[s * vocab + v]));
                    var mineSpec = g.Spec[s] ?? new[] { -1, -1 };
                    if (mineSpec[0] != spec[s * 2] || mineSpec[1] != spec[s * 2 + 1])
                        specDiff++;
                }
                var tri = expected.ReadFloats("greedy_triangles");
                var sameTri = g.Triangles != null && g.Triangles.Length == tri.Length &&
                              g.Triangles.Zip(tri, (a, b) => Math.Abs(a - b) < 1e-6f).All(x => x);
                Line($"greedy: {g.Tokens.Count} tokens ({tokens.Length} expected, " +
                     (sameTokens ? "identical" : $"first difference at {firstDiff}") + $"), {g.Steps} steps, " +
                     $"logits max |diff| {maxLogit.ToString("E2", inv)} over {steps} steps, speculator differs at {specDiff} steps, " +
                     $"{(g.Triangles?.Length ?? 0) / 9} triangles{(sameTri ? " (identical)" : "")}");
                Line($"greedy timing: prefill {g.PrefillMs:F0} ms, decode {g.DecodeMs:F0} ms, {g.TokensPerSecond:F1} tokens/s, " +
                     $"step p50 {g.StepPercentile(0.5):F1} ms, p90 {g.StepPercentile(0.9):F1} ms, speculator {g.SpeculatorMs:F0} ms");
                ok &= sameTokens && maxLogit < 5e-2 && specDiff == 0 && sameTri;

                // the cache growing in place (a copy into a bigger one) and released at the next sequence: with chunks of
                // 32 positions the box's sequence grows it 3 times, and the tokens must not change
                var chunk = KvCache.Chunk;
                KvCache.Chunk = 32;
                try
                {
                    var grows0 = runtime.CacheGrows;
                    var small = await runtime.GenerateAsync(cond, o);
                    var sameSmall = small.Tokens.SequenceEqual(g.Tokens);
                    double maxSmall = 0;
                    for (var s = 0; s < Math.Min(small.Logits.Count, g.Logits.Count); s++)
                        for (var v = 0; v < vocab; v++)
                            maxSmall = Math.Max(maxSmall, Math.Abs(small.Logits[s][v] - g.Logits[s][v]));
                    Line($"cache in chunks of 32: grown {runtime.CacheGrows - grows0} times, tokens " +
                         (sameSmall ? "identical" : "DIFFERENT") + $", logits max |diff| {maxSmall.ToString("E2", inv)} from the first run");
                    ok &= sameSmall && maxSmall < 1e-3 && runtime.CacheGrows - grows0 >= 3;
                }
                finally
                {
                    KvCache.Chunk = chunk;
                }

                var seeded = await runtime.GenerateAsync(cond, new GenerateOptions
                {
                    Seed = 0, MaxNewTokens = maxNew, Speculator = true, SyncReadback = !asyncReadback, TopK = 10, TopP = 0.8,
                    Temperature = 0.5
                });
                var seedTokens = expected.ReadInts("seed0_tokens");
                var sameSeed = seedTokens.Length == seeded.Tokens.Count && seedTokens.Zip(seeded.Tokens, (a, b) => a == b).All(x => x);
                Line($"seed 0 ({(asyncReadback ? "asynchronous" : "synchronous")} readback): {seeded.Tokens.Count} tokens ({seedTokens.Length} expected" +
                     (sameSeed ? ", identical" : ", DIFFERENT") + $"), {seeded.TokensPerSecond:F1} tokens/s, " +
                     $"{(seeded.Triangles?.Length ?? 0) / 9} triangles");
                ok &= sameSeed;
            }
        }
        finally
        {
            runtime.Dispose();
            if (_resultPath != null)
                File.WriteAllText(_resultPath, Report.ToString());
        }
        return ok;
    }
}
