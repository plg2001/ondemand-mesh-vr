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
/// Checks a model on the headset (Assets/Scripts/OnDevice) on this PC against what the Python reference computed
/// (models/export_ondevice.py --fixtures, the reference itself checked against the model with --check):
///  - MeshPad: the sketch's pixels, the encoder's output, the greedy tokens with the decoder's logits at every step, the
///    speculator's guesses, the triangles, and the tokens sampled with seed 0 (SplitMix64 is the same in both);
///  - MeshAnything V2 (the package's manifest says input "points"): the cloud read as the app reads it, the normals, the
///    server's 8192 rows, the normalised input and its features (PointInput), the encoder's output, the greedy tokens
///    with the decoder's logits at every step, the triangles in the model's and in the object's frame. Its package with
///    random weights (export_ondevice.py --model meshanything --random-weights --fixtures) checks all of it without the
///    real weights;
///  - FastMesh (kind "fastmesh"): the same input with its normalisation, both encoders' three outputs, the greedy
///    vertex tokens with the logits at every step (block embedding, clamped positions), then on the reference's sampled
///    sequence the vertices, the refiner, the pair logits, the triangles, the clean-up and the object's frame, and a
///    sequence sampled here with seed 0 (reported: a near-tie can choose another token);
///  - MeshInPainting (kind "meshinpainting"): as MeshPad (its sketch red, the Llama decoder, her speculator), greedy
///    only: her decoding has no seed.
/// Menu Tools > On-device, or in batch mode (Unity closed; exit code 0 = passed):
///   Unity.exe -batchmode -projectPath unity/OnDemandMeshVR -executeMethod OnDeviceSelfTest.RunFromCommandLine
///     -logFile selftest.log [-ondevicePackage DIR] [-ondeviceBackend gpu|cpu] [-ondevicePrecision fp16|fp32]
///     [-ondeviceParts encoder,decoder] [-ondeviceEngine kernels|sentis] [-ondeviceResult result.json]
/// </summary>
public static class OnDeviceSelfTest
{
    static Task<bool> _running;
    static string _resultPath;

    static string PackageOf(string folder) =>
        Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "..", "checkpoints", "ondevice", folder));

    static string DefaultPackage => PackageOf("meshpad");

    [MenuItem("Tools/On-device/Self-test MeshPad (GPU)")]
    static void MenuGpu() => Start(DefaultPackage, BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshPad (CPU)")]
    static void MenuCpu() => Start(DefaultPackage, BackendType.CPU, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshAnything V2 (GPU)")]
    static void MenuMav2Gpu() => Start(PackageOf("meshanything"), BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshAnything V2, random weights (GPU)")]
    static void MenuMav2RandomGpu() => Start(PackageOf("meshanything_random"), BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshAnything V2, random weights (CPU)")]
    static void MenuMav2RandomCpu() => Start(PackageOf("meshanything_random"), BackendType.CPU, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test FastMesh (GPU)")]
    static void MenuFastMeshGpu() => Start(PackageOf("fastmesh"), BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshInPainting (GPU)")]
    static void MenuMipGpu() => Start(PackageOf("meshinpainting"), BackendType.GPUCompute, false, "encoder,decoder", null);

    [MenuItem("Tools/On-device/Self-test MeshInPainting (CPU)")]
    static void MenuMipCpu() => Start(PackageOf("meshinpainting"), BackendType.CPU, false, "encoder,decoder", null);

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
        MeshPadRuntime.OwnKernels = Arg("-ondeviceEngine", "kernels") != "sentis";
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

    /// <summary>The GPU bench of the headset (GpuBench) on this PC's GPU, in batch mode: -executeMethod
    /// OnDeviceSelfTest.BenchFromCommandLine [-force-vulkan] (the headset's API); passed = every product that ran is right.</summary>
    public static void BenchFromCommandLine()
    {
        var ok = false;
        try
        {
            CsvLog.Folder = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "Temp"));
            var task = GpuBench.RunAsync(null, false);
            if (!task.IsCompleted)
                Debug.LogError("[OnDeviceSelfTest] the bench did not run synchronously");
            else
            {
                var products = task.Result.Where(r => r.Test == "product" && string.IsNullOrEmpty(r.Detail)).ToList();
                ok = products.Count > 10 && products.All(r => r.Error < (r.Kernel.Contains("H_") || r.Kernel.StartsWith("N16") ? 0.1 : 1e-3));
            }
        }
        catch (Exception e)
        {
            Debug.LogError($"[OnDeviceSelfTest] {e}");
        }
        finally
        {
            CsvLog.Folder = null;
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
    /// sketches (MeshPad, MeshInPainting) or clouds (MeshAnything V2, FastMesh) with the app's decoding and attempts, and writes
    /// ondevice_timings.csv, ondevice_load.csv and the OBJ meshes in Application.persistentDataPath (printed), for
    /// benchmarks/quest_report.py's accuracy.
    ///   -executeMethod OnDeviceSelfTest.ReconstructFromCommandLine [-ondeviceModel meshpad|meshinpainting|meshanything|fastmesh]
    ///   [-ondevicePackage DIR] [-ondeviceObjects box_01,lamp_01] [-ondeviceBackend gpu|cpu]
    ///   [-ondevicePrecision fp16|fp32] [-ondeviceEncoder start|demand|pc] [-ondeviceMaxTokens 4000] [-ondeviceBudget 300]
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
            var model = Arg("-ondeviceModel", "meshpad");
            var settings = new OnDeviceSettings
            {
                model = model, package = Arg("-ondevicePackage", PackageOf(model)), backend = Arg("-ondeviceBackend", "gpu"),
                precision = Arg("-ondevicePrecision", "fp16"), encoder = Arg("-ondeviceEncoder", "start"),
                conditions = "cond_demo_room.safetensors", sync_readback = true,
                speculator = model == "meshpad" || model == "meshinpainting",
                max_new_tokens = int.Parse(Arg("-ondeviceMaxTokens", "4000"), CultureInfo.InvariantCulture),
                time_budget_s = float.Parse(Arg("-ondeviceBudget", "300"), CultureInfo.InvariantCulture),
                objects = Arg("-ondeviceOnly", "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries)
            };
            var scene = Path.Combine(Application.streamingAssetsPath, "Scenes", "demo_room");
            var ids = Arg("-ondeviceObjects", "box_01,lamp_01").Split(',');
            var inputs = ids.Select(id => new ObjectInput(
                id, settings.InputKind == "sketch" ? File.ReadAllBytes(Path.Combine(scene, id + "_sketch.png")) : null,
                PointCloudIO.ParseXyz(File.ReadAllText(Path.Combine(scene, id + ".xyz"))))).ToList();
            using var generator = new OnDeviceReconstructor(settings);
            var load = generator.LoadAsync(inputs);
            if (!load.IsCompleted)
                throw new InvalidOperationException("loading did not run synchronously");
            Debug.Log($"[OnDeviceSelfTest] {settings.Label}: {generator.State}, {generator.Info}");
            ok = generator.State == OnDeviceReconstructor.Status.Ready;
            foreach (var input in inputs)
            {
                var id = input.Id;
                var task = generator.ReconstructAsync(input, null);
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
                    var mesh = OnDeviceReconstructor.BuildMesh(r.Triangles, r.ObjectFrame);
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
            if (runtime.Input == "points")
                return await RunPoints(package, parts, expected, runtime);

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
                Line($"encoder ({runtime.EncoderEngine}): loaded in {loadS:F1} s ({runtime.EncoderBytes / 1048576.0:F0} MB), encoded in {encS:F2} s, " +
                     $"max |diff| {maxDiff.ToString("E2", inv)} (relative {(maxDiff / maxRef).ToString("E2", inv)})");
                ok &= maxDiff / maxRef < 2e-3;
                runtime.UnloadEncoder();
            }

            if (parts.Contains("decoder"))
            {
                var maxNew = expected.MetaInt("max_new_tokens");
                var t0 = DateTime.Now;
                await runtime.LoadDecoderAsync();
                Line($"decoder + speculator ({runtime.DecoderEngine}): loaded in {(DateTime.Now - t0).TotalSeconds:F1} s ({runtime.DecoderBytes / 1048576.0:F0} MB)");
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
                // 32 positions the box's sequence grows it 3 times (MeshInPainting's box, 43 tokens: chunks of 4, 5 times), and the
                // tokens must not change
                var chunk = KvCache.Chunk;
                var testChunk = g.Tokens.Count < 150 ? 4 : 32;
                KvCache.Chunk = testChunk;
                try
                {
                    var grows0 = runtime.CacheGrows;
                    var small = await runtime.GenerateAsync(cond, o);
                    var sameSmall = small.Tokens.SequenceEqual(g.Tokens);
                    double maxSmall = 0;
                    for (var s = 0; s < Math.Min(small.Logits.Count, g.Logits.Count); s++)
                        for (var v = 0; v < vocab; v++)
                            maxSmall = Math.Max(maxSmall, Math.Abs(small.Logits[s][v] - g.Logits[s][v]));
                    Line($"cache in chunks of {testChunk}: grown {runtime.CacheGrows - grows0} times, tokens " +
                         (sameSmall ? "identical" : "DIFFERENT") + $", logits max |diff| {maxSmall.ToString("E2", inv)} from the first run");
                    ok &= sameSmall && maxSmall < 1e-3 && runtime.CacheGrows - grows0 >= 3;
                }
                finally
                {
                    KvCache.Chunk = chunk;
                }

                // phase 3: from the tokens another device had generated when it disappeared, whatever the pass it was at
                var ends = new System.Collections.Generic.List<int>();
                for (var at = 0; at < g.Tokens.Count; ends.Add(at))
                    at += MeshPadSampling.IsSpecial(g.Tokens[at]) ? 1 : 3;
                foreach (var at in new[] { ends[0], ends[ends.Count / 3], ends[2 * ends.Count / 3], ends[ends.Count - 2], g.Tokens.Count })
                {
                    var resumed = o;
                    resumed.Resume = g.Tokens.GetRange(0, at);
                    var r = await runtime.GenerateAsync(cond, resumed);
                    var sameRest = r.Tokens.SequenceEqual(g.Tokens) && r.Resumed == at;
                    var sameMesh = r.Triangles != null && g.Triangles != null && r.Triangles.SequenceEqual(g.Triangles);
                    Line($"resumed after {at} of {g.Tokens.Count} tokens: {(sameRest ? "identical" : "DIFFERENT")}, {r.Steps} passes, " +
                         $"prefill {r.PrefillMs:F0} ms, received tokens fed in {r.ResumeMs:F0} ms");
                    ok &= sameRest && sameMesh;
                }

                if (!expected.Has("seed0_tokens"))  // MeshInPainting: greedy only
                    return ok;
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

                // a sampled sequence passed from the edge: its tokens come without the bos it begins with, and the random
                // numbers go on from where they were
                var passes = new System.Collections.Generic.List<int> { 1 };
                for (var at = 1; at < seeded.Tokens.Count; passes.Add(at))
                    at += MeshPadSampling.IsSpecial(seeded.Tokens[at]) ? 1 : 3;
                foreach (var at in new[] { passes[1], passes[passes.Count / 3], passes[2 * passes.Count / 3], passes[passes.Count - 2] })
                {
                    var r = await runtime.GenerateAsync(cond, new GenerateOptions
                    {
                        Seed = 0, MaxNewTokens = maxNew, Speculator = true, SyncReadback = !asyncReadback, TopK = 10, TopP = 0.8,
                        Temperature = 0.5, Resume = seeded.Tokens.GetRange(1, at - 1)
                    });
                    var sameRest = r.Tokens.SequenceEqual(seeded.Tokens) && r.Resumed == at && r.Lead == 1;
                    Line($"seed 0 resumed after {at} of {seeded.Tokens.Count} tokens: {(sameRest ? "identical" : "DIFFERENT")}, {r.Steps} passes, " +
                         $"prefill {r.PrefillMs:F0} ms, received tokens fed in {r.ResumeMs:F0} ms");
                    ok &= sameRest;
                }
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

    static double MaxDiff(float[] a, float[] b)
    {
        if (a.Length != b.Length)
            return double.PositiveInfinity;
        double m = 0;
        for (var i = 0; i < a.Length; i++)
            m = Math.Max(m, Math.Abs(a[i] - b[i]));
        return m;
    }

    /// <summary>MeshAnything V2 and FastMesh: the input prepared as the headset prepares it, then the encoders and the
    /// greedy decoder (FastMesh: then its mesh networks, RunFastMeshParts).</summary>
    static async Task<bool> RunPoints(string package, string parts, SafetensorsFile expected, MeshPadRuntime runtime)
    {
        var inv = CultureInfo.InvariantCulture;
        var ok = true;
        // ---- the cloud, as the app reads it from StreamingAssets (PointCloudIO.ParseXyz), and its input
        var xyz = PointCloudIO.ParseXyz(File.ReadAllText(Path.Combine(package, "selftest", "cloud.xyz")));
        var parseDiff = MaxDiff(xyz, expected.ReadFloats("xyz"));
        Line($"cloud: {xyz.Length / 3} points read as the app reads them, max |diff| from numpy's {parseDiff.ToString("E2", inv)}");
        ok &= parseDiff == 0;
        var seed = (ulong)expected.MetaInt("seed");
        PointInput.Prepare(xyz, seed, frame: runtime.PointsFrame);  // first run: JIT
        var p = PointInput.Prepare(xyz, seed, frame: runtime.PointsFrame);
        var nRef = expected.ReadFloats("normals");
        int flipped = 0, n = xyz.Length / 3;
        for (var i = 0; i < n; i++)
            if (p.Normals[i * 3] * nRef[i * 3] + p.Normals[i * 3 + 1] * nRef[i * 3 + 1] + p.Normals[i * 3 + 2] * nRef[i * 3 + 2] < 0)
                flipped++;
        var normalsDiff = MaxDiff(p.Normals, nRef);
        Line($"normals: {p.NormalsMs:F0} ms, max |diff| {normalsDiff.ToString("E2", inv)}, {flipped} of {n} oriented the other way");
        ok &= normalsDiff < 1e-5 && flipped == 0;
        var rows = expected.ReadInts("index");
        var sameRows = rows.Length == p.Index.Length && rows.Zip(p.Index, (a, b) => a == b).All(x => x);
        Line($"rows: {p.Rows} ({(sameRows ? "the server's, as numpy's generator picks them" : "DIFFERENT from Python")}), " +
             $"input prepared in {p.TotalMs:F0} ms");
        ok &= sameRows;
        var center = expected.Metadata["center"].Split(',').Select(s => float.Parse(s, inv)).ToArray();
        var scale = double.Parse(expected.Metadata["scale"], inv);
        var frameDiff = Math.Max(MaxDiff(p.Center, center), Math.Abs(p.Scale - scale) / scale);
        var pcDiff = MaxDiff(p.Pc, expected.ReadFloats("pc"));
        var t0 = DateTime.Now;
        var features = PointInput.Features(p.Pc, p.Rows);
        var featMs = (DateTime.Now - t0).TotalMilliseconds;
        var featDiff = MaxDiff(features, expected.ReadFloats("features"));
        Line($"normalised input max |diff| {pcDiff.ToString("E2", inv)}, normalisation {frameDiff.ToString("E2", inv)}, " +
             $"features ({featMs:F0} ms) max |diff| {featDiff.ToString("E2", inv)}");
        ok &= pcDiff < 1e-6 && frameDiff < 1e-6 && featDiff < 1e-5;

        var cond = expected.ReadFloats("cond");
        if (parts.Contains("encoder"))
        {
            t0 = DateTime.Now;
            await runtime.LoadEncoderAsync();
            var loadS = (DateTime.Now - t0).TotalSeconds;
            var refFeatures = expected.ReadFloats("features");  // the encoder alone, on exactly the reference's input
            await runtime.EncodePointsAsync(refFeatures, p.Rows, true);  // first run: shaders, allocations
            t0 = DateTime.Now;
            var mine = await runtime.EncodePointsAsync(refFeatures, p.Rows, true);
            var encS = (DateTime.Now - t0).TotalSeconds;
            var outputs = runtime.IsFastMesh
                ? new[] { ("cond", mine.Cond), ("refine_cond", mine.Refine), ("face_cond", mine.Face) }
                : new[] { ("cond", mine.Cond) };
            var rel = new StringBuilder();
            foreach (var (name, values) in outputs)
            {
                var want = expected.ReadFloats(name);
                double maxDiff = 0, maxRef = 0;
                for (var i = 0; i < want.Length && values != null && i < values.Length; i++)
                {
                    maxDiff = Math.Max(maxDiff, Math.Abs(values[i] - want[i]));
                    maxRef = Math.Max(maxRef, Math.Abs(want[i]));
                }
                rel.Append($", {name} max |diff| {maxDiff.ToString("E2", inv)} (relative {(maxDiff / maxRef).ToString("E2", inv)})");
                ok &= values != null && values.Length == want.Length && maxDiff / maxRef < 2e-3;
            }
            Line($"encoder{(runtime.IsFastMesh ? "s" : "")}: loaded in {loadS:F1} s ({runtime.EncoderBytes / 1048576.0:F0} MB), " +
                 $"{p.Rows} rows encoded in {encS:F2} s" + rel);
            runtime.UnloadEncoder();
        }

        if (parts.Contains("decoder"))
        {
            var maxNew = expected.MetaInt("max_new_tokens");
            t0 = DateTime.Now;
            await runtime.LoadDecoderAsync();
            Line($"decoder{(runtime.IsFastMesh ? ", refiner and face network" : "")}: loaded in " +
                 $"{(DateTime.Now - t0).TotalSeconds:F1} s ({runtime.DecoderBytes / 1048576.0:F0} MB), " +
                 $"speculator {(runtime.HasSpeculator ? "PRESENT" : "none")}, position offset {runtime.PosOffset}" +
                 (runtime.IsFastMesh ? $", positions clamped at {runtime.PosClamp}, face ids {runtime.FaceRule}" : ""));
            ok &= !runtime.HasSpeculator && runtime.PosOffset == 2;
            if (runtime.IsFastMesh)
                ok &= runtime.FaceRule == "block:515" && runtime.PosClamp < int.MaxValue;
            var o = new GenerateOptions { Greedy = true, MaxNewTokens = maxNew, SyncReadback = true, KeepLogits = true };
            var g = await runtime.GenerateAsync(cond, o);
            var tokens = expected.ReadInts("greedy_tokens");
            var logits = expected.ReadFloats("greedy_logits");
            var firstDiff = -1;
            for (var i = 0; i < Math.Min(tokens.Length, g.Tokens.Count) && firstDiff < 0; i++)
                if (tokens[i] != g.Tokens[i])
                    firstDiff = i;
            var sameTokens = firstDiff < 0 && tokens.Length == g.Tokens.Count;
            int vocab = expected.Get("greedy_logits").Shape[1], steps = Math.Min(g.Logits.Count, logits.Length / vocab);
            double maxLogit = 0;
            for (var s = 0; s < steps; s++)
                for (var v = 0; v < vocab; v++)
                    maxLogit = Math.Max(maxLogit, Math.Abs(g.Logits[s][v] - logits[s * vocab + v]));
            if (runtime.IsFastMesh)
            {
                Line($"greedy: {g.Tokens.Count} tokens ({tokens.Length} expected, " +
                     (sameTokens ? "identical" : $"first difference at {firstDiff}") + $"), {g.Steps} steps, " +
                     $"logits max |diff| {maxLogit.ToString("E2", inv)} over {steps} steps");
                Line($"greedy timing: prefill {g.PrefillMs:F0} ms, decode {g.DecodeMs:F0} ms, {g.TokensPerSecond:F1} tokens/s, " +
                     $"step p50 {g.StepPercentile(0.5):F1} ms, p90 {g.StepPercentile(0.9):F1} ms, cache {runtime.CacheBytes / 1048576.0:F0} MB");
                ok &= sameTokens && maxLogit < 5e-2;
                return ok & await RunFastMeshParts(expected, runtime, center, scale);
            }
            var tri = MeshPadSampling.Detokenize(MeshPadSampling.MeshTokens(g.Tokens, maxNew), out _);
            var sameTri = MaxDiff(tri, expected.ReadFloats("greedy_triangles")) < 1e-6;
            var objDiff = MaxDiff(PointInput.ToObject(tri, center, scale, runtime.PointsFrame.OutputScale),
                                  expected.ReadFloats("object_triangles"));
            Line($"greedy: {g.Tokens.Count} tokens ({tokens.Length} expected, " +
                 (sameTokens ? "identical" : $"first difference at {firstDiff}") + $"), {g.Steps} steps, " +
                 $"logits max |diff| {maxLogit.ToString("E2", inv)} over {steps} steps, {tri.Length / 9} triangles" +
                 $"{(sameTri ? " (identical)" : "")}, in the object's frame max |diff| {objDiff.ToString("E2", inv)}");
            Line($"greedy timing: prefill {g.PrefillMs:F0} ms, decode {g.DecodeMs:F0} ms, {g.TokensPerSecond:F1} tokens/s, " +
                 $"step p50 {g.StepPercentile(0.5):F1} ms, p90 {g.StepPercentile(0.9):F1} ms, cache {runtime.CacheBytes / 1048576.0:F0} MB");
            ok &= sameTokens && maxLogit < 5e-2 && sameTri && objDiff < 1e-5;

            var chunk = KvCache.Chunk;  // the cache growing in place, as for MeshPad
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
        }
        return ok;
    }

    /// <summary>FastMesh after its decoder, on the reference's sampled sequence: the vertices, the refiner (on the
    /// reference's vertices), the pair logits (on the reference's refined vertices), the triangles of the adjacency, the
    /// clean-up and the object's frame; then a sequence sampled here (seed 0) and its mesh.</summary>
    static async Task<bool> RunFastMeshParts(SafetensorsFile expected, MeshPadRuntime runtime, float[] center, double scale)
    {
        var inv = CultureInfo.InvariantCulture;
        var ok = true;
        var sampled = expected.ReadInts("sampled_tokens").ToList();
        var vertices = FastMeshMesh.Vertices(MeshPadSampling.MeshTokens(sampled, runtime.MaxNewTokens));
        var wantV = expected.ReadFloats("vertices");
        var n = wantV.Length / 3;
        var vDiff = MaxDiff(vertices, wantV);
        var t0 = DateTime.Now;
        var refined = await runtime.RefineAsync(wantV, n, expected.ReadFloats("refine_cond"), true);
        var refineMs = (DateTime.Now - t0).TotalMilliseconds;
        var wantR = expected.ReadFloats("refined");
        var rDiff = MaxDiff(refined, wantR);
        t0 = DateTime.Now;
        var logits = await runtime.PairLogitsAsync(wantR, n, expected.ReadFloats("face_cond"), true);
        var pairMs = (DateTime.Now - t0).TotalMilliseconds;
        var wantL = expected.ReadFloats("pair_logits");
        double lDiff = 0;
        int edgesMine = 0, edgesRef = 0;
        for (var i = 0; i < n; i++)
            for (var j = i + 1; j < n; j++)
            {
                lDiff = Math.Max(lDiff, Math.Abs(logits[i * n + j] - wantL[i * n + j]));
                edgesMine += logits[i * n + j] > 0 ? 1 : 0;
                edgesRef += wantL[i * n + j] > 0 ? 1 : 0;
            }
        t0 = DateTime.Now;
        var cliques = FastMeshMesh.Triangles(logits, n, runtime.FaceThreshold);
        var (mv, mf) = FastMeshMesh.Clean(wantR, cliques);
        var meshMs = (DateTime.Now - t0).TotalMilliseconds;
        var wantC = expected.ReadInts("cliques");
        var mine = new System.Collections.Generic.HashSet<(int, int, int)>();
        for (var f = 0; f < cliques.Count; f += 3)
            mine.Add((cliques[f], cliques[f + 1], cliques[f + 2]));
        var diffC = 0;
        for (var f = 0; f < wantC.Length; f += 3)
            if (!mine.Remove((wantC[f], wantC[f + 1], wantC[f + 2])))
                diffC++;
        diffC += mine.Count;
        // the clean-up on the reference's own triangles: exactly the reference's mesh
        var refCliques = expected.ReadInts("cliques").ToList();
        var (cv, cf) = FastMeshMesh.Clean(wantR, refCliques);
        var sameClean = MaxDiff(cv, expected.ReadFloats("mesh_vertices")) == 0 && cf.SequenceEqual(expected.ReadInts("faces"));
        var objDiff = MaxDiff(PointInput.ToObject(cv, center, scale, runtime.PointsFrame.OutputScale),
                              expected.ReadFloats("object_vertices"));
        Line($"vertices of the sampled sequence: {vertices.Length / 3} ({n} expected), max |diff| {vDiff.ToString("E2", inv)}; " +
             $"refiner {refineMs:F0} ms, max |diff| {rDiff.ToString("E2", inv)}");
        Line($"face network {pairMs:F0} ms: pair logits max |diff| {lDiff.ToString("E2", inv)}, edges {edgesMine} " +
             $"({edgesRef} expected), triangles {cliques.Count / 3} ({wantC.Length / 3} expected, {diffC} differ), " +
             $"clean-up {meshMs:F0} ms: {mf.Length / 3} faces; on the reference's triangles " +
             $"{(sameClean ? "identical" : "DIFFERENT")}, object frame max |diff| {objDiff.ToString("E2", inv)}");
        ok &= vDiff == 0 && rDiff < 1e-5 && lDiff < 5e-2 && diffC <= Math.Max(2, wantC.Length / 3 / 100) && sameClean
              && objDiff < 1e-5;

        // a whole sampled generation here, seed 0, as the app samples (reported: near-ties may differ)
        var gen = runtime.Generation;
        var seeded = await runtime.GenerateAsync(expected.ReadFloats("cond"), new GenerateOptions
        {
            Seed = 0, MaxNewTokens = runtime.MaxNewTokens, SyncReadback = true, TopK = (int)gen["top_k"],
            TopP = (double)gen["top_p"], Temperature = (double)gen["temperature"]
        });
        var firstDiff = -1;
        for (var i = 0; i < Math.Min(sampled.Count, seeded.Tokens.Count) && firstDiff < 0; i++)
            if (sampled[i] != seeded.Tokens[i])
                firstDiff = i;
        var same = firstDiff < 0 && sampled.Count == seeded.Tokens.Count;
        var sv = FastMeshMesh.Vertices(seeded.MeshTokenIds);
        var sr = await runtime.RefineAsync(sv, sv.Length / 3, expected.ReadFloats("refine_cond"), true);
        var sl = await runtime.PairLogitsAsync(sr, sv.Length / 3, expected.ReadFloats("face_cond"), true);
        var (smv, smf) = FastMeshMesh.Clean(sr, FastMeshMesh.Triangles(sl, sv.Length / 3, runtime.FaceThreshold));
        Line($"seed 0 here: {seeded.Tokens.Count} tokens ({sampled.Count} in Python, " +
             (same ? "identical" : $"first difference at {firstDiff}") + $"), {seeded.TokensPerSecond:F1} tokens/s, " +
             $"{sv.Length / 3} vertices, mesh {smv.Length / 3} vertices {smf.Length / 3} faces");
        return ok;
    }
}
