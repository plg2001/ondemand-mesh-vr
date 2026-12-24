using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using Unity.InferenceEngine;
using UnityEngine;

namespace OnDevice
{
    /// <summary>
    /// A safetensors file written by models/mesh_wrappers/ondevice.py (8-byte header length, JSON header, raw
    /// little-endian data). Tensors are read one at a time, straight into Sentis tensors on the chosen backend: on the
    /// GPU only the GPU copy stays (the CPU staging buffer is freed at once), so loading never holds the weights twice.
    /// </summary>
    public sealed class SafetensorsFile : IDisposable
    {
        public sealed class Entry
        {
            public string Name, DType;
            public int[] Shape;
            public long Begin, End;
            public long Bytes => End - Begin;
            public int Length
            {
                get
                {
                    long n = 1;
                    foreach (var d in Shape) n *= d;
                    return (int)n;
                }
            }
        }

        public readonly string Path;
        public readonly Dictionary<string, Entry> Entries = new Dictionary<string, Entry>();
        public readonly Dictionary<string, string> Metadata = new Dictionary<string, string>();
        readonly FileStream _stream;
        readonly long _dataStart;
        byte[] _buffer = new byte[0];

        static float[] _halfToFloat;  // all 65536 fp16 values as float: converting is one lookup per element

        public SafetensorsFile(string path)
        {
            Path = path;
            _stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
            var lengthBytes = new byte[8];
            ReadExactly(lengthBytes, 8);
            var headerLength = BitConverter.ToInt64(lengthBytes, 0);
            if (headerLength <= 0 || headerLength > 100_000_000)
                throw new InvalidDataException($"{path}: not a safetensors file");
            var header = new byte[headerLength];
            ReadExactly(header, (int)headerLength);
            _dataStart = 8 + headerLength;
            var json = JObject.Parse(System.Text.Encoding.UTF8.GetString(header));
            foreach (var p in json.Properties())
            {
                if (p.Name == "__metadata__")
                {
                    foreach (var m in ((JObject)p.Value).Properties())
                        Metadata[m.Name] = (string)m.Value;
                    continue;
                }
                var o = (JObject)p.Value;
                var offsets = (JArray)o["data_offsets"];
                var shape = (JArray)o["shape"];
                var e = new Entry
                {
                    Name = p.Name, DType = (string)o["dtype"], Begin = (long)offsets[0], End = (long)offsets[1],
                    Shape = new int[shape.Count]
                };
                for (var i = 0; i < shape.Count; i++)
                    e.Shape[i] = (int)shape[i];
                Entries[p.Name] = e;
            }
        }

        public long DataBytes
        {
            get
            {
                long n = 0;
                foreach (var e in Entries.Values) n += e.Bytes;
                return n;
            }
        }

        public bool Has(string name) => Entries.ContainsKey(name);

        public Entry Get(string name) =>
            Entries.TryGetValue(name, out var e) ? e : throw new KeyNotFoundException($"{System.IO.Path.GetFileName(Path)}: no tensor '{name}'");

        public int MetaInt(string key) => int.Parse(Metadata[key], CultureInfo.InvariantCulture);

        /// <summary>A value that packages written before it existed do not have (MeshPad's of 24 November).</summary>
        public int MetaInt(string key, int fallback) => Metadata.ContainsKey(key) ? MetaInt(key) : fallback;
        public float MetaFloat(string key) => float.Parse(Metadata[key], NumberStyles.Float, CultureInfo.InvariantCulture);

        public int[] MetaInts(string key)
        {
            var parts = Metadata[key].Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
            var r = new int[parts.Length];
            for (var i = 0; i < parts.Length; i++)
                r[i] = int.Parse(parts[i], CultureInfo.InvariantCulture);
            return r;
        }

        /// <summary>Tables the graphs read a few rows of (IndexSelect, Narrow): always converted to float at load,
        /// otherwise a cast in the graph would convert the whole table (embed_positions: 42 MB) at every step.</summary>
        static readonly HashSet<string> Tables = new HashSet<string>
        {
            "embed_tokens", "embed_faces", "embed_positions", "embed_cond_positions", "cond_embed", "emb.0", "emb.1",
            "emb.2", "prefix", "coord_embed", "xyz_embed"
        };

        public static bool StoredAsFloat(string name, bool asFloat) => asFloat || Tables.Contains(name);

        /// <summary>DataType a weight gets as a graph input: fp16 stays Short (2 bytes, cast by the graph) unless
        /// asFloat, which converts it once at load (4 bytes, no cast at run time).</summary>
        public DataType InputType(string name, bool asFloat)
        {
            var e = Get(name);
            switch (e.DType)
            {
                case "F16": return StoredAsFloat(name, asFloat) ? DataType.Float : DataType.Short;
                case "F32": return DataType.Float;
                case "I32": return DataType.Int;
                default: throw new NotSupportedException($"{name}: dtype {e.DType}");
            }
        }

        /// <summary>The tensor as a Sentis tensor on the given backend (see InputType for its data type).</summary>
        public Tensor Load(string name, bool asFloat, BackendType backend)
        {
            var e = Get(name);
            ReadBytes(e);
            var shape = new TensorShape(e.Shape);
            asFloat = StoredAsFloat(name, asFloat);
            Tensor t;
            if (e.DType == "F16" && !asFloat)
            {
                var data = new CPUTensorData((int)((e.Bytes + 3) / 4));
                NativeTensorArray.BlockCopy(_buffer, 0, data.array, 0, (int)e.Bytes);
                t = new Tensor<short>(shape, data);
            }
            else if (e.DType == "F16")
            {
                t = new Tensor<float>(shape, HalfToFloat(_buffer, e.Length));
            }
            else
            {
                var data = new CPUTensorData((int)(e.Bytes / 4));
                NativeTensorArray.BlockCopy(_buffer, 0, data.array, 0, (int)e.Bytes);
                t = e.DType == "I32" ? new Tensor<int>(shape, data) : (Tensor)new Tensor<float>(shape, data);
            }
            if (backend == BackendType.GPUCompute)
                ComputeTensorData.Pin(t);  // uploads, then frees the CPU copy
            return t;
        }

        /// <summary>The tensor's empty CPU storage (main thread) for Fill.</summary>
        public CPUTensorData Storage(string name, bool asFloat)
        {
            var e = Get(name);
            return new CPUTensorData(e.DType == "F16" && !StoredAsFloat(name, asFloat) ? (int)((e.Bytes + 3) / 4) : e.Length);
        }

        /// <summary>Reads the tensor into its storage; any thread, one at a time, after PrepareToFill.</summary>
        public void Fill(string name, bool asFloat, CPUTensorData data)
        {
            var e = Get(name);
            ReadBytes(e);
            if (e.DType != "F16" || !StoredAsFloat(name, asFloat))
            {
                NativeTensorArray.BlockCopy(_buffer, 0, data.array, 0, (int)e.Bytes);
                return;
            }
            if (_floats.Length < e.Length)
                _floats = new float[e.Length];
            for (int i = 0, b = 0; i < e.Length; i++, b += 2)
                _floats[i] = _halfToFloat[_buffer[b] | (_buffer[b + 1] << 8)];
            NativeTensorArray.Copy(_floats, 0, data.array, 0, e.Length);
        }

        float[] _floats = new float[0];

        /// <summary>What Fill needs of Unity, which only the main thread may ask.</summary>
        public static void PrepareToFill() => HalfToFloat(new byte[0], 0);

        /// <summary>The filled storage as the tensor Load returns (main thread).</summary>
        public Tensor Wrap(string name, bool asFloat, CPUTensorData data, BackendType backend)
        {
            var e = Get(name);
            var shape = new TensorShape(e.Shape);
            var t = e.DType == "I32" ? new Tensor<int>(shape, data)
                : e.DType == "F16" && !StoredAsFloat(name, asFloat) ? new Tensor<short>(shape, data)
                : (Tensor)new Tensor<float>(shape, data);
            if (backend == BackendType.GPUCompute)
                ComputeTensorData.Pin(t);
            return t;
        }

        /// <summary>A tensor's values as float (fp16 converted), for small tensors read on the CPU.</summary>
        public float[] ReadFloats(string name)
        {
            var e = Get(name);
            ReadBytes(e);
            if (e.DType == "F16")
                return HalfToFloat(_buffer, e.Length);
            if (e.DType != "F32")
                throw new NotSupportedException($"{name}: {e.DType} is not a float tensor");
            var r = new float[e.Length];
            Buffer.BlockCopy(_buffer, 0, r, 0, (int)e.Bytes);
            return r;
        }

        /// <summary>An fp16 tensor's values as they are stored.</summary>
        public ushort[] ReadHalves(string name)
        {
            var e = Get(name);
            if (e.DType != "F16")
                throw new NotSupportedException($"{name}: {e.DType} is not an fp16 tensor");
            ReadBytes(e);
            var r = new ushort[e.Length];
            Buffer.BlockCopy(_buffer, 0, r, 0, (int)e.Bytes);
            return r;
        }

        public int[] ReadInts(string name)
        {
            var e = Get(name);
            if (e.DType != "I32")
                throw new NotSupportedException($"{name}: {e.DType} is not an int32 tensor");
            ReadBytes(e);
            var r = new int[e.Length];
            Buffer.BlockCopy(_buffer, 0, r, 0, (int)e.Bytes);
            return r;
        }

        void ReadBytes(Entry e)
        {
            if (_buffer.Length < e.Bytes)
                _buffer = new byte[e.Bytes];
            _stream.Seek(_dataStart + e.Begin, SeekOrigin.Begin);
            ReadExactly(_buffer, (int)e.Bytes);
        }

        void ReadExactly(byte[] into, int count)
        {
            var read = 0;
            while (read < count)
            {
                var n = _stream.Read(into, read, count - read);
                if (n <= 0)
                    throw new EndOfStreamException($"{Path}: truncated file");
                read += n;
            }
        }

        /// <summary>count little-endian fp16 values as float.</summary>
        public static float[] HalfToFloat(byte[] bytes, int count)
        {
            if (_halfToFloat == null)
            {
                var table = new float[65536];
                for (var i = 0; i < table.Length; i++)
                    table[i] = Mathf.HalfToFloat((ushort)i);
                _halfToFloat = table;
            }
            var r = new float[count];
            for (int i = 0, b = 0; i < count; i++, b += 2)
                r[i] = _halfToFloat[bytes[b] | (bytes[b + 1] << 8)];
            return r;
        }

        /// <summary>Lets the staging buffer go (the largest tensor read so far) and closes the file.</summary>
        public void Dispose()
        {
            _buffer = new byte[0];
            _floats = new float[0];
            _stream.Dispose();
        }
    }

    /// <summary>The weights of one network part, by name, on one backend; disposed together.</summary>
    public sealed class WeightSet : IDisposable
    {
        readonly Dictionary<string, Tensor> _tensors = new Dictionary<string, Tensor>();
        public readonly SafetensorsFile File;
        public readonly bool AsFloat;
        public readonly BackendType Backend;
        public long Bytes { get; private set; }

        public WeightSet(SafetensorsFile file, bool asFloat, BackendType backend)
        {
            File = file;
            AsFloat = asFloat;
            Backend = backend;
        }

        public Tensor this[string name]
        {
            get
            {
                if (!_tensors.TryGetValue(name, out var t))
                    Add(name, t = File.Load(name, AsFloat, Backend));
                return t;
            }
        }

        void Add(string name, Tensor t)
        {
            _tensors[name] = t;
            var e = File.Get(name);
            Bytes += t.dataType == DataType.Short ? e.Length * 2L : e.Length * 4L;
        }

        const long BatchBytes = 16 << 20;

        /// <summary>Loads the tensors not there yet while the app draws: another thread reads and converts them, about
        /// 16 MB at a time, and the main thread only wraps the result.</summary>
        public async Task PreloadAsync(IEnumerable<string> names, CancellationToken ct)
        {
            SafetensorsFile.PrepareToFill();
            var batch = new List<(string name, CPUTensorData data)>();
            long bytes = 0;

            async Task Flush()
            {
                if (batch.Count == 0)
                    return;
                try
                {
                    await Task.Run(() =>
                    {
                        foreach (var (name, data) in batch)
                            File.Fill(name, AsFloat, data);
                    });
                }
                catch
                {
                    foreach (var (_, data) in batch)
                        data.Dispose();
                    throw;
                }
                foreach (var (name, data) in batch)
                    Add(name, File.Wrap(name, AsFloat, data, Backend));
                batch.Clear();
                bytes = 0;
                ct.ThrowIfCancellationRequested();
            }

            foreach (var name in names)
            {
                if (_tensors.ContainsKey(name))
                    continue;
                batch.Add((name, File.Storage(name, AsFloat)));
                bytes += File.Get(name).Bytes;
                if (bytes > BatchBytes)
                    await Flush();
            }
            await Flush();
        }

        public int Count => _tensors.Count;

        public void Dispose()
        {
            foreach (var t in _tensors.Values)
                t.Dispose();
            _tensors.Clear();
            Bytes = 0;
        }
    }
}
