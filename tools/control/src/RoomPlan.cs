// The room seen from above, the heart of the session page: every object drawn with its own points, in the state of
// the session (left out, chosen, waiting, being generated with a ring that fills, ready with its mesh, failed). Before
// a session a click on an object chooses it or leaves it out.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

enum PlanState { Off, Chosen, Queued, Generating, Done, Failed }

sealed class RoomPlan : Control
{
    sealed class Look
    {
        public PlanState State = PlanState.Chosen;
        public string Line;
        public double Progress = -1;
        public PointF[] Mesh;   // from above, 3 points per triangle
    }

    const int PointsDrawn = 700;  // of the 2048 of each cloud: enough for the shape, cheap to draw
    static readonly Color Generating = Color.FromArgb(227, 154, 12);

    RoomScene scene;
    readonly Dictionary<string, Look> looks = new Dictionary<string, Look>();
    Bitmap cache;
    bool dirty = true;
    string hover;
    float scale = 1, x0, z0, offsetX, offsetY;
    Size fittedSize;
    RoomScene fittedScene;

    public bool Selecting { get; set; }
    public event Action<string> Toggled;

    public RoomPlan()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        BackColor = Theme.Sheet;
    }

    public RoomScene Scene
    {
        get => scene;
        set
        {
            scene = value;
            looks.Clear();
            Changed();
        }
    }

    Look LookOf(string id)
    {
        if (!looks.TryGetValue(id, out var look)) looks[id] = look = new Look();
        return look;
    }

    public void SetState(string id, PlanState state, string line = null, double progress = -1)
    {
        var look = LookOf(id);
        if (look.State == state && look.Line == line && Math.Abs(look.Progress - progress) < 0.005) return;
        look.State = state;
        look.Line = line;
        look.Progress = progress;
        Changed();
    }

    public PlanState StateOf(string id) => looks.TryGetValue(id, out var l) ? l.State : PlanState.Chosen;

    public void SetMesh(string id, MeshData mesh)
    {
        var o = scene?.Objects.FirstOrDefault(x => x.Id == id);
        if (o == null) return;
        LookOf(id).Mesh = mesh == null ? null : RoomScene.PlanOf(mesh, o);
        Changed();
    }

    void Changed()
    {
        dirty = true;
        Invalidate();
    }

    protected override void OnResize(EventArgs e)
    {
        dirty = true;
        base.OnResize(e);
    }

    /// <summary>The room's extent and the scale that fits it in the control, computed again only when the scene or the
    /// size changes (every point passes through ToScreen: fitting each time would be quadratic).</summary>
    void Fit()
    {
        if (scene == null || scene.Objects.Count == 0 || (fittedScene == scene && fittedSize == Size)) return;
        fittedScene = scene;
        fittedSize = Size;
        var all = scene.Objects.SelectMany(o => o.Points).Concat(new[] { new PointF(0, 0) }).ToList();
        float minX = all.Min(p => p.X) - 0.1f, maxX = all.Max(p => p.X) + 0.1f;
        float minZ = all.Min(p => p.Y) - 0.1f, maxZ = all.Max(p => p.Y) + 0.1f;
        // around the objects, room for the labels
        scale = Math.Max(1, Math.Min((Width - Theme.S(100)) / (maxX - minX), (Height - Theme.S(84)) / (maxZ - minZ)));
        x0 = minX;
        z0 = minZ;
        offsetX = (Width - (maxX - minX) * scale) / 2;
        offsetY = (Height - (maxZ - minZ) * scale) / 2;
    }

    /// <summary>A point of the room (x, z in metres) on the control: +z, towards the starting point's back, is down.</summary>
    public PointF ToScreen(PointF room)
    {
        Fit();
        return new PointF(offsetX + (room.X - x0) * scale, offsetY + (room.Y - z0) * scale);
    }

    RectangleF ExtentOf(RoomObject o)
    {
        var look = LookOf(o.Id);
        var pts = (look.State == PlanState.Done && look.Mesh != null ? look.Mesh : o.Points).Select(ToScreen).ToList();
        if (pts.Count == 0)
        {
            var c = ToScreen(o.Center);
            return new RectangleF(c.X - 4, c.Y - 4, 8, 8);
        }
        float l = pts.Min(p => p.X), t = pts.Min(p => p.Y), r = pts.Max(p => p.X), b = pts.Max(p => p.Y);
        return RectangleF.FromLTRB(l, t, r, b);
    }

    /// <summary>The object under a point of the control, or null.</summary>
    public string HitTest(Point p)
    {
        if (scene == null) return null;
        return scene.Objects.Where(o => RectangleF.Inflate(ExtentOf(o), Theme.S(8), Theme.S(8)).Contains(p))
                    .OrderBy(o =>
                    {
                        var c = ToScreen(o.Center);
                        return (c.X - p.X) * (c.X - p.X) + (c.Y - p.Y) * (c.Y - p.Y);
                    })
                    .Select(o => o.Id).FirstOrDefault();
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        var over = Selecting ? HitTest(e.Location) : null;
        Cursor = over != null ? Cursors.Hand : Cursors.Default;
        if (over != hover) { hover = over; Changed(); }
        base.OnMouseMove(e);
    }

    protected override void OnMouseLeave(EventArgs e)
    {
        if (hover != null) { hover = null; Changed(); }
        base.OnMouseLeave(e);
    }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        if (Selecting && e.Button == MouseButtons.Left)
        {
            var hit = HitTest(e.Location);
            if (hit != null) Toggled?.Invoke(hit);
        }
        base.OnMouseUp(e);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        if (Width <= 0 || Height <= 0) return;
        if (dirty || cache == null || cache.Size != Size)
        {
            cache?.Dispose();
            cache = new Bitmap(Width, Height, System.Drawing.Imaging.PixelFormat.Format24bppRgb);  // GDI text needs an opaque surface
            using (var g = Graphics.FromImage(cache)) Draw(g);
            dirty = false;
        }
        e.Graphics.DrawImageUnscaled(cache, 0, 0);
    }

    /// <summary>The whole plan in the control's size.</summary>
    public void Draw(Graphics g)
    {
        g.Clear(Theme.Sheet);
        if (scene == null) return;
        Fit();
        PlaceLabels(g);
        using (var minor = new Pen(Theme.PaperGrid))
        using (var major = new Pen(Theme.PaperGridStrong))
        {
            for (float x = (float)Math.Ceiling((x0 - offsetX / scale) * 2) / 2; ToScreen(new PointF(x, 0)).X <= Width; x += 0.5f)
            {
                var sx = ToScreen(new PointF(x, 0)).X;
                g.DrawLine(Math.Abs(x - Math.Round(x)) < 1e-3 ? major : minor, sx, 0, sx, Height);
            }
            for (float z = (float)Math.Ceiling((z0 - offsetY / scale) * 2) / 2; ToScreen(new PointF(0, z)).Y <= Height; z += 0.5f)
            {
                var sy = ToScreen(new PointF(0, z)).Y;
                g.DrawLine(Math.Abs(z - Math.Round(z)) < 1e-3 ? major : minor, 0, sy, Width, sy);
            }
        }
        g.SmoothingMode = SmoothingMode.AntiAlias;

        // where the headset starts
        var origin = ToScreen(new PointF(0, 0));
        using (var ring = new Pen(Color.FromArgb(201, 206, 199)) { DashPattern = new[] { 2f, 3f } })
            g.DrawEllipse(ring, origin.X - Theme.S(22), origin.Y - Theme.S(22), Theme.S(44), Theme.S(44));
        using (var mark = new SolidBrush(Theme.Muted))
            g.FillPolygon(mark, new[] { new PointF(origin.X - Theme.S(7), origin.Y + Theme.S(6)),
                                        new PointF(origin.X, origin.Y - Theme.S(8)),
                                        new PointF(origin.X + Theme.S(7), origin.Y + Theme.S(6)) });

        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;  // GDI text is ragged on a bitmap
        Write(g, "visore", Theme.PlanLineSmall, Theme.Muted, origin.X, origin.Y + Theme.S(23));

        // one metre
        float bar = scale, left = Theme.S(10), bottom = Height - Theme.S(12);
        using (var ink = new Pen(Theme.Ink, 1.5f))
        {
            g.DrawLine(ink, left, bottom, left + bar, bottom);
            g.DrawLine(ink, left, bottom - Theme.S(4), left, bottom + Theme.S(4));
            g.DrawLine(ink, left + bar, bottom - Theme.S(4), left + bar, bottom + Theme.S(4));
        }
        Write(g, "1 m", Theme.PlanLineSmall, Theme.Muted, left + bar + Theme.S(18), bottom - Theme.PlanLineSmall.GetHeight(g) / 2);

        foreach (var o in scene.Objects)
        {
            var look = LookOf(o.Id);
            if (look.State == PlanState.Done && look.Mesh != null)
            {
                using var fill = new SolidBrush(Theme.LampGo);
                using var edge = new Pen(Theme.Go, 0.8f) { LineJoin = LineJoin.Round };
                for (int i = 0; i + 2 < look.Mesh.Length; i += 3)
                {
                    var tri = new[] { ToScreen(look.Mesh[i]), ToScreen(look.Mesh[i + 1]), ToScreen(look.Mesh[i + 2]) };
                    g.FillPolygon(fill, tri);
                    g.DrawPolygon(edge, tri);
                }
            }
            else
            {
                var (color, radius) = look.State switch
                {
                    PlanState.Off => (Theme.Spent, 0.9f),
                    PlanState.Chosen => (Theme.Ink, 1.05f),
                    PlanState.Generating => (Generating, 1.15f),
                    PlanState.Done => (Theme.Go, 1.35f),
                    PlanState.Failed => (Color.FromArgb(200, Theme.Stop), 1.15f),
                    _ => (Color.FromArgb(128, Theme.Ink), 1.05f),
                };
                var r = radius * Theme.Scale;
                using var dot = new SolidBrush(color);
                int step = Math.Max(1, o.Points.Length / PointsDrawn);
                for (int i = 0; i < o.Points.Length; i += step)
                {
                    var p = ToScreen(o.Points[i]);
                    g.FillEllipse(dot, p.X - r, p.Y - r, 2 * r, 2 * r);
                }
            }
            if (hover == o.Id)
            {
                using var outline = new Pen(Theme.Ink) { DashPattern = new[] { 3f, 2f } };
                var box = RectangleF.Inflate(ExtentOf(o), Theme.S(5), Theme.S(5));
                g.DrawRectangle(outline, box.X, box.Y, box.Width, box.Height);
            }
            if (look.State == PlanState.Generating)
            {
                var c = ToScreen(o.Center);
                var body = BodyOf(o);
                float R = Math.Max(body.Width, body.Height) / 2 + Theme.S(9);
                using (var track = new Pen(Color.FromArgb(90, Theme.LampAmber), Theme.S(4)))
                    g.DrawEllipse(track, c.X - R, c.Y - R, 2 * R, 2 * R);
                // not under a degree: it would not show, and GDI+ throws OutOfMemoryException for arcs of about
                // 0.0002-0.01 degrees (an object asked for a millisecond ago: 18 Dec 2026)
                float sweep = (float)(360 * Math.Min(1, look.Progress));
                if (sweep >= 1)
                    using (var arc = new Pen(Generating, Theme.S(4)) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        g.DrawArc(arc, c.X - R, c.Y - R, 2 * R, 2 * R, -90, sweep);
            }
        }

        // labels last, over every object
        foreach (var o in scene.Objects)
        {
            var look = LookOf(o.Id);
            var place = places[o.Id];
            var box = place.Box;
            bool two = !string.IsNullOrEmpty(look.Line);
            float nameHeight = nameFont.GetHeight(g), lineHeight = lineFont.GetHeight(g);
            // a name alone stays next to its object: at the bottom of its place when that is above
            float y = two || !place.Above ? box.Top : box.Bottom - nameHeight;
            var nameColor = look.State == PlanState.Off ? Theme.Faint : Theme.Ink;
            var lineColor = look.State == PlanState.Generating ? Theme.AmberInk
                : look.State == PlanState.Failed ? Theme.Stop : look.State == PlanState.Done ? Theme.Go : Theme.Muted;
            float wide = Math.Max(TextWidth(g, o.Name, nameFont), two ? TextWidth(g, look.Line, lineFont) : 0);
            float center = box.Left + box.Width / 2;
            using (var plate = new SolidBrush(Color.FromArgb(225, Theme.Sheet)))
                g.FillRectangle(plate, center - wide / 2 - Theme.S(2), y, wide + Theme.S(4), nameHeight + (two ? lineHeight : 0));
            Write(g, o.Name, nameFont, nameColor, center, y);
            if (two) Write(g, look.Line, lineFont, lineColor, center, y + nameHeight);
        }
        g.SmoothingMode = SmoothingMode.Default;
    }

    // ------------------------------------------------------------------ the labels' places
    sealed class Place
    {
        public RectangleF Box;
        public bool Above;
    }

    readonly Dictionary<string, Place> places = new Dictionary<string, Place>();
    Font nameFont, lineFont;
    RoomScene placedScene;
    Size placedSize;

    static float TextWidth(Graphics g, string text, Font font) =>
        g.MeasureString(text, font, PointF.Empty, StringFormat.GenericTypographic).Width;

    static void Write(Graphics g, string text, Font font, Color color, float center, float top)
    {
        using var brush = new SolidBrush(color);
        g.DrawString(text, font, brush, new PointF((float)Math.Round(center - TextWidth(g, text, font) / 2), (float)Math.Round(top)),
                     StringFormat.GenericTypographic);
    }

    /// <summary>Where each object's label goes: next to it, not on another label nor on another object. Every label has
    /// the room for its longest text, so the places do not move while a session writes new times in them.</summary>
    void PlaceLabels(Graphics g)
    {
        if (placedScene == scene && placedSize == Size && places.Count == scene.Objects.Count) return;
        placedScene = scene;
        placedSize = Size;
        bool large = Math.Min(Width, Height) >= Theme.S(440);
        nameFont = large ? Theme.PlanName : Theme.Name;
        lineFont = large ? Theme.PlanLine : Theme.PlanLineSmall;
        float height = nameFont.GetHeight(g) + lineFont.GetHeight(g), gap = Theme.S(4);
        var bodies = scene.Objects.ToDictionary(o => o.Id, BodyOf);
        var origin = ToScreen(new PointF(0, 0));
        var fixedParts = new List<RectangleF>
        {
            new RectangleF(origin.X - Theme.S(24), origin.Y - Theme.S(22), Theme.S(48), Theme.S(62)),   // the headset
            new RectangleF(0, Height - Theme.S(22), scale + Theme.S(34), Theme.S(22)),                  // the scale
        };
        var options = new Dictionary<string, List<Place>>();
        foreach (var o in scene.Objects)
        {
            var body = bodies[o.Id];
            float width = Math.Max(TextWidth(g, o.Name, nameFont), TextWidth(g, "00,0 s   F 0,00", lineFont)) + Theme.S(4);
            float cx = body.Left + body.Width / 2, cy = body.Top + body.Height / 2;
            var list = new List<Place>();
            foreach (var shift in new[] { 0f, -0.3f, 0.3f, -0.6f, 0.6f })
            {
                list.Add(new Place { Box = new RectangleF(cx - width / 2 + shift * width, body.Top - gap - height, width, height), Above = true });
                list.Add(new Place { Box = new RectangleF(cx - width / 2 + shift * width, body.Bottom + gap, width, height) });
            }
            foreach (var shift in new[] { 0f, -0.5f, 0.5f })
            {
                list.Add(new Place { Box = new RectangleF(body.Right + gap, cy - height / 2 + shift * height, width, height) });
                list.Add(new Place { Box = new RectangleF(body.Left - gap - width, cy - height / 2 + shift * height, width, height) });
            }
            list.Add(new Place { Box = new RectangleF(cx - width / 2, cy - height / 2, width, height) });  // on the object: the last resort
            options[o.Id] = list;
        }
        places.Clear();
        float Cost(string id, int index)
        {
            var box = options[id][index].Box;
            float Over(RectangleF other)
            {
                var common = RectangleF.Intersect(box, other);
                return common.Width > 0 && common.Height > 0 ? common.Width * common.Height : 0;
            }
            var inside = RectangleF.Intersect(box, new RectangleF(0, 0, Width, Height));
            float outside = box.Width * box.Height - Math.Max(0, inside.Width) * Math.Max(0, inside.Height);
            return index * 4 + outside * 20 + places.Where(p => p.Key != id).Sum(p => Over(RectangleF.Inflate(p.Value.Box, Theme.S(3), 0)) * 12) +
                   bodies.Sum(b => Over(b.Value) * 4) + fixedParts.Sum(Over) * 4;
        }
        for (int round = 0; round < 6; round++)  // each in its best place given the others, until nobody moves
        {
            bool moved = false;
            foreach (var o in scene.Objects)
            {
                var best = options[o.Id][Enumerable.Range(0, options[o.Id].Count).OrderBy(i => Cost(o.Id, i)).First()];
                if (places.TryGetValue(o.Id, out var now) && now == best) continue;
                places[o.Id] = best;
                moved = true;
            }
            if (!moved) break;
        }
    }

    /// <summary>The area of the labels that cover one another, for the checks.</summary>
    public float LabelsOverlap()
    {
        var all = places.Values.ToList();
        float total = 0;
        for (int i = 0; i < all.Count; i++)
            for (int j = i + 1; j < all.Count; j++)
            {
                var common = RectangleF.Intersect(all[i].Box, all[j].Box);
                if (common.Width > 0 && common.Height > 0) total += common.Width * common.Height;
            }
        return total;
    }

    /// <summary>The object as its cloud covers it, whatever is drawn of it: its label does not move when the mesh comes.</summary>
    RectangleF BodyOf(RoomObject o)
    {
        if (o.Points.Length == 0) return ExtentOf(o);
        var pts = o.Points.Select(ToScreen).ToList();
        return RectangleF.FromLTRB(pts.Min(p => p.X), pts.Min(p => p.Y), pts.Max(p => p.X), pts.Max(p => p.Y));
    }
}
