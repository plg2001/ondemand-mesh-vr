using System;
using System.Threading.Tasks;
using Unity.InferenceEngine;
using UnityEngine;

namespace OnDevice
{
    /// <summary>
    /// The decoder's key/value cache, one pair of tensors per layer, written in place: keys as (heads, head_dim,
    /// capacity) so that q @ K needs no transpose, values as (heads, capacity, head_dim). A step's graph reads the
    /// whole capacity, so positions past Length are masked (cache_mask, -1e9) and zero-filled (0 x garbage could be
    /// NaN). The capacity grows by chunks of 256 positions: a step never reads more than 256 unused positions, and a
    /// growth (a copy of the cache) happens about every 100 steps; a new sequence starts again from a small cache, so
    /// an object's time does not depend on the one generated before it. On the GPU the writes are a compute shader
    /// (Resources/OnDevice/KvCopy.compute) queued after the step's own work; on the CPU, plain copies.
    /// </summary>
    public sealed class KvCache : IDisposable
    {
        public static int Chunk = 256;  // the self-test makes it small, so that a short sequence grows the cache
        public readonly int Layers, Heads, HeadDim;
        public readonly BackendType Backend;
        public int Capacity { get; private set; }
        public int Length { get; private set; }
        public int Grows { get; private set; }
        public Tensor<float> Mask { get; private set; }
        public long Bytes => 2L * Layers * Heads * HeadDim * Capacity * sizeof(float);

        Tensor<float>[] _k, _v;
        float[] _mask = new float[0];
        static ComputeShader _shader;
        static int _kernel;
        static readonly int IdSrc = Shader.PropertyToID("Src"), IdDst = Shader.PropertyToID("Dst");
        static readonly int[] IdParams = Array.ConvertAll(
            new[] { "H", "N", "D", "SrcH", "SrcN", "SrcD", "SrcOffset", "DstH", "DstN", "DstD", "DstOffset", "GroupsX" },
            Shader.PropertyToID);

        public KvCache(int layers, int heads, int headDim, BackendType backend)
        {
            Layers = layers;
            Heads = heads;
            HeadDim = headDim;
            Backend = backend;
            _k = new Tensor<float>[layers];
            _v = new Tensor<float>[layers];
            if (backend == BackendType.GPUCompute && _shader == null)
            {
                _shader = Resources.Load<ComputeShader>("OnDevice/KvCopy");
                if (_shader == null)
                    throw new InvalidOperationException("Resources/OnDevice/KvCopy.compute not found");
                _kernel = _shader.FindKernel("CopyBlock");
            }
        }

        public Tensor<float> K(int layer) => _k[layer];
        public Tensor<float> V(int layer) => _v[layer];

        static int ChunkedCapacity(int needed) => (needed + Chunk - 1) / Chunk * Chunk + Chunk;

        /// <summary>Starts a new sequence of about `expected` positions: a cache grown bigger by an earlier one is
        /// released (Ensure allocates a small one), otherwise every step would read thousands of unused positions.</summary>
        public void Reset(int expected)
        {
            Length = 0;
            if (Capacity > ChunkedCapacity(expected))
                Release();
        }

        void Release()
        {
            for (var i = 0; i < Layers; i++)
            {
                _k[i]?.Dispose();
                _v[i]?.Dispose();
                _k[i] = _v[i] = null;
            }
            Capacity = 0;
        }

        /// <summary>Makes room for `needed` positions; true if the tensors were replaced (set them on the worker).
        /// pause is awaited after every layer: a growth copies tens of MB, too much for one frame.</summary>
        public async Task<bool> EnsureAsync(int needed, Func<Task> pause)
        {
            if (needed <= Capacity && _k[0] != null)
                return false;
            var capacity = ChunkedCapacity(needed);
            for (var i = 0; i < Layers; i++)
            {
                if (i > 0)
                    await pause();
                var k = NewTensor(new TensorShape(Heads, HeadDim, capacity));
                var v = NewTensor(new TensorShape(Heads, capacity, HeadDim));
                if (_k[i] != null && Length > 0)
                {
                    // keys: (h, d, p) with stride capacity on d; values: (h, p, d)
                    Copy(_k[i], k, Heads, Length, HeadDim, HeadDim * Capacity, 1, Capacity, 0, HeadDim * capacity, 1, capacity, 0);
                    Copy(_v[i], v, Heads, Length, HeadDim, Capacity * HeadDim, HeadDim, 1, 0, capacity * HeadDim, HeadDim, 1, 0);
                }
                _k[i]?.Dispose();
                _v[i]?.Dispose();
                _k[i] = k;
                _v[i] = v;
            }
            if (_k[0] != null && Capacity > 0)
                Grows++;
            Capacity = capacity;
            Mask?.Dispose();
            Mask = NewTensor(new TensorShape(1, capacity));
            _mask = new float[capacity];
            return true;
        }

        /// <summary>cache_mask for the next step: 0 for the Length positions in use, -1e9 for the rest.</summary>
        public void UpdateMask()
        {
            for (var i = 0; i < _mask.Length; i++)
                _mask[i] = i < Length ? 0f : MeshPadNetworks.MaskValue;
            Mask.Upload(_mask);
        }

        /// <summary>Writes the keys/values of `count` new tokens, (heads, count, head_dim) per layer, at position Length.
        /// pause is awaited after every layer, as in EnsureAsync: a prefill writes 200 positions (null: all at once).</summary>
        public async Task AppendAsync(Func<int, Tensor> newK, Func<int, Tensor> newV, int count, Func<Task> pause = null)
        {
            if (Length + count > Capacity)
                throw new InvalidOperationException("KvCache: EnsureAsync() first");
            for (var i = 0; i < Layers; i++)
            {
                if (i > 0 && pause != null)
                    await pause();
                Copy(newK(i), _k[i], Heads, count, HeadDim, count * HeadDim, HeadDim, 1, 0, HeadDim * Capacity, 1, Capacity, Length);
                Copy(newV(i), _v[i], Heads, count, HeadDim, count * HeadDim, HeadDim, 1, 0, Capacity * HeadDim, HeadDim, 1, Length * HeadDim);
            }
            Length += count;
        }

        Tensor<float> NewTensor(TensorShape shape)
        {
            if (Backend == BackendType.GPUCompute)
                return new Tensor<float>(shape, new ComputeTensorData(shape.length, clearOnInit: true));
            return new Tensor<float>(shape, new CPUTensorData(shape.length, clearOnInit: true));
        }

        void Copy(Tensor src, Tensor dst, int h, int n, int d, int sH, int sN, int sD, int sOff, int dH, int dN, int dD, int dOff)
        {
            var total = h * n * d;
            if (total == 0)
                return;
            if (Backend == BackendType.GPUCompute)
            {
                var groups = (total + 255) / 256;
                var gx = Math.Min(groups, 65535);
                var gy = (groups + gx - 1) / gx;
                _shader.SetBuffer(_kernel, IdSrc, ComputeTensorData.Pin(src).buffer);
                _shader.SetBuffer(_kernel, IdDst, ComputeTensorData.Pin(dst).buffer);
                var values = new[] { h, n, d, sH, sN, sD, sOff, dH, dN, dD, dOff, gx };
                for (var i = 0; i < values.Length; i++)
                    _shader.SetInt(IdParams[i], values[i]);
                _shader.Dispatch(_kernel, gx, gy, 1);
                return;
            }
            src.CompleteAllPendingOperations();
            dst.CompleteAllPendingOperations();
            var s = CPUTensorData.Pin(src).array.GetNativeArrayHandle<float>();
            var o = CPUTensorData.Pin(dst).array.GetNativeArrayHandle<float>();
            if (sD == 1 && dD == 1 && sN == d && dN == d)
            {
                for (var a = 0; a < h; a++)  // rows of a head are contiguous on both sides
                    NativeArrayCopy(s, sOff + a * sH, o, dOff + a * dH, n * d);
                return;
            }
            if (sN == 1 && dN == 1)
            {
                for (var a = 0; a < h; a++)  // a growing cache's keys: the positions of a dimension are contiguous
                    for (var c = 0; c < d; c++)
                        NativeArrayCopy(s, sOff + a * sH + c * sD, o, dOff + a * dH + c * dD, n);
                return;
            }
            for (var a = 0; a < h; a++)
                for (var b = 0; b < n; b++)
                    for (var c = 0; c < d; c++)
                        o[dOff + a * dH + b * dN + c * dD] = s[sOff + a * sH + b * sN + c * sD];
        }

        static void NativeArrayCopy(Unity.Collections.NativeArray<float> src, int srcIndex,
                                    Unity.Collections.NativeArray<float> dst, int dstIndex, int length) =>
            Unity.Collections.NativeArray<float>.Copy(src, srcIndex, dst, dstIndex, length);

        public void Dispose()
        {
            Release();
            Mask?.Dispose();
            Mask = null;
            Length = 0;
        }
    }
}
