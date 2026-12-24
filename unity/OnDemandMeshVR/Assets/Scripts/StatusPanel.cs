using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using TMPro;
using UnityEngine;

/// <summary>
/// The status panel of the headset, small, low on the left of the view. On top who is working: the edge server and the headset
/// (amber = it is making meshes), the link between them (its dots run when something is coming) and the server's lamp.
/// Below, a tile for every object of the room, always the same one: grey = waiting (its sketch, or some of its points), amber =
/// being made, with the mesh growing over the sketch, a bar and the seconds left; light = finished. However many are made
/// together the panel stays the same size. At the bottom the speed, the model, the headset's temperature.
/// With nothing being made it folds down to the line on top.
/// The tiles draw the room's own meshes and sketches (the same memory, no copies), without lights; everything flat is
/// two meshes painted again four times a second (PanelPainter).
/// </summary>
public class StatusPanel : MonoBehaviour
{
    public enum Edge { NotUsed, Starting, Online, Offline }

    /// <summary>What the scene says, four times a second.</summary>
    public struct Status
    {
        public Edge Edge;
        public bool EdgeWorks, HeadsetWorks;  // making meshes now
        public bool Coming;                   // something is coming from the edge
        public string Model;
        public float Fps, Temperature;        // NaN = not known
        public string Alert;                  // "" = nothing wrong; takes the place of the line at the bottom
        public bool Busy;                     // something is being made: open
    }

    // the panel in millimetres, y down from its top
    const float Width = 372f, HeaderHeight = 58f, Side = 10f, Gap = 5f, TileHeight = 76f, RowGap = 8f, FooterHeight = 50f;
    const float LinkFrom = 142f, LinkTo = 240f;
    // where it is: metres from the eyes, degrees to the left and below where the head points (of its middle when open)
    const float Distance = 1.0f, ToTheLeft = 23f, Below = 24f;
    const float Lag = 0.08f;     // seconds it takes to come along with the head
    const float FoldAfter = 6f;  // seconds with nothing being made

    static readonly Color Back = Hex(0x14181d), Tile = Hex(0x262e37), Rule = Hex(0x3a444e), Amber = Hex(0xf0a72a),
        Ice = Hex(0xcfe6f5), White = Hex(0xeef3f7), Grey = Hex(0x9fb0bf), Slate = Hex(0x7a8896), Faint = Hex(0x55616c),
        Green = Hex(0x5fd08a), Red = Hex(0xff6b63);

    static Color Hex(int rgb, float a = 1f) => new Color((rgb >> 16) / 255f, (rgb >> 8 & 255) / 255f, (rgb & 255) / 255f, a);

    // the two icons, 32 mm wide
    static readonly float[][] ServerIcon =
    {
        new[] { 5f, 4, 27, 4, 27, 13, 5, 13, 5, 4 }, new[] { 5f, 18, 27, 18, 27, 27, 5, 27, 5, 18 },
        new[] { 9f, 8.5f, 10, 8.5f }, new[] { 9f, 22.5f, 10, 22.5f }, new[] { 16f, 8.5f, 23, 8.5f }, new[] { 16f, 22.5f, 23, 22.5f }
    };
    static readonly float[][] HeadsetIcon =
    {
        new[] { 3f, 10, 29, 10, 29, 24, 20, 24, 16, 20, 12, 24, 3, 24, 3, 10 },
        new[] { 7f, 10, 8.4f, 7.6f, 11, 6, 16, 5.4f, 21, 6, 23.6f, 7.6f, 25, 10 }
    };

    /// <summary>An object of the room in its tile.</summary>
    sealed class Cell
    {
        public SceneObject Object;
        public float X, Y;                       // the tile's corner in the body, mm
        public Transform Pivot;                  // at the middle of the picture, 1 = the object's longest side
        public MeshRenderer Sketch, Dots, Mini;  // Sketch null if it has none
        public Material Stroke, Dot;
        public MeshFilter MiniMesh;
        public Transform MiniTransform;
        public Mesh DotsMesh, Shown;
        public int Tokens;                       // seen at the last count
        public float Part = -1f;                 // of the bar; negative = nobody knows
        public int Seconds = -1;                 // left; negative = nobody knows
    }

    enum Look { Waiting, Working, Stopped, Done, Failed, Out }

    readonly List<Cell> _cells = new List<Cell>();
    Transform _head, _body, _top, _flow;
    PanelPainter _paper, _sheet;                 // the background and the line on top; the tiles' flat part
    TextMeshPro _left, _right, _footer;
    TextMeshPro[] _rows;
    MeshRenderer _flowRenderer;
    Material _flat, _made, _done, _failed;
    float _tileWidth, _bodyHeight;
    int _columns;
    readonly StringBuilder _line = new StringBuilder();
    Status _status = new Status { Model = "", Alert = "", Fps = float.NaN, Temperature = float.NaN };

    const int Bars = 24;
    readonly float[] _rates = new float[Bars];
    float _lastBar, _lastCount;
    float _open, _lastNews = float.NegativeInfinity;
    bool _placed;
    Quaternion _turn = Quaternion.identity;  // the head's, a moment ago

    /// <summary>Tokens per second, of all the objects being made.</summary>
    public float Rate { get; private set; }

    // ------------------------------------------------------------------ building
    public static StatusPanel Create(Transform head)
    {
        var panel = new GameObject("Status Panel").AddComponent<StatusPanel>();
        panel._head = head;
        panel.Build();
        return panel;
    }

    void Build()
    {
        var shader = Resources.Load<Shader>("StatusPanel");
        _flat = new Material(shader);
        Material Solid(Color color)
        {
            var m = new Material(shader) { color = color, renderQueue = 2450 };  // before what is transparent, writing depth
            m.SetFloat("_Mode", 1f);
            m.SetFloat("_Src", (float)UnityEngine.Rendering.BlendMode.One);
            m.SetFloat("_Dst", (float)UnityEngine.Rendering.BlendMode.Zero);
            m.SetFloat("_ZWrite", 1f);
            return m;
        }
        (_made, _done, _failed) = (Solid(Amber), Solid(Ice), Solid(Red));

        _paper = new PanelPainter(Width);
        Part("Paper", transform, _paper.Mesh, _flat, 1);
        _top = Node("Top", transform);
        _left = Label("Edge", _top, 56f, 16f, 84f, 38f, TextAlignmentOptions.TopLeft);
        _right = Label("Headset", _top, 244f, 16f, 82f, 38f, TextAlignmentOptions.TopRight);
        _left.lineSpacing = _right.lineSpacing = 8f;
        var dots = new PanelPainter(Width);
        var count = (int)((LinkTo - LinkFrom) / 10f);
        for (var i = 0; i < count; i++)  // fading at the ends, where they come and go as they run
            dots.Disc(LinkFrom + 10f * i, 0f, 1.5f, new Color(Amber.r, Amber.g, Amber.b, Mathf.Clamp01(Mathf.Min(i, count - 1 - i) / 2f)));
        dots.Apply();
        _flowRenderer = Part("Flow", _top, dots.Mesh, _flat, 2);
        _flow = _flowRenderer.transform;
        _body = Node("Body", transform);
        _sheet = new PanelPainter(Width);
        Part("Sheet", _body, _sheet.Mesh, _flat, 2);
        _bodyHeight = FooterHeight;
        _footer = Label("Footer", _body, 0f, 0f, Width - 2 * Side, 20f, TextAlignmentOptions.Left);
        Fold(0f);
    }

    static Transform Node(string name, Transform parent)
    {
        var t = new GameObject(name).transform;
        t.SetParent(parent, false);
        return t;
    }

    static MeshRenderer Part(string name, Transform parent, Mesh mesh, Material material, int order)
    {
        var t = Node(name, parent);
        t.gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
        var r = t.gameObject.AddComponent<MeshRenderer>();
        r.sharedMaterial = material;
        r.sortingOrder = order;
        r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        r.receiveShadows = false;
        r.lightProbeUsage = UnityEngine.Rendering.LightProbeUsage.Off;
        r.reflectionProbeUsage = UnityEngine.Rendering.ReflectionProbeUsage.Off;
        return r;
    }

    /// <summary>A text in the rectangle (x, y, w, h) of its parent, in mm, y down.</summary>
    static TextMeshPro Label(string name, Transform parent, float x, float y, float w, float h, TextAlignmentOptions alignment)
    {
        var t = Node(name, parent).gameObject.AddComponent<TextMeshPro>();
        t.rectTransform.sizeDelta = new Vector2(w, h) * 0.001f;
        t.fontSize = 0.14f;  // 3D TextMeshPro: 1 = 0.1 m em height
        t.alignment = alignment;
        t.textWrappingMode = TextWrappingModes.NoWrap;
        t.overflowMode = TextOverflowModes.Truncate;
        t.color = White;
        t.richText = true;
        t.text = "";
        t.sortingOrder = 4;
        Put(t, x, y);
        return t;
    }

    /// <summary>The text's corner at (x, y) mm of its parent, y down.</summary>
    static void Put(TextMeshPro t, float x, float y)
    {
        var size = t.rectTransform.sizeDelta;
        t.transform.localPosition = new Vector3((x - 0.5f * Width) * 0.001f + 0.5f * size.x, -0.001f * y - 0.5f * size.y, -0.001f);
    }

    /// <summary>The objects of the room, once it is loaded.</summary>
    public void SetRoom(IReadOnlyList<SceneObject> objects)
    {
        if (_cells.Count > 0 || objects.Count == 0)
            return;
        var rows = objects.Count <= 14 ? 2 : 3;
        _columns = Mathf.Max(6, Mathf.CeilToInt((float)objects.Count / rows));
        rows = Mathf.CeilToInt((float)objects.Count / _columns);
        _tileWidth = (Width - 2 * Side - (_columns - 1) * Gap) / _columns;
        _bodyHeight = rows * (TileHeight + RowGap) + FooterHeight;
        _body.localPosition = Vector3.zero;
        for (var i = 0; i < objects.Count; i++)
            _cells.Add(MakeCell(objects[i], Side + i % _columns * (_tileWidth + Gap), i / _columns * (TileHeight + RowGap)));
        _rows = new TextMeshPro[rows];
        for (var r = 0; r < rows; r++)
        {
            _rows[r] = Label($"Seconds {r + 1}", _body, 0f, r * (TileHeight + RowGap) + 58f, Width, 17f, TextAlignmentOptions.Left);
            _rows[r].fontSize = 0.13f;
        }
        _footer.overflowMode = TextOverflowModes.Ellipsis;
        Put(_footer, Side + 2f, _bodyHeight - FooterHeight + 18f);
        Fold(_open);
    }

    Cell MakeCell(SceneObject o, float x, float y)
    {
        var shader = _flat.shader;
        var cell = new Cell { Object = o, X = x, Y = y, Pivot = Node(o.objectId, _body) };
        var picture = Mathf.Min(_tileWidth - 2f, 50f);
        cell.Pivot.localPosition = new Vector3((x + 0.5f * _tileWidth - 0.5f * Width) * 0.001f, -0.001f * (y + 35f), 0f);
        // the frame of the sketch fills the picture, and the mesh is seen as the sketch was drawn: one replaces the other
        cell.Pivot.localScale = Vector3.one * (0.001f * picture / o.SketchSide);
        if (o.SketchTexture != null)
        {
            cell.Stroke = new Material(shader);
            cell.Stroke.SetFloat("_Mode", 2f);
            cell.Stroke.SetTexture("_Sketch", o.SketchTexture);
            cell.Sketch = Part("Sketch", cell.Pivot, QuadMesh(), cell.Stroke, 3);
            cell.Sketch.transform.localScale = Vector3.one * o.SketchSide;
        }
        var seen = Quaternion.Inverse(Quaternion.LookRotation(-o.SketchFrom, Vector3.up));
        cell.DotsMesh = DotsMesh(o.LocalPoints, seen);
        cell.Dot = new Material(shader);
        cell.Dots = Part("Points", cell.Pivot, cell.DotsMesh, cell.Dot, 3);
        cell.Mini = Part("Mesh", cell.Pivot, null, _made, 0);
        cell.MiniMesh = cell.Mini.GetComponent<MeshFilter>();
        cell.MiniTransform = cell.Mini.transform;
        cell.MiniTransform.localRotation = seen;
        cell.MiniTransform.localScale = Vector3.one * 0.94f;  // it is nearer than the sketch: as large to the eye
        cell.MiniTransform.localPosition = new Vector3(0f, 0f, -0.6f);  // in front of the tile, not through it
        return cell;
    }

    static Mesh _quad;

    static Mesh QuadMesh()
    {
        if (_quad != null)
            return _quad;
        _quad = new Mesh { name = "quad" };
        _quad.SetVertices(new[] { new Vector3(-0.5f, -0.5f), new Vector3(0.5f, -0.5f), new Vector3(-0.5f, 0.5f), new Vector3(0.5f, 0.5f) });
        _quad.SetUVs(0, new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) });
        _quad.SetTriangles(new[] { 0, 2, 1, 1, 2, 3 }, 0);
        return _quad;
    }

    /// <summary>Some points of the cloud as little squares facing who looks at the panel.</summary>
    static Mesh DotsMesh(Vector3[] points, Quaternion seen)
    {
        const float half = 0.011f;  // of the longest side
        var v = new List<Vector3>();
        var c = new List<Color>();
        var t = new List<int>();
        for (var i = 0; i < points.Length; i += Mathf.Max(1, points.Length / 220))
        {
            var p = seen * points[i];
            p.z = 0f;
            var n = v.Count;
            v.Add(p + new Vector3(-half, 0f));
            v.Add(p + new Vector3(0f, half));
            v.Add(p + new Vector3(0f, -half));
            v.Add(p + new Vector3(half, 0f));
            for (var k = 0; k < 4; k++)
                c.Add(Color.white);
            t.AddRange(new[] { n, n + 1, n + 2, n + 1, n + 3, n + 2 });
        }
        var mesh = new Mesh { name = "points" };
        mesh.SetVertices(v);
        mesh.SetColors(c);
        mesh.SetTriangles(t, 0);
        mesh.RecalculateBounds();
        return mesh;
    }

    // ------------------------------------------------------------------ four times a second
    /// <summary>progress: of an object being made, 0-1 and the seconds left; negative when nobody knows.</summary>
    public void Show(in Status status, Func<SceneObject, (float part, int seconds)> progress)
    {
        _status = status;
        if (status.Busy || status.Alert.Length > 0)
            _lastNews = Time.unscaledTime;
        Count();
        foreach (var c in _cells)
            (c.Part, c.Seconds) = LookOf(c.Object) == Look.Working ? progress(c.Object) : (c.Part, -1);
        PaintPaper();
        Set(_left, $"{Tag(status.EdgeWorks ? Amber : Grey)}Edge\n<size=88%><indent=15%>" + status.Edge switch
        {
            Edge.Online => Tag(White) + "online",
            Edge.Starting => Tag(Amber) + "starting",
            Edge.Offline => Tag(Red) + "offline",
            _ => Tag(Grey) + "not used"
        });
        Set(_right, $"{Tag(status.HeadsetWorks ? Amber : Grey)}Headset\n<size=88%>{Tag(White)}" + (status.Fps > 0f ? $"{status.Fps:F0} fps" : ""));
        if (_rows != null && _body.gameObject.activeSelf)
            PaintBody();
    }

    static readonly Dictionary<Color, string> Tags = new Dictionary<Color, string>();

    static string Tag(Color c) => Tags.TryGetValue(c, out var tag) ? tag : Tags[c] = $"<color=#{ColorUtility.ToHtmlStringRGB(c)}>";

    static void Set(TextMeshPro t, string text)
    {
        if (t.text != text)
            t.text = text;
    }

    /// <summary>Tokens per second, averaged over a couple of seconds: the headset's GPU hands them out in groups.</summary>
    void Count()
    {
        var now = Time.unscaledTime;
        var dt = now - _lastCount;
        _lastCount = now;
        var made = 0;
        foreach (var c in _cells)
        {
            var tokens = c.Object.StreamedTokens;
            made += Mathf.Max(0, tokens - c.Tokens);
            c.Tokens = tokens;
        }
        if (dt > 0f && dt < 5f)
            Rate = Mathf.Lerp(Rate, made / dt, 1f - Mathf.Exp(-dt / 1.5f));
        if (Rate < 0.05f)
            Rate = 0f;
        if (now - _lastBar < 0.5f)
            return;
        _lastBar = now;
        Array.Copy(_rates, 1, _rates, 0, Bars - 1);
        _rates[Bars - 1] = Rate;
    }

    static Look LookOf(SceneObject o) => o.state switch
    {
        SceneObject.State.Requesting => Look.Working,
        SceneObject.State.MeshReady => Look.Done,
        SceneObject.State.Failed when o.NotServedByChoice => Look.Out,
        SceneObject.State.Failed when o.Interrupted => Look.Stopped,
        SceneObject.State.Failed when !o.WillRetry => Look.Failed,
        _ => Look.Waiting
    };

    /// <summary>The background, as tall as the panel is open, and the line on top.</summary>
    void PaintPaper()
    {
        var height = HeaderHeight + _open * _bodyHeight;
        var p = _paper;
        p.Clear();
        p.Rise = height;
        p.RoundRect(0f, 0f, Width, height, 12f, Back);
        var s = _status;
        void Icon(float[][] paths, float x, Color color)
        {
            foreach (var path in paths)
                p.Path(x, 13f, path, 1.7f, color);
        }
        var edge = s.EdgeWorks ? Amber : s.Edge == Edge.Online ? Slate : Faint;
        if (s.EdgeWorks)
        {
            p.Rect(17f, 17f, 22f, 9f, Alpha(Amber, 0.16f));
            p.Rect(17f, 31f, 22f, 9f, Alpha(Amber, 0.16f));
        }
        Icon(ServerIcon, 12f, edge);
        if (s.HeadsetWorks)
            p.Rect(331f, 23f, 26f, 14f, Alpha(Amber, 0.16f));
        Icon(HeadsetIcon, 328f, s.HeadsetWorks ? Amber : Slate);
        const float lampX = 60.5f, lampY = 40.5f;
        if (s.Edge == Edge.NotUsed)
            p.Ring(lampX, lampY, 2.6f, 3.8f, Slate);
        else
            p.Disc(lampX, lampY, 4f, s.Edge == Edge.Online ? Green : s.Edge == Edge.Offline ? Red
                   : Alpha(Amber, Mathf.Repeat(Time.unscaledTime, 1f) < 0.5f ? 1f : 0.25f));  // starting: it blinks
        const float y = 29f, middle = 0.5f * (LinkFrom + LinkTo);
        if (s.Edge == Edge.Offline)
        {
            p.Line(LinkFrom, y, middle - 14f, y, 1.6f, Faint);
            p.Line(middle + 14f, y, LinkTo, y, 1.6f, Faint);
            p.Line(middle - 6f, y - 6f, middle + 6f, y + 6f, 2f, Red);
            p.Line(middle + 6f, y - 6f, middle - 6f, y + 6f, 2f, Red);
        }
        else if (s.Edge != Edge.NotUsed && !s.Coming)
            p.Line(LinkFrom, y, LinkTo, y, 1.2f, Rule);
        if (_flowRenderer.enabled != s.Coming)
            _flowRenderer.enabled = s.Coming;
        p.Apply();
    }

    static Color Alpha(Color c, float a) => new Color(c.r, c.g, c.b, a);

    /// <summary>The tiles and the line at the bottom.</summary>
    void PaintBody()
    {
        var p = _sheet;
        p.Clear();
        p.Rect(Side, 0f, Width - 2 * Side, 0.8f, Rule);
        for (var i = 0; i < _cells.Count; i++)
        {
            var c = _cells[i];
            var look = LookOf(c.Object);
            var y = c.Y + 10f;
            p.RoundRect(c.X, y, _tileWidth, TileHeight, 4f, Tile);
            if (look is Look.Working or Look.Stopped)
            {
                float x = c.X + 6f, w = _tileWidth - 12f, at = y + TileHeight - 8f;
                p.Rect(x, at, w, 3f, Rule);
                if (c.Part >= 0f)
                    p.Rect(x, at, w * c.Part, 3f, look == Look.Working ? Amber : Slate);
                else if (look == Look.Working)  // nobody knows how long it takes: a piece that goes to and fro
                    p.Rect(x + 0.75f * w * Mathf.PingPong(Time.unscaledTime * 0.6f, 1f), at, 0.25f * w, 3f, Amber);
            }
            Dress(c, look);
        }
        for (var r = 0; r < _rows.Length; r++)
            Set(_rows[r], RowText(r));

        var top = _bodyHeight - FooterHeight + 8f;
        p.Rect(Side, top, Width - 2 * Side, 0.8f, Rule);
        if (_status.Alert.Length > 0)
            Set(_footer, _status.Alert);
        else
        {
            var most = 10f;
            foreach (var rate in _rates)
                most = Mathf.Max(most, rate);
            float X(int i) => Side + 4f + 76f * i / (Bars - 1);
            float Y(int i) => top + 34f - 24f * _rates[i] / most;
            for (var i = 1; i < Bars; i++)
                p.Line(X(i - 1), Y(i - 1), X(i), Y(i), 1.8f, Rate > 0f ? Amber : Slate);
            Set(_footer, $"<pos=26%>{Rate:F0} tok/s<pos=47%>{_status.Model}" +
                         (_status.Temperature > 0f ? $"<pos=89%>{_status.Temperature:F0} °C" : ""));
        }
        p.Apply();
    }

    /// <summary>The seconds left of the objects of a row, each in the middle of its tile.</summary>
    string RowText(int row)
    {
        _line.Clear();
        for (var i = row * _columns; i < Mathf.Min((row + 1) * _columns, _cells.Count); i++)
        {
            var c = _cells[i];
            if (c.Seconds < 0)
                continue;
            var digits = c.Seconds < 10 ? 1 : c.Seconds < 100 ? 2 : 3;
            var width = 13f * (0.556f * digits + 0.278f + 0.5f);  // of "12 s" in the font, mm
            _line.Append("<pos=").Append((100f * (c.X + 0.5f * (_tileWidth - width)) / Width).ToString("0.0", CultureInfo.InvariantCulture))
                 .Append("%>").Append(c.Seconds).Append(" s");
        }
        return _line.ToString();
    }

    /// <summary>What the tile shows: the sketch (or the points) and over it the mesh the object has in the room.</summary>
    static void Dress(Cell c, Look look)
    {
        var o = c.Object;
        var source = o.ShownMesh;
        var mesh = source != null ? source.sharedMesh : null;
        if (mesh != c.Shown || (mesh == null) != !c.Mini.enabled)
        {
            c.Shown = mesh;
            c.MiniMesh.sharedMesh = mesh;
            c.Mini.enabled = mesh != null;
        }
        var color = look switch
        {
            Look.Working => Alpha(Amber, mesh == null ? 1f : 0.35f),
            Look.Stopped => Alpha(Slate, mesh == null ? 1f : 0.35f),
            Look.Failed => Red,
            Look.Out => Alpha(Slate, 0.3f),
            _ => Slate
        };
        var sketch = c.Sketch != null && o.UsesSketch && look != Look.Done;
        var dots = !sketch && look != Look.Done;
        if (c.Sketch != null && c.Sketch.enabled != sketch)
            c.Sketch.enabled = sketch;
        if (c.Dots.enabled != dots)
            c.Dots.enabled = dots;
        var pen = sketch ? c.Stroke : c.Dot;
        if ((sketch || dots) && pen.color != color)
            pen.color = color;
    }

    /// <summary>The materials of the meshes in the tiles.</summary>
    void Colour()
    {
        foreach (var c in _cells)
        {
            var look = LookOf(c.Object);
            var material = look == Look.Done ? _done : look == Look.Failed ? _failed : _made;
            if (c.Mini.sharedMaterial != material)
                c.Mini.sharedMaterial = material;
        }
    }

    // ------------------------------------------------------------------ every frame
    void OnEnable() => _placed = false;

    void LateUpdate()
    {
        if (_head == null)
            return;
        Follow(Time.unscaledDeltaTime);
        Animate(Time.unscaledDeltaTime);
    }

    /// <summary>In front of this camera at once, open or folded (the pictures of the tests).</summary>
    public void PlaceAt(Transform head, float open = 1f)
    {
        var was = _head;
        _head = head;
        _placed = false;
        Follow(0f);
        Fold(open);
        Animate(0f);
        _head = was;
        _placed = false;
    }

    /// <summary>Always at the same place of the view: it goes where the head goes, softly.</summary>
    void Follow(float dt)
    {
        _turn = _placed ? Quaternion.Slerp(_turn, _head.rotation, 1f - Mathf.Exp(-dt / Lag)) : _head.rotation;
        _placed = true;
        var turn = _turn * Quaternion.Euler(Below, -ToTheLeft, 0f);
        var full = 0.001f * (HeaderHeight + _bodyHeight);
        transform.SetPositionAndRotation(_head.position + turn * new Vector3(0f, -0.5f * full, Distance), turn);
    }

    void Animate(float dt)
    {
        var open = Mathf.MoveTowards(_open, Time.unscaledTime - _lastNews < FoldAfter ? 1f : 0f, dt / 0.4f);
        if (open != _open)
            Fold(open);
        if (_status.Coming)
            _flow.localPosition = new Vector3(0.001f * Mathf.Repeat(Time.unscaledTime * 22f, 10f), -0.029f, -0.001f);
        if (_open > 0f)
            Colour();
    }

    /// <summary>open: 0 = only the line on top, at the bottom of the panel's place; 1 = all of it.</summary>
    void Fold(float open)
    {
        _open = open;
        var shown = open > 0.01f;
        _body.localScale = new Vector3(1f, Mathf.Max(open, 0.01f), 1f);
        _body.localPosition = new Vector3(0f, 0.001f * open * _bodyHeight, 0f);
        _top.localPosition = new Vector3(0f, 0.001f * (open * _bodyHeight + HeaderHeight), 0f);
        if (_body.gameObject.activeSelf != shown)
            _body.gameObject.SetActive(shown);
        if (shown && _rows != null)
            PaintBody();
        PaintPaper();
    }

    void OnDestroy()
    {
        Destroy(_paper.Mesh);
        Destroy(_sheet.Mesh);
        Destroy(_flowRenderer.GetComponent<MeshFilter>().sharedMesh);
        foreach (var m in new[] { _flat, _made, _done, _failed })
            Destroy(m);
        foreach (var c in _cells)  // their meshes and sketches are the room's
        {
            Destroy(c.DotsMesh);
            Destroy(c.Dot);
            Destroy(c.Stroke);
        }
    }
}
