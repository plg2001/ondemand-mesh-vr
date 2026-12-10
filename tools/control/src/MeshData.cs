// The meshes the session produces, read and drawn by the panel itself: the headset's OBJ files and the server's
// .glb files, shaded grey from the sketches' viewpoint (azimuth 45°, elevation 30°) with a z-buffer in software, as the
// approved mockup shows them.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;

namespace EdgeControl;

sealed class MeshData
{
    public float[] Positions = new float[0];  // x, y, z per vertex
    public int[] Indices = new int[0];        // three per triangle
    public int Triangles => Indices.Length / 3;

    /// <summary>"v x y z" and "f a b c" lines (indices from 1, "a/b/c" forms and polygons fanned into triangles).</summary>
    public static MeshData LoadObj(string path)
    {
        var positions = new List<float>();
        var indices = new List<int>();
        foreach (var raw in File.ReadLines(path))
        {
            var line = raw.Trim();
            if (line.StartsWith("v "))
            {
                var p = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                for (int i = 1; i <= 3; i++) positions.Add(float.Parse(p[i], CultureInfo.InvariantCulture));
            }
            else if (line.StartsWith("f "))
            {
                var p = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries).Skip(1)
                            .Select(t => int.Parse(t.Split('/')[0], CultureInfo.InvariantCulture)).ToArray();
                int count = positions.Count / 3;
                int Index(int i) => i > 0 ? i - 1 : count + i;
                for (int i = 1; i + 1 < p.Length; i++)
                {
                    indices.Add(Index(p[0]));
                    indices.Add(Index(p[i]));
                    indices.Add(Index(p[i + 1]));
                }
            }
        }
        return new MeshData { Positions = positions.ToArray(), Indices = indices.ToArray() };
    }

    /// <summary>The first primitive of a binary glTF: POSITION (float VEC3) and its indices, or a triangle soup.</summary>
    public static MeshData LoadGlb(string path)
    {
        var bytes = File.ReadAllBytes(path);
        if (bytes.Length < 20 || BitConverter.ToUInt32(bytes, 0) != 0x46546C67) throw new InvalidDataException($"{path}: not a .glb");
        int jsonLength = BitConverter.ToInt32(bytes, 12);
        var json = Json.Parse(Encoding.UTF8.GetString(bytes, 20, jsonLength));
        int binStart = 20 + jsonLength + 8;
        var accessors = (object[])json["accessors"];
        var views = (object[])json["bufferViews"];
        var primitive = (Dictionary<string, object>)((object[])((Dictionary<string, object>)((object[])json["meshes"])[0])["primitives"])[0];
        var attributes = (Dictionary<string, object>)primitive["attributes"];

        int Offset(Dictionary<string, object> accessor)
        {
            var view = (Dictionary<string, object>)views[(int)(Json.Num(accessor, "bufferView") ?? 0)];
            return binStart + (int)(Json.Num(view, "byteOffset") ?? 0) + (int)(Json.Num(accessor, "byteOffset") ?? 0);
        }

        var pos = (Dictionary<string, object>)accessors[(int)Json.Num(attributes, "POSITION")];
        int vertices = (int)Json.Num(pos, "count");
        var positions = new float[vertices * 3];
        Buffer.BlockCopy(bytes, Offset(pos), positions, 0, positions.Length * 4);
        int[] indices;
        if (primitive.ContainsKey("indices"))
        {
            var acc = (Dictionary<string, object>)accessors[(int)Json.Num(primitive, "indices")];
            int count = (int)Json.Num(acc, "count"), at = Offset(acc), type = (int)Json.Num(acc, "componentType");
            indices = new int[count];
            for (int i = 0; i < count; i++)
                indices[i] = type == 5125 ? (int)BitConverter.ToUInt32(bytes, at + 4 * i)
                    : type == 5123 ? BitConverter.ToUInt16(bytes, at + 2 * i) : bytes[at + i];
        }
        else indices = Enumerable.Range(0, vertices).ToArray();
        return new MeshData { Positions = positions, Indices = indices };
    }

    public static MeshData Load(string path) =>
        path.EndsWith(".glb", StringComparison.OrdinalIgnoreCase) ? LoadGlb(path) : LoadObj(path);

    /// <summary>The same mesh with its bounding box centred and its longest side 1 (the objects' local frame).</summary>
    public MeshData Canonical()
    {
        var lo = new[] { float.MaxValue, float.MaxValue, float.MaxValue };
        var hi = new[] { float.MinValue, float.MinValue, float.MinValue };
        for (int i = 0; i < Positions.Length; i++)
        {
            lo[i % 3] = Math.Min(lo[i % 3], Positions[i]);
            hi[i % 3] = Math.Max(hi[i % 3], Positions[i]);
        }
        float longest = Math.Max(1e-9f, Enumerable.Range(0, 3).Max(a => hi[a] - lo[a]));
        var p = new float[Positions.Length];
        for (int i = 0; i < p.Length; i++) p[i] = (Positions[i] - (lo[i % 3] + hi[i % 3]) / 2) / longest;
        return new MeshData { Positions = p, Indices = (int[])Indices.Clone() };
    }
}

static class MeshRender
{
    /// <summary>The mesh shaded grey on white (60 + 160 · light: the faces towards the camera stay visible on white), seen
    /// from azimuth/elevation, filling the image.</summary>
    public static Bitmap Shade(MeshData mesh, int size, double azimuthDeg = 45, double elevationDeg = 30)
    {
        var m = mesh.Canonical();
        double az = azimuthDeg * Math.PI / 180, el = elevationDeg * Math.PI / 180;
        var toCamera = new[] { Math.Cos(el) * Math.Sin(az), Math.Sin(el), Math.Cos(el) * Math.Cos(az) };
        var right = Normalize(Cross(new[] { 0.0, 1, 0 }, toCamera));
        var up = Cross(toCamera, right);
        var light = Normalize(new[] { 0.3, 0.5, 0.8 });

        int n = m.Positions.Length / 3;
        var sx = new double[n];
        var sy = new double[n];
        var sz = new double[n];
        double radius = 1e-9;
        for (int i = 0; i < n; i++)
        {
            var p = new double[] { m.Positions[3 * i], m.Positions[3 * i + 1], m.Positions[3 * i + 2] };
            sx[i] = Dot(p, right);
            sy[i] = Dot(p, up);
            sz[i] = Dot(p, toCamera);
            radius = Math.Max(radius, Math.Sqrt(Dot(p, p)));
        }
        double scale = 0.46 * size / radius;
        for (int i = 0; i < n; i++)
        {
            sx[i] = size / 2.0 + sx[i] * scale;
            sy[i] = size / 2.0 - sy[i] * scale;
        }

        var depth = new double[size * size];
        for (int i = 0; i < depth.Length; i++) depth[i] = double.NegativeInfinity;
        var pixels = new int[size * size];
        for (int i = 0; i < pixels.Length; i++) pixels[i] = unchecked((int)0xFFFFFFFF);
        for (int t = 0; t + 2 < m.Indices.Length; t += 3)
        {
            int a = m.Indices[t], b = m.Indices[t + 1], c = m.Indices[t + 2];
            // the face's normal in camera space, turned towards the camera (the app draws both sides)
            var e1 = new[] { sx[b] - sx[a], -(sy[b] - sy[a]), sz[b] - sz[a] };
            var e2 = new[] { sx[c] - sx[a], -(sy[c] - sy[a]), sz[c] - sz[a] };
            var normal = Normalize(Cross(e1, e2));
            if (double.IsNaN(normal[0])) continue;
            if (normal[2] < 0) normal = normal.Select(v => -v).ToArray();
            int grey = (int)Math.Round(60 + 160 * Math.Max(0, Math.Min(1, Dot(normal, light))));
            int color = unchecked((int)0xFF000000) | (grey << 16) | (grey << 8) | grey;
            int x0 = Math.Max(0, (int)Math.Floor(Math.Min(sx[a], Math.Min(sx[b], sx[c]))));
            int x1 = Math.Min(size - 1, (int)Math.Ceiling(Math.Max(sx[a], Math.Max(sx[b], sx[c]))));
            int y0 = Math.Max(0, (int)Math.Floor(Math.Min(sy[a], Math.Min(sy[b], sy[c]))));
            int y1 = Math.Min(size - 1, (int)Math.Ceiling(Math.Max(sy[a], Math.Max(sy[b], sy[c]))));
            double area = (sx[b] - sx[a]) * (sy[c] - sy[a]) - (sx[c] - sx[a]) * (sy[b] - sy[a]);
            if (Math.Abs(area) < 1e-12) continue;
            for (int y = y0; y <= y1; y++)
                for (int x = x0; x <= x1; x++)
                {
                    double px = x + 0.5, py = y + 0.5;
                    double w0 = ((sx[b] - px) * (sy[c] - py) - (sx[c] - px) * (sy[b] - py)) / area;
                    double w1 = ((sx[c] - px) * (sy[a] - py) - (sx[a] - px) * (sy[c] - py)) / area;
                    double w2 = 1 - w0 - w1;
                    if (w0 < 0 || w1 < 0 || w2 < 0) continue;
                    double z = w0 * sz[a] + w1 * sz[b] + w2 * sz[c];
                    int k = y * size + x;
                    if (z <= depth[k]) continue;
                    depth[k] = z;
                    pixels[k] = color;
                }
        }
        var bitmap = new Bitmap(size, size, PixelFormat.Format32bppArgb);
        var data = bitmap.LockBits(new Rectangle(0, 0, size, size), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
        for (int y = 0; y < size; y++) Marshal.Copy(pixels, y * size, data.Scan0 + y * data.Stride, size);
        bitmap.UnlockBits(data);
        return bitmap;
    }

    static double Dot(double[] a, double[] b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    static double[] Cross(double[] a, double[] b) =>
        new[] { a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0] };
    static double[] Normalize(double[] v)
    {
        var l = Math.Sqrt(Dot(v, v));
        return v.Select(x => x / l).ToArray();
    }
}

/// <summary>Shaded thumbnails of mesh files, drawn once per file version and size.</summary>
static class MeshThumbs
{
    static readonly Dictionary<(string, DateTime, int), Bitmap> Cache = new Dictionary<(string, DateTime, int), Bitmap>();

    /// <summary>The thumbnail, or null when the file is missing or unreadable.</summary>
    public static Bitmap Get(string path, int size)
    {
        if (string.IsNullOrEmpty(path) || !File.Exists(path)) return null;
        var key = (path, File.GetLastWriteTimeUtc(path), size);
        if (Cache.TryGetValue(key, out var hit)) return hit;
        try
        {
            var image = MeshRender.Shade(MeshData.Load(path), size);
            Cache[key] = image;
            return image;
        }
        catch (Exception ex) when (ex is IOException || ex is InvalidDataException || ex is FormatException ||
                                   ex is IndexOutOfRangeException || ex is ArgumentException || ex is InvalidCastException ||
                                   ex is KeyNotFoundException || ex is NullReferenceException)
        {
            return null;
        }
    }
}
