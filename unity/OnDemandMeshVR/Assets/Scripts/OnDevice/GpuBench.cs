using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Unity.InferenceEngine;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.XR;
using Debug = UnityEngine.Debug;

namespace OnDevice
{
    /// <summary>
    /// What the headset's GPU does with the products our models are made of (ondevice.json gpu_bench, quest.py session
    /// device --gpu-bench; about a minute, before the model is loaded): Sentis' product with 1, 3, 4 and 64 rows (it
    /// computes 64 whatever they are) against the kernels of Resources/OnDevice/GpuBench.compute, the cost of a small
    /// operation, how long a result takes to come back, and how much work a frame can hold at 72 fps. One row per
    /// measurement in gpu_bench.csv. The sizes are MeshInPainting's MLP (768 x 1536) and RADIO's (1280 x 5120); the
    /// weights change at every product, as in a model, or the system cache would hold them all.
    /// </summary>
    public static class GpuBench
    {
        public const string File = "gpu_bench.csv";
        const string Header = "timestamp,clocks,test,kernel,rows,k,n,count,ms,gflops,error,detail";

        /// <summary>One result: ms per operation, and the largest difference from the product computed on the CPU.</summary>
        public struct Row
        {
            public string Clocks, Test, Kernel, Detail;
            public int Rows, K, N, Count;
            public double Ms, Gflops, Error;
        }

        static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

        // kernel, rows it computes at a time
        static readonly (string name, int rows)[] Ours =
        {
            ("B32_R1", 1), ("P16_R1", 1), ("T16_R1", 1), ("T16S_R1", 1),
            ("B32_R3", 3), ("P16_R3", 3), ("P16S_R3", 3), ("T16_R3", 3), ("T16S_R3", 3), ("T16H_R3", 3), ("N16_R3", 3),
        };
        static readonly (string name, int rows)[] OursMany =
        {
            ("P16_R8", 8), ("T16_R4", 4), ("T16_R8", 8), ("T16H_R4", 4), ("T16H_R8", 8), ("N16_R8", 8),
        };

        /// <summary>Runs everything; progress(done, total). yield: false in batch mode, where nothing resumes a task.</summary>
        public static async Task<List<Row>> RunAsync(Action<int, int> progress, bool yield, CancellationToken ct = default)
        {
            var results = new List<Row>();
            var path = CsvLog.PathOf(File);
            if (System.IO.File.Exists(path))
                System.IO.File.Delete(path);  // one run per file
            void Add(Row r)
            {
                results.Add(r);
                CsvLog.Append(File, Header, string.Join(",", CsvLog.Now, r.Clocks, r.Test, r.Kernel, r.Rows, r.K, r.N, r.Count,
                    r.Ms.ToString("F4", Inv), r.Gflops.ToString("F1", Inv), r.Error.ToString("G3", Inv), (r.Detail ?? "").Replace(",", ";")));
                Debug.Log(FormattableString.Invariant($"[GpuBench] {r.Clocks} {r.Test} {r.Kernel} rows {r.Rows} {r.K}x{r.N}: {r.Ms:F3} ms, {r.Gflops:F1} GFLOP/s, error {r.Error:G3} {r.Detail}"));
            }

            Add(new Row { Test = "device", Kernel = SystemInfo.graphicsDeviceName.Replace(",", " "), Detail =
                $"{SystemInfo.graphicsDeviceVersion}; group {SystemInfo.maxComputeWorkGroupSize}; texture {SystemInfo.maxTextureSize}; " +
                $"async compute {SystemInfo.supportsAsyncCompute}; gpu recorder {SystemInfo.supportsGpuRecorder}; " +
                $"async readback {SystemInfo.supportsAsyncGPUReadback}; refresh {XRDevice.refreshRate:F0}" });

            var sizes = new[] { (k: 768, n: 1536, copies: 16), (k: 1280, n: 5120, copies: 3) };
            var passes = Application.isEditor ? new[] { "normal" } : new[] { "normal", "high" };
            int done = 0, total = passes.Length * (4 + Ours.Length + 2 + 1 + OursMany.Length * 2) + 8;
            async Task Next()
            {
                progress?.Invoke(++done, total);
                ct.ThrowIfCancellationRequested();
                if (yield)
                    for (var i = 0; i < 2; i++)
                        await Task.Yield();
            }

            foreach (var clocks in passes)
            {
                HeadsetPower.Gpu(clocks == "high");
                if (yield)
                    await Task.Delay(500, ct);
                foreach (var (k, n, copies) in sizes)
                {
                    var small = n < 4096;
                    var rowsMax = small ? 64 : 204;
                    using var d = new Data(k, n, copies, rowsMax);
                    foreach (var rows in small ? new[] { 1, 3, 4, 64 } : new[] { 204 })
                    {
                        Add(Sentis(d, rows, clocks));
                        await Next();
                    }
                    if (small)
                        foreach (var (name, r) in Ours)
                        {
                            if (Product(d, name, r, r, clocks) is Row row)
                                Add(row);
                            await Next();
                        }
                    foreach (var (name, r) in OursMany)
                    {
                        if (Product(d, name, r, rowsMax, clocks) is Row row)
                            Add(row);
                        await Next();
                    }
                }
                Add(Small(clocks, true));
                await Next();
                Add(Small(clocks, false));
                await Next();
            }
            if (yield)
            {
                Add(await ReadbackAsync(ct));
                await Next();
                using var d = new Data(768, 1536, 16, 8);
                foreach (var ms in new[] { 0, 2, 4, 6, 8, 10 })
                {
                    Add(await FrameShareAsync(d, ms, ct));
                    await Next();
                }
            }
            HeadsetPower.Gpu(false);
            return results;
        }

        // ------------------------------------------------------------------ the products
        static ComputeShader Load(string file) => Resources.Load<ComputeShader>("OnDevice/" + file);

        /// <summary>Weights in every form the kernels read, activations, and the CPU's product of the first rows.</summary>
        sealed class Data : IDisposable
        {
            public readonly int K, N, Copies;
            public readonly ComputeBuffer X, O;
            readonly ushort[] _half;
            readonly float[] _x;
            readonly Dictionary<string, List<IDisposable>> _weights = new Dictionary<string, List<IDisposable>>();
            readonly List<Texture2D> _textures = new List<Texture2D>();
            float[] _expected;

            public Data(int k, int n, int copies, int rows)
            {
                (K, N, Copies) = (k, n, copies);
                var random = new System.Random(1);
                _half = new ushort[k * n];
                for (var i = 0; i < _half.Length; i++)
                    _half[i] = Mathf.FloatToHalf((float)(random.NextDouble() * 0.2 - 0.1));
                var padded = (rows + 7) / 8 * 8;  // a kernel of 8 rows reads whole groups
                _x = new float[padded * k];
                for (var i = 0; i < _x.Length; i++)
                    _x[i] = (float)(random.NextDouble() * 2 - 1);
                X = new ComputeBuffer(padded * k / 4, 16);
                X.SetData(_x);
                O = new ComputeBuffer(padded * n / 4, 16);
            }

            public float[] Activations(int rows)
            {
                var r = new float[rows * K];
                Array.Copy(_x, r, r.Length);
                return r;
            }

            public float[] WeightsAsFloat()
            {
                var w = new float[_half.Length];
                for (var i = 0; i < w.Length; i++)
                    w[i] = Mathf.HalfToFloat(_half[i]);
                return w;
            }

            /// <summary>The first row's product on the CPU.</summary>
            public float[] Expected
            {
                get
                {
                    if (_expected != null)
                        return _expected;
                    var sum = new double[N];
                    for (var k = 0; k < K; k++)
                        for (var n = 0; n < N; n++)
                            sum[n] += (double)_x[k] * Mathf.HalfToFloat(_half[k * N + n]);
                    return _expected = Array.ConvertAll(sum, v => (float)v);
                }
            }

            /// <summary>Drops the weights of the other forms: only one is in memory at a time.</summary>
            void Only(string form)
            {
                foreach (var key in new List<string>(_weights.Keys))
                    if (key != form)
                    {
                        foreach (var w in _weights[key])
                            w.Dispose();
                        _weights.Remove(key);
                    }
                if (form == "T16")
                    return;
                foreach (var t in _textures)
                    Destroy(t);
                _textures.Clear();
            }

            public ComputeBuffer Buffer(string form, int copy)
            {
                Only(form);
                if (!_weights.TryGetValue(form, out var list))
                {
                    _weights[form] = list = new List<IDisposable>();
                    var floats = form == "B32" ? WeightsAsFloat() : null;
                    for (var i = 0; i < Copies; i++)
                    {
                        var b = new ComputeBuffer(K * N / 4, form == "B32" ? 16 : 8);
                        if (floats != null)
                            b.SetData(floats);
                        else
                            b.SetData(_half);
                        list.Add(b);
                    }
                }
                return (ComputeBuffer)list[copy % Copies];
            }

            public Texture2D Texture(int copy)
            {
                Only("T16");
                while (_textures.Count < Copies)
                {
                    var t = new Texture2D(N / 4, K, GraphicsFormat.R16G16B16A16_SFloat, TextureCreationFlags.DontInitializePixels);
                    t.SetPixelData(_half, 0);
                    t.Apply(false, true);
                    _textures.Add(t);
                }
                return _textures[copy % Copies];
            }

            public void Dispose()
            {
                Only("");
                X.Dispose();
                O.Dispose();
            }
        }

        static void Destroy(UnityEngine.Object o)
        {
            if (Application.isPlaying)
                UnityEngine.Object.Destroy(o);
            else
                UnityEngine.Object.DestroyImmediate(o);
        }

        static double Difference(ComputeBuffer o, float[] expected)
        {
            var got = new float[expected.Length];
            o.GetData(got, 0, 0, got.Length);
            var worst = 0.0;
            for (var i = 0; i < got.Length; i++)
                worst = float.IsNaN(got[i]) ? double.PositiveInfinity : Math.Max(worst, Math.Abs(got[i] - expected[i]));
            return worst;
        }

        /// <summary>Milliseconds of one operation: `queue(count)` queues some, a float read back waits for them; the count grows
        /// until they last long enough, what the wait costs with nothing queued is taken off, the median of five counts.</summary>
        static (double ms, int count) Measure(Action<int> queue, ComputeBuffer result)
        {
            var bench = Load("GpuBench");
            var fence = bench.FindKernel("Fence");
            using var f = new ComputeBuffer(1, 4);
            var one = new float[1];
            double Time(int count)
            {
                var t = Stopwatch.StartNew();
                if (count > 0)
                    queue(count);
                bench.SetBuffer(fence, "FIn", result);
                bench.SetBuffer(fence, "F", f);
                bench.Dispatch(fence, 1, 1, 1);
                f.GetData(one);
                return t.Elapsed.TotalMilliseconds;
            }
            Time(1);  // the pipeline is created by the first
            var empty = double.MaxValue;
            for (var i = 0; i < 5; i++)
                empty = Math.Min(empty, Time(0));
            var n = 1;
            var ms = Time(n);
            while (ms - empty < 40 && n < 4096)
            {
                n = Math.Min(4096, Math.Max(n * 2, (int)(n * 60 / Math.Max(1, ms - empty))));
                ms = Time(n);
            }
            var all = new double[5];
            for (var i = 0; i < all.Length; i++)
                all[i] = (Time(n) - empty) / n;
            Array.Sort(all);
            return (all[2], n);
        }

        static double Gflops(int rows, int k, int n, double ms) => 2.0 * rows * k * n / 1e6 / ms;

        static void QueueProduct(CommandBuffer cb, ComputeShader shader, int kernel, string form, Data d, int rowsPerThread, int rows, int copy)
        {
            cb.SetComputeIntParam(shader, "Rows", rows);
            cb.SetComputeIntParam(shader, "K4", d.K / 4);
            cb.SetComputeIntParam(shader, "N4", d.N / 4);
            cb.SetComputeBufferParam(shader, kernel, "X", d.X);
            cb.SetComputeBufferParam(shader, kernel, "O", d.O);
            if (form == "T16")
                cb.SetComputeTextureParam(shader, kernel, "WT16", d.Texture(copy));
            else
                cb.SetComputeBufferParam(shader, kernel, form == "B32" ? "WB32" : "WP16", d.Buffer(form, copy));
            shader.GetKernelThreadGroupSizes(kernel, out var gx, out var gy, out _);
            var groupsY = ((rows + rowsPerThread - 1) / rowsPerThread + (int)gy - 1) / (int)gy;
            cb.DispatchCompute(shader, kernel, (d.N / 4 + (int)gx - 1) / (int)gx, Math.Max(1, groupsY), 1);
        }

        static (ComputeShader shader, int kernel, string form)? Find(string name)
        {
            var shader = Load(name.StartsWith("N16") ? "GpuBenchNative" : "GpuBench");
            if (shader == null || !shader.HasKernel(name))
                return null;
            var kernel = shader.FindKernel(name);
            if (!shader.IsSupported(kernel))
                return null;
            return (shader, kernel, name.StartsWith("T16") ? "T16" : name.StartsWith("B32") ? "B32" : "P16");
        }

        static Row? Product(Data d, string name, int rowsPerThread, int rows, string clocks)
        {
            var row = new Row { Clocks = clocks, Test = "product", Kernel = name, Rows = rows, K = d.K, N = d.N };
            try
            {
                if (!(Find(name) is var (shader, kernel, form)))
                {
                    row.Detail = "not supported here";
                    return row;
                }
                using var cb = new CommandBuffer();
                (row.Ms, row.Count) = Measure(count =>
                {
                    cb.Clear();
                    for (var i = 0; i < count; i++)
                        QueueProduct(cb, shader, kernel, form, d, rowsPerThread, rows, i);
                    Graphics.ExecuteCommandBuffer(cb);
                }, d.O);
                row.Gflops = Gflops(rows, d.K, d.N, row.Ms);
                row.Error = Difference(d.O, d.Expected);
            }
            catch (Exception e)
            {
                row.Detail = e.Message.Split('\n')[0];
            }
            return row;
        }

        /// <summary>Functional.MatMul, as our networks use it, with the weights as float inputs.</summary>
        static Row Sentis(Data d, int rows, string clocks)
        {
            var g = new FunctionalGraph();
            var x = g.AddInput(DataType.Float, new TensorShape(rows, d.K), "x");
            var w = g.AddInput(DataType.Float, new TensorShape(d.K, d.N), "w");
            g.AddOutput(Functional.MatMul(x, w), "o");
            using var worker = new Worker(g.Compile(), BackendType.GPUCompute);
            using var tx = new Tensor<float>(new TensorShape(rows, d.K), d.Activations(rows));
            var floats = d.WeightsAsFloat();
            var weights = new List<Tensor<float>>();
            try
            {
                for (var i = 0; i < Math.Min(8, d.Copies); i++)
                {
                    var t = new Tensor<float>(new TensorShape(d.K, d.N), floats);
                    ComputeTensorData.Pin(t);
                    weights.Add(t);
                }
                worker.SetInput("x", tx);
                void Queue(int count)
                {
                    for (var i = 0; i < count; i++)
                    {
                        worker.SetInput("w", weights[i % weights.Count]);
                        worker.Schedule();
                    }
                }
                Queue(1);
                var o = ComputeTensorData.Pin(worker.PeekOutput("o")).buffer;
                var (ms, n) = Measure(Queue, o);
                o = ComputeTensorData.Pin(worker.PeekOutput("o")).buffer;
                return new Row
                {
                    Clocks = clocks, Test = "product", Kernel = "Sentis", Rows = rows, K = d.K, N = d.N, Count = n, Ms = ms,
                    Gflops = Gflops(rows, d.K, d.N, ms), Error = Difference(o, d.Expected)
                };
            }
            finally
            {
                foreach (var t in weights)
                    t.Dispose();
            }
        }

        // ------------------------------------------------------------------ what is around the products
        /// <summary>A chain of small operations, each reading what the one before wrote: the GPU's time of one, and (detail)
        /// the main thread's. One command buffer, or a Dispatch each as Sentis' layers.</summary>
        static Row Small(string clocks, bool commandBuffer)
        {
            var shader = Load("GpuBench");
            var kernel = shader.FindKernel("Tiny");
            using var o = new ComputeBuffer(576, 16);  // 3 rows x 768
            o.SetData(new float[576 * 4]);
            using var cb = new CommandBuffer();
            double main = 0;
            var (ms, n) = Measure(count =>
            {
                var t = Stopwatch.StartNew();
                if (commandBuffer)
                {
                    cb.Clear();
                    cb.SetComputeBufferParam(shader, kernel, "O", o);
                    for (var i = 0; i < count; i++)
                        cb.DispatchCompute(shader, kernel, 9, 1, 1);
                    Graphics.ExecuteCommandBuffer(cb);
                }
                else
                {
                    for (var i = 0; i < count; i++)
                    {
                        shader.SetBuffer(kernel, "O", o);
                        shader.Dispatch(kernel, 9, 1, 1);
                    }
                }
                main = t.Elapsed.TotalMilliseconds / count;
            }, o);
            return new Row
            {
                Clocks = clocks, Test = "small", Kernel = commandBuffer ? "command buffer" : "dispatch", Count = n, Ms = ms,
                Detail = FormattableString.Invariant($"main thread {main * 1000:F1} us each")
            };
        }

        /// <summary>How long after its request a small result is back, with frames being drawn.</summary>
        static async Task<Row> ReadbackAsync(CancellationToken ct)
        {
            using var o = new ComputeBuffer(4, 4);
            o.SetData(new float[4]);
            var ms = new List<double>();
            var frames = new List<int>();
            for (var i = 0; i < 30; i++)
            {
                ct.ThrowIfCancellationRequested();
                var t = Stopwatch.StartNew();
                var from = Time.frameCount;
                var r = AsyncGPUReadback.Request(o);
                while (!r.done)
                    await Task.Yield();
                ms.Add(t.Elapsed.TotalMilliseconds);
                frames.Add(Time.frameCount - from);
            }
            ms.Sort();
            frames.Sort();
            return new Row { Test = "readback", Kernel = "async", Count = ms.Count, Ms = ms[15], Detail = $"{frames[15]} frames (median)" };
        }

        /// <summary>Two seconds with about `ms` of products queued every frame: the frame rate that is left.</summary>
        static async Task<Row> FrameShareAsync(Data d, int ms, CancellationToken ct)
        {
            var row = new Row { Clocks = "high", Test = "frame share", Kernel = "T16_R3", Rows = 3, K = d.K, N = d.N, Detail = $"{ms} ms asked per frame" };
            if (!(Find("T16_R3") is var (shader, kernel, form)))
                return row;
            using var cb = new CommandBuffer();
            void Queue(int count)
            {
                cb.Clear();
                for (var i = 0; i < count; i++)
                    QueueProduct(cb, shader, kernel, form, d, 3, 3, i);
                Graphics.ExecuteCommandBuffer(cb);
            }
            var each = Measure(Queue, d.O).ms;
            var perFrame = (int)Math.Round(ms / Math.Max(1e-3, each));
            for (var i = 0; i < 20; i++)
                await Task.Yield();
            var displays = new List<XRDisplaySubsystem>();
            SubsystemManager.GetSubsystems(displays);
            var t = Stopwatch.StartNew();
            var from = Time.frameCount;
            var gpu = new List<float>();
            while (t.Elapsed.TotalSeconds < 2)
            {
                ct.ThrowIfCancellationRequested();
                if (perFrame > 0)
                    Queue(perFrame);
                await Task.Yield();
                if (displays.Count > 0 && displays[0].TryGetAppGPUTimeLastFrame(out var s))
                    gpu.Add(s * 1000);
            }
            var frames = Time.frameCount - from;
            row.Count = perFrame;
            row.Ms = t.Elapsed.TotalMilliseconds / frames;
            gpu.Sort();
            row.Detail += FormattableString.Invariant($"; {frames / t.Elapsed.TotalSeconds:F1} fps; ") +
                          (gpu.Count > 0 ? FormattableString.Invariant($"app gpu {gpu[gpu.Count / 2]:F2} ms") : "app gpu time not given");
            return row;
        }
    }
}
