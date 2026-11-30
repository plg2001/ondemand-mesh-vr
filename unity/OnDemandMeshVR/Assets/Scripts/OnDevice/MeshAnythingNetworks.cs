using System;
using Unity.InferenceEngine;

namespace OnDevice
{
    /// <summary>
    /// MeshAnything V2's point encoder built with Sentis' functional API, mirroring MeshAnythingReference.encode in
    /// models/mesh_wrappers/ondevice_meshanything.py operation by operation (that reference is checked against
    /// MeshAnything V2's own code): Michelangelo's ShapeVAE-256 encoder (257 learned queries attend to the points'
    /// features, then 8 blocks and a layer norm), the mean of its KL layer, post_kl and 16 more blocks (the shape latents),
    /// and MeshAnything V2's two projections -> 257 condition embeddings for the decoder (MeshPadNetworks: the same
    /// ShapeOPT decoder as MeshPad's). Input "features" (rows, 54) from PointInput.Features; output "cond" (257, 1024).
    /// Weights are graph inputs, as for MeshPad (GraphWeights).
    /// </summary>
    public static class MeshAnythingNetworks
    {
        public static MeshPadNetworks.Built Encoder(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int width = f.MetaInt("width"), heads = f.MetaInt("heads"), hd = width / heads;
            int encLayers = f.MetaInt("enc_layers"), decLayers = f.MetaInt("dec_layers"), nq = f.Get("query").Shape[0];
            float eps = f.MetaFloat("ln_eps"), scale = 1f / (float)Math.Sqrt(hd);  // Michelangelo: hd^-1/4 on q and on k

            FunctionalTensor Lin(FunctionalTensor x, string p)
            {
                var y = Functional.MatMul(x, w[p + ".weight"]);
                return f.Has(p + ".bias") ? y + w[p + ".bias"] : y;  // ShapeVAE-256: no q/k/v biases
            }
            FunctionalTensor Ln(FunctionalTensor x, string p) => Functional.LayerNorm(x, w[p + ".weight"], w[p + ".bias"], eps);
            FunctionalTensor Attend(FunctionalTensor q, FunctionalTensor k, FunctionalTensor v) =>
                Functional.MatMul(Functional.Softmax(Functional.MatMul(q, k.Transpose(1, 2)) * scale, 2), v);
            FunctionalTensor Mlp(FunctionalTensor x, string p) => Lin(Functional.Gelu(Lin(x, p + ".fc")), p + ".out");
            FunctionalTensor Block(FunctionalTensor x, string p, int n)
            {
                // c_qkv is split per head: q, k, v of head 0, then of head 1...
                var qkv = Lin(Ln(x, p + ".ln_1"), p + ".qkv").Reshape(new[] { n, heads, 3, hd }).Permute(new[] { 2, 1, 0, 3 });
                var o = Attend(qkv.Select(0, 0), qkv.Select(0, 1), qkv.Select(0, 2)).Transpose(0, 1).Reshape(new[] { n, width });
                x = x + Lin(o, p + ".proj");
                return x + Mlp(Ln(x, p + ".ln_2"), p);
            }

            var features = g.AddInput(DataType.Float, new DynamicTensorShape(-1, f.MetaInt("features")), "features");
            var data = Lin(features, "input_proj");                                              // (rows, width)
            var query = w["query"];                                                               // (257, width)
            var q0 = Lin(Ln(query, "ca.ln_1"), "ca.q").Reshape(new[] { nq, heads, hd }).Transpose(0, 1);  // (heads, 257, hd)
            var kv = Lin(Ln(data, "ca.ln_2"), "ca.kv").Reshape(new[] { -1, heads, 2, hd }).Permute(new[] { 2, 1, 0, 3 });
            var x = query + Lin(Attend(q0, kv.Select(0, 0), kv.Select(0, 1)).Transpose(0, 1).Reshape(new[] { nq, width }), "ca.proj");
            x = x + Mlp(Ln(x, "ca.ln_3"), "ca");
            for (var i = 0; i < encLayers; i++)
                x = Block(x, $"enc.{i}", nq);
            x = Ln(x, "ln_post");
            var head = x.Narrow(0, 0, 1);                                                         // shape_embed
            var latents = x.Narrow(0, 1, nq - 1);
            var y = Lin(Lin(latents, "pre_kl"), "post_kl");                                       // the posterior's mean
            for (var i = 0; i < decLayers; i++)
                y = Block(y, $"dec.{i}", nq - 1);
            var cond = Functional.Concat(new[]
            {
                Lin(head, "cond_head_proj"), Lin(Functional.Concat(new[] { latents, y }, 1), "cond_proj")
            }, 0);
            g.AddOutput(cond, "cond");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }
    }
}
