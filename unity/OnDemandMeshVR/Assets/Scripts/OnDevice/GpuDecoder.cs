using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;

namespace OnDevice
{
    /// <summary>
    /// MeshInPainting's (Llama) and MeshPad's (OPT) decoder and speculator on the headset's GPU without Sentis (kernels: Resources/OnDevice/
    /// GpuDecoder.compute). Sentis' product computes 64 rows whatever they are and a pass has 3; here a pass is what it is,
    /// and the state of the generation stays on the GPU: the token is chosen there, the speculator follows, and the next
    /// pass starts from them without waiting for the CPU, which reads the tokens a few frames later. The work is a list of
    /// pieces, a dispatch or a layer each: the caller says how many go in a frame. The same tokens as MeshInPaintingReference
    /// (Python) and as Sentis on the CPU: OnDeviceSelfTest.
    /// </summary>
    public sealed class GpuDecoder : GpuNetwork
    {
        const int First = 0, Last = 1, Count = 2, Done = 3, Vertex = 4, Coord = 5, Token = 6, Face = 9, Passes = 12, StepRows = 13,
                  Size = 16;               // the State buffer, as in the compute file
        const int MaxPositions = 4352, BlockRows = 64, Step = 3;  // rows of a prefix block, of a pass

        readonly int _layers, _hidden, _ffn, _vocab, _specDim;
        readonly bool _opt;                // MeshPad: learned positions, norms after the sums, as many key heads as query heads
        readonly int _heads, _kvHeads;
        readonly float _eps, _specEps, _alpha;
        readonly int[] _specHidden;
        readonly bool _labelPad;           // the speculator's second head reads the token pad, not the first one's guess
        float[] _tokenTable, _faceTable;   // the prefix's rows are embedded here
        Layer[] _layer;
        Speculator _spec;
        Texture2D _head;
        float[] _positionTable, _condPositions, _flags;  // OPT
        ComputeBuffer _positions, _draws, _norm, _rope, _tokens, _faces, _h, _q, _att, _m, _state, _specState, _p, _p2, _logits, _guess;
        ComputeBuffer[] _cache;
        List<Piece> _stepPieces;

        public long CacheBytes => _cache == null ? 0 : (long)_layers * Capacity * CacheStride * 16;
        public int Capacity { get; private set; }
        public int Grows { get; private set; }

        int CacheStride => _kvHeads * 32;  // float4 of a position: the key heads and the value heads of 64

        struct Layer
        {
            public Texture2D Qkv, Out, Gate, Down;  // OPT: Gate is fc1, Down fc2
            public ComputeBuffer Ln1, Ln2, Ln1Bias, Ln2Bias, QkvBias, OutBias, GateBias, DownBias;
        }

        struct Speculator
        {
            public Texture2D[] Proj, Head;
            public ComputeBuffer[] Emb, Ln, Bias;
        }

        /// <summary>Work queued together. Cost: about how many ms of the Quest 2's GPU it takes (GpuPace).</summary>
        public struct Piece
        {
            public CommandBuffer Commands;
            public double Cost;
        }

        /// <summary>The package is one these kernels are written for.</summary>
        public static bool Supports(SafetensorsFile d) =>
            (IsLlama(d) ? d.MetaInt("heads") == 12 && d.MetaInt("kv_heads") == 3 && d.MetaInt("head_dim") == 64
                        : d.MetaInt("heads") == 16 && d.MetaInt("hidden") == 1024 && d.MetaInt("post_ln", 0) == 1 &&
                          d.MetaInt("pos_offset", 0) == 0 && !d.Metadata.ContainsKey("face_rule")) &&
            d.MetaInt("vocab") == MeshPadSampling.Vocab && d.MetaInts("spec_hidden").Length == 4 && TexturesSupported;

        static bool IsLlama(SafetensorsFile d) => d.Metadata.TryGetValue("arch", out var arch) && arch == "llama";

        public GpuDecoder(SafetensorsFile d, SafetensorsFile s) : base("GpuDecoder")
        {
            _opt = !IsLlama(d);
            _heads = d.MetaInt("heads");
            _kvHeads = _opt ? _heads : d.MetaInt("kv_heads");
            _labelPad = s.Metadata.TryGetValue("inds", out var inds) && inds == "label_pad";
            _layers = d.MetaInt("layers");
            _hidden = d.MetaInt("hidden");
            _ffn = d.MetaInt("ffn");
            _vocab = d.MetaInt("vocab");
            _eps = d.MetaFloat("ln_eps");
            _specHidden = d.MetaInts("spec_hidden");
            _specDim = s.MetaInt("emb_dim");
            _specEps = s.MetaFloat("eps");
            _alpha = s.MetaFloat("alpha");
        }

        // ------------------------------------------------------------------ weights
        public async Task LoadAsync(SafetensorsFile d, SafetensorsFile s, bool yield, CancellationToken ct)
        {
            Task<Texture2D> Weights(SafetensorsFile f, params string[] names) => base.Weights(f, yield, ct, names);
            Task<ComputeBuffer> Values(SafetensorsFile f, params string[] names) => base.Values(f, yield, ct, names);

            SafetensorsFile.PrepareToFill();
            _tokenTable = d.ReadFloats("embed_tokens");
            _faceTable = d.ReadFloats("embed_faces");
            _tokens = Buffer(_tokenTable);
            _faces = Buffer(_faceTable);
            if (_opt)
            {
                _condPositions = d.ReadFloats("embed_cond_positions");
                _flags = d.ReadFloats("cond_embed");
                _positionTable = await Read(() =>
                {
                    var all = d.ReadFloats("embed_positions");
                    Array.Resize(ref all, MaxPositions * _hidden);
                    return all;
                }, yield, ct);
                var step = new float[_positionTable.Length];  // a generated token's: its position and the flag of the sequence
                for (var i = 0; i < step.Length; i++)
                    step[i] = _positionTable[i] + _flags[_hidden + i % _hidden];
                _positions = Buffer(step);
                _draws = Keep(new ComputeBuffer(MaxPositions, 4));
            }
            else
            {
                _norm = await Values(d, "norm.weight");
                _rope = Buffer(Rope(d.ReadFloats("inv_freq")));
            }
            _head = await Weights(d, "lm_head.weight");
            _layer = new Layer[_layers];
            for (var i = 0; i < _layers; i++)
            {
                var p = $"layers.{i}.";
                var qkv = await Read(() =>
                {
                    var w = Columns(d, p + "q.weight", p + "k.weight", p + "v.weight");
                    return (_opt ? w.data : Pair(w.data, w.n), w.n, w.k);
                }, yield, ct);
                var bias = await Read(() =>
                {
                    var b = new List<float>();
                    foreach (var n in new[] { "q.bias", "k.bias", "v.bias" })
                        b.AddRange(d.ReadFloats(p + n));
                    return _opt ? b.ToArray() : Pair(b.ToArray(), b.Count);
                }, yield, ct);
                if (_opt)
                {
                    _layer[i] = new Layer
                    {
                        Qkv = Texture(qkv), QkvBias = Buffer(bias),
                        Out = await Weights(d, p + "o.weight"), OutBias = await Values(d, p + "o.bias"),
                        Gate = await Weights(d, p + "fc1.weight"), GateBias = await Values(d, p + "fc1.bias"),
                        Down = await Weights(d, p + "fc2.weight"), DownBias = await Values(d, p + "fc2.bias"),
                        Ln1 = await Values(d, p + "ln1.weight"), Ln1Bias = await Values(d, p + "ln1.bias"),
                        Ln2 = await Values(d, p + "ln2.weight"), Ln2Bias = await Values(d, p + "ln2.bias")
                    };
                    continue;
                }
                _layer[i] = new Layer
                {
                    Qkv = Texture(qkv), QkvBias = Buffer(bias),
                    Out = await Weights(d, p + "o.weight"), OutBias = await Values(d, p + "o.bias"),
                    Gate = await Weights(d, p + "gate.weight", p + "up.weight"), GateBias = await Values(d, p + "gate.bias", p + "up.bias"),
                    Down = await Weights(d, p + "down.weight"), DownBias = await Values(d, p + "down.bias"),
                    Ln1 = await Values(d, p + "ln1.weight"), Ln2 = await Values(d, p + "ln2.weight")
                };
            }
            _spec = new Speculator { Proj = new Texture2D[2], Head = new Texture2D[2], Emb = new ComputeBuffer[2], Ln = new ComputeBuffer[2], Bias = new ComputeBuffer[2] };
            for (var i = 0; i < 2; i++)
            {
                _spec.Proj[i] = await Weights(s, $"proj.{i}.weight");
                _spec.Head[i] = await Weights(s, $"head.{i}.weight");
                _spec.Emb[i] = await Values(s, $"emb.{i}");
                _spec.Ln[i] = await Values(s, $"ln.{i}.weight");
                _spec.Bias[i] = await Values(s, $"ln.{i}.bias");
            }
            _h = Work(BlockRows * _hidden);
            _q = Work(BlockRows * _hidden);
            _att = Work(BlockRows * _hidden);
            _m = Work(BlockRows * _ffn);
            _specState = Work(_specDim);
            _p = Work(_specDim);
            _p2 = Work(_specDim);
            _logits = Work(_vocab);
            _guess = Work(_vocab);
            _state = Keep(new ComputeBuffer(Size + MaxPositions + 8, 4));
        }

        /// <summary>Queries and keys: the columns of each head of 64 as (2t, 2t+1, 2t+32, 2t+33), those the rotation pairs;
        /// the values (the last 192) as they are.</summary>
        static T[] Pair<T>(T[] w, int n)
        {
            var rotated = n - 192;
            var row = new T[n];
            for (var r = 0; r < w.Length; r += n)
            {
                Array.Copy(w, r, row, 0, n);
                for (var h = 0; h < rotated; h += 64)
                    for (var t = 0; t < 16; t++)
                    {
                        w[r + h + 4 * t] = row[h + 2 * t];
                        w[r + h + 4 * t + 1] = row[h + 2 * t + 1];
                        w[r + h + 4 * t + 2] = row[h + 2 * t + 32];
                        w[r + h + 4 * t + 3] = row[h + 2 * t + 33];
                    }
            }
            return w;
        }

        /// <summary>For each position, 16 texels (cos 2t, cos 2t+1, sin 2t, sin 2t+1); on the CPU, a phone GPU's cosine of a
        /// large angle is not good enough.</summary>
        static float[] Rope(float[] inv)
        {
            var r = new float[MaxPositions * 64];
            for (var p = 0; p < MaxPositions; p++)
                for (var d = 0; d < 32; d++)
                {
                    var angle = (float)p * inv[d];
                    var at = p * 64 + d / 2 * 4 + d % 2;
                    r[at] = (float)Math.Cos(angle);
                    r[at + 2] = (float)Math.Sin(angle);
                }
            return r;
        }

        // ------------------------------------------------------------------ the pieces of a pass
        void Product(CommandBuffer cb, string kernel, ComputeBuffer x, Texture2D w, ComputeBuffer o, int n, int k, int rows,
                     ComputeBuffer ln = null, ComputeBuffer bias = null, int from = 0)
        {
            var id = Kernel(kernel);
            cb.SetComputeIntParam(Shader, "Rows", rows);
            cb.SetComputeIntParam(Shader, "K4", k / 4);
            cb.SetComputeIntParam(Shader, "N4", n / 4);
            cb.SetComputeIntParam(Shader, "XAt", from / 4);
            cb.SetComputeBufferParam(Shader, id, "X", x);
            cb.SetComputeTextureParam(Shader, id, "W", w);
            cb.SetComputeBufferParam(Shader, id, "O", o);
            if (ln != null)
                cb.SetComputeBufferParam(Shader, id, "Ln", ln);
            if (bias != null)
                cb.SetComputeBufferParam(Shader, id, "Bias", bias);
            cb.DispatchCompute(Shader, id, (n / 4 + 15) / 16, 1, rows <= Step ? 1 : (rows + 15) / 16);
        }

        /// <summary>GpuBench on the Quest 2, 23 December: a million weights take 0.12 ms for the three rows of a pass, 0.018 a
        /// row when they are many.</summary>
        static double Cost(int n, int k, int rows) => (double)n * k / 1e6 * (rows <= Step ? 0.12 : 0.018 * rows);

        /// <summary>A layer on `rows` rows of H; five dispatches in one piece, or in as many as there are (the prefix's).</summary>
        IEnumerable<Piece> LayerPieces(int i, int rows, bool whole)
        {
            var l = _layer[i];
            var many = rows > Step ? "Many" : "";
            var piece = new Piece { Commands = new CommandBuffer { name = $"decoder layer {i}" } };
            for (var op = 0; op < 5; op++)
            {
                var cb = piece.Commands;
                switch (op)
                {
                    case 0:
                        var name = (_opt ? "OptQkv" : "Qkv") + many;
                        var qkv = Kernel(name);
                        int k = _hidden, width = (_heads + 2 * _kvHeads) * 64;
                        cb.SetComputeFloatParam(Shader, "Eps", _eps);
                        if (!_opt)
                            cb.SetComputeBufferParam(Shader, qkv, "Rope", _rope);
                        cb.SetComputeBufferParam(Shader, qkv, "Kv", _cache[i]);
                        cb.SetComputeBufferParam(Shader, qkv, "State", _state);
                        Product(cb, name, _h, l.Qkv, _q, width, k, rows, _opt ? null : l.Ln1, l.QkvBias);
                        piece.Cost += Cost(width, k, rows);
                        break;
                    case 1:
                        var attend = Kernel(_opt ? "OptAttend" : "Attend");
                        cb.SetComputeBufferParam(Shader, attend, "X", _q);
                        cb.SetComputeBufferParam(Shader, attend, "O", _att);
                        cb.SetComputeBufferParam(Shader, attend, "Kv", _cache[i]);
                        cb.SetComputeBufferParam(Shader, attend, "State", _state);
                        cb.SetComputeIntParam(Shader, "Rows", rows);
                        cb.SetComputeIntParam(Shader, "Blocks", (Capacity + 127) / 128);
                        cb.DispatchCompute(Shader, attend, _kvHeads, (rows + Step - 1) / Step, 1);
                        piece.Cost += (0.1 + 0.1 * Capacity / 256) * ((rows + Step - 1) / Step);  // it reads the cache
                        break;
                    case 2:
                        Product(cb, "AddTo" + many, _att, l.Out, _h, _hidden, _hidden, rows, null, l.OutBias);
                        if (_opt)
                            Norm(cb, l.Ln1, l.Ln1Bias, rows);
                        piece.Cost += Cost(_hidden, _hidden, rows);
                        break;
                    case 3:
                        cb.SetComputeFloatParam(Shader, "Eps", _eps);
                        Product(cb, (_opt ? "OptFc1" : "Gate") + many, _h, l.Gate, _m, _ffn, _hidden, rows, _opt ? null : l.Ln2, l.GateBias);
                        piece.Cost += Cost(_opt ? _ffn : 2 * _ffn, _hidden, rows);
                        break;
                    default:
                        Product(cb, "AddTo" + many, _m, l.Down, _h, _hidden, _ffn, rows, null, l.DownBias);
                        if (_opt)
                            Norm(cb, l.Ln2, l.Ln2Bias, rows);
                        piece.Cost += Cost(_hidden, _ffn, rows);
                        break;
                }
                if (whole && op < 4)
                    continue;
                yield return piece;
                piece = new Piece { Commands = new CommandBuffer { name = $"decoder layer {i}" } };
            }
        }

        /// <summary>OPT's norm after a sum, on H in place.</summary>
        void Norm(CommandBuffer cb, ComputeBuffer ln, ComputeBuffer bias, int rows)
        {
            var id = Kernel("OptNorm");
            cb.SetComputeIntParam(Shader, "N4", _hidden / 4);
            cb.SetComputeFloatParam(Shader, "Eps", _eps);
            cb.SetComputeBufferParam(Shader, id, "O", _h);
            cb.SetComputeBufferParam(Shader, id, "Ln", ln);
            cb.SetComputeBufferParam(Shader, id, "Bias", bias);
            cb.DispatchCompute(Shader, id, rows, 1, 1);
        }

        /// <summary>The last token's hidden state after layer i, one of the four the speculator reads (transformers'
        /// hidden_states[k] is the input of layer k).</summary>
        void Keep(CommandBuffer cb, int i)
        {
            var at = Array.IndexOf(_specHidden, i + 1);
            if (at < 0 || i + 1 == _layers && !_opt)  // Llama's last one comes after its final norm
                return;
            var keep = Kernel("KeepState");
            cb.SetComputeIntParam(Shader, "N4", _hidden / 4);
            cb.SetComputeIntParam(Shader, "At", at);
            cb.SetComputeBufferParam(Shader, keep, "X", _h);
            cb.SetComputeBufferParam(Shader, keep, "O", _specState);
            cb.SetComputeBufferParam(Shader, keep, "State", _state);
            cb.DispatchCompute(Shader, keep, (_hidden / 4 + 63) / 64, 1, 1);
        }

        /// <summary>From the last hidden state to the tokens of the pass and the rows of the next: norm, logits, the token,
        /// the speculator's two, their embeddings. fed: rows of the prefix (0: a step's, which the GPU knows).</summary>
        IEnumerable<Piece> ChoicePieces(int fed, GenerateOptions o)
        {
            CommandBuffer cb;
            int guess = Kernel("Guess"), act = Kernel("SpecNorm"), embed = Kernel(_opt ? "OptEmbed" : "Embed");
            if (!_opt)
            {
                var norm = Kernel("NormState");
                cb = new CommandBuffer { name = "decoder norm" };
                cb.SetComputeFloatParam(Shader, "Eps", _eps);
                cb.SetComputeIntParam(Shader, "N4", _hidden / 4);
                cb.SetComputeIntParam(Shader, "At", 3);
                cb.SetComputeBufferParam(Shader, norm, "X", _h);
                cb.SetComputeBufferParam(Shader, norm, "O", _specState);
                cb.SetComputeBufferParam(Shader, norm, "Ln", _norm);
                cb.SetComputeBufferParam(Shader, norm, "State", _state);
                cb.DispatchCompute(Shader, norm, 1, 1, 1);
                yield return new Piece { Commands = cb };
            }
            var last = new CommandBuffer { name = "decoder logits" };
            var draw = _opt && !o.Greedy;
            var choose = Kernel(draw ? "Draw" : "Choose");
            // the last hidden state is the last quarter of the speculator's input
            Product(last, "Head", _specState, _head, _logits, _vocab, _hidden, 1, from: 3 * _hidden);
            last.SetComputeBufferParam(Shader, choose, "X", _logits);
            last.SetComputeBufferParam(Shader, choose, "State", _state);
            if (draw)
            {
                last.SetComputeBufferParam(Shader, choose, "Draws", _draws);
                last.SetComputeIntParam(Shader, "TopK", o.TopK);
                last.SetComputeFloatParam(Shader, "TopP", (float)o.TopP);
                last.SetComputeFloatParam(Shader, "Temperature", (float)o.Temperature);
            }
            last.DispatchCompute(Shader, choose, 1, 1, 1);
            yield return new Piece { Commands = last, Cost = Cost(_vocab, _hidden, 1) };
            for (var i = 0; i < 2; i++)
            {
                cb = new CommandBuffer { name = "speculator" };
                var proj = Kernel("Proj");
                cb.SetComputeIntParam(Shader, "At", i);
                cb.SetComputeIntParam(Shader, "LabelPad", _labelPad ? 1 : 0);
                cb.SetComputeFloatParam(Shader, "Alpha", _alpha);
                cb.SetComputeBufferParam(Shader, proj, "State", _state);
                cb.SetComputeBufferParam(Shader, proj, "Tokens", _spec.Emb[i]);
                // head 1 reads what head 0 made: from one buffer to the other
                ComputeBuffer from = i == 0 ? _specState : _p, to = i == 0 ? _p : _p2;
                Product(cb, "Proj", from, _spec.Proj[i], to, _specDim, _specDim, 1);
                cb.SetComputeFloatParam(Shader, "Eps", _specEps);
                cb.SetComputeBufferParam(Shader, act, "O", to);
                cb.SetComputeBufferParam(Shader, act, "Ln", _spec.Ln[i]);
                cb.SetComputeBufferParam(Shader, act, "Bias", _spec.Bias[i]);
                cb.DispatchCompute(Shader, act, 1, 1, 1);
                Product(cb, "Head", to, _spec.Head[i], _guess, _vocab, _specDim, 1);
                cb.SetComputeIntParam(Shader, "Rows", o.MaxNewTokens);
                cb.SetComputeIntParam(Shader, "Loop", _opt ? 1 : 0);
                cb.SetComputeIntParam(Shader, "Speculate", o.Speculator || !_opt ? 1 : 0);
                cb.SetComputeIntParam(Shader, "Reset", fed);
                cb.SetComputeBufferParam(Shader, guess, "X", _guess);
                cb.SetComputeBufferParam(Shader, guess, "State", _state);
                cb.DispatchCompute(Shader, guess, 1, 1, 1);
                if (i == 1)
                {
                    cb.SetComputeIntParam(Shader, "N4", _hidden / 4);
                    cb.SetComputeBufferParam(Shader, embed, "O", _h);
                    cb.SetComputeBufferParam(Shader, embed, "Tokens", _tokens);
                    cb.SetComputeBufferParam(Shader, embed, "Faces", _faces);
                    if (_opt)
                        cb.SetComputeBufferParam(Shader, embed, "Positions", _positions);
                    cb.SetComputeBufferParam(Shader, embed, "State", _state);
                    cb.DispatchCompute(Shader, embed, (_hidden / 4 + 63) / 64, 1, 1);
                }
                yield return new Piece { Commands = cb, Cost = Cost(_specDim, _specDim, 1) };
            }
        }

        List<Piece> PassPieces(int rows, int fed, GenerateOptions o, bool choose, bool whole)
        {
            var all = new List<Piece>();
            for (var i = 0; i < _layers; i++)
            {
                all.AddRange(LayerPieces(i, rows, whole));
                if (choose)
                    Keep(all[all.Count - 1].Commands, i);
            }
            if (choose)
                all.AddRange(ChoicePieces(fed, o));
            return all;
        }

        // ------------------------------------------------------------------ cache
        /// <summary>Room for this many positions; what is there is copied on the GPU.</summary>
        void Ensure(int positions, int used)
        {
            if (positions > MaxPositions)
                throw new InvalidOperationException($"{positions} positions, at most {MaxPositions}");
            if (positions <= Capacity)
                return;
            var old = _cache;
            Capacity = Rounded(positions);
            _cache = new ComputeBuffer[_layers];
            var id = Kernel("Grow");
            for (var i = 0; i < _layers; i++)
            {
                _cache[i] = new ComputeBuffer(Capacity * CacheStride, 16);
                if (old == null)
                    continue;
                if (used > 0)
                {
                    Shader.SetInt("At", used * CacheStride);
                    Shader.SetBuffer(id, "KvIn", old[i]);
                    Shader.SetBuffer(id, "Kv", _cache[i]);
                    Shader.Dispatch(id, (used * CacheStride + 255) / 256, 1, 1);
                }
                old[i].Release();
            }
            if (old != null)
                Grows++;
            Forget();
        }

        static int Rounded(int positions) => Math.Min(MaxPositions, (positions + KvCache.Chunk - 1) / KvCache.Chunk * KvCache.Chunk);

        void Forget()  // the pieces name the cache's buffers
        {
            if (_stepPieces != null)
                foreach (var p in _stepPieces)
                    p.Commands.Release();
            _stepPieces = null;
        }

        // ------------------------------------------------------------------ generation
        /// <summary>From the condition (199 rows) to the tokens: the prefix (condition, its two ids, Llama's bos), the bos her
        /// generate feeds again and the tokens already there (g.Tokens, resumed) in blocks, then a pass after the other.
        /// frame: called between pieces with the cost queued since the last call, it waits for the next frame when that is
        /// enough (null = the whole pass at once and every pass read before the next: the self-test).</summary>
        public async Task GenerateAsync(float[] cond, int[] condIds, Generation g, GenerateOptions o, Stopwatch clock, Func<double, Task> frame,
                                        Action<Generation> progress, CancellationToken ct)
        {
            var faceOf16 = new MeshPadSampling.FaceIds16();
            var faceOf = new MeshPadSampling.FaceIds();
            int FaceOf(int token) => _opt ? faceOf.Next(token) : faceOf16.Next(token);
            int condRows = cond.Length / _hidden, prefix = condRows + condIds.Length + (_opt ? 0 : 2), rows = prefix + g.Tokens.Count;
            var x = new float[rows * _hidden];
            void Embed(int row, int token, int face)
            {
                for (var d = 0; d < _hidden; d++)
                    x[row * _hidden + d] = _tokenTable[token * _hidden + d] + _faceTable[face * _hidden + d];
            }
            void Add(int row, float[] table, int from)
            {
                for (var d = 0; d < _hidden; d++)
                    x[row * _hidden + d] += table[from * _hidden + d];
            }
            var condAt = _opt ? condIds.Length : 0;  // OPT: the condition's ids come first, with positions of their own
            Array.Copy(cond, 0, x, condAt * _hidden, cond.Length);
            for (var i = 0; i < condIds.Length; i++)
                Embed(_opt ? i : condRows + i, condIds[i], condIds[i]);
            if (_opt)
            {
                for (var r = 0; r < prefix; r++)
                {
                    if (r < condIds.Length)
                        Add(r, _condPositions, condIds[r] + 2);  // OPTLearnedPositionalEmbedding: position + 2
                    else
                        Add(r, _positionTable, r);
                    Add(r, _flags, 0);
                }
            }
            else
            {
                Embed(prefix - 2, MeshPadSampling.Bos, MeshPadSampling.Bos);
                Embed(prefix - 1, MeshPadSampling.Bos, FaceOf(MeshPadSampling.Bos));  // her generate feeds it again
            }
            for (var i = 0; i < g.Tokens.Count; i++)
            {
                Embed(prefix + i, g.Tokens[i], FaceOf(g.Tokens[i]));
                if (!_opt)
                    continue;
                Add(prefix + i, _positionTable, prefix + i);
                Add(prefix + i, _flags, 1);
            }
            if (_opt && !o.Greedy)
            {
                var rng = new MeshPadSampling.SplitMix64(o.Seed);
                rng.Skip(MeshPadSampling.PassesOf(g.Tokens, o.Speculator));
                var draws = new float[MaxPositions];
                for (var i = 0; i < draws.Length; i++)
                    draws[i] = (float)rng.Uniform();
                _draws.SetData(draws);
            }

            Forget();  // the options are in the pieces
            if (Capacity > Rounded(rows + 4 * Step))  // the longer cache of the sequence before
                DropCache();
            Ensure(rows + 4 * Step, 0);
            var state = new uint[Size + MaxPositions + 8];
            state[Count] = (uint)g.Tokens.Count;
            state[Vertex] = (uint)(_opt ? faceOf.Vertex : faceOf16.Vertex);
            state[Coord] = (uint)(_opt ? faceOf.Coord : faceOf16.Coord);
            for (var i = 0; i < g.Tokens.Count; i++)
                state[Size + i] = (uint)g.Tokens[i];
            // Llama without tokens: the first one comes from the prefix's own bos, the row before the refed one's
            var last = g.Tokens.Count > 0 || _opt ? rows - 1 : rows - 2;
            if (last / BlockRows != (rows - 1) / BlockRows)
                throw new InvalidOperationException("the prefix's last two rows are in two blocks");
            _state.SetData(state);
            var queued = 0.0;
            async Task RunAsync(IEnumerable<Piece> pieces)
            {
                foreach (var p in pieces)
                {
                    ct.ThrowIfCancellationRequested();
                    Graphics.ExecuteCommandBuffer(p.Commands);
                    queued += p.Cost;
                    if (frame != null)
                    {
                        await frame(queued);
                        queued = 0;
                    }
                }
            }
            for (var at = 0; at < rows; at += BlockRows)
            {
                var count = Math.Min(BlockRows, rows - at);
                _h.SetData(x, at * _hidden, 0, count * _hidden);
                state[First] = (uint)at;
                state[Last] = (uint)Math.Max(0, Math.Min(count - 1, last - at));
                var final = at + count == rows;
                _state.SetData(state, 0, 0, 2);
                var pieces = PassPieces(count, count, o, final, frame == null);
                try
                {
                    await RunAsync(pieces);
                    if (frame == null)
                        _logits.GetData(new float[4], 0, 0, 4);  // waits: seconds of work in one submission look like a hang to a phone's driver
                }
                finally
                {
                    foreach (var p in pieces)
                        p.Commands.Release();
                }
            }

            int queuedPasses = 1, read = 0, seen = g.Tokens.Count;  // the prefix's choice is the first pass
            var done = false;
            Exception failure = null;
            var decode = Stopwatch.StartNew();
            var sinceLast = Stopwatch.StartNew();
            void Take(uint[] s)
            {
                if ((int)s[Passes] <= read && s[Done] == 0)
                    return;
                if (read == 0)
                {
                    g.PrefillMs = clock.Elapsed.TotalMilliseconds;
                    decode.Restart();
                }
                else if (s[Passes] > read)
                    for (var i = read; i < s[Passes]; i++)
                        g.StepMs.Add(sinceLast.Elapsed.TotalMilliseconds / (s[Passes] - read));
                sinceLast.Restart();
                read = (int)s[Passes];
                g.Steps = read - 1;
                for (; seen < s[Count]; seen++)
                    g.Tokens.Add((int)s[Size + seen]);
                g.DecodeMs = decode.Elapsed.TotalMilliseconds;
                done = s[Done] != 0;
                progress?.Invoke(g);
            }
            void Ask()
            {
                if (frame == null)
                {
                    if (o.KeepLogits)
                    {
                        var logits = new float[_vocab];
                        _logits.GetData(logits);
                        g.Logits.Add(logits);
                    }
                    var before = seen;
                    _state.GetData(state);
                    Take(state);
                    g.Spec.Add(seen - before == Step ? new[] { g.Tokens[seen - 2], g.Tokens[seen - 1] } : null);
                    return;
                }
                AsyncGPUReadback.Request(_state, r =>
                {
                    if (r.hasError)
                        failure = new InvalidOperationException("the GPU's state could not be read");
                    else if (!done)
                        Take(r.GetData<uint>().ToArray());
                });
            }
            Ask();
            while (!done)
            {
                ct.ThrowIfCancellationRequested();
                if (failure != null)
                    throw failure;
                if (o.TimeBudgetSeconds > 0 && clock.Elapsed.TotalSeconds > o.TimeBudgetSeconds)
                {
                    g.TimedOut = true;
                    break;
                }
                if (queuedPasses - read >= Ahead)  // what is queued after the end is wasted
                {
                    await frame(double.PositiveInfinity);
                    continue;
                }
                // the most the sequence can be when this pass runs
                var used = rows + Step * queuedPasses;
                if (used + Step > MaxPositions)
                    break;
                Ensure(used + Step, used);
                _stepPieces ??= PassPieces(Step, 0, o, true, true);
                await RunAsync(_stepPieces);
                queuedPasses++;
                Ask();
            }
            g.Truncated = g.Tokens.Count == 0 || g.Tokens[g.Tokens.Count - 1] != MeshPadSampling.Eos;
            g.DecodeMs = decode.Elapsed.TotalMilliseconds;
            g.CachePositions = rows + g.Tokens.Count;
        }

        /// <summary>Passes queued before the first of them has been read.</summary>
        public static int Ahead = 4;

        public override void Dispose()
        {
            DropCache();
            base.Dispose();
        }

        void DropCache()
        {
            Forget();
            if (_cache != null)
                foreach (var b in _cache)
                    b.Release();
            _cache = null;
            Capacity = 0;
        }
    }
}
