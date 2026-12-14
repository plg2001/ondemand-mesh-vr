using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// A mesh shown while it is generated: the tokens the edge streams become triangles (StripDecoder) and one Mesh gets
/// the new ones in place, at most every 100 ms, without allocating per update: on the headset a garbage collection
/// would show as a stutter. Model frame: the generated meshes fill [-0.5, 0.5] almost exactly as the object's frame
/// does (within 2% on 11 of demo_room's 12 objects; the laptop's is lower), so the finished mesh, which has the
/// server's exact transform, replaces it without a jump. Flat normals, as the finished mesh. Triangles without area and
/// repeated ones are left out, as the server does with its own (mesh_io.cleanup): MeshInPainting writes many, and two
/// copies facing opposite ways would flicker.
/// </summary>
public sealed class GrowingMesh
{
    public const double UpdateSeconds = 0.1;

    /// <summary>Made by the Update that shows the first triangle (null until then); whoever shows it owns it
    /// (RuntimeMeshLoader.ShowGrowing).</summary>
    public Mesh Mesh { get; private set; }

    /// <summary>Triangles shown.</summary>
    public int Triangles { get; private set; }

    /// <summary>Tokens received.</summary>
    public int Tokens { get; private set; }

    public StripDecoder Decoder { get; } = new StripDecoder();

    readonly List<int> _kept = new List<int>();            // the decoder's triangles that are part of the mesh
    readonly HashSet<ulong> _seen = new HashSet<ulong>();  // their corners, whatever the order
    int _looked;                                           // the decoder's triangles looked at so far
    readonly List<Vector3> _vertices = new List<Vector3>(), _normals = new List<Vector3>();
    readonly List<int> _indices = new List<int>();
    double _next = double.NegativeInfinity;

    public void Add(int[] ids)
    {
        foreach (var id in ids)
            Decoder.Add(id);
        Tokens += ids.Length;
    }

    /// <summary>Puts the new triangles in the mesh if there are any and the last update is at least 100 ms old; true
    /// when it did.</summary>
    public bool Update(double now)
    {
        if (now < _next)
            return false;
        Look();
        if (_kept.Count == Triangles)
            return false;
        _next = now + UpdateSeconds;
        var c = Decoder.Triangles;
        for (var f = Triangles; f < _kept.Count; f++)
        {
            var at = 9 * _kept[f];
            var a = new Vector3(-c[at], c[at + 1], c[at + 2]);  // glTF axes -> Unity's: x negated
            var b = new Vector3(-c[at + 3], c[at + 4], c[at + 5]);
            var d = new Vector3(-c[at + 6], c[at + 7], c[at + 8]);
            var n = Vector3.Cross(d - a, b - a).normalized;  // the winding of OnDeviceReconstructor.BuildMesh
            _vertices.Add(a);
            _vertices.Add(b);
            _vertices.Add(d);
            for (var k = 0; k < 3; k++)
                _normals.Add(n);
            _indices.Add(3 * f);
            _indices.Add(3 * f + 2);
            _indices.Add(3 * f + 1);
        }
        Triangles = _kept.Count;
        if (Mesh == null)  // the first time, or removed from the scene meanwhile
        {
            Mesh = new Mesh { name = "growing" };
            Mesh.MarkDynamic();
        }
        if (_vertices.Count > 65535)
            Mesh.indexFormat = IndexFormat.UInt32;
        Mesh.SetVertices(_vertices);
        Mesh.SetNormals(_normals);
        Mesh.SetTriangles(_indices, 0, false);
        Mesh.bounds = new Bounds(Vector3.zero, Vector3.one * 1.01f);  // the model's box: no recalculation
        return true;
    }

    /// <summary>The finished mesh, 9 floats per triangle in the object's frame (glTF axes): what is kept of the first
    /// raw triangles, placed as the server placed its own, (p - centre) * scale. (A sequence cut short may end with
    /// a triangle here that the server's does not have.)</summary>
    public float[] Finished(int raw, double[] centre, double scale)
    {
        Look();
        var count = 0;
        while (count < _kept.Count && _kept[count] < raw)
            count++;
        var triangles = new float[9 * count];
        for (var i = 0; i < triangles.Length; i++)
            triangles[i] = (float)((Decoder.Triangles[9 * _kept[i / 9] + i % 9] - centre[i % 3]) * scale);
        return triangles;
    }

    /// <summary>The finished mesh when there is no server to say how to place it: as its canonical() does, the box
    /// centred and its longest side 1. Empty without triangles.</summary>
    public float[] Finished()
    {
        Look();
        double[] lo = { double.MaxValue, double.MaxValue, double.MaxValue }, hi = { double.MinValue, double.MinValue, double.MinValue };
        foreach (var f in _kept)
            for (var i = 0; i < 9; i++)
            {
                var x = Decoder.Triangles[9 * f + i];
                lo[i % 3] = Math.Min(lo[i % 3], x);
                hi[i % 3] = Math.Max(hi[i % 3], x);
            }
        if (_kept.Count == 0)
            return Array.Empty<float>();
        var size = Math.Max(hi[0] - lo[0], Math.Max(hi[1] - lo[1], hi[2] - lo[2]));
        return Finished(int.MaxValue, new[] { (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2 }, 1 / Math.Max(size, 1e-9));
    }

    /// <summary>Goes through the decoder's new triangles: one with area whose corners are not those of another is part
    /// of the mesh. On the tokens' grid (128 steps per axis), where both are exact.</summary>
    void Look()
    {
        var c = Decoder.Triangles;
        for (; _looked < c.Count / 9; _looked++)
        {
            var at = 9 * _looked;
            int ax = Grid(c[at]), ay = Grid(c[at + 1]), az = Grid(c[at + 2]);
            int bx = Grid(c[at + 3]), by = Grid(c[at + 4]), bz = Grid(c[at + 5]);
            int dx = Grid(c[at + 6]), dy = Grid(c[at + 7]), dz = Grid(c[at + 8]);
            int ux = bx - ax, uy = by - ay, uz = bz - az, vx = dx - ax, vy = dy - ay, vz = dz - az;
            if (uy * vz == uz * vy && uz * vx == ux * vz && ux * vy == uy * vx)
                continue;  // its corners are on one line
            ulong a = Corner(ax, ay, az), b = Corner(bx, by, bz), d = Corner(dx, dy, dz);
            if (a > b) (a, b) = (b, a);
            if (b > d) (b, d) = (d, b);
            if (a > b) (a, b) = (b, a);
            if (_seen.Add(a << 42 | b << 21 | d))
                _kept.Add(_looked);
        }
    }

    static int Grid(float x) => (int)Math.Round((x + 0.5) * 128);

    static ulong Corner(int x, int y, int z) => (ulong)(x << 14 | y << 7 | z);
}
