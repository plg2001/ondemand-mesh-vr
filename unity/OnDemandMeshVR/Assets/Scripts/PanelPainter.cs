using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// Flat shapes in one mesh, drawn with one call: rectangles, lines, discs. Coordinates in millimetres of the panel, x to the
/// right and y down; Rise is where y = 0 is, in mm above the mesh's origin. Clear and draw again as often as needed: after
/// the first time nothing is allocated.
/// </summary>
public sealed class PanelPainter
{
    readonly List<Vector3> _vertices = new List<Vector3>();
    readonly List<Color> _colors = new List<Color>();
    readonly List<int> _indices = new List<int>();
    readonly float _width;

    public readonly Mesh Mesh = new Mesh { name = "panel" };
    public float Rise;

    /// <param name="width">of the panel in mm: the mesh's origin is in its middle</param>
    public PanelPainter(float width)
    {
        _width = width;
        Mesh.MarkDynamic();
        Mesh.bounds = new Bounds(Vector3.zero, Vector3.one);  // the panel is half a metre at most: never recalculated
    }

    public void Clear()
    {
        _vertices.Clear();
        _colors.Clear();
        _indices.Clear();
    }

    public void Apply()
    {
        Mesh.Clear();  // keeps the bounds below
        Mesh.SetVertices(_vertices);
        Mesh.SetColors(_colors);
        Mesh.SetTriangles(_indices, 0, false);
        Mesh.bounds = new Bounds(Vector3.zero, Vector3.one);
    }

    int Add(float x, float y, Color c)
    {
        _vertices.Add(new Vector3((x - 0.5f * _width) * 0.001f, (Rise - y) * 0.001f, 0f));
        _colors.Add(c);
        return _vertices.Count - 1;
    }

    void Triangle(int a, int b, int c)
    {
        _indices.Add(a);
        _indices.Add(b);
        _indices.Add(c);
    }

    public void Rect(float x, float y, float w, float h, Color color)
    {
        var c = color.linear;  // the project's colour space is linear: vertex colours are not converted by Unity
        int a = Add(x, y, c), b = Add(x + w, y, c), d = Add(x, y + h, c), e = Add(x + w, y + h, c);
        Triangle(a, b, d);
        Triangle(b, e, d);
    }

    public void RoundRect(float x, float y, float w, float h, float r, Color color)
    {
        const int steps = 5;  // per corner
        var c = color.linear;
        var middle = Add(x + 0.5f * w, y + 0.5f * h, c);
        var first = _vertices.Count;
        for (var k = 0; k < 4; k++)
            for (var i = 0; i <= steps; i++)
            {
                var a = (k + (float)i / steps) * 0.5f * Mathf.PI;  // from the right, going down
                float cx = k is 0 or 3 ? x + w - r : x + r, cy = k < 2 ? y + h - r : y + r;
                Add(cx + r * Mathf.Cos(a), cy + r * Mathf.Sin(a), c);
            }
        var n = _vertices.Count - first;
        for (var i = 0; i < n; i++)
            Triangle(middle, first + i, first + (i + 1) % n);
    }

    public void Disc(float x, float y, float r, Color color) => Ring(x, y, 0f, r, color);

    public void Ring(float x, float y, float inner, float outer, Color color)
    {
        const int around = 16;
        var c = color.linear;
        var first = _vertices.Count;
        for (var i = 0; i < around; i++)
        {
            var a = 2f * Mathf.PI * i / around;
            Add(x + inner * Mathf.Cos(a), y + inner * Mathf.Sin(a), c);
            Add(x + outer * Mathf.Cos(a), y + outer * Mathf.Sin(a), c);
        }
        for (var i = 0; i < around; i++)
        {
            int a = first + 2 * i, b = first + 2 * ((i + 1) % around);
            Triangle(a, a + 1, b);
            Triangle(b, a + 1, b + 1);
        }
    }

    public void Line(float x0, float y0, float x1, float y1, float width, Color color)
    {
        var c = color.linear;
        float dx = x1 - x0, dy = y1 - y0, s = 0.5f * width / Mathf.Max(Mathf.Sqrt(dx * dx + dy * dy), 1e-4f);
        dx *= s;
        dy *= s;  // half the width, also beyond the ends: the corners of a path are closed
        int a = Add(x0 - dx - dy, y0 - dy + dx, c), b = Add(x0 - dx + dy, y0 - dy - dx, c),
            d = Add(x1 + dx - dy, y1 + dy + dx, c), e = Add(x1 + dx + dy, y1 + dy - dx, c);
        Triangle(a, b, d);
        Triangle(b, e, d);
    }

    /// <summary>Lines through these points (x, y, x, y...), moved by (x, y).</summary>
    public void Path(float x, float y, float[] points, float width, Color color)
    {
        for (var i = 0; i + 3 < points.Length; i += 2)
            Line(x + points[i], y + points[i + 1], x + points[i + 2], y + points[i + 3], width, color);
    }
}
