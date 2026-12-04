using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Unity.InferenceEngine;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace OnDevice
{
    /// <summary>Options of one generation.</summary>
    public struct GenerateOptions
    {
        public ulong Seed;
        public bool Greedy;               // argmax instead of sampling (self-test)
        public int MaxNewTokens;
        public double TimeBudgetSeconds;  // 0 = none
        public bool Speculator;
        public bool SyncReadback;         // wait for the GPU on the main thread (faster, frames held up to ~50 ms)
        public bool KeepLogits;           // self-test
        public int TopK;
        public double TopP, Temperature;
    }

    /// <summary>What a generation did, and how long each part took (milliseconds of wall-clock time on the headset).</summary>
    public sealed class Generation
    {
        public ulong Seed;
        public readonly List<int> Tokens = new List<int>();          // every generated id, specials included
        public readonly List<float[]> Logits = new List<float[]>();  // only with KeepLogits
        public readonly List<int[]> Spec = new List<int[]>();        // the speculator's (y, z) after each choice, or null
        public readonly List<double> StepMs = new List<double>();    // each decoder pass after the prefill (incl. speculator)
        public int Steps;
        public bool Truncated, TimedOut, DetokenizeError;
        public int MeshTokens;
        public int[] MeshTokenIds;                                    // MeshTokens' ids (-1 = special), for FastMesh's vertices
        public float[] Triangles;                                     // (F * 9), MeshPad's frame; null if fewer than 2
        public int Vertices, Cliques;                                 // FastMesh: generated vertices, triangles of the adjacency
        public double RefineMs, FacesMs;                              // FastMesh: the refiner, the face network + triangles
        public double PrefillMs, DecodeMs, SpeculatorMs, TotalMs;
        public int CachePositions;
        public bool SpeculatorUsed;
        public double Elapsed => _clock.Elapsed.TotalSeconds;
        internal readonly Stopwatch _clock = Stopwatch.StartNew();

        public double TokensPerSecond => DecodeMs > 0 ? Tokens.Count / (DecodeMs / 1000.0) : 0;

        public double StepPercentile(double q)
        {
            if (StepMs.Count == 0)
                return 0;
            var s = StepMs.ToArray();
            Array.Sort(s);
            return s[Math.Min(s.Length - 1, (int)Math.Floor(q * (s.Length - 1) + 0.5))];
        }
    }

    /// <summary>An object's condition embeddings: the decoder's (all models) and FastMesh's refiner's and face
    /// network's (257 * 1024 and 257 * 768, from its second encoder).</summary>
    public sealed class Conditions
    {
        public float[] Cond, Refine, Face;
    }

    /// <summary>
    /// A model on the headset with Sentis: the package of models/export_ondevice.py (manifest.json + safetensors),
    /// networks from MeshPadNetworks, cache from KvCache, sampling from MeshPadSampling. MeshPad (manifest input
    /// "sketch": RADIO on the sketch, decoder with the speculator) or MeshAnything V2 (input "points": the point encoder
    /// of MeshAnythingNetworks on PointInput's features, the same decoder without speculator) or FastMesh (input
    /// "points", kind "fastmesh": two point encoders, the decoder generating vertices only, with its block embedding and
    /// clamped positions, then FastMeshNetworks' refiner and face network) or MeshInPainting (kind "meshinpainting":
    /// MeshPad's RADIO with red strokes and a vision_norm, a Llama decoder from LlamaNetworks (metadata arch "llama"),
    /// her speculator). Encoder and decoder are loaded separately, so the encoder (MeshPad: 1.3 GB in fp16) can be freed
    /// before the decoder is loaded.
    /// </summary>
    public sealed class MeshPadRuntime : IDisposable
    {
        public readonly string Folder;
        public readonly BackendType Backend;
        public readonly bool Fp32;  // weights converted to float at load (2x memory, no cast at every use)
        public readonly string Input;  // what the encoder takes: "sketch" (MeshPad, MeshInPainting) or "points" (MeshAnything V2, FastMesh)
        public readonly string Kind;   // meshpad | meshanything | fastmesh | meshinpainting
        public readonly PointInput.Frame PointsFrame;  // the points models' normalisation (manifest "points")
        public readonly bool RedStrokes;               // MeshInPainting: the sketch's strokes red (manifest sketch.red)
        public readonly bool SpeculatorRequired;       // MeshInPainting spec_long: its decoder never learnt y and z
        public bool IsFastMesh => Kind == "fastmesh";

        /// <summary>Give frames back to the player loop while loading and generating (Task.Yield). Off for the
        /// editor's batch-mode self-test, where nothing resumes a yielded task: everything then runs synchronously.</summary>
        public static bool YieldToFrames = true;

        readonly Newtonsoft.Json.Linq.JObject _manifest;
        SafetensorsFile _encFile, _decFile, _specFile;
        WeightSet _encW, _decW, _specW;
        Worker _encoder, _prefill, _step, _speculator;
        WeightSet _enc2W, _refineW, _faceW;            // FastMesh
        Worker _encoder2, _refine, _faceNet, _facePairs;
        int _refineWidth, _faceWidth, _meshCondLength, _lastDim, _nDiscrete;
        KvCache _cache;
        Tensor<float> _image, _cond;
        Tensor<int> _specToken;
        readonly Dictionary<int, (Tensor<int> tokens, Tensor<int> faces, Tensor<int> positions, Tensor<int> last, Tensor<float> mask)> _stepInputs =
            new Dictionary<int, (Tensor<int>, Tensor<int>, Tensor<int>, Tensor<int>, Tensor<float>)>();
        MeshPadNetworks.Built _stepNet;

        public int CondLength { get; private set; }
        public int Hidden { get; private set; }
        public int PrefixLength { get; private set; }
        public int PosOffset { get; private set; }     // embed_positions row = index in the sequence + this
        public int PosClamp { get; private set; } = int.MaxValue;  // FastMesh: index clamped at max_position_embeddings - 2
        public string FaceRule { get; private set; } = "loop";     // MeshPad's face ids, FastMesh's "block:515", MeshInPainting's "llama16"
        public string Arch { get; private set; } = "opt";          // the decoder: ShapeOPT, or MeshInPainting's "llama"
        public bool RefeedBos { get; private set; }                // MeshInPainting: the first step feeds the bos again
        public float FaceThreshold { get; private set; } = 0.5f;   // FastMesh: sigmoid(pair logit) above it = an edge
        public int MaxNewTokens { get; private set; }              // the package's own limit (manifest)
        public bool HasSpeculator => _speculator != null;
        public bool EncoderLoaded => _encoder != null;
        public bool DecoderLoaded => _step != null;
        public long EncoderBytes => (_encW?.Bytes ?? 0) + (_enc2W?.Bytes ?? 0);
        public long DecoderBytes => (_decW?.Bytes ?? 0) + (_specW?.Bytes ?? 0) + (_refineW?.Bytes ?? 0) + (_faceW?.Bytes ?? 0);
        public long CacheBytes => _cache?.Bytes ?? 0;
        public int CacheGrows => _cache?.Grows ?? 0;

        public MeshPadRuntime(string folder, BackendType backend, bool fp32)
        {
            Folder = folder;
            Backend = backend;
            Fp32 = fp32;
            _manifest = Newtonsoft.Json.Linq.JObject.Parse(File.ReadAllText(Path.Combine(Folder, "manifest.json")));
            Input = (string)_manifest["input"] ?? "sketch";
            Kind = (string)_manifest["kind"] ?? (string)_manifest["model"] ?? "meshpad";
            PointsFrame = PointInput.Frame.FromManifest(_manifest["points"]);
            RedStrokes = _manifest["sketch"]?["red"] != null && (bool)_manifest["sketch"]["red"];
            SpeculatorRequired = _manifest["speculator_required"] != null && (bool)_manifest["speculator_required"];
            var limit = _manifest["generation"]?["max_new_tokens"];
            MaxNewTokens = limit != null ? (int)limit : int.MaxValue;
        }

        /// <summary>The package's decoding settings (manifest "generation"): MeshPad samples (top-k 10, top-p 0.8,
        /// temperature 0.5, attempts 3), MeshAnything V2 is greedy (one attempt).</summary>
        public Newtonsoft.Json.Linq.JToken Generation => _manifest["generation"];

        bool HasFile(string part) => _manifest["files"]?[part] != null;

        string FileOf(string part) => Path.Combine(Folder, (string)_manifest["files"][part]["name"]);

        /// <summary>Sets every weight of a graph on its worker, loading it if needed; yields to the player loop now
        /// and then, so the app keeps drawing frames while hundreds of MB are read.</summary>
        static async Task BindAsync(Worker worker, MeshPadNetworks.Built net, WeightSet weights, CancellationToken ct)
        {
            var last = Stopwatch.StartNew();
            foreach (var name in net.Weights.Names)
            {
                worker.SetInput(name, weights[name]);
                if (YieldToFrames && last.ElapsedMilliseconds > 30)
                {
                    ct.ThrowIfCancellationRequested();
                    await Task.Yield();
                    last.Restart();
                }
            }
        }

        // ------------------------------------------------------------------ encoder
        public async Task LoadEncoderAsync(CancellationToken ct = default)
        {
            if (_encoder != null)
                return;
            _encFile = new SafetensorsFile(FileOf("encoder"));
            // fp16 weights: in fp32 MeshPad's RADIO alone would take 2.5 GB (MeshAnything V2's encoder 0.7 GB)
            var net = Input == "points" ? MeshAnythingNetworks.Encoder(_encFile, false, latents: IsFastMesh)
                                        : MeshPadNetworks.Encoder(_encFile, false);
            _encW = new WeightSet(_encFile, false, Backend);
            _encoder = new Worker(net.Model, Backend);
            if (Input != "points")
            {
                _image = new Tensor<float>(new TensorShape(1, 3, 224, 224));
                _encoder.SetInput("image", _image);
            }
            await BindAsync(_encoder, net, _encW, ct);
            _encFile.Dispose();  // closes the file: everything is on the backend now
            if (IsFastMesh)  // the refiner's and face network's encoder
            {
                using var f2 = new SafetensorsFile(FileOf("encoder2"));
                var net2 = FastMeshNetworks.Encoder2(f2, false);
                _enc2W = new WeightSet(f2, false, Backend);
                _encoder2 = new Worker(net2.Model, Backend);
                await BindAsync(_encoder2, net2, _enc2W, ct);
            }
        }

        public void UnloadEncoder()
        {
            _encoder?.Dispose();
            _encW?.Dispose();
            _image?.Dispose();
            _encoder2?.Dispose();
            _enc2W?.Dispose();
            _encoder = _encoder2 = null;
            _encW = _enc2W = null;
            _image = null;
        }

        /// <summary>strokes (224 * 224, row-major from the top, true = black) -> condition embeddings (199 * hidden).</summary>
        public async Task<float[]> EncodeAsync(bool[] strokes, bool syncReadback)
        {
            if (_encoder == null || _image == null)
                throw new InvalidOperationException("sketch encoder not loaded");
            _image.Upload(SketchImage.ToImage(strokes, RedStrokes));
            _encoder.Schedule();
            return await ReadFloats(_encoder.PeekOutput("cond"), syncReadback);
        }

        /// <summary>MeshAnything V2: features (rows * 54, PointInput.Features) -> condition embeddings (257 * hidden).
        /// FastMesh: also its second encoder (the vertex encoder's latents and the features) -> the refiner's and the
        /// face network's.</summary>
        public async Task<Conditions> EncodePointsAsync(float[] features, int rows, bool syncReadback)
        {
            if (_encoder == null || Input != "points")
                throw new InvalidOperationException("point encoder not loaded");
            using var input = new Tensor<float>(new TensorShape(rows, PointInput.FeatureCount), features);
            _encoder.SetInput("features", input);
            _encoder.Schedule();
            var c = new Conditions { Cond = await ReadFloats(_encoder.PeekOutput("cond"), syncReadback) };
            if (IsFastMesh)
            {
                _encoder2.SetInput("features", input);
                _encoder2.SetInput("latents", _encoder.PeekOutput("latents"));
                _encoder2.Schedule();
                c.Refine = await ReadFloats(_encoder2.PeekOutput("refine_cond"), syncReadback);
                c.Face = await ReadFloats(_encoder2.PeekOutput("face_cond"), syncReadback);
            }
            return c;
        }

        // ------------------------------------------------------------------ decoder
        public async Task LoadDecoderAsync(CancellationToken ct = default)
        {
            if (_step != null)
                return;
            _decFile = new SafetensorsFile(FileOf("decoder"));
            CondLength = _decFile.MetaInt("cond_length");
            Hidden = _decFile.MetaInt("hidden");
            Arch = _decFile.Metadata.TryGetValue("arch", out var arch) ? arch : "opt";
            var llama = Arch == "llama";
            // MeshInPainting's prefix ends with a bos after the condition ids
            PrefixLength = CondLength + _decFile.MetaInts("cond_ids").Length + (llama ? 1 : 0);
            PosOffset = _decFile.MetaInt("pos_offset", 0);
            PosClamp = _decFile.MetaInt("pos_clamp", int.MaxValue);
            FaceRule = _decFile.Metadata.TryGetValue("face_rule", out var rule) ? rule : "loop";
            RefeedBos = _decFile.MetaInt("refeed_bos", 0) == 1;
            _decW = new WeightSet(_decFile, Fp32, Backend);

            var prefillNet = llama ? LlamaNetworks.Prefill(_decFile, Fp32) : MeshPadNetworks.Prefill(_decFile, Fp32);
            _stepNet = llama ? LlamaNetworks.Step(_decFile, Fp32) : MeshPadNetworks.Step(_decFile, Fp32);
            _prefill = new Worker(prefillNet.Model, Backend);
            _step = new Worker(_stepNet.Model, Backend);
            _cond = new Tensor<float>(new TensorShape(CondLength, Hidden));
            _prefill.SetInput("cond", _cond);
            await BindAsync(_prefill, prefillNet, _decW, ct);
            await BindAsync(_step, _stepNet, _decW, ct);  // the same tensors: loaded once
            if (HasFile("speculator") && _decFile.MetaInts("spec_hidden").Length > 0)  // MeshPad's; MeshAnything V2 has none
            {
                _specFile = new SafetensorsFile(FileOf("speculator"));
                _specW = new WeightSet(_specFile, Fp32, Backend);
                var specNet = MeshPadNetworks.Speculator(_specFile, Fp32);
                _speculator = new Worker(specNet.Model, Backend);
                _specToken = new Tensor<int>(new TensorShape(1));
                _speculator.SetInput("token", _specToken);
                await BindAsync(_speculator, specNet, _specW, ct);
                _specFile.Dispose();
            }
            int heads = _decFile.MetaInt("heads");
            _cache = llama  // the key/value heads only, as the graphs read them
                ? new KvCache(_decFile.MetaInt("layers"), _decFile.MetaInt("kv_heads"), _decFile.MetaInt("head_dim"), Backend)
                : new KvCache(_decFile.MetaInt("layers"), heads, Hidden / heads, Backend);
            _decFile.Dispose();
            if (IsFastMesh)
                await LoadMeshNetworksAsync(ct);
        }

        /// <summary>FastMesh's refiner and face network (the face network's two graphs share one set of weights).</summary>
        async Task LoadMeshNetworksAsync(CancellationToken ct)
        {
            using (var rf = new SafetensorsFile(FileOf("refine")))
            {
                var net = FastMeshNetworks.Refine(rf, Fp32);
                _refineW = new WeightSet(rf, Fp32, Backend);
                _refine = new Worker(net.Model, Backend);
                await BindAsync(_refine, net, _refineW, ct);
                _refineWidth = rf.MetaInt("width");
                _meshCondLength = rf.MetaInt("cond_length");
            }
            using (var ff = new SafetensorsFile(FileOf("face")))
            {
                var net = FastMeshNetworks.FaceNet(ff, Fp32);
                var pairs = FastMeshNetworks.FacePairs(ff, Fp32);
                _faceW = new WeightSet(ff, Fp32, Backend);
                _faceNet = new Worker(net.Model, Backend);
                _facePairs = new Worker(pairs.Model, Backend);
                await BindAsync(_faceNet, net, _faceW, ct);
                await BindAsync(_facePairs, pairs, _faceW, ct);
                _faceWidth = ff.MetaInt("width");
                _lastDim = ff.MetaInt("last_dim");
                _nDiscrete = ff.MetaInt("n_discrete");
                FaceThreshold = ff.MetaFloat("threshold");
            }
        }

        /// <summary>FastMesh's VertRefine: vertices (count * 3) -> each moved inside its 1/128 cell.</summary>
        public async Task<float[]> RefineAsync(float[] vertices, int count, float[] refineCond, bool syncReadback)
        {
            using var v = new Tensor<float>(new TensorShape(count, 3), vertices);
            using var c = new Tensor<float>(new TensorShape(_meshCondLength, _refineWidth), refineCond);
            _refine.SetInput("vertices", v);
            _refine.SetInput("refine_cond", c);
            _refine.Schedule();
            return await ReadFloats(_refine.PeekOutput("refined"), syncReadback);
        }

        /// <summary>FastMesh's FaceGen on the refined vertices: the pair logits (count * count; row i holds (i, j)),
        /// rowsPerPass rows against all vertices per pass.</summary>
        public async Task<float[]> PairLogitsAsync(float[] refined, int count, float[] faceCond, bool syncReadback,
                                                   int rowsPerPass = 64)
        {
            using var coords = new Tensor<int>(new TensorShape(count, 3), FastMeshMesh.Coords(refined, _nDiscrete));
            using var c = new Tensor<float>(new TensorShape(_meshCondLength, _faceWidth), faceCond);
            _faceNet.SetInput("coords", coords);
            _faceNet.SetInput("face_cond", c);
            _faceNet.Schedule();
            var h1 = await ReadFloats(_faceNet.PeekOutput("h1"), syncReadback);
            var h2 = await ReadFloats(_faceNet.PeekOutput("h2"), syncReadback);
            _facePairs.SetInput("h1", _faceNet.PeekOutput("h1"));
            _facePairs.SetInput("h2", _faceNet.PeekOutput("h2"));
            var logits = new float[count * count];
            var per = _lastDim * 3;
            for (var r0 = 0; r0 < count; r0 += rowsPerPass)
            {
                var r = Math.Min(rowsPerPass, count - r0);
                var a = new float[r * per];
                var b = new float[r * per];
                Array.Copy(h1, r0 * per, a, 0, r * per);
                Array.Copy(h2, r0 * per, b, 0, r * per);
                using var ta = new Tensor<float>(new TensorShape(r, _lastDim, 3), a);
                using var tb = new Tensor<float>(new TensorShape(r, _lastDim, 3), b);
                _facePairs.SetInput("h1_rows", ta);
                _facePairs.SetInput("h2_rows", tb);
                _facePairs.Schedule();
                var block = await ReadFloats(_facePairs.PeekOutput("logits"), syncReadback);
                Array.Copy(block, 0, logits, r0 * count, r * count);
            }
            return logits;
        }

        public void UnloadDecoder()
        {
            foreach (var w in new[] { _prefill, _step, _speculator, _refine, _faceNet, _facePairs })
                w?.Dispose();
            _prefill = _step = _speculator = _refine = _faceNet = _facePairs = null;
            _decW?.Dispose();
            _specW?.Dispose();
            _refineW?.Dispose();
            _faceW?.Dispose();
            _decW = _specW = _refineW = _faceW = null;
            _cache?.Dispose();
            _cache = null;
            _cond?.Dispose();
            _specToken?.Dispose();
            _cond = null;
            _specToken = null;
            foreach (var v in _stepInputs.Values)
            {
                v.tokens.Dispose();
                v.faces.Dispose();
                v.positions.Dispose();
                v.last.Dispose();
                v.mask.Dispose();
            }
            _stepInputs.Clear();
        }

        (Tensor<int> tokens, Tensor<int> faces, Tensor<int> positions, Tensor<int> last, Tensor<float> mask) StepInputs(int count)
        {
            if (_stepInputs.TryGetValue(count, out var s))
                return s;
            var mask = new float[count * count];
            for (var r = 0; r < count; r++)
                for (var c = r + 1; c < count; c++)
                    mask[r * count + c] = MeshPadNetworks.MaskValue;
            s = (new Tensor<int>(new TensorShape(count)), new Tensor<int>(new TensorShape(count)),
                 new Tensor<int>(new TensorShape(count)), new Tensor<int>(new TensorShape(1), new[] { count - 1 }),
                 new Tensor<float>(new TensorShape(count, count), mask));
            _stepInputs[count] = s;
            return s;
        }

        void BindCache()
        {
            for (var i = 0; i < _cache.Layers; i++)
            {
                _step.SetInput($"cache_k.{i}", _cache.K(i));
                _step.SetInput($"cache_v.{i}", _cache.V(i));
            }
            _step.SetInput("cache_mask", _cache.Mask);
        }

        /// <summary>MeshPad's sampling loop on the headset; progress is called after every decoder pass.</summary>
        public async Task<Generation> GenerateAsync(float[] cond, GenerateOptions o, Action<Generation> progress = null,
                                                    CancellationToken ct = default)
        {
            if (_step == null)
                throw new InvalidOperationException("decoder not loaded");
            var g = new Generation { Seed = o.Seed };
            var rng = o.Greedy ? null : new MeshPadSampling.SplitMix64(o.Seed);
            var clock = Stopwatch.StartNew();
            var sinceYield = Stopwatch.StartNew();

            _cond.Upload(cond);
            _prefill.Schedule();
            _cache.Reset(PrefixLength + 3);
            if (_cache.Ensure(PrefixLength + 3))
                BindCache();
            _cache.Append(i => _prefill.PeekOutput($"k.{i}"), i => _prefill.PeekOutput($"v.{i}"), PrefixLength);
            var logits = await ReadFloats(_prefill.PeekOutput("logits"), o.SyncReadback);
            var speculate = (o.Speculator || SpeculatorRequired) && HasSpeculator;
            g.SpeculatorUsed = speculate;
            var state = speculate ? _prefill.PeekOutput("state") : null;
            g.PrefillMs = clock.Elapsed.TotalMilliseconds;

            Func<int, int> faceOf;
            if (FaceRule.StartsWith("block"))  // FastMesh: row 1 for the specials and block tokens, 0 for offsets
            {
                var limit = FaceRule.Contains(":") ? int.Parse(FaceRule.Substring(FaceRule.IndexOf(':') + 1)) : 515;
                faceOf = t => t < limit ? 1 : 0;
            }
            else if (FaceRule == "llama16")
                faceOf = new MeshPadSampling.FaceIds16().Next;
            else
                faceOf = new MeshPadSampling.FaceIds().Next;
            var bosPending = RefeedBos;
            var fresh = new List<int>(3);
            var decode = Stopwatch.StartNew();
            while (true)
            {
                ct.ThrowIfCancellationRequested();
                var step = Stopwatch.StartNew();
                if (o.KeepLogits)
                    g.Logits.Add(logits);
                var x = MeshPadSampling.SampleToken(logits, rng, o.TopK, o.TopP, o.Temperature);
                fresh.Clear();
                fresh.Add(x);
                if (speculate && !MeshPadSampling.IsSpecial(x))
                {
                    var t0 = step.Elapsed.TotalMilliseconds;
                    _specToken.Upload(new[] { x });
                    _speculator.SetInput("state", state);
                    _speculator.Schedule();
                    var preds = await ReadInts(_speculator.PeekOutput("tokens"), o.SyncReadback);
                    fresh.Add(preds[0]);
                    fresh.Add(preds[1]);
                    g.Spec.Add(new[] { preds[0], preds[1] });
                    g.SpeculatorMs += step.Elapsed.TotalMilliseconds - t0;
                }
                else
                    g.Spec.Add(null);
                g.Tokens.AddRange(fresh);
                if (g.Tokens[g.Tokens.Count - 1] == MeshPadSampling.Eos || g.Tokens.Count >= o.MaxNewTokens)
                {
                    g.Truncated = g.Tokens[g.Tokens.Count - 1] != MeshPadSampling.Eos;
                    break;
                }
                if (o.TimeBudgetSeconds > 0 && clock.Elapsed.TotalSeconds > o.TimeBudgetSeconds)
                {
                    g.TimedOut = g.Truncated = true;
                    break;
                }

                var first = PrefixLength + g.Tokens.Count - fresh.Count;
                if (RefeedBos)  // MeshInPainting: [bos] + the first tokens from the prefix's end, then one position further
                {
                    if (bosPending)
                    {
                        fresh.Insert(0, MeshPadSampling.Bos);
                        bosPending = false;
                    }
                    else
                        first++;
                }
                var count = fresh.Count;
                var inputs = StepInputs(count);
                var ids = fresh.ToArray();
                var faceIds = new int[count];
                var positions = new int[count];
                for (var j = 0; j < count; j++)
                {
                    faceIds[j] = faceOf(ids[j]);
                    // embed_positions row: index in the sequence (+ 2: MeshAnything V2, FastMesh; FastMesh clamps it)
                    positions[j] = Math.Min(first + j, PosClamp) + PosOffset;
                }
                inputs.tokens.Upload(ids);
                inputs.faces.Upload(faceIds);
                inputs.positions.Upload(positions);
                _step.SetInput("tokens", inputs.tokens);
                _step.SetInput("faces", inputs.faces);
                _step.SetInput("positions", inputs.positions);
                _step.SetInput("last", inputs.last);
                _step.SetInput("new_mask", inputs.mask);
                if (_cache.Ensure(_cache.Length + count))
                    BindCache();
                _cache.UpdateMask();
                _step.Schedule();
                _cache.Append(i => _step.PeekOutput($"k.{i}"), i => _step.PeekOutput($"v.{i}"), count);
                logits = await ReadFloats(_step.PeekOutput("logits"), o.SyncReadback);
                if (speculate)
                    state = _step.PeekOutput("state");
                g.Steps++;
                g.StepMs.Add(step.Elapsed.TotalMilliseconds);
                g.DecodeMs = decode.Elapsed.TotalMilliseconds;
                progress?.Invoke(g);
                if (o.SyncReadback && YieldToFrames && sinceYield.ElapsedMilliseconds > 50)
                {
                    await Task.Yield();  // let a frame be drawn
                    sinceYield.Restart();
                }
            }
            g.DecodeMs = decode.Elapsed.TotalMilliseconds;
            g.CachePositions = _cache.Length;
            // MeshInPainting: her generate returns input_ids, which start with the bos (dropped by the first slot)
            var sequence = RefeedBos ? new List<int>(g.Tokens.Count + 1) { MeshPadSampling.Bos } : g.Tokens;
            if (RefeedBos)
                sequence.AddRange(g.Tokens);
            var meshTokens = MeshPadSampling.MeshTokens(sequence, o.MaxNewTokens);
            foreach (var t in meshTokens)
                if (t != -1)
                    g.MeshTokens++;
            g.MeshTokenIds = meshTokens;
            if (!FaceRule.StartsWith("block"))  // MeshPad's / MeshAnything V2's / MeshInPainting's triangles; FastMesh's tokens are vertices only
            {
                var tri = MeshPadSampling.Detokenize(meshTokens, out g.DetokenizeError);
                g.Triangles = tri.Length >= 18 ? tri : null;
            }
            g.TotalMs = clock.Elapsed.TotalMilliseconds;
            return g;
        }

        static async Task<float[]> ReadFloats(Tensor t, bool sync)
        {
            var f = (Tensor<float>)t;
            if (sync)
            {
                using var c = f.ReadbackAndClone();
                return c.DownloadToArray();
            }
            using var a = await f.ReadbackAndCloneAsync();
            return a.DownloadToArray();
        }

        static async Task<int[]> ReadInts(Tensor t, bool sync)
        {
            var f = (Tensor<int>)t;
            if (sync)
            {
                using var c = f.ReadbackAndClone();
                return c.DownloadToArray();
            }
            using var a = await f.ReadbackAndCloneAsync();
            return a.DownloadToArray();
        }

        public void Dispose()
        {
            UnloadEncoder();
            UnloadDecoder();
        }
    }

    /// <summary>A sketch PNG as MeshPad's model input, as models/mesh_wrappers/sketch.py does it.</summary>
    public static class SketchImage
    {
        public const int Size = 224;

        /// <summary>PNG -> strokes (row-major from the top): transparent = white, grey &lt; 128 = stroke, other sizes
        /// resized with nearest neighbour (PIL's NEAREST: source pixel floor((i + 0.5) * src / dst)).</summary>
        public static bool[] Strokes(byte[] png)
        {
            var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            try
            {
                if (!tex.LoadImage(png))
                    throw new InvalidDataException("not an image");
                var px = tex.GetPixels32();
                int w = tex.width, h = tex.height;
                var r = new bool[Size * Size];
                for (var y = 0; y < Size; y++)
                {
                    var sy = Math.Min(h - 1, (int)Math.Floor((y + 0.5) * h / Size));
                    var row = h - 1 - sy;  // Unity's pixel rows start at the bottom
                    for (var x = 0; x < Size; x++)
                    {
                        var sx = Math.Min(w - 1, (int)Math.Floor((x + 0.5) * w / Size));
                        var p = px[row * w + sx];
                        double a = p.a / 255.0;
                        double rr = p.r * a + 255 * (1 - a), gg = p.g * a + 255 * (1 - a), bb = p.b * a + 255 * (1 - a);
                        var grey = ((int)Math.Round(rr) * 19595 + (int)Math.Round(gg) * 38470 + (int)Math.Round(bb) * 7471 + 0x8000) >> 16;
                        r[y * Size + x] = grey < 128;
                    }
                }
                return r;
            }
            finally
            {
                if (Application.isPlaying)
                    UnityEngine.Object.Destroy(tex);
                else
                    UnityEngine.Object.DestroyImmediate(tex);  // the editor self-test runs outside Play mode
            }
        }

        /// <summary>(1, 3, 224, 224) floats, white 1, stroke 0, the three channels equal (MeshPad's pil_to_tensor); red:
        /// the red channel all 1, the strokes red (MeshInPainting's training data for a generation from scratch).</summary>
        public static float[] ToImage(bool[] strokes, bool red = false)
        {
            var n = Size * Size;
            var img = new float[3 * n];
            for (var i = 0; i < n; i++)
            {
                img[n + i] = img[2 * n + i] = strokes[i] ? 0f : 1f;
                img[i] = red ? 1f : img[n + i];
            }
            return img;
        }
    }
}
