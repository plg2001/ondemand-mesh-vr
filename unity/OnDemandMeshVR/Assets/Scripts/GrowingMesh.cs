using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>What the tokens of a mesh are, and where they go in the object's frame: (p - Centre) * Scale.</summary>
public sealed class PiecesFrame
{
    public bool Vertices;  // FastMesh: its tokens are vertices
    public double[] Centre = { 0, 0, 0 };
    public double Scale = 1;

    /// <summary>A sketch model's: triangles in its own frame. The meshes fill [-0.5, 0.5] almost exactly as the object's
    /// frame does (within 2% on 11 of demo_room's 12 objects; the laptop's is lower), and where they really go is only
    /// known at the end.</summary>
    public static readonly PiecesFrame Model = new PiecesFrame();

    public static PiecesFrame Of(StreamStart s) =>
        new PiecesFrame { Vertices = s.pieces == "vertices", Centre = s.centre, Scale = s.scale };

    /// <summary>A point of the tokens' grid in Unity's axes (glTF: x negated), local to the object.</summary>
    public Vector3 Place(float x, float y, float z) =>
        new Vector3(-(float)((x - Centre[0]) * Scale), (float)((y - Centre[1]) * Scale), (float)((z - Centre[2]) * Scale));

    public bool Same(PiecesFrame o) =>
        Vertices == o.Vertices && Math.Abs(Scale - o.Scale) < 1e-9 && Math.Abs(Centre[0] - o.Centre[0]) < 1e-9 &&
        Math.Abs(Centre[1] - o.Centre[1]) < 1e-9 && Math.Abs(Centre[2] - o.Centre[2]) < 1e-9;
}

/// <summary>
/// A mesh shown while it is generated: the tokens become triangles (StripDecoder), or FastMesh's vertices (VertexDecoder)
/// drawn as dots, and one Mesh gets the new ones in place, at most every 100 ms, without allocating per update: on the
/// headset a garbage collection would show as a stutter. They are where the finished mesh will be (PiecesFrame), which
/// replaces them without a jump. Flat normals, as the finished mesh. Triangles without area and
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

    /// <summary>Vertices shown, while there are no triangles yet (FastMesh).</summary>
    public int Vertices { get; private set; }

    /// <summary>There is something to see.</summary>
    public bool Any => Triangles + Vertices > 0;

    public readonly PiecesFrame Frame;

    /// <summary>Tokens received.</summary>
    public int Tokens { get; private set; }

    public StripDecoder Decoder { get; } = new StripDecoder();
    readonly VertexDecoder _dots = new VertexDecoder();

    readonly List<int> _kept = new List<int>();            // the decoder's triangles that are part of the mesh
    readonly HashSet<ulong> _seen = new HashSet<ulong>();  // their corners, whatever the order
    int _looked;                                           // the decoder's triangles looked at so far
    readonly List<Vector3> _vertices = new List<Vector3>(), _normals = new List<Vector3>();
    readonly List<int> _indices = new List<int>();
    double _next = double.NegativeInfinity;
    int _latest;                                           // where the last update's pieces begin in _vertices

    public GrowingMesh(PiecesFrame frame = null) => Frame = frame ?? PiecesFrame.Model;

    public void Add(int[] ids)
    {
        foreach (var id in ids)
            if (Frame.Vertices)
                _dots.Add(id);
            else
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
        if (_kept.Count == Triangles && _dots.Vertices.Count == 3 * Vertices)
            return false;
        _next = now + UpdateSeconds;
        _latest = _vertices.Count;
        for (; Vertices < _dots.Vertices.Count / 3; Vertices++)
            AddDot(Frame.Place(_dots.Vertices[3 * Vertices], _dots.Vertices[3 * Vertices + 1], _dots.Vertices[3 * Vertices + 2]));
        var c = Decoder.Triangles;
        for (var f = Triangles; f < _kept.Count; f++)
        {
            var at = 9 * _kept[f];
            var a = Frame.Place(c[at], c[at + 1], c[at + 2]);
            var b = Frame.Place(c[at + 3], c[at + 4], c[at + 5]);
            var d = Frame.Place(c[at + 6], c[at + 7], c[at + 8]);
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
        Mesh.bounds = new Bounds(Frame.Place(0, 0, 0), Vector3.one * (float)(Frame.Scale * 1.01 + 2 * DotRadius));  // the model's box: no recalculation
        return true;
    }

    // How near a piece reaches the points of the object's cloud, whose longest side is 1: a triangle those on it (the
    // model's surface is not exactly the cloud's), a vertex those around it, or it would be lost among them.
    const float TriangleReach = 0.03f, DotReach = 0.08f;

    /// <summary>The last update was the first: all the pieces are new.</summary>
    public bool Begins => _latest == 0;

    /// <summary>Where the model is: the last vertex of what is shown, in the object's frame.</summary>
    public Vector3 Head => Frame.Vertices ? 0.5f * (_vertices[^6] + _vertices[^5]) : _vertices[^1];

    /// <summary>A piece added by the last update is at this point of the object's cloud: the point can go.</summary>
    public bool Reaches(Vector3 p)
    {
        if (Frame.Vertices)
        {
            for (var i = _latest; i < _vertices.Count; i += Corners.Length)
                if ((p - 0.5f * (_vertices[i] + _vertices[i + 1])).sqrMagnitude < DotReach * DotReach)
                    return true;
            return false;
        }
        for (var i = _latest; i < _vertices.Count; i += 3)
        {
            var off = Vector3.Dot(_normals[i], p - _vertices[i]);  // from its plane: rules most of them out
            if (off < TriangleReach && off > -TriangleReach &&
                Distance2(p, _vertices[i], _vertices[i + 1], _vertices[i + 2], _normals[i]) < TriangleReach * TriangleReach)
                return true;
        }
        return false;
    }

    /// <summary>Squared distance from a point to a triangle (n: its unit normal).</summary>
    static float Distance2(Vector3 p, Vector3 a, Vector3 b, Vector3 c, Vector3 n)
    {
        float ab = Beyond(p, a, b, n), bc = Beyond(p, b, c, n), ca = Beyond(p, c, a, n);
        if ((ab > 0 && bc > 0 && ca > 0) || (ab < 0 && bc < 0 && ca < 0))  // above its inside (never without a normal)
        {
            var off = Vector3.Dot(n, p - a);
            return off * off;
        }
        return Mathf.Min(ToEdge(p, a, b), Mathf.Min(ToEdge(p, b, c), ToEdge(p, c, a)));
    }

    static float Beyond(Vector3 p, Vector3 a, Vector3 b, Vector3 n) => Vector3.Dot(Vector3.Cross(b - a, p - a), n);

    static float ToEdge(Vector3 p, Vector3 a, Vector3 b)
    {
        var ab = b - a;
        return (p - a - Mathf.Clamp01(Vector3.Dot(p - a, ab) / ab.sqrMagnitude) * ab).sqrMagnitude;
    }

    const float DotRadius = 0.012f;  // of the object's longest side: 2 cm across on a chair
    static readonly Vector3[] Corners = { Vector3.right, Vector3.left, Vector3.up, Vector3.down, Vector3.forward, Vector3.back };

    /// <summary>A vertex as a small octahedron: 6 corners with their own normals, 8 faces.</summary>
    void AddDot(Vector3 at)
    {
        var first = _vertices.Count;
        foreach (var corner in Corners)
        {
            _vertices.Add(at + corner * DotRadius);
            _normals.Add(corner);
        }
        for (var x = 0; x < 2; x++)
            for (var y = 2; y < 4; y++)
                for (var z = 4; z < 6; z++)
                {
                    var outward = ((x + y + z) & 1) == 0;  // clockwise seen from outside
                    _indices.Add(first + x);
                    _indices.Add(first + (outward ? y : z));
                    _indices.Add(first + (outward ? z : y));
                }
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
