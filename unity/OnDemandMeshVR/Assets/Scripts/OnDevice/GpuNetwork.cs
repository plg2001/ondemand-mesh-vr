using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Experimental.Rendering;

namespace OnDevice
{
    /// <summary>What our own GPU networks (GpuDecoder, GpuEncoder) share: a compute shader and weights, the matrices as fp16
    /// RGBA textures (texel (n / 4, k): from input k to four outputs; GpuBench: on the Quest 2 the fastest way to read
    /// them), the vectors as fp32 buffers.</summary>
    public abstract class GpuNetwork : IDisposable
    {
        protected readonly ComputeShader Shader;
        readonly Dictionary<string, int> _kernels = new Dictionary<string, int>();
        readonly List<Texture2D> _textures = new List<Texture2D>();
        readonly List<ComputeBuffer> _buffers = new List<ComputeBuffer>();

        public long Bytes { get; private set; }

        public static bool TexturesSupported =>
            SystemInfo.supportsComputeShaders && SystemInfo.IsFormatSupported(GraphicsFormat.R16G16B16A16_SFloat, GraphicsFormatUsage.Sample);

        protected GpuNetwork(string shader)
        {
            Shader = Resources.Load<ComputeShader>("OnDevice/" + shader);
            if (Shader == null)
                throw new InvalidOperationException($"Resources/OnDevice/{shader}.compute not found");
        }

        protected int Kernel(string name)
        {
            if (!_kernels.TryGetValue(name, out var id))
                _kernels[name] = id = Shader.FindKernel(name);
            return id;
        }

        /// <summary>Reading the file: on another thread when the app draws frames meanwhile.</summary>
        protected static async Task<T> Read<T>(Func<T> read, bool yield, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            return yield ? await Task.Run(read) : read();
        }

        protected async Task<Texture2D> Weights(SafetensorsFile f, bool yield, CancellationToken ct, params string[] names) =>
            Texture(await Read(() => Columns(f, names), yield, ct));

        protected async Task<ComputeBuffer> Values(SafetensorsFile f, bool yield, CancellationToken ct, params string[] names) =>
            Buffer(await Read(() =>
            {
                var all = new List<float>();
                foreach (var n in names)
                    all.AddRange(f.ReadFloats(n));
                return all.ToArray();
            }, yield, ct));

        /// <summary>Matrices (k, n) side by side: fp16 rows of all their outputs, as a texture's rows take them.</summary>
        protected static (ushort[] data, int n, int k) Columns(SafetensorsFile f, params string[] names)
        {
            int n = 0, k = f.Get(names[0]).Shape[0], at = 0;
            if (names.Length == 1)
                return (f.ReadHalves(names[0]), f.Get(names[0]).Shape[1], k);
            foreach (var name in names)
                n += f.Get(name).Shape[1];
            var all = new ushort[k * n];
            foreach (var name in names)
            {
                var part = f.ReadHalves(name);
                var width = f.Get(name).Shape[1];
                for (var r = 0; r < k; r++)
                    Array.Copy(part, r * width, all, r * n + at, width);
                at += width;
            }
            return (all, n, k);
        }

        protected Texture2D Texture((ushort[] data, int n, int k) w)
        {
            var t = new Texture2D(w.n / 4, w.k, GraphicsFormat.R16G16B16A16_SFloat, TextureCreationFlags.DontInitializePixels)
            {
                filterMode = FilterMode.Point, hideFlags = HideFlags.DontSave
            };
            t.SetPixelData(w.data, 0);
            t.Apply(false, true);  // the CPU's copy goes
            _textures.Add(t);
            Bytes += w.data.Length * 2L;
            return t;
        }

        protected ComputeBuffer Buffer(float[] values)
        {
            var b = Work(values.Length);
            b.SetData(values);
            Bytes += values.Length * 4L;
            return b;
        }

        protected ComputeBuffer Work(int floats) => Keep(new ComputeBuffer(floats / 4, 16));

        protected ComputeBuffer Keep(ComputeBuffer b)
        {
            _buffers.Add(b);
            return b;
        }

        public virtual void Dispose()
        {
            foreach (var t in _textures)
                if (Application.isPlaying)
                    UnityEngine.Object.Destroy(t);
                else
                    UnityEngine.Object.DestroyImmediate(t);
            foreach (var b in _buffers)
                b.Release();
            _textures.Clear();
            _buffers.Clear();
        }
    }
}
