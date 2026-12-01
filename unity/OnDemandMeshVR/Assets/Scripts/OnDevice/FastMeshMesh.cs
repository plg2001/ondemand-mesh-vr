using System;
using System.Collections.Generic;

namespace OnDevice
{
    /// <summary>
    /// FastMesh's geometry around its networks, as models/mesh_wrappers/ondevice_fastmesh.py (detokenize_vertices,
    /// triangles_of, clean_mesh; tests/test_ondevice_fastmesh.py checks them against FastMesh's and trimesh's own code):
    /// the vertices of the generated tokens, the 9-bit coordinates the face network takes, the triangles of the
    /// adjacency (every 3-clique, as FaceGen's networkx postprocess) and the clean-up trimesh applies before the server
    /// sends the mesh (merged duplicates, no degenerate or repeated faces, no unused vertices).
    /// </summary>
    public static class FastMeshMesh
    {
        public const double MergeTol = 1e-8;  // trimesh's tol.merge

        /// <summary>SingleGPT.detokenize of MeshTokens' ids (-1 = a special, skipped): a block token (&lt; 8^3) sets the
        /// block, an offset token adds a vertex; coordinate / 128 - 0.5. Returns V * 3.</summary>
        public static float[] Vertices(int[] tokens, int blockSize = 8, int offsetSize = 16)
        {
            int bs2 = blockSize * blockSize, nb = bs2 * blockSize, os2 = offsetSize * offsetSize;
            float div = blockSize * offsetSize;
            int bx = 0, by = 0, bz = 0;
            var v = new List<float>();
            foreach (var t0 in tokens)
            {
                if (t0 < 0)
                    continue;
                if (t0 < nb)
                {
                    bx = t0 / bs2 * offsetSize;
                    by = t0 % bs2 / blockSize * offsetSize;
                    bz = t0 % blockSize * offsetSize;
                    continue;
                }
                var t = t0 - nb;
                v.Add((t / os2 + bx) / div - 0.5f);
                v.Add((t % os2 / offsetSize + by) / div - 0.5f);
                v.Add((t % offsetSize + bz) / div - 0.5f);
            }
            return v.ToArray();
        }

        /// <summary>MeshGen.forward: ((v + 0.5) * 512) truncated, the face network's coordinates.</summary>
        public static int[] Coords(float[] refined, int nDiscrete)
        {
            var c = new int[refined.Length];
            for (var i = 0; i < c.Length; i++)
                c[i] = (int)((refined[i] + 0.5f) * nDiscrete);
            return c;
        }

        /// <summary>FaceGen's triangles: i &lt; j &lt; c all joined (sigmoid(logit) &gt; threshold for i &lt; j), in networkx's
        /// order (i, then j, then c ascending). logits: n * n, row i holds the pairs (i, j &gt; i).</summary>
        public static List<int> Triangles(float[] logits, int n, float threshold)
        {
            var nbrs = new List<int>[n];  // the joined j > i of each i, ascending
            var joined = new HashSet<long>();
            for (var i = 0; i < n; i++)
            {
                nbrs[i] = new List<int>();
                for (var j = i + 1; j < n; j++)
                    if (1f / (1f + (float)Math.Exp(-logits[i * n + j])) > threshold)
                    {
                        nbrs[i].Add(j);
                        joined.Add((long)i * n + j);
                    }
            }
            var faces = new List<int>();
            for (var i = 0; i < n; i++)
            {
                var a = nbrs[i];
                for (var x = 0; x < a.Count; x++)
                    for (var y = x + 1; y < a.Count; y++)
                        if (joined.Contains((long)a[x] * n + a[y]))
                        {
                            faces.Add(i);
                            faces.Add(a[x]);
                            faces.Add(a[y]);
                        }
            }
            return faces;
        }

        static long Key(float x) => (long)Math.Round(x * 1e8, MidpointRounding.ToEven);  // trimesh: (v * 1e8).round()

        /// <summary>trimesh's processing of FaceGen's mesh (Trimesh(...) merges the vertices the faces use, then
        /// nondegenerate_faces, unique_faces, remove_unreferenced_vertices), in trimesh's order. Not fix_normals: it only
        /// turns faces over, and the app draws both sides.</summary>
        public static (float[] vertices, int[] faces) Clean(float[] v, List<int> faces)
        {
            int nv = v.Length / 3, nf = faces.Count / 3;
            if (nf == 0 || nv == 0)
                return (new float[0], new int[0]);
            var referenced = new bool[nv];
            foreach (var i in faces)
                referenced[i] = true;
            var first = new Dictionary<(long, long, long), int>();
            var keep = new List<int>();
            var inverse = new int[nv];
            for (var i = 0; i < nv; i++)
            {
                if (!referenced[i])
                    continue;
                var key = (Key(v[3 * i]), Key(v[3 * i + 1]), Key(v[3 * i + 2]));
                if (!first.TryGetValue(key, out var id))
                {
                    id = keep.Count;
                    first[key] = id;
                    keep.Add(i);
                }
                inverse[i] = id;
            }
            var merged = new double[keep.Count * 3];
            for (var k = 0; k < keep.Count; k++)
                for (var a = 0; a < 3; a++)
                    merged[3 * k + a] = v[3 * keep[k] + a];
            var kept = new List<int>(faces.Count);
            var seen = new HashSet<(int, int, int)>();
            for (var f = 0; f < nf; f++)
            {
                int a = inverse[faces[3 * f]], b = inverse[faces[3 * f + 1]], c = inverse[faces[3 * f + 2]];
                if (Degenerate(merged, a, b, c))
                    continue;
                var s = Sorted(a, b, c);
                if (!seen.Add(s))
                    continue;
                kept.Add(a);
                kept.Add(b);
                kept.Add(c);
            }
            var used = new bool[keep.Count];
            foreach (var i in kept)
                used[i] = true;
            var remap = new int[keep.Count];
            var outV = new List<float>();
            for (int i = 0, n = 0; i < keep.Count; i++)
            {
                if (!used[i])
                    continue;
                remap[i] = n++;
                for (var a = 0; a < 3; a++)
                    outV.Add((float)merged[3 * i + a]);
            }
            var outF = new int[kept.Count];
            for (var i = 0; i < kept.Count; i++)
                outF[i] = remap[kept[i]];
            return (outV.ToArray(), outF);
        }

        static (int, int, int) Sorted(int a, int b, int c)
        {
            if (a > b) (a, b) = (b, a);
            if (b > c) (b, c) = (c, b);
            if (a > b) (a, b) = (b, a);
            return (a, b, c);
        }

        /// <summary>trimesh.triangles.nondegenerate: false when either height of the triangle's 2D box is &lt;= 1e-8.</summary>
        static bool Degenerate(double[] v, int a, int b, int c)
        {
            double e1x = v[3 * b] - v[3 * a], e1y = v[3 * b + 1] - v[3 * a + 1], e1z = v[3 * b + 2] - v[3 * a + 2];
            double e2x = v[3 * c] - v[3 * b], e2y = v[3 * c + 1] - v[3 * b + 1], e2z = v[3 * c + 2] - v[3 * b + 2];
            double cx = e1y * e2z - e1z * e2y, cy = e1z * e2x - e1x * e2z, cz = e1x * e2y - e1y * e2x;
            var area = Math.Sqrt(cx * cx + cy * cy + cz * cz) / 2.0;
            double bx = v[3 * c] - v[3 * a], by = v[3 * c + 1] - v[3 * a + 1], bz = v[3 * c + 2] - v[3 * a + 2];
            var la = Math.Sqrt(e1x * e1x + e1y * e1y + e1z * e1z);
            var lb = Math.Sqrt(bx * bx + by * by + bz * bz);
            var ha = la > MergeTol ? area * 2 / la : 0;
            var hb = lb > MergeTol ? area * 2 / lb : 0;
            return !(ha > MergeTol && hb > MergeTol);
        }

        /// <summary>Indexed mesh -> triangles (F * 9), as the app's other models give them.</summary>
        public static float[] Soup(float[] vertices, int[] faces)
        {
            var t = new float[faces.Length * 3];
            for (var i = 0; i < faces.Length; i++)
                for (var a = 0; a < 3; a++)
                    t[3 * i + a] = vertices[3 * faces[i] + a];
            return t;
        }
    }
}
