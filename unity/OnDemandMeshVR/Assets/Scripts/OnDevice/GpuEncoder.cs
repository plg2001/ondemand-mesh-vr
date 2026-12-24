using System;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;

namespace OnDevice
{
    /// <summary>
    /// The sketch encoder (RADIO v2.5-H, 32 blocks, and the projections to the decoder's width; MeshInPainting's LayerNorm
    /// after them) on the headset's GPU without Sentis: kernels in Resources/OnDevice/GpuEncoder.compute. A product is cut
    /// into pieces of some rows, so that a frame can take one: whole, the largest holds the Quest 2's GPU for 24 ms.
    /// </summary>
    public sealed class GpuEncoder : GpuNetwork
    {
        const int PieceRows = 32;       // two groups of 16
        const double RowCost = 0.018;   // ms of the Quest 2's GPU for a million weights and a row (GpuBench, 23 December: 110 GFLOP/s)
        const int ImageSize = 224;

        struct Block
        {
            public Texture2D Qkv, Proj, Fc1, Fc2;
            public ComputeBuffer Ln1, Ln1Bias, Ln2, Ln2Bias, QkvBias, ProjBias, Fc1Bias, Fc2Bias;
        }

        readonly int _dim, _depth, _grid, _patch, _skip, _rows, _out;
        readonly float _eps, _normEps;
        readonly bool _norm;
        Block[] _blocks;
        Texture2D _patchW, _headProj, _proj;
        ComputeBuffer _zero, _headBias, _projBias, _ln, _lnBias, _x, _h, _a, _qkv, _att, _m, _c, _cond;
        float[] _start, _mean, _std;

        public static bool Supports(SafetensorsFile f) =>
            f.MetaInt("dim") == 1280 && f.MetaInt("heads") == 16 && f.MetaInt("num_skip") + f.MetaInt("grid") * f.MetaInt("grid") <= 256 &&
            f.Metadata["summary_idxs"] == "0,1,2" && TexturesSupported;

        public GpuEncoder(SafetensorsFile f) : base("GpuEncoder")
        {
            _dim = f.MetaInt("dim");
            _depth = f.MetaInt("depth");
            _grid = f.MetaInt("grid");
            _patch = f.MetaInt("patch");
            _skip = f.MetaInt("num_skip");
            _rows = _skip + _grid * _grid;
            _out = f.MetaInt("out_dim");
            _eps = f.MetaFloat("ln_eps");
            _norm = f.Has("vision_norm.weight");
            _normEps = _norm ? f.MetaFloat("vision_norm_eps") : 0;
        }

        public async Task LoadAsync(SafetensorsFile f, bool yield, CancellationToken ct)
        {
            Task<Texture2D> W(string name) => Weights(f, yield, ct, name);
            Task<ComputeBuffer> V(string name) => Values(f, yield, ct, name);
            SafetensorsFile.PrepareToFill();
            _mean = f.ReadFloats("mean");
            _std = f.ReadFloats("std");
            // what the rows are before the patches are added: the prefix tokens, then the positions
            _start = new float[_rows * _dim];
            f.ReadFloats("prefix").CopyTo(_start, 0);
            f.ReadFloats("pos").CopyTo(_start, _skip * _dim);
            _patchW = await W("patch.weight");
            _blocks = new Block[_depth];
            for (var i = 0; i < _depth; i++)
            {
                var b = $"blocks.{i}.";
                _blocks[i] = new Block
                {
                    Ln1 = await V(b + "norm1.weight"), Ln1Bias = await V(b + "norm1.bias"),
                    Qkv = await W(b + "qkv.weight"), QkvBias = await V(b + "qkv.bias"),
                    Proj = await W(b + "proj.weight"), ProjBias = await V(b + "proj.bias"),
                    Ln2 = await V(b + "norm2.weight"), Ln2Bias = await V(b + "norm2.bias"),
                    Fc1 = await W(b + "fc1.weight"), Fc1Bias = await V(b + "fc1.bias"),
                    Fc2 = await W(b + "fc2.weight"), Fc2Bias = await V(b + "fc2.bias")
                };
            }
            _headProj = await W("cond_head_proj.weight");
            _headBias = await V("cond_head_proj.bias");
            _proj = await W("cond_proj.weight");
            _projBias = await V("cond_proj.bias");
            if (_norm)
            {
                _ln = await V("vision_norm.weight");
                _lnBias = await V("vision_norm.bias");
            }
            _zero = Buffer(new float[_dim]);
            _x = Work(_grid * _grid * 3 * _patch * _patch);
            _h = Work(_rows * _dim);
            _a = Work(_rows * _dim);
            _qkv = Work(_rows * 3 * _dim);
            _att = Work(_rows * _dim);
            _m = Work(_rows * 4 * _dim);
            _c = Work((3 + _grid * _grid) * _out);
            _cond = Work((3 + _grid * _grid) * _out);
        }

        /// <summary>image: (3, 224, 224), 0..1. frame: as GpuDecoder's (null = all at once, and the result is waited for).</summary>
        public async Task<float[]> EncodeAsync(float[] image, Func<double, Task> frame)
        {
            int n = _grid * _grid, size = 3 * _patch * _patch;
            var x = new float[n * size];
            for (int p = 0, at = 0; p < n; p++)  // RADIO's Im2Patches: (py px) (c yy xx)
                for (var c = 0; c < 3; c++)
                    for (var yy = 0; yy < _patch; yy++)
                        for (var xx = 0; xx < _patch; xx++, at++)
                            x[at] = (image[(c * ImageSize + p / _grid * _patch + yy) * ImageSize + p % _grid * _patch + xx] - _mean[c]) / _std[c];
            _x.SetData(x);
            _h.SetData(_start);
            using var cb = new CommandBuffer { name = "encoder" };
            async Task Go(double cost)
            {
                Graphics.ExecuteCommandBuffer(cb);
                cb.Clear();
                if (frame != null)
                    await frame(cost);
            }
            async Task Mul(string kernel, ComputeBuffer from, Texture2D w, ComputeBuffer bias, ComputeBuffer to, int k, int width, int rows, int xRow = 0, int oRow = 0)
            {
                var id = Kernel(kernel);
                for (var at = 0; at < rows; at += PieceRows)
                {
                    var some = Math.Min(PieceRows, rows - at);
                    cb.SetComputeIntParam(Shader, "Rows", rows);
                    cb.SetComputeIntParam(Shader, "RowAt", at);
                    cb.SetComputeIntParam(Shader, "K4", k / 4);
                    cb.SetComputeIntParam(Shader, "N4", width / 4);
                    cb.SetComputeIntParam(Shader, "XRow", xRow);
                    cb.SetComputeIntParam(Shader, "ORow", oRow);
                    cb.SetComputeBufferParam(Shader, id, "X", from);
                    cb.SetComputeTextureParam(Shader, id, "W", w);
                    cb.SetComputeBufferParam(Shader, id, "Bias", bias);
                    cb.SetComputeBufferParam(Shader, id, "O", to);
                    cb.DispatchCompute(Shader, id, (width / 4 + 15) / 16, (some + 15) / 16, 1);
                    await Go((double)k * width * some / 1e6 * RowCost);
                }
            }
            void Norm(ComputeBuffer from, ComputeBuffer ln, ComputeBuffer bias, ComputeBuffer to, int width, int rows, float eps)
            {
                var id = Kernel("Norm");
                cb.SetComputeIntParam(Shader, "N4", width / 4);
                cb.SetComputeFloatParam(Shader, "Eps", eps);
                cb.SetComputeBufferParam(Shader, id, "X", from);
                cb.SetComputeBufferParam(Shader, id, "Ln", ln);
                cb.SetComputeBufferParam(Shader, id, "Bias", bias);
                cb.SetComputeBufferParam(Shader, id, "O", to);
                cb.DispatchCompute(Shader, id, rows, 1, 1);
            }
            await Mul("MulAdd", _x, _patchW, _zero, _h, size, _dim, n, 0, _skip);
            foreach (var b in _blocks)
            {
                Norm(_h, b.Ln1, b.Ln1Bias, _a, _dim, _rows, _eps);
                await Mul("Mul", _a, b.Qkv, b.QkvBias, _qkv, _dim, 3 * _dim, _rows);
                var attend = Kernel("Attend");
                for (var at = 0; at < _rows; at += 2 * PieceRows)
                {
                    var some = Math.Min(2 * PieceRows, _rows - at);
                    cb.SetComputeIntParam(Shader, "Rows", _rows);
                    cb.SetComputeIntParam(Shader, "RowAt", at);
                    cb.SetComputeBufferParam(Shader, attend, "X", _qkv);
                    cb.SetComputeBufferParam(Shader, attend, "O", _att);
                    cb.DispatchCompute(Shader, attend, 16, (some + 3) / 4, 1);
                    await Go(2.0 * _rows * _dim * some / 1e6 * RowCost * 3);
                }
                await Mul("MulAdd", _att, b.Proj, b.ProjBias, _h, _dim, _dim, _rows);
                Norm(_h, b.Ln2, b.Ln2Bias, _a, _dim, _rows, _eps);
                await Mul("MulGelu", _a, b.Fc1, b.Fc1Bias, _m, _dim, 4 * _dim, _rows);
                await Mul("MulAdd", _m, b.Fc2, b.Fc2Bias, _h, 4 * _dim, _dim, _rows);
                if (frame == null)
                    _h.GetData(x, 0, 0, 4);  // waits: seconds of work in one submission look like a hang to a phone's driver
            }
            var last = _norm ? _c : _cond;
            await Mul("Mul", _h, _headProj, _headBias, last, _dim, _out, 3);
            await Mul("Mul", _h, _proj, _projBias, last, _dim, _out, n, _skip, 3);
            if (_norm)
            {
                Norm(_c, _ln, _lnBias, _cond, _out, 3 + n, _normEps);
                await Go(0);
            }
            if (frame == null)
            {
                var r = new float[(3 + n) * _out];
                _cond.GetData(r);
                return r;
            }
            var done = new TaskCompletionSource<float[]>();
            AsyncGPUReadback.Request(_cond, r =>
            {
                if (r.hasError)
                    done.SetException(new InvalidOperationException("the encoder's output could not be read"));
                else
                    done.SetResult(r.GetData<float>().ToArray());
            });
            return await done.Task;
        }
    }
}
