using System;
using System.Collections.Generic;

namespace OnDevice
{
    /// <summary>
    /// The CPU side of MeshPad's generation, the same as models/mesh_wrappers/ondevice.py (tests/test_ondevice.py
    /// checks that one against MeshPad's code): sampling with transformers' warpers, the face-id state machine, the
    /// post-processing of the generated ids and loop_detokenize.
    /// </summary>
    public static class MeshPadSampling
    {
        public const int Bos = 0, Eos = 1, Pad = 2, NDiscrete = 128, Sep = NDiscrete + 3, Vocab = NDiscrete + 4;
        public const int MaxTriangles = 1600;  // n_max_triangles of MeshPad's args.yaml (size of the detokenize buffer)

        public static bool IsSpecial(int token) => token == Bos || token == Eos || token == Pad || token == Sep;

        /// <summary>How many decoder passes gave these tokens, hence how many random numbers a sampled generation drew for
        /// them: with the speculator an x brings its y and z, a special token comes alone.</summary>
        public static int PassesOf(IReadOnlyList<int> tokens, bool speculator = true)
        {
            var passes = 0;
            for (var at = 0; at < tokens.Count; passes++)
                at += speculator && !IsSpecial(tokens[at]) ? 3 : 1;
            return passes;
        }

        /// <summary>SplitMix64: a seed gives the same draws here and in Python.</summary>
        public sealed class SplitMix64
        {
            ulong _state;
            public SplitMix64(ulong seed) => _state = seed;

            /// <summary>As if so many numbers had been drawn already.</summary>
            public void Skip(int draws)
            {
                unchecked
                {
                    _state += (ulong)draws * 0x9E3779B97F4A7C15UL;
                }
            }

            public ulong Next()
            {
                unchecked
                {
                    _state += 0x9E3779B97F4A7C15UL;
                    var z = _state;
                    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
                    z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
                    return z ^ (z >> 31);
                }
            }

            public double Uniform() => (Next() >> 11) * (1.0 / (1UL << 53));
        }

        /// <summary>Temperature, top-k (ties with the k-th kept), top-p (ascending order, the tail whose cumulative
        /// mass is &lt;= 1 - top_p removed, the most likely kept), softmax; in double, as the Python reference.</summary>
        public static double[] SamplingProbs(float[] logits, int topK, double topP, double temperature)
        {
            var n = logits.Length;
            var s = new double[n];
            for (var i = 0; i < n; i++)
                s[i] = logits[i] / temperature;
            var sorted = (double[])s.Clone();
            Array.Sort(sorted);
            var kth = sorted[n - Math.Min(topK, n)];
            for (var i = 0; i < n; i++)
                if (s[i] < kth)
                    s[i] = double.NegativeInfinity;
            var order = new int[n];
            for (var i = 0; i < n; i++)
                order[i] = i;
            Array.Sort(order, (a, b) => s[a] < s[b] ? -1 : s[a] > s[b] ? 1 : a.CompareTo(b));  // stable ascending
            var top = s[order[n - 1]];
            var p = new double[n];
            double sum = 0;
            for (var j = 0; j < n; j++)
            {
                p[j] = Math.Exp(s[order[j]] - top);
                sum += p[j];
            }
            double cum = 0;
            var remove = new bool[n];
            for (var j = 0; j < n; j++)
            {
                cum += p[j] / sum;
                remove[j] = cum <= 1 - topP;
            }
            remove[n - 1] = false;
            for (var j = 0; j < n; j++)
                if (remove[j])
                    s[order[j]] = double.NegativeInfinity;
            var max = double.NegativeInfinity;
            foreach (var v in s)
                max = Math.Max(max, v);
            sum = 0;
            var probs = new double[n];
            for (var i = 0; i < n; i++)
            {
                probs[i] = Math.Exp(s[i] - max);
                sum += probs[i];
            }
            for (var i = 0; i < n; i++)
                probs[i] /= sum;
            return probs;
        }

        /// <summary>One draw from SamplingProbs; rng null = greedy (first index of the maximum).</summary>
        public static int SampleToken(float[] logits, SplitMix64 rng, int topK, double topP, double temperature)
        {
            if (rng == null)
            {
                var best = 0;
                for (var i = 1; i < logits.Length; i++)
                    if (logits[i] > logits[best])
                        best = i;
                return best;
            }
            var p = SamplingProbs(logits, topK, topP, temperature);
            var u = rng.Uniform();
            double c = 0;
            var lastNonZero = 0;
            for (var i = 0; i < p.Length; i++)
            {
                if (p[i] <= 0)
                    continue;
                lastNonZero = i;
                c += p[i];
                if (u < c)
                    return i;
            }
            return lastNonZero;
        }

        /// <summary>MeshPad's OPTLoopEmbedding: the face embedding (0-9) of each token fed to the decoder.</summary>
        public sealed class FaceIds
        {
            int _state = 9, _loop;
            public int Vertex => _state;   // named as FaceIds16's, for GpuDecoder
            public int Coord => _loop;

            public int Next(int token)
            {
                if (token == Bos || token == Eos || token == Pad)
                {
                    _state = 9;
                    _loop = 0;
                    return token;
                }
                if (token == Sep)
                {
                    _state = 9;
                    _loop = 0;
                    return 3;
                }
                int face;
                if (_state == 0)
                    face = 7 + _loop % 3;
                else
                {
                    _state--;
                    face = 4 + _loop % 3;
                }
                _loop++;
                return face;
            }
        }

        /// <summary>MeshPadAdd.generate's post-processing: buffer of maxNewTokens (padded with eos), first and last slot
        /// dropped, specials -> -1, coordinates shifted to 0..127 (128 = the strip separator).</summary>
        /// <summary>MeshInPainting's face_ids_from_sequence one token at a time: 0-2 the specials, 3 the strip separator,
        /// 4 + 3 * min(vertex in the strip, 3) + coordinate (16 rows).</summary>
        public sealed class FaceIds16
        {
            int _vertex, _coord;
            public int Vertex => _vertex;
            public int Coord => _coord;

            public int Next(int token)
            {
                if (token == Bos || token == Eos || token == Pad)
                {
                    _vertex = _coord = 0;
                    return token;
                }
                if (token == Sep)
                {
                    _vertex = _coord = 0;
                    return 3;
                }
                var face = 4 + 3 * Math.Min(_vertex, 3) + _coord;
                if (++_coord == 3)
                {
                    _coord = 0;
                    _vertex++;
                }
                return face;
            }
        }

        public static int[] MeshTokens(List<int> generated, int maxNewTokens)
        {
            var r = new int[Math.Max(0, maxNewTokens - 2)];
            for (var j = 0; j < r.Length; j++)
            {
                var t = j + 1 < generated.Count ? generated[j + 1] : Eos;
                r[j] = t == Bos || t == Eos || t == Pad ? -1 : t - 3;
            }
            return r;
        }

        /// <summary>loop_detokenize: complete triangles as (F * 9) floats in MeshPad's frame ([-0.5, 0.5), +Y up)
        /// and its error mark (the sequence does not end on a whole triangle, or has fewer than two).</summary>
        public static float[] Detokenize(int[] tokens, out bool error)
        {
            var n = MaxTriangles * 3 * 10;  // vertices
            var c = new float[n * 3];
            for (var i = 0; i < c.Length; i++)
                c[i] = float.NaN;
            float[] first = { -0.1f, 0.0f, 0.1f, -0.1f, 0.1f, 0.2f, -0.3f, 0.3f, 0.2f };
            Array.Copy(first, c, 9);
            int check = 0, count = 0;
            var err = false;
            foreach (var t in tokens)
            {
                if (t == -1)
                {
                    if (check < 9 || check % 3 != 0)
                        err = true;
                    break;
                }
                if (t == NDiscrete)
                {
                    if (check < 9 || check % 3 != 0)
                    {
                        err = true;
                        break;
                    }
                    check = 0;
                    continue;
                }
                if (check % 3 == 0 && check >= 9)
                {
                    Array.Copy(c, (count - 2) * 3, c, count * 3, 3);
                    Array.Copy(c, (count - 1) * 3, c, (count + 1) * 3, 3);
                    count += 2;
                }
                c[count * 3 + check % 3] = (float)(t / (double)NDiscrete - 0.5);
                if (check % 3 == 2)
                    count++;
                check++;
            }
            if (count <= 3 || check % 3 != 0)
                err = true;
            if (err)
                c[c.Length - 1] = 0f;
            var last = c[c.Length - 1];
            error = !float.IsNaN(last) && !float.IsInfinity(last) && last == 0f;
            var valid = new List<float>();
            for (var f = 0; f < n / 3; f++)
            {
                var ok = true;
                for (var k = 0; k < 9 && ok; k++)
                    ok = !float.IsNaN(c[f * 9 + k]);
                if (!ok)
                    continue;
                for (var k = 0; k < 9; k++)
                    valid.Add(c[f * 9 + k]);
            }
            return valid.ToArray();
        }
    }
}
