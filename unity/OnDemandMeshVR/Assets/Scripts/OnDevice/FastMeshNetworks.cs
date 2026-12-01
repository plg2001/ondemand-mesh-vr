using System;
using Unity.InferenceEngine;

namespace OnDevice
{
    /// <summary>
    /// FastMesh's networks besides its vertex decoder (that is MeshPadNetworks.Prefill / Step: the same ShapeOPT, with
    /// FastMesh's block embedding and clamped positions), built with Sentis' functional API, mirroring
    /// FastMeshReference in models/mesh_wrappers/ondevice_fastmesh.py operation by operation (that reference is checked
    /// against FastMesh's own code):
    ///  - Encoder2: the second Michelangelo encoder (the refiner's and the face network's, the same weights): the
    ///    refiner's condition from the vertex encoder's latents, the face network's from the points;
    ///  - Refine: VertRefine, a bidirectional transformer that moves every vertex inside its 1/128 cell;
    ///  - FaceNet: FaceGen's transformer on the vertices -> two unit feature sets per vertex;
    ///  - FacePairs: the pair logits of a block of rows against every vertex (FaceGen's distance features and MLP),
    ///    a block at a time so the (rows, vertices, 32, 3) differences stay small.
    /// The AdaLN blocks have no layer-norm weights, one qkv matrix with bias [q, 0, v] and the scale 0.25 / sqrt(hd).
    /// </summary>
    public static class FastMeshNetworks
    {
        /// <summary>Inputs "features" (rows, 54) and "latents" (257, width): the vertex encoder's latents
        /// (MeshAnythingNetworks.Encoder with latents). Outputs "refine_cond" (257, refine width), "face_cond" (257, face width).</summary>
        public static MeshPadNetworks.Built Encoder2(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            var p = new Perceiver(w, f);
            var features = g.AddInput(DataType.Float, new DynamicTensorShape(-1, f.MetaInt("features")), "features");
            var latV = g.AddInput(DataType.Float, new TensorShape(p.Queries, f.MetaInt("width")), "latents");
            // VertRefine.process_point_feature of VertGen's latents: its own encoder's shape latents, its projections
            g.AddOutput(p.Project(latV, p.ShapeLatents(latV.Narrow(0, 1, p.Queries - 1)), "refine."), "refine_cond");
            var lat = p.EncodeLatents(features);
            g.AddOutput(p.Project(lat, p.ShapeLatents(lat.Narrow(0, 1, p.Queries - 1))), "face_cond");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }

        static float[] Fill(int n, float v)
        {
            var a = new float[n];
            for (var i = 0; i < n; i++)
                a[i] = v;
            return a;
        }

        /// <summary>The AdaLNSelfAttn blocks (no affine layer norms, bidirectional attention) on x (n, width).</summary>
        static FunctionalTensor Blocks(GraphWeights w, SafetensorsFile f, FunctionalTensor x)
        {
            int width = f.MetaInt("width"), heads = f.MetaInt("heads"), hd = width / heads, layers = f.MetaInt("layers");
            float eps = f.MetaFloat("ln_eps"), scale = f.MetaFloat("attn_scale");
            var ones = Functional.Constant(new TensorShape(width), Fill(width, 1f));
            var zeros = Functional.Constant(new TensorShape(width), new float[width]);
            for (var i = 0; i < layers; i++)
            {
                var p = $"blk.{i}.";
                var a = Functional.LayerNorm(x, ones, zeros, eps);
                var qkv = (Functional.MatMul(a, w[p + "qkv.weight"]) + w[p + "qkv.bias"])
                    .Reshape(new[] { -1, 3, heads, hd }).Permute(new[] { 1, 2, 0, 3 });           // (3, heads, n, hd)
                var att = Functional.Softmax(Functional.MatMul(qkv.Select(0, 0), qkv.Select(0, 1).Transpose(1, 2)) * scale, 2);
                var o = Functional.MatMul(att, qkv.Select(0, 2)).Transpose(0, 1).Reshape(new[] { -1, width });
                x = x + Functional.MatMul(o, w[p + "proj.weight"]) + w[p + "proj.bias"];
                a = Functional.LayerNorm(x, ones, zeros, eps);
                var m = Functional.Gelu(Functional.MatMul(a, w[p + "fc1.weight"]) + w[p + "fc1.bias"]);
                x = x + Functional.MatMul(m, w[p + "fc2.weight"]) + w[p + "fc2.bias"];
            }
            return x;
        }

        /// <summary>Inputs "vertices" (V, 3) in [-0.5, 0.5) and "refine_cond" (257, width). Output "refined" (V, 3): each
        /// vertex plus clamp(offset, 0, 1) / 128 (VertRefine.refine_vertices).</summary>
        public static MeshPadNetworks.Built Refine(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int width = f.MetaInt("width"), condLength = f.MetaInt("cond_length");
            var vertices = g.AddInput(DataType.Float, new DynamicTensorShape(-1, 3), "vertices");
            var cond = g.AddInput(DataType.Float, new TensorShape(condLength, width), "refine_cond");
            var proj = Functional.MatMul(vertices, w["pe.basis"]);                                 // PointEmbed: (V, 24)
            var emb = Functional.MatMul(Functional.Concat(new[] { Functional.Sin(proj), Functional.Cos(proj), vertices }, 1),
                                        w["pe.mlp.weight"]) + w["pe.mlp.bias"];
            var h = Blocks(w, f, Functional.Concat(new[] { cond, emb }, 0))[condLength..];
            var offset = Functional.Clamp(Functional.MatMul(h, w["offset_head.weight"]) + w["offset_head.bias"], 0f, 1f)
                         / (float)f.MetaInt("offset_div");
            g.AddOutput(vertices + offset, "refined");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }

        /// <summary>Inputs "coords" (V, 3) int: the refined vertices as 9-bit coordinates ((v + 0.5) * 512, MeshGen),
        /// and "face_cond" (257, width). Outputs "h1", "h2" (V, last_dim, 3): FaceGen's last head split in two, each
        /// triple divided by its length (+ 1e-6).</summary>
        public static MeshPadNetworks.Built FaceNet(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            int width = f.MetaInt("width"), condLength = f.MetaInt("cond_length"), last = f.MetaInt("last_dim");
            var coords = g.AddInput(DataType.Int, new DynamicTensorShape(-1, 3), "coords");
            var cond = g.AddInput(DataType.Float, new TensorShape(condLength, width), "face_cond");
            var third = width / 3;
            var emb = w["coord_embed"].IndexSelect(0, coords.Reshape(new[] { -1 })).Reshape(new[] { -1, 3, third })
                      + w["xyz_embed"].Narrow(0, 0, 3);                                            // x, y, z rows
            emb = Functional.MatMul(emb.Reshape(new[] { -1, width }), w["vert_proj.weight"]) + w["vert_proj.bias"];
            var h = Blocks(w, f, Functional.Concat(new[] { cond, emb }, 0))[condLength..];
            h = Functional.MatMul(h, w["last_head.weight"]).Reshape(new[] { -1, last, 6 });
            FunctionalTensor Unit(FunctionalTensor x) => x / (Functional.Sqrt(Functional.ReduceSumSquare(x, 2, true)) + 1e-6f);
            g.AddOutput(Unit(h.Narrow(2, 0, 3)), "h1");
            g.AddOutput(Unit(h.Narrow(2, 3, 3)), "h2");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }

        /// <summary>Inputs "h1_rows", "h2_rows" (R, last, 3): a block of vertices; "h1", "h2" (V, last, 3): all of them.
        /// Output "logits" (R, V): FaceGen's refine_layer on |h1_j - h1_i|^2 - |h2_j - h2_i|^2 (per channel); joined
        /// when sigmoid(logit) &gt; the threshold.</summary>
        public static MeshPadNetworks.Built FacePairs(SafetensorsFile f, bool asFloat)
        {
            var g = new FunctionalGraph();
            var w = new GraphWeights(g, f, asFloat);
            var last = f.MetaInt("last_dim");
            var h1Rows = g.AddInput(DataType.Float, new DynamicTensorShape(-1, last, 3), "h1_rows");
            var h2Rows = g.AddInput(DataType.Float, new DynamicTensorShape(-1, last, 3), "h2_rows");
            var h1 = g.AddInput(DataType.Float, new DynamicTensorShape(-1, last, 3), "h1");
            var h2 = g.AddInput(DataType.Float, new DynamicTensorShape(-1, last, 3), "h2");
            var d1 = Functional.ReduceSumSquare(h1.Unsqueeze(0) - h1Rows.Unsqueeze(1), 3);         // (R, V, last)
            var d2 = Functional.ReduceSumSquare(h2.Unsqueeze(0) - h2Rows.Unsqueeze(1), 3);
            var x = Functional.Gelu(Functional.MatMul(d1 - d2, w["pair0.weight"]) + w["pair0.bias"]);
            g.AddOutput(Functional.MatMul(x, w["pair2.weight"]).Squeeze(new[] { 2 }), "logits");
            return new MeshPadNetworks.Built { Model = g.Compile(), Weights = w };
        }
    }
}
