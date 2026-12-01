using System;
using System.Collections.Generic;
using System.Diagnostics;

namespace OnDevice
{
    /// <summary>
    /// MeshAnything V2's and FastMesh's input prepared on the headset as the edge server prepares an object's cloud
    /// (edge/reconstruction.py, ModelBackend.reconstruct), the same as models/mesh_wrappers/point_input.py, its Python
    /// twin, operation by operation (the editor's self-test compares them; tests/test_ondevice_meshanything.py checks the
    /// twin against the server's own functions):
    ///  - normals: PCA of the 30 nearest neighbours with Open3D's FastEigen3x3 (the server's directions on every point),
    ///    oriented along a minimum spanning tree of the Euclidean minimum spanning tree plus the 30-nearest-neighbour
    ///    graph weighted by 1 - |n_i . n_j|, from the highest point turned towards +z, then most normals away from the
    ///    centroid. Open3D also leaves out the neighbour edges of its Delaunay tetrahedralisation, which the headset does
    ///    not compute: the same normals on convex objects, another orientation on part of the points of the others;
    ///  - the server's 8192 rows: every point once, then the repeats of numpy's default_rng(seed).choice (NumpyRandom);
    ///  - its normalisation (bounding-box centre; MeshAnything V2: max |coordinate| 0.9995, FastMesh: longest side 1.9)
    ///    and the encoder's Fourier features (the same Michelangelo encoder in both).
    /// Coordinates are glTF's, in the object's local frame, as stored in the scene and sent to the server.
    /// </summary>
    public static class PointInput
    {
        public const int KNormals = 30, ModelPoints = 8192, NumFreqs = 8;
        public const int FeatureCount = 3 + 3 * 2 * NumFreqs + 3;  // coordinates, sin, cos, normal
        public const double NormaliseMax = 0.9995, OutputScale = 0.9995 / 0.5;

        /// <summary>How the model normalises a cloud (the package's manifest, "points"): MeshAnything V2 scales the
        /// largest |x - centre| to a value (0.9995), FastMesh the longest side of the bounding box (1.9).</summary>
        public enum Normalise { MaxAbs, Longest }

        /// <summary>A model's normalisation and the factor that maps its output back ([-0.5, 0.5] -> normalised frame).</summary>
        public readonly struct Frame
        {
            public readonly Normalise How;
            public readonly double Value, OutputScale;

            public Frame(Normalise how, double value, double outputScale)
            {
                How = how;
                Value = value;
                OutputScale = outputScale;
            }

            public static readonly Frame MeshAnything = new Frame(Normalise.MaxAbs, NormaliseMax, PointInput.OutputScale);
            public static readonly Frame FastMesh = new Frame(Normalise.Longest, 2 * 0.95, 2.0);

            /// <summary>From the manifest's "points" (MeshAnything V2's packages of 29 Nov have only normalise_max).</summary>
            public static Frame FromManifest(Newtonsoft.Json.Linq.JToken points)
            {
                if (points == null)
                    return MeshAnything;
                var how = (string)points["normalise"] == "longest" ? Normalise.Longest : Normalise.MaxAbs;
                var value = points["normalise_value"] ?? points["normalise_max"];
                var output = points["output_scale"];
                return new Frame(how, value != null ? (double)value : how == Normalise.Longest ? 1.9 : NormaliseMax,
                                 output != null ? (double)output : how == Normalise.Longest ? 2.0 : PointInput.OutputScale);
            }
        }

        public sealed class Prepared
        {
            public float[] Pc;          // Rows * 6: normalised coordinates, then the unit normal
            public int[] Index;         // the stored point of each row
            public float[] Normals;     // points * 3
            public float[] Center;      // x_model = (x - Center) * Scale
            public double Scale;
            public double NormalsMs, TotalMs;
            public int Rows => Index.Length;
        }

        /// <summary>A stored cloud (points * 3) -> the model's input, as the server: normals (estimated here unless
        /// given), 8192 rows (the same repeated points for the same seed), normalised.</summary>
        public static Prepared Prepare(float[] xyz, ulong seed, float[] normals = null, int target = ModelPoints,
                                       int k = KNormals, Frame? frame = null)
        {
            var clock = Stopwatch.StartNew();
            normals ??= EstimateNormals(xyz, k);
            var normalsMs = clock.Elapsed.TotalMilliseconds;
            var index = ResampleIndex(xyz.Length / 3, target, seed);
            var (center, scale) = Normalisation(xyz, frame ?? Frame.MeshAnything);
            var s = (float)scale;  // numpy: the float64 scale is used as float32 by the float32 array
            var pc = new float[index.Length * 6];
            for (var r = 0; r < index.Length; r++)
            {
                var i = index[r];
                for (var a = 0; a < 3; a++)
                {
                    pc[r * 6 + a] = (xyz[i * 3 + a] - center[a]) * s;
                    pc[r * 6 + 3 + a] = normals[i * 3 + a];
                }
            }
            return new Prepared
            {
                Pc = pc, Index = index, Normals = normals, Center = center, Scale = scale, NormalsMs = normalsMs,
                TotalMs = clock.Elapsed.TotalMilliseconds
            };
        }

        /// <summary>normalizer_meshanything: the bounding box's centre (float32) and 0.9995 / max |x - centre|;
        /// normalizer_fastmesh: the same centre and 1.9 / the longest side (hi - lo in float32). numpy divides in float64.
        /// The repeated rows do not change the box: computed on the stored points.</summary>
        public static (float[] center, double scale) Normalisation(float[] xyz) => Normalisation(xyz, Frame.MeshAnything);

        public static (float[] center, double scale) Normalisation(float[] xyz, Frame frame)
        {
            var lo = new[] { float.MaxValue, float.MaxValue, float.MaxValue };
            var hi = new[] { float.MinValue, float.MinValue, float.MinValue };
            for (var i = 0; i < xyz.Length; i++)
            {
                lo[i % 3] = Math.Min(lo[i % 3], xyz[i]);
                hi[i % 3] = Math.Max(hi[i % 3], xyz[i]);
            }
            var c = new float[3];
            for (var a = 0; a < 3; a++)
                c[a] = (lo[a] + hi[a]) / 2f;
            if (frame.How == Normalise.Longest)
            {
                var side = Math.Max(hi[0] - lo[0], Math.Max(hi[1] - lo[1], hi[2] - lo[2]));
                return (c, frame.Value / side);
            }
            var m = 0f;
            for (var i = 0; i < xyz.Length; i++)
                m = Math.Max(m, Math.Abs(xyz[i] - c[i % 3]));
            return (c, frame.Value / m);
        }

        /// <summary>pointcloud.resample for at most `target` points ("repeat"): every point once, then the server's
        /// random repeats (numpy's default_rng(seed).choice(n, target - n)).</summary>
        public static int[] ResampleIndex(int n, int target, ulong seed)
        {
            if (n > target)
                throw new NotSupportedException($"{n} points: more than the model's {target} (the headset only repeats points)");
            var idx = new int[target];
            for (var i = 0; i < n; i++)
                idx[i] = i;
            if (n < target)
            {
                var rng = new NumpyRandom(seed);
                for (var i = n; i < target; i++)
                    idx[i] = (int)rng.Bounded((uint)n);
            }
            return idx;
        }

        /// <summary>Michelangelo's FourierEmbedder(8, include_pi false) of the normalised coordinates (the coordinates,
        /// then sin and cos of each coordinate times 2^0..2^7), then the normal: Rows * 54.</summary>
        public static float[] Features(float[] pc, int rows)
        {
            var f = new float[rows * FeatureCount];
            for (var r = 0; r < rows; r++)
            {
                var o = r * FeatureCount;
                for (var a = 0; a < 3; a++)
                {
                    var x = pc[r * 6 + a];
                    f[o + a] = x;
                    f[o + 3 + 6 * NumFreqs + a] = pc[r * 6 + 3 + a];
                    for (var q = 0; q < NumFreqs; q++)
                    {
                        var e = x * (float)(1 << q);  // exact: a power of two
                        f[o + 3 + a * NumFreqs + q] = (float)Math.Sin(e);
                        f[o + 3 + 3 * NumFreqs + a * NumFreqs + q] = (float)Math.Cos(e);
                    }
                }
            }
            return f;
        }

        /// <summary>The model's vertices or triangles ([-0.5, 0.5], x y z in turn) in the object's frame, as the server
        /// maps its mesh: v * output scale (MeshAnything V2 0.9995 / 0.5, FastMesh 2), then the inverse normalisation
        /// (Normalizer.invert), in double.</summary>
        public static float[] ToObject(float[] tri, float[] center, double scale, double outputScale = OutputScale)
        {
            var r = new float[tri.Length];
            for (var i = 0; i < tri.Length; i++)
                r[i] = (float)(tri[i] * outputScale / scale + center[i % 3]);
            return r;
        }

        // ------------------------------------------------------------------ normals
        /// <summary>The normals of a cloud (points * 3, glTF frame), unit length, as point_input.estimate_normals.</summary>
        public static float[] EstimateNormals(float[] xyz, int k = KNormals)
        {
            var n = xyz.Length / 3;
            k = Math.Max(3, Math.Min(k, n - 1));
            var p = new double[n * 3];
            for (var i = 0; i < p.Length; i++)
                p[i] = xyz[i];
            var nb = Knn(p, n, k);
            var nrm = new double[n * 3];
            for (var i = 0; i < n; i++)
            {
                var v = FastEigen3x3(Covariance(p, nb, i * k, k));
                if (v.x == 0 && v.y == 0 && v.z == 0)
                    v = (0, 0, 1);  // Open3D: a neighbourhood without a normal gets (0, 0, 1)
                nrm[i * 3] = v.x;
                nrm[i * 3 + 1] = v.y;
                nrm[i * 3 + 2] = v.z;
            }
            Orient(p, nrm, nb, n, k);
            // pointcloud.estimate_normals: most normals point away from the centroid (a closed object)
            double cx = 0, cy = 0, cz = 0;
            for (var i = 0; i < n; i++)
            {
                cx += p[i * 3];
                cy += p[i * 3 + 1];
                cz += p[i * 3 + 2];
            }
            cx /= n;
            cy /= n;
            cz /= n;
            var outward = 0;
            for (var i = 0; i < n; i++)
                if (nrm[i * 3] * (p[i * 3] - cx) + nrm[i * 3 + 1] * (p[i * 3 + 1] - cy) + nrm[i * 3 + 2] * (p[i * 3 + 2] - cz) > 0)
                    outward++;
            var sign = outward * 2 < n ? -1.0 : 1.0;
            // float32, then unit length in float32 (pointcloud.unit)
            var r = new float[n * 3];
            for (var i = 0; i < n; i++)
            {
                float x = (float)(sign * nrm[i * 3]), y = (float)(sign * nrm[i * 3 + 1]), z = (float)(sign * nrm[i * 3 + 2]);
                var s = x * x;
                s += y * y;
                s += z * z;
                var len = (float)Math.Sqrt(s);
                if (len < 1e-12f)
                {
                    r[i * 3 + 1] = 1f;
                    continue;
                }
                r[i * 3] = x / len;
                r[i * 3 + 1] = y / len;
                r[i * 3 + 2] = z / len;
            }
            return r;
        }

        /// <summary>The k nearest points of every point, itself first, nearest first, ties to the lower index (numpy's
        /// stable argsort of the squared distances): n * k indices.</summary>
        static int[] Knn(double[] p, int n, int k)
        {
            var nb = new int[n * k];
            var bestD = new double[k];
            var bestJ = new int[k];
            for (var i = 0; i < n; i++)
            {
                double xi = p[i * 3], yi = p[i * 3 + 1], zi = p[i * 3 + 2];
                var count = 0;
                for (var j = 0; j < n; j++)
                {
                    double dx = xi - p[j * 3], dy = yi - p[j * 3 + 1], dz = zi - p[j * 3 + 2];
                    var d = dx * dx + dy * dy + dz * dz;
                    if (count == k && d >= bestD[k - 1])
                        continue;
                    var pos = count < k ? count++ : k - 1;
                    while (pos > 0 && bestD[pos - 1] > d)
                    {
                        bestD[pos] = bestD[pos - 1];
                        bestJ[pos] = bestJ[pos - 1];
                        pos--;
                    }
                    bestD[pos] = d;
                    bestJ[pos] = j;
                }
                Array.Copy(bestJ, 0, nb, i * k, k);
            }
            return nb;
        }

        /// <summary>Open3D's ComputeCovariance from the cumulants, in the neighbours' order: (c00, c01, c02, c11, c12, c22).</summary>
        static double[] Covariance(double[] p, int[] nb, int offset, int k)
        {
            var s = new double[9];
            for (var t = 0; t < k; t++)
            {
                var j = nb[offset + t];
                double x = p[j * 3], y = p[j * 3 + 1], z = p[j * 3 + 2];
                s[0] += x;
                s[1] += y;
                s[2] += z;
                s[3] += x * x;
                s[4] += x * y;
                s[5] += x * z;
                s[6] += y * y;
                s[7] += y * z;
                s[8] += z * z;
            }
            double count = k;
            for (var t = 0; t < 9; t++)
                s[t] /= count;
            return new[]
            {
                s[3] - s[0] * s[0], s[4] - s[0] * s[1], s[5] - s[0] * s[2],
                s[6] - s[1] * s[1], s[7] - s[1] * s[2], s[8] - s[2] * s[2]
            };
        }

        static double Dot((double x, double y, double z) a, (double x, double y, double z) b) => a.x * b.x + a.y * b.y + a.z * b.z;

        static (double x, double y, double z) Cross((double x, double y, double z) a, (double x, double y, double z) b) =>
            (a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);

        static (double x, double y, double z) Eigenvector0(double a00, double a01, double a02, double a11, double a12,
                                                            double a22, double eval0)
        {
            var r0 = (a00 - eval0, a01, a02);
            var r1 = (a01, a11 - eval0, a12);
            var r2 = (a02, a12, a22 - eval0);
            var c = new[] { Cross(r0, r1), Cross(r0, r2), Cross(r1, r2) };
            var d = new[] { Dot(c[0], c[0]), Dot(c[1], c[1]), Dot(c[2], c[2]) };
            var imax = 0;
            if (d[1] > d[imax])
                imax = 1;
            if (d[2] > d[imax])
                imax = 2;
            var s = Math.Sqrt(d[imax]);
            return (c[imax].x / s, c[imax].y / s, c[imax].z / s);
        }

        static (double x, double y, double z) Eigenvector1(double a00, double a01, double a02, double a11, double a12,
                                                            double a22, (double x, double y, double z) e0, double eval1)
        {
            (double x, double y, double z) u;
            if (Math.Abs(e0.x) > Math.Abs(e0.y))
            {
                var inv = 1 / Math.Sqrt(e0.x * e0.x + e0.z * e0.z);
                u = (-e0.z * inv, 0.0, e0.x * inv);
            }
            else
            {
                var inv = 1 / Math.Sqrt(e0.y * e0.y + e0.z * e0.z);
                u = (0.0, e0.z * inv, -e0.y * inv);
            }
            var v = Cross(e0, u);
            var au = (a00 * u.x + a01 * u.y + a02 * u.z, a01 * u.x + a11 * u.y + a12 * u.z, a02 * u.x + a12 * u.y + a22 * u.z);
            var av = (a00 * v.x + a01 * v.y + a02 * v.z, a01 * v.x + a11 * v.y + a12 * v.z, a02 * v.x + a12 * v.y + a22 * v.z);
            var m00 = u.x * au.Item1 + u.y * au.Item2 + u.z * au.Item3 - eval1;
            var m01 = u.x * av.Item1 + u.y * av.Item2 + u.z * av.Item3;
            var m11 = v.x * av.Item1 + v.y * av.Item2 + v.z * av.Item3 - eval1;
            if (Math.Abs(m00) >= Math.Abs(m11))
            {
                if (Math.Max(Math.Abs(m00), Math.Abs(m01)) > 0)
                {
                    if (Math.Abs(m00) >= Math.Abs(m01))
                    {
                        m01 /= m00;
                        m00 = 1 / Math.Sqrt(1 + m01 * m01);
                        m01 *= m00;
                    }
                    else
                    {
                        m00 /= m01;
                        m01 = 1 / Math.Sqrt(1 + m00 * m00);
                        m00 *= m01;
                    }
                    return (m01 * u.x - m00 * v.x, m01 * u.y - m00 * v.y, m01 * u.z - m00 * v.z);
                }
                return u;
            }
            if (Math.Max(Math.Abs(m11), Math.Abs(m01)) > 0)
            {
                if (Math.Abs(m11) >= Math.Abs(m01))
                {
                    m01 /= m11;
                    m11 = 1 / Math.Sqrt(1 + m01 * m01);
                    m01 *= m11;
                }
                else
                {
                    m11 /= m01;
                    m01 = 1 / Math.Sqrt(1 + m11 * m11);
                    m11 *= m01;
                }
                return (m11 * u.x - m01 * v.x, m11 * u.y - m01 * v.y, m11 * u.z - m01 * v.z);
            }
            return u;
        }

        /// <summary>Open3D's FastEigen3x3 (Geometric Tools' robust symmetric 3x3 solver): the eigenvector of the smallest
        /// eigenvalue; (0, 0, 0) for a zero matrix.</summary>
        static (double x, double y, double z) FastEigen3x3(double[] cov)
        {
            double c00 = cov[0], c01 = cov[1], c02 = cov[2], c11 = cov[3], c12 = cov[4], c22 = cov[5];
            var maxCoeff = Math.Max(Math.Max(Math.Max(c00, c01), Math.Max(c02, c11)), Math.Max(c12, c22));
            if (maxCoeff == 0)
                return (0, 0, 0);
            double a00 = c00 / maxCoeff, a01 = c01 / maxCoeff, a02 = c02 / maxCoeff;
            double a11 = c11 / maxCoeff, a12 = c12 / maxCoeff, a22 = c22 / maxCoeff;
            var norm = a01 * a01 + a02 * a02 + a12 * a12;
            if (norm > 0)
            {
                var q = (a00 + a11 + a22) / 3;
                double b00 = a00 - q, b11 = a11 - q, b22 = a22 - q;
                var p = Math.Sqrt((b00 * b00 + b11 * b11 + b22 * b22 + norm * 2) / 6);
                var d00 = b11 * b22 - a12 * a12;
                var d01 = a01 * b22 - a12 * a02;
                var d02 = a01 * a12 - b11 * a02;
                var det = (b00 * d00 - a01 * d01 + a02 * d02) / (p * p * p);
                var halfDet = Math.Min(Math.Max(det * 0.5, -1.0), 1.0);
                var angle = Math.Acos(halfDet) / 3.0;
                const double twoThirdsPi = 2.09439510239319549;
                var beta2 = Math.Cos(angle) * 2;
                var beta0 = Math.Cos(angle + twoThirdsPi) * 2;
                var beta1 = -(beta0 + beta2);
                double ev0 = q + p * beta0, ev1 = q + p * beta1, ev2 = q + p * beta2;
                if (halfDet >= 0)
                {
                    var e2 = Eigenvector0(a00, a01, a02, a11, a12, a22, ev2);
                    if (ev2 < ev0 && ev2 < ev1)
                        return e2;
                    var e1 = Eigenvector1(a00, a01, a02, a11, a12, a22, e2, ev1);
                    if (ev1 < ev0 && ev1 < ev2)
                        return e1;
                    return Cross(e1, e2);
                }
                var e0 = Eigenvector0(a00, a01, a02, a11, a12, a22, ev0);
                if (ev0 < ev1 && ev0 < ev2)
                    return e0;
                var f1 = Eigenvector1(a00, a01, a02, a11, a12, a22, e0, ev1);
                if (ev1 < ev0 && ev1 < ev2)
                    return f1;
                return Cross(e0, f1);
            }
            if (a00 < a11 && a00 < a22)
                return (1, 0, 0);
            if (a11 < a00 && a11 < a22)
                return (0, 1, 0);
            return (0, 0, 1);
        }

        struct Edge
        {
            public int I, J;
            public double W;
        }

        /// <summary>OrientNormalsConsistentTangentPlane(k) (Hoppe et al.; Open3D's, without its Delaunay edges left
        /// out): flips normals so that neighbours agree.</summary>
        static void Orient(double[] p, double[] nrm, int[] nb, int n, int k)
        {
            double Weight(int a, int b) =>
                1.0 - Math.Abs(nrm[a * 3] * nrm[b * 3] + nrm[a * 3 + 1] * nrm[b * 3 + 1] + nrm[a * 3 + 2] * nrm[b * 3 + 2]);

            var edges = new List<Edge>(n * k);
            var seen = new HashSet<long>();
            foreach (var e in EuclideanMst(p, n))
            {
                edges.Add(new Edge { I = e.I, J = e.J, W = Weight(e.I, e.J) });
                seen.Add((long)e.I * n + e.J);
            }
            for (var i = 0; i < n; i++)
                for (var t = 1; t < k; t++)
                {
                    var j = nb[i * k + t];
                    if (j == i)
                        continue;
                    var key = (long)Math.Min(i, j) * n + Math.Max(i, j);
                    if (seen.Add(key))
                        edges.Add(new Edge { I = i, J = j, W = Weight(i, j) });
                }
            var order = new int[edges.Count];
            for (var e = 0; e < order.Length; e++)
                order[e] = e;
            Array.Sort(order, (a, b) => edges[a].W < edges[b].W ? -1 : edges[a].W > edges[b].W ? 1 : a.CompareTo(b));  // stable
            var parent = new int[n];
            var size = new int[n];
            for (var i = 0; i < n; i++)
            {
                parent[i] = i;
                size[i] = 1;
            }
            int Find(int x)
            {
                var root = x;
                while (parent[root] != root)
                    root = parent[root];
                while (parent[x] != root)
                {
                    var next = parent[x];
                    parent[x] = root;
                    x = next;
                }
                return root;
            }
            var tree = new List<int>[n];
            for (var i = 0; i < n; i++)
                tree[i] = new List<int>(4);
            foreach (var e in order)
            {
                int a = Find(edges[e].I), b = Find(edges[e].J);
                if (a == b)
                    continue;
                if (size[a] < size[b])
                    (a, b) = (b, a);
                parent[b] = a;
                size[a] += size[b];
                tree[edges[e].I].Add(edges[e].J);
                tree[edges[e].J].Add(edges[e].I);
            }
            var top = 0;  // the first of the highest points (largest z), its normal towards +z
            for (var i = 1; i < n; i++)
                if (p[i * 3 + 2] > p[top * 3 + 2])
                    top = i;
            if (nrm[top * 3 + 2] < 0)
                Flip(nrm, top);
            var visited = new bool[n];
            var queue = new List<int>(n) { top };
            for (var head = 0; head < queue.Count; head++)
            {
                var v = queue[head];
                visited[v] = true;
                foreach (var u in tree[v])
                {
                    if (visited[u])
                        continue;
                    queue.Add(u);
                    if (nrm[v * 3] * nrm[u * 3] + nrm[v * 3 + 1] * nrm[u * 3 + 1] + nrm[v * 3 + 2] * nrm[u * 3 + 2] < 0)
                        Flip(nrm, u);
                }
            }
        }

        static void Flip(double[] nrm, int i)
        {
            nrm[i * 3] = -nrm[i * 3];
            nrm[i * 3 + 1] = -nrm[i * 3 + 1];
            nrm[i * 3 + 2] = -nrm[i * 3 + 2];
        }

        struct MstEdge
        {
            public int I, J;
            public double D;
        }

        /// <summary>Prim's minimum spanning tree of the complete graph (squared distances), its edges (I &lt; J) in the
        /// order Kruskal would add them: ascending distance, ties by (I, J).</summary>
        static List<MstEdge> EuclideanMst(double[] p, int n)
        {
            var best = new double[n];
            var from = new int[n];
            var done = new bool[n];
            for (var i = 0; i < n; i++)
            {
                double dx = p[i * 3] - p[0], dy = p[i * 3 + 1] - p[1], dz = p[i * 3 + 2] - p[2];
                best[i] = dx * dx + dy * dy + dz * dz;
            }
            done[0] = true;
            var edges = new List<MstEdge>(n - 1);
            for (var step = 1; step < n; step++)
            {
                var j = -1;
                for (var i = 0; i < n; i++)
                    if (!done[i] && (j < 0 || best[i] < best[j]))
                        j = i;
                var f = from[j];
                edges.Add(new MstEdge { I = Math.Min(f, j), J = Math.Max(f, j), D = best[j] });
                done[j] = true;
                double xj = p[j * 3], yj = p[j * 3 + 1], zj = p[j * 3 + 2];
                for (var i = 0; i < n; i++)
                {
                    if (done[i])
                        continue;
                    double dx = p[i * 3] - xj, dy = p[i * 3 + 1] - yj, dz = p[i * 3 + 2] - zj;
                    var d = dx * dx + dy * dy + dz * dz;
                    if (d < best[i])
                    {
                        best[i] = d;
                        from[i] = j;
                    }
                }
            }
            edges.Sort((a, b) => a.D < b.D ? -1 : a.D > b.D ? 1 : a.I != b.I ? a.I.CompareTo(b.I) : a.J.CompareTo(b.J));
            return edges;
        }
    }

    /// <summary>
    /// numpy.random.default_rng(seed) as pointcloud.resample uses it: SeedSequence -> PCG64 (128-bit LCG, XSL-RR
    /// output), integers(0, n) by Lemire's method on the buffered 32-bit halves of each 64-bit output. The same as
    /// point_input.NumpyRandom, which tests/test_ondevice_meshanything.py checks against numpy itself.
    /// </summary>
    public sealed class NumpyRandom
    {
        const uint InitA = 0x43B0D7E5, MultA = 0x931E8875, InitB = 0x8B51F9DD, MultB = 0x58F38DED;
        const uint MixMultL = 0xCA01F9DD, MixMultR = 0x4973F715;
        const ulong MulHi = 0x2360ED051FC65DA4UL, MulLo = 0x4385DF649FCCF645UL;

        ulong _hi, _lo;
        readonly ulong _incHi, _incLo;
        uint _half;
        bool _hasHalf;

        public NumpyRandom(ulong seed)
        {
            var w = SeedSequenceWords(seed);
            _incHi = (w[2] << 1) | (w[3] >> 63);  // inc = (initseq << 1) | 1, initseq = w2:w3
            _incLo = (w[3] << 1) | 1UL;
            Step();
            unchecked
            {
                var lo = _lo + w[1];  // state += initstate (w0:w1)
                _hi = _hi + w[0] + (lo < _lo ? 1UL : 0UL);
                _lo = lo;
            }
            Step();
        }

        /// <summary>SeedSequence(seed).generate_state(4, uint64): pool of 4 words, no spawn key.</summary>
        static ulong[] SeedSequenceWords(ulong seed)
        {
            var entropy = new List<uint>();
            if (seed == 0)
                entropy.Add(0);
            for (var s = seed; s > 0; s >>= 32)
                entropy.Add((uint)s);
            var hashConst = InitA;
            uint HashMix(uint value)
            {
                unchecked
                {
                    value ^= hashConst;
                    hashConst *= MultA;
                    value *= hashConst;
                    return value ^ (value >> 16);
                }
            }
            uint Mix(uint x, uint y)
            {
                unchecked
                {
                    var r = MixMultL * x - MixMultR * y;
                    return r ^ (r >> 16);
                }
            }
            var pool = new uint[4];
            for (var i = 0; i < 4; i++)
                pool[i] = HashMix(i < entropy.Count ? entropy[i] : 0);
            for (var src = 0; src < 4; src++)
                for (var dst = 0; dst < 4; dst++)
                    if (src != dst)
                        pool[dst] = Mix(pool[dst], HashMix(pool[src]));
            for (var src = 4; src < entropy.Count; src++)
                for (var dst = 0; dst < 4; dst++)
                    pool[dst] = Mix(pool[dst], HashMix(entropy[src]));
            var hc = InitB;
            var words = new uint[8];
            for (var i = 0; i < 8; i++)
                unchecked
                {
                    var v = pool[i % 4] ^ hc;
                    hc *= MultB;
                    v *= hc;
                    words[i] = v ^ (v >> 16);
                }
            var r64 = new ulong[4];
            for (var i = 0; i < 4; i++)
                r64[i] = words[2 * i] | ((ulong)words[2 * i + 1] << 32);
            return r64;
        }

        static void MulFull(ulong a, ulong b, out ulong hi, out ulong lo)
        {
            unchecked
            {
                ulong aL = (uint)a, aH = a >> 32, bL = (uint)b, bH = b >> 32;
                ulong ll = aL * bL, lh = aL * bH, hl = aH * bL, hh = aH * bH;
                var mid = (ll >> 32) + (uint)lh + (uint)hl;
                lo = (mid << 32) | (uint)ll;
                hi = hh + (lh >> 32) + (hl >> 32) + (mid >> 32);
            }
        }

        void Step()  // state = state * multiplier + inc (mod 2^128)
        {
            unchecked
            {
                MulFull(_lo, MulLo, out var hi, out var lo);
                hi += _hi * MulLo + _lo * MulHi;
                var sum = lo + _incLo;
                hi += _incHi + (sum < lo ? 1UL : 0UL);
                _hi = hi;
                _lo = sum;
            }
        }

        public ulong NextU64()
        {
            Step();
            var x = _hi ^ _lo;
            var rot = (int)(_hi >> 58);
            return (x >> rot) | (x << ((64 - rot) & 63));
        }

        public uint NextU32()
        {
            if (_hasHalf)
            {
                _hasHalf = false;
                return _half;
            }
            var x = NextU64();
            _half = (uint)(x >> 32);
            _hasHalf = true;
            return (uint)x;
        }

        /// <summary>An integer in [0, high), high &gt; 0: numpy's buffered_bounded_lemire_uint32.</summary>
        public uint Bounded(uint high)
        {
            var m = (ulong)NextU32() * high;
            var leftover = (uint)m;
            if (leftover < high)
            {
                var threshold = (uint.MaxValue - (high - 1)) % high;
                while (leftover < threshold)
                {
                    m = (ulong)NextU32() * high;
                    leftover = (uint)m;
                }
            }
            return (uint)(m >> 32);
        }
    }
}
