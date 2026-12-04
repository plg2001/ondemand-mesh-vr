using System;
using System.Collections.Generic;
using Unity.InferenceEngine;

namespace OnDevice
{
    /// <summary>
    /// MeshInPainting's decoder (ShapeLlama: decoder file metadata arch "llama") built with Sentis' functional API,
    /// mirroring MeshInPaintingReference in models/mesh_wrappers/ondevice_meshinpainting.py operation by operation:
    /// pre-norm Llama layers (RMSNorm, rotary positions, query heads grouped on fewer key/value heads, SwiGLU MLP, all
    /// projections with biases), then the final RMSNorm and lm_head. The same inputs and outputs as MeshPadNetworks'
    /// Prefill and Step, so MeshPadRuntime drives both the same way: the cache holds the key/value heads only
    /// (kv_heads), keys after the rotation.
    ///  - Prefill: the 199 condition embeddings, then the embeddings of [bos, eos] and of a bos (token + face-id rows),
    ///    at positions 0..201;
    ///  - Step: new tokens (token + face-id embedding) at the given positions, attending to the cache.
    /// The speculator state is transformers' hidden_states[k] of the last new token for k in spec_hidden: the output
    /// of layer k - 1, or the final normed one for k = layers (her speculator_append: hidden_states[-4:]).
    /// </summary>
    public static class LlamaNetworks
    {
        static FunctionalTensor Rms(FunctionalTensor x, FunctionalTensor weight, float eps) =>
            x * Functional.RSqrt(Functional.ReduceMean(x * x, 1, true) + eps) * weight;  // x (T, hidden)

        /// <summary>transformers' LlamaRotaryEmbedding (default rope): angles position * inv_freq, twice.</summary>
        static (FunctionalTensor cos, FunctionalTensor sin) Rope(FunctionalTensor positions, FunctionalTensor invFreq)
        {
            var f = positions.Float().Reshape(new[] { -1, 1 }) * invFreq.Reshape(new[] { 1, -1 });  // (T, hd / 2)
            var angles = Functional.Concat(new[] { f, f }, 1);                                     // (T, hd)
            return (Functional.Cos(angles), Functional.Sin(angles));
        }

        /// <summary>apply_rotary_pos_emb on x (heads, T, hd): x * cos + rotate_half(x) * sin.</summary>
        static FunctionalTensor Rotate(FunctionalTensor x, FunctionalTensor cos, FunctionalTensor sin, int hd)
        {
            var half = hd / 2;
            var rotated = Functional.Concat(new[] { -x.Narrow(2, half, half), x.Narrow(2, 0, half) }, 2);
            return x * cos + rotated * sin;
        }

        struct LayerOut
        {
            public FunctionalTensor H, K, V;
        }

        /// <summary>One layer on the new tokens h (T, hidden). kt / v: the cache (kv_heads, hd, C) and (kv_heads, C, hd)
        /// with cacheMask (1, C); null in the prefill. newMask (T, T): causal among the new tokens.</summary>
        static LayerOut Layer(GraphWeights w, int i, FunctionalTensor h, int heads, int kvHeads, int hd, float eps,
                              FunctionalTensor cos, FunctionalTensor sin, FunctionalTensor kt, FunctionalTensor v,
                              FunctionalTensor cacheMask, FunctionalTensor newMask)
        {
            var p = $"layers.{i}.";
            var group = heads / kvHeads;
            var a = Rms(h, w[p + "ln1.weight"], eps);
            var q = (Functional.MatMul(a, w[p + "q.weight"]) + w[p + "q.bias"]).Reshape(new[] { -1, heads, hd }).Transpose(0, 1);
            var k = (Functional.MatMul(a, w[p + "k.weight"]) + w[p + "k.bias"]).Reshape(new[] { -1, kvHeads, hd }).Transpose(0, 1);
            var vn = (Functional.MatMul(a, w[p + "v.weight"]) + w[p + "v.bias"]).Reshape(new[] { -1, kvHeads, hd }).Transpose(0, 1);
            q = Rotate(q, cos, sin, hd) * (1f / (float)Math.Sqrt(hd));
            k = Rotate(k, cos, sin, hd);
            // query head j * group + r reads key/value head j: (kv_heads, group * T, hd), rows r * T + t
            var qg = q.Reshape(new[] { kvHeads, -1, hd });
            var sNew = Functional.MatMul(qg, k.Transpose(1, 2)) + newMask.Tile(new[] { group, 1 });  // (kv_heads, group T, T)
            FunctionalTensor att;
            if (kt == null)
            {
                att = Functional.MatMul(Functional.Softmax(sNew, 2), vn);
            }
            else
            {
                var sOld = Functional.MatMul(qg, kt) + cacheMask;                                       // (kv_heads, group T, C)
                var top = Functional.Max(Functional.ReduceMax(sOld, 2, true), Functional.ReduceMax(sNew, 2, true));
                var eOld = Functional.Exp(sOld - top);
                var eNew = Functional.Exp(sNew - top);
                att = (Functional.MatMul(eOld, v) + Functional.MatMul(eNew, vn)) /
                      (Functional.ReduceSum(eOld, 2, true) + Functional.ReduceSum(eNew, 2, true));
            }
            var o = att.Reshape(new[] { heads, -1, hd }).Transpose(0, 1).Reshape(new[] { -1, heads * hd });
            h = h + Functional.MatMul(o, w[p + "o.weight"]) + w[p + "o.bias"];
            a = Rms(h, w[p + "ln2.weight"], eps);
            var m = Functional.Swish(Functional.MatMul(a, w[p + "gate.weight"]) + w[p + "gate.bias"]) *
                    (Functional.MatMul(a, w[p + "up.weight"]) + w[p + "up.bias"]);
            h = h + Functional.MatMul(m, w[p + "down.weight"]) + w[p + "down.bias"];
            return new LayerOut { H = h, K = k, V = vn };
        }

        /// <summary>The layers and the final norm; outputs logits (1, vocab), the speculator "state" (1, 4 hidden) of the
        /// last new token (only with spec_hidden), and k.i / v.i (kv_heads, T, hd) for KvCache.</summary>
        static void Layers(FunctionalGraph g, GraphWeights w, SafetensorsFile f, FunctionalTensor h, FunctionalTensor positions,
                           FunctionalTensor last, FunctionalTensor cacheMask, FunctionalTensor newMask, bool withCache)
        {
            int layers = f.MetaInt("layers"), heads = f.MetaInt("heads"), kvHeads = f.MetaInt("kv_heads");
            int hd = f.MetaInt("head_dim");
            float eps = f.MetaFloat("ln_eps");
            var (cos, sin) = Rope(positions, w["inv_freq"]);
            var want = new HashSet<int>(f.MetaInts("spec_hidden"));
            var states = new SortedDictionary<int, FunctionalTensor>();
            var kv = new List<(FunctionalTensor, FunctionalTensor)>();
            for (var i = 0; i < layers; i++)
            {
                if (want.Contains(i))
                    states[i] = h.IndexSelect(0, last);
                FunctionalTensor kt = null, v = null;
                if (withCache)
                {
                    kt = g.AddInput(DataType.Float, new DynamicTensorShape(kvHeads, hd, -1), $"cache_k.{i}");
                    v = g.AddInput(DataType.Float, new DynamicTensorShape(kvHeads, -1, hd), $"cache_v.{i}");
                }
                var r = Layer(w, i, h, heads, kvHeads, hd, eps, cos, sin, kt, v, cacheMask, newMask);
                h = r.H;
                kv.Add((r.K, r.V));
            }
            h = Rms(h, w["norm.weight"], eps);
            var lastH = h.IndexSelect(0, last);
            if (want.Contains(layers))
                states[layers] = lastH;
            g.AddOutput(Functional.MatMul(lastH, w["lm_head.weight"]), "logits");
            if (states.Count > 0)
                g.AddOutput(Functional.Concat(new List<FunctionalTensor>(states.Values).ToArray(), 1), "state");
            for (var i = 0; i < kv.Count; i++)
            {
                g.AddOutput(kv[i].Item1, $"k.{i}");
                g.AddOutput(kv[i].Item2, $"v.{i}");
            }
        }

        /// <summary>Input "cond" (cond_length, hidden): then [bos, eos] and a bos (face ids = the ids), positions 0..n-1.</summary>
        public static MeshPadNetworks.Built Prefill(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int hidden = f.MetaInt("hidden"), condLength = f.MetaInt("cond_length");
            var condIds = f.MetaInts("cond_ids");
            var ids = new int[condIds.Length + 1];
            Array.Copy(condIds, ids, condIds.Length);
            ids[condIds.Length] = MeshPadSampling.Bos;
            var cond = g.AddInput(DataType.Float, new TensorShape(condLength, hidden), "cond");
            var idT = Functional.Constant(ids);
            var tail = w["embed_tokens"].IndexSelect(0, idT) + w["embed_faces"].IndexSelect(0, idT);
            var x = Functional.Concat(new[] { cond, tail }, 0);
            var n = condLength + ids.Length;
            var positions = new int[n];
            var mask = new float[n * n];
            for (var r = 0; r < n; r++)
            {
                positions[r] = r;
                for (var c = r + 1; c < n; c++)
                    mask[r * n + c] = MeshPadNetworks.MaskValue;
            }
            Layers(g, w, f, x, Functional.Constant(positions), Functional.Constant(new[] { n - 1 }), null,
                   Functional.Constant(new TensorShape(n, n), mask), false);
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }

        /// <summary>Inputs as MeshPadNetworks.Step: tokens, faces, positions (T) int; last (1) int = T - 1;
        /// cache_mask (1, C) float; new_mask (T, T) float; cache_k.i (kv_heads, hd, C), cache_v.i (kv_heads, C, hd).</summary>
        public static MeshPadNetworks.Built Step(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            var tokens = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "tokens");
            var faces = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "faces");
            var positions = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "positions");
            var last = g.AddInput(DataType.Int, new TensorShape(1), "last");
            var cacheMask = g.AddInput(DataType.Float, new DynamicTensorShape(1, -1), "cache_mask");
            var newMask = g.AddInput(DataType.Float, new DynamicTensorShape(-1, -1), "new_mask");
            var x = w["embed_tokens"].IndexSelect(0, tokens) + w["embed_faces"].IndexSelect(0, faces);
            Layers(g, w, f, x, positions, last, cacheMask, newMask, true);
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }
    }
}
