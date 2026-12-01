using System;
using Unity.InferenceEngine;

namespace OnDevice
{
    /// <summary>
    /// Michelangelo's ShapeVAE-256 point encoder in a graph, mirroring MeshAnythingReference in
    /// models/mesh_wrappers/ondevice_meshanything.py operation by operation (that reference is checked against
    /// MeshAnything V2's and FastMesh's own code): EncodeLatents = 257 learned queries attend to the points' features,
    /// then 8 blocks and a layer norm (encode_latents); ShapeLatents = the mean of its KL layer, post_kl and 16 more
    /// blocks (to_shape_latents); Project = a model's two projections (process_point_feature). Weights from one file.
    /// </summary>
    public sealed class Perceiver
    {
        readonly GraphWeights _w;
        readonly SafetensorsFile _f;
        readonly int _width, _heads, _hd, _encLayers, _decLayers;
        readonly float _eps, _scale;
        public readonly int Queries;

        public Perceiver(GraphWeights w, SafetensorsFile f)
        {
            _w = w;
            _f = f;
            _width = f.MetaInt("width");
            _heads = f.MetaInt("heads");
            _hd = _width / _heads;
            _encLayers = f.MetaInt("enc_layers");
            _decLayers = f.MetaInt("dec_layers");
            Queries = f.Get("query").Shape[0];
            _eps = f.MetaFloat("ln_eps");
            _scale = 1f / (float)Math.Sqrt(_hd);  // Michelangelo: hd^-1/4 on q and on k
        }

        FunctionalTensor Lin(FunctionalTensor x, string p)
        {
            var y = Functional.MatMul(x, _w[p + ".weight"]);
            return _f.Has(p + ".bias") ? y + _w[p + ".bias"] : y;  // ShapeVAE-256: no q/k/v biases
        }

        FunctionalTensor Ln(FunctionalTensor x, string p) => Functional.LayerNorm(x, _w[p + ".weight"], _w[p + ".bias"], _eps);

        FunctionalTensor Attend(FunctionalTensor q, FunctionalTensor k, FunctionalTensor v) =>
            Functional.MatMul(Functional.Softmax(Functional.MatMul(q, k.Transpose(1, 2)) * _scale, 2), v);

        FunctionalTensor Mlp(FunctionalTensor x, string p) => Lin(Functional.Gelu(Lin(x, p + ".fc")), p + ".out");

        FunctionalTensor Block(FunctionalTensor x, string p, int n)
        {
            // c_qkv is split per head: q, k, v of head 0, then of head 1...
            var qkv = Lin(Ln(x, p + ".ln_1"), p + ".qkv").Reshape(new[] { n, _heads, 3, _hd }).Permute(new[] { 2, 1, 0, 3 });
            var o = Attend(qkv.Select(0, 0), qkv.Select(0, 1), qkv.Select(0, 2)).Transpose(0, 1).Reshape(new[] { n, _width });
            x = x + Lin(o, p + ".proj");
            return x + Mlp(Ln(x, p + ".ln_2"), p);
        }

        /// <summary>features (rows, 54) -> (257, width): the shape embedding, then the 256 latents.</summary>
        public FunctionalTensor EncodeLatents(FunctionalTensor features)
        {
            int nq = Queries;
            var data = Lin(features, "input_proj");                                              // (rows, width)
            var query = _w["query"];                                                              // (257, width)
            var q0 = Lin(Ln(query, "ca.ln_1"), "ca.q").Reshape(new[] { nq, _heads, _hd }).Transpose(0, 1);  // (heads, 257, hd)
            var kv = Lin(Ln(data, "ca.ln_2"), "ca.kv").Reshape(new[] { -1, _heads, 2, _hd }).Permute(new[] { 2, 1, 0, 3 });
            var x = query + Lin(Attend(q0, kv.Select(0, 0), kv.Select(0, 1)).Transpose(0, 1).Reshape(new[] { nq, _width }), "ca.proj");
            x = x + Mlp(Ln(x, "ca.ln_3"), "ca");
            for (var i = 0; i < _encLayers; i++)
                x = Block(x, $"enc.{i}", nq);
            return Ln(x, "ln_post");
        }

        /// <summary>The 256 latents (rows 1.. of EncodeLatents) -> shape latents: the posterior's mean, post_kl, blocks.</summary>
        public FunctionalTensor ShapeLatents(FunctionalTensor latents)
        {
            var y = Lin(Lin(latents, "pre_kl"), "post_kl");
            for (var i = 0; i < _decLayers; i++)
                y = Block(y, $"dec.{i}", Queries - 1);
            return y;
        }

        /// <summary>process_point_feature: [cond_head_proj(shape embedding); cond_proj(latents, shape latents)].
        /// prefix: another model's projections in the same file (FastMesh's refiner: "refine.").</summary>
        public FunctionalTensor Project(FunctionalTensor lat, FunctionalTensor shape, string prefix = "")
        {
            var head = lat.Narrow(0, 0, 1);
            var latents = lat.Narrow(0, 1, Queries - 1);
            return Functional.Concat(new[]
            {
                Lin(head, prefix + "cond_head_proj"), Lin(Functional.Concat(new[] { latents, shape }, 1), prefix + "cond_proj")
            }, 0);
        }
    }

    /// <summary>
    /// MeshAnything V2's point encoder: Perceiver.EncodeLatents, ShapeLatents and MeshAnything V2's two projections
    /// -> 257 condition embeddings for the decoder (MeshPadNetworks: the same ShapeOPT decoder as MeshPad's). Input
    /// "features" (rows, 54) from PointInput.Features; output "cond" (257, 1024) and, with latents, "latents" (257,
    /// width): FastMesh's vertex encoder, whose latents its refiner also takes (FastMeshNetworks.Encoder2). Weights are
    /// graph inputs, as for MeshPad (GraphWeights).
    /// </summary>
    public static class MeshAnythingNetworks
    {
        public static MeshPadNetworks.Built Encoder(SafetensorsFile f, bool asFloat, bool latents = false)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            var p = new Perceiver(w, f);
            var features = g.AddInput(DataType.Float, new DynamicTensorShape(-1, f.MetaInt("features")), "features");
            var lat = p.EncodeLatents(features);
            var cond = p.Project(lat, p.ShapeLatents(lat.Narrow(0, 1, p.Queries - 1)));
            g.AddOutput(cond, "cond");
            if (latents)
                g.AddOutput(lat, "latents");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }
    }
}
