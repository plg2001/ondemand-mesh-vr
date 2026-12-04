using System;
using System.Collections.Generic;
using Unity.InferenceEngine;

namespace OnDevice
{
    /// <summary>
    /// The weights of a graph are graph inputs, not constants: they are loaded once, straight to the GPU, and set on
    /// the worker (a model's constants would also stay in CPU memory, which on the Quest is the same RAM). Each
    /// weight is declared with the type it is stored in: an fp16 matrix enters as Short and is cast to float by the
    /// graph right where it is used ("fp16" precision: half the memory, a conversion at every use).
    /// </summary>
    public sealed class GraphWeights
    {
        readonly FunctionalGraph _graph;
        readonly SafetensorsFile _file;
        readonly bool _asFloat;
        readonly Dictionary<string, FunctionalTensor> _inputs = new Dictionary<string, FunctionalTensor>();  // as float
        public readonly List<string> Names = new List<string>();

        public GraphWeights(FunctionalGraph graph, SafetensorsFile file, bool asFloat)
        {
            _graph = graph;
            _file = file;
            _asFloat = asFloat;
        }

        /// <summary>The weight as a float tensor of the graph.</summary>
        public FunctionalTensor this[string name]
        {
            get
            {
                if (!_inputs.TryGetValue(name, out var x))
                {
                    var e = _file.Get(name);
                    var type = _file.InputType(name, _asFloat);
                    x = _graph.AddInput(type, new TensorShape(e.Shape), name);
                    if (type != DataType.Float)
                        x = x.Float();  // fp16 storage: one cast where the graph uses it
                    _inputs[name] = x;
                    Names.Add(name);
                }
                return x;
            }
        }

        /// <summary>Sets every weight of the graph on its worker.</summary>
        public void Bind(Worker worker, WeightSet weights)
        {
            foreach (var n in Names)
                worker.SetInput(n, weights[n]);
        }
    }

    /// <summary>
    /// MeshPad's networks built with Sentis' functional API, mirroring MeshPadReference in
    /// models/mesh_wrappers/ondevice.py operation by operation:
    ///  - Encoder: RADIO v2.5-H on a 224x224 sketch -> 199 condition embeddings (MeshPad's process_image);
    ///  - Prefill: the 2 condition ids + 199 embeddings through the 24 OPT layers -> first logits, keys/values;
    ///  - Step: 1 or 3 new tokens attending to the cached keys/values (one softmax over cache and new tokens) ->
    ///    next logits and the new tokens' keys/values, which KvCache then writes into the cache in place;
    ///  - Speculator: the y and z tokens of a vertex from its x token and four hidden states.
    /// Prefill and Step are also MeshAnything V2's decoder (the same ShapeOPT; its encoder is MeshAnythingNetworks): the
    /// decoder file's metadata says what differs, no condition ids (cond_ids empty), OPT's position offset (pos_offset
    /// 2: embed_positions row = index in the sequence + 2) and no speculator (spec_hidden empty: no "state" output).
    /// </summary>
    public static class MeshPadNetworks
    {
        public const float MaskValue = -1e9f;  // softmax weight 0 (not -inf: no inf - inf anywhere)

        public sealed class Built
        {
            public Model Model;
            public GraphWeights Weights;
        }

        // ------------------------------------------------------------------ encoder
        public static Built Encoder(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int dim = f.MetaInt("dim"), heads = f.MetaInt("heads"), depth = f.MetaInt("depth");
            int grid = f.MetaInt("grid"), patch = f.MetaInt("patch"), skip = f.MetaInt("num_skip");
            float eps = f.MetaFloat("ln_eps");
            int hd = dim / heads, nPatch = grid * grid;
            float scale = 1f / (float)Math.Sqrt(hd);

            var image = g.AddInput(DataType.Float, new TensorShape(1, 3, grid * patch, grid * patch), "image");
            var x = (image - w["mean"].Reshape(new[] { 1, 3, 1, 1 })) / w["std"].Reshape(new[] { 1, 3, 1, 1 });
            // 'b c (py yy) (px xx) -> (py px) (c yy xx)' (RADIO's Im2Patches), batch of one
            x = x.Reshape(new[] { 3, grid, patch, grid, patch }).Permute(new[] { 1, 3, 0, 2, 4 }).Reshape(new[] { nPatch, 3 * patch * patch });
            var h = Functional.Concat(new[] { w["prefix"], Functional.MatMul(x, w["patch.weight"]) + w["pos"] }, 0);
            var n = skip + nPatch;
            for (var i = 0; i < depth; i++)
            {
                var b = $"blocks.{i}.";
                var a = Functional.LayerNorm(h, w[b + "norm1.weight"], w[b + "norm1.bias"], eps);
                var qkv = Functional.MatMul(a, w[b + "qkv.weight"]) + w[b + "qkv.bias"];          // (n, 3 dim)
                qkv = qkv.Reshape(new[] { n, 3, heads, hd }).Permute(new[] { 1, 2, 0, 3 });    // (3, heads, n, hd)
                var q = qkv.Select(0, 0);
                var k = qkv.Select(0, 1);
                var v = qkv.Select(0, 2);
                var att = Functional.Softmax(Functional.MatMul(q, k.Transpose(1, 2)) * scale, 2);
                var o = Functional.MatMul(att, v).Transpose(0, 1).Reshape(new[] { n, dim });
                h = h + Functional.MatMul(o, w[b + "proj.weight"]) + w[b + "proj.bias"];
                a = Functional.LayerNorm(h, w[b + "norm2.weight"], w[b + "norm2.bias"], eps);
                var m = Functional.Gelu(Functional.MatMul(a, w[b + "fc1.weight"]) + w[b + "fc1.bias"]);
                h = h + Functional.MatMul(m, w[b + "fc2.weight"]) + w[b + "fc2.bias"];
            }
            var summary = h.IndexSelect(0, Functional.Constant(f.MetaInts("summary_idxs")));
            var feats = h.Narrow(0, skip, nPatch);
            var cond = Functional.Concat(new[]
            {
                Functional.MatMul(summary, w["cond_head_proj.weight"]) + w["cond_head_proj.bias"],
                Functional.MatMul(feats, w["cond_proj.weight"]) + w["cond_proj.bias"]
            }, 0);
            if (f.Has("vision_norm.weight"))  // MeshInPainting: a LayerNorm after the projections
                cond = Functional.LayerNorm(cond, w["vision_norm.weight"], w["vision_norm.bias"], f.MetaFloat("vision_norm_eps"));
            g.AddOutput(cond, "cond");
            return new Built { Model = g.Compile(), Weights = w };
        }

        // ------------------------------------------------------------------ decoder
        struct LayerOut
        {
            public FunctionalTensor H, K, V;
        }

        /// <summary>One post-LN OPT layer on the new tokens h (T, hidden). kt / v: the cache (heads, hd, C) and
        /// (heads, C, hd) with cacheMask (1, C); null in the prefill. newMask (T, T): causal among the new tokens.</summary>
        static LayerOut Layer(GraphWeights w, int i, FunctionalTensor h, int heads, int hd, float eps,
                              FunctionalTensor kt, FunctionalTensor v, FunctionalTensor cacheMask, FunctionalTensor newMask)
        {
            var p = $"layers.{i}.";
            int hidden = heads * hd;
            var q = ((Functional.MatMul(h, w[p + "q.weight"]) + w[p + "q.bias"]) * (1f / (float)Math.Sqrt(hd)))
                .Reshape(new[] { -1, heads, hd }).Transpose(0, 1);                              // (heads, T, hd)
            var k = (Functional.MatMul(h, w[p + "k.weight"]) + w[p + "k.bias"]).Reshape(new[] { -1, heads, hd }).Transpose(0, 1);
            var vn = (Functional.MatMul(h, w[p + "v.weight"]) + w[p + "v.bias"]).Reshape(new[] { -1, heads, hd }).Transpose(0, 1);
            var sNew = Functional.MatMul(q, k.Transpose(1, 2)) + newMask;                       // (heads, T, T)
            FunctionalTensor att;
            if (kt == null)
            {
                att = Functional.MatMul(Functional.Softmax(sNew, 2), vn);
            }
            else
            {
                var sOld = Functional.MatMul(q, kt) + cacheMask;                                   // (heads, T, C)
                var top = Functional.Max(Functional.ReduceMax(sOld, 2, true), Functional.ReduceMax(sNew, 2, true));
                var eOld = Functional.Exp(sOld - top);
                var eNew = Functional.Exp(sNew - top);
                att = (Functional.MatMul(eOld, v) + Functional.MatMul(eNew, vn)) /
                      (Functional.ReduceSum(eOld, 2, true) + Functional.ReduceSum(eNew, 2, true));
            }
            var o = att.Transpose(0, 1).Reshape(new[] { -1, hidden });
            h = h + Functional.MatMul(o, w[p + "o.weight"]) + w[p + "o.bias"];
            h = Functional.LayerNorm(h, w[p + "ln1.weight"], w[p + "ln1.bias"], eps);
            var f = Functional.Relu(Functional.MatMul(h, w[p + "fc1.weight"]) + w[p + "fc1.bias"]);
            h = h + Functional.MatMul(f, w[p + "fc2.weight"]) + w[p + "fc2.bias"];
            h = Functional.LayerNorm(h, w[p + "ln2.weight"], w[p + "ln2.bias"], eps);
            return new LayerOut { H = h, K = k, V = vn };
        }

        /// <summary>The 24 layers; outputs logits (1, vocab), the speculator state (1, 4 hidden) of the last new token
        /// (only with a speculator), and k.i / v.i (heads, T, hd) for KvCache.</summary>
        static void Layers(FunctionalGraph g, GraphWeights w, SafetensorsFile f, FunctionalTensor h, FunctionalTensor last,
                           FunctionalTensor cacheMask, FunctionalTensor newMask, bool withCache)
        {
            int layers = f.MetaInt("layers"), heads = f.MetaInt("heads"), hd = f.MetaInt("hidden") / heads;
            float eps = f.MetaFloat("ln_eps");
            var specAt = new HashSet<int>();
            foreach (var k in f.MetaInts("spec_hidden"))
                specAt.Add(k - 1);  // transformers' hidden_states[k] = output of layer k - 1
            var spec = new List<FunctionalTensor>();
            var kv = new List<(FunctionalTensor, FunctionalTensor)>();
            for (var i = 0; i < layers; i++)
            {
                FunctionalTensor kt = null, v = null;
                if (withCache)
                {
                    kt = g.AddInput(DataType.Float, new DynamicTensorShape(heads, hd, -1), $"cache_k.{i}");
                    v = g.AddInput(DataType.Float, new DynamicTensorShape(heads, -1, hd), $"cache_v.{i}");
                }
                var r = Layer(w, i, h, heads, hd, eps, kt, v, cacheMask, newMask);
                h = r.H;
                kv.Add((r.K, r.V));
                if (specAt.Contains(i))
                    spec.Add(h.IndexSelect(0, last));
            }
            g.AddOutput(Functional.MatMul(h.IndexSelect(0, last), w["lm_head.weight"]), "logits");
            if (spec.Count > 0)
                g.AddOutput(Functional.Concat(spec.ToArray(), 1), "state");
            for (var i = 0; i < kv.Count; i++)
            {
                g.AddOutput(kv[i].Item1, $"k.{i}");
                g.AddOutput(kv[i].Item2, $"v.{i}");
            }
        }

        /// <summary>The prefix: MeshPad's condition ids [bos, eos] (face ids 0, 1; positions from the condition-sequence
        /// table) and its 199 embeddings, or MeshAnything V2's 257 embeddings alone; condition flag 0. The first
        /// embedding's embed_positions row is the number of ids + pos_offset (2 in both). Input "cond" (cond_length, hidden).</summary>
        public static Built Prefill(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int hidden = f.MetaInt("hidden"), condLength = f.MetaInt("cond_length");
            var ids = f.MetaInts("cond_ids");
            var cond = g.AddInput(DataType.Float, new TensorShape(condLength, hidden), "cond");
            var embPos = w["embed_positions"].Narrow(0, ids.Length + f.MetaInt("pos_offset", 0), condLength);
            FunctionalTensor x, pos;
            if (ids.Length > 0)
            {
                var idT = Functional.Constant(ids);
                var head = w["embed_tokens"].IndexSelect(0, idT) + w["embed_faces"].IndexSelect(0, idT);
                x = Functional.Concat(new[] { head, cond }, 0);
                var condPos = new int[ids.Length];
                for (var i = 0; i < ids.Length; i++)
                    condPos[i] = ids[i] + 2;  // OPTLearnedPositionalEmbedding: position + 2
                pos = Functional.Concat(new[] { w["embed_cond_positions"].IndexSelect(0, Functional.Constant(condPos)), embPos }, 0);
            }
            else
            {
                x = cond;
                pos = embPos;
            }
            x = x + w["cond_embed"].Narrow(0, 0, 1);
            var n = ids.Length + condLength;
            var mask = new float[n * n];
            for (var r = 0; r < n; r++)
                for (var c = r + 1; c < n; c++)
                    mask[r * n + c] = MaskValue;
            Layers(g, w, f, x + pos, Functional.Constant(new[] { n - 1 }), null,
                   Functional.Constant(new TensorShape(n, n), mask), false);
            return new Built { Model = g.Compile(), Weights = w };
        }

        /// <summary>Inputs: tokens, faces, positions (T) int; last (1) int = T - 1; cache_mask (1, C) float;
        /// new_mask (T, T) float; cache_k.i (heads, hd, C), cache_v.i (heads, C, hd).</summary>
        public static Built Step(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            var tokens = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "tokens");
            var faces = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "faces");
            var positions = g.AddInput(DataType.Int, new DynamicTensorShape(-1), "positions");
            var last = g.AddInput(DataType.Int, new TensorShape(1), "last");
            var cacheMask = g.AddInput(DataType.Float, new DynamicTensorShape(1, -1), "cache_mask");
            var newMask = g.AddInput(DataType.Float, new DynamicTensorShape(-1, -1), "new_mask");
            var x = w["embed_tokens"].IndexSelect(0, tokens) + w["embed_faces"].IndexSelect(0, faces)
                    + w["cond_embed"].Narrow(0, 1, 1) + w["embed_positions"].IndexSelect(0, positions);
            Layers(g, w, f, x, last, cacheMask, newMask, true);
            return new Built { Model = g.Compile(), Weights = w };
        }

        // ------------------------------------------------------------------ speculator
        /// <summary>Inputs: state (1, emb_dim) float, token (1) int. Output "tokens" (n_predict) int: greedy guesses.
        /// Head i reads head i - 1's guess (MLPSpeculator.generate_suffixes, MeshPad), or, with metadata inds
        /// "label_pad" (MeshInPainting's speculator_append: forward with the label [x, pad, pad]), the token pad.</summary>
        public static Built Speculator(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int nPredict = f.MetaInt("n_predict"), embDim = f.MetaInt("emb_dim");
            float alpha = f.MetaFloat("alpha"), eps = f.MetaFloat("eps");
            var labelPad = f.Metadata.TryGetValue("inds", out var inds) && inds == "label_pad";
            var x = g.AddInput(DataType.Float, new TensorShape(1, embDim), "state");
            var ind = g.AddInput(DataType.Int, new TensorShape(1), "token");
            var pad = Functional.Constant(new[] { MeshPadSampling.Pad });
            var preds = new List<FunctionalTensor>();
            for (var i = 0; i < nPredict; i++)
            {
                var read = i > 0 && labelPad ? pad : ind;
                x = Functional.MatMul(x, w[$"proj.{i}.weight"]) + w[$"emb.{i}"].IndexSelect(0, read) * alpha;
                // fms LayerNormParameterized without mean: x * rsqrt(mean(x^2) + eps) * weight + bias
                x = x * Functional.RSqrt(Functional.ReduceMean(x * x, 1, true) + eps) * w[$"ln.{i}.weight"] + w[$"ln.{i}.bias"];
                x = Functional.Gelu(x);
                ind = Functional.ArgMax(Functional.MatMul(x, w[$"head.{i}.weight"]), 1);
                preds.Add(ind);
            }
            g.AddOutput(Functional.Concat(preds.ToArray(), 0), "tokens");
            return new Built { Model = g.Compile(), Weights = w };
        }
    }
}
