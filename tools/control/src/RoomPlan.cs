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
        float minX = all.Min(p => p.X) - 0.45f, maxX = all.Max(p => p.X) + 0.45f;
        float minZ = all.Min(p => p.Y) - 0.55f, maxZ = all.Max(p => p.Y) + 0.55f;
        scale = Math.Min(Width / (maxX - minX), Height / (maxZ - minZ));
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
        using (var minor = new Pen(Theme.PaperGrid))
        using (var major = new Pen(Theme.PaperGridStrong))
        {
            for (float x = (float)Math.Ceiling(x0 * 2) / 2; ToScreen(new PointF(x, 0)).X <= Width; x += 0.5f)
            {
                var sx = ToScreen(new PointF(x, 0)).X;
                g.DrawLine(Math.Abs(x - Math.Round(x)) < 1e-3 ? major : minor, sx, 0, sx, Height);
            }
            for (float z = (float)Math.Ceiling(z0 * 2) / 2; ToScreen(new PointF(0, z)).Y <= Height; z += 0.5f)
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
        Caption(g, "visore", Theme.Small, Theme.Muted, origin.X, origin.Y + Theme.S(28));

        // one metre
        float bar = scale, left = Theme.S(10), bottom = Height - Theme.S(12);
        using (var ink = new Pen(Theme.Ink, 1.5f))
        {
            g.DrawLine(ink, left, bottom, left + bar, bottom);
            g.DrawLine(ink, left, bottom - Theme.S(4), left, bottom + Theme.S(4));
            g.DrawLine(ink, left + bar, bottom - Theme.S(4), left + bar, bottom + Theme.S(4));
        }
        TextRenderer.DrawText(g, "1 m", Theme.Small, new Point((int)(left + bar + Theme.S(5)), (int)bottom - Theme.LineHeight(Theme.Small) / 2),
                              Theme.Muted, TextFormatFlags.NoPadding);

        foreach (var o in scene.Objects)
        {
            var look = LookOf(o.Id);
            if (look.State == PlanState.Done && look.Mesh != null)
            {
                using var fill = new SolidBrush(Theme.MeshInk);
                using var edge = new Pen(Theme.MeshInk, 0.6f) { LineJoin = LineJoin.Round };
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
                    PlanState.Done => (Theme.MeshInk, 1.35f),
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
                float R = Theme.S(52);
                using (var track = new Pen(Color.FromArgb(90, Theme.LampAmber), Theme.S(4)))
                    g.DrawEllipse(track, c.X - R, c.Y - R, 2 * R, 2 * R);
                if (look.Progress > 0)
                    using (var arc = new Pen(Generating, Theme.S(4)) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        g.DrawArc(arc, c.X - R, c.Y - R, 2 * R, 2 * R, -90, (float)(360 * Math.Min(1, look.Progress)));
            }
        }

        // labels last, over every cloud: name, then the state on a second line, outside the object's own extent
        foreach (var o in scene.Objects)
        {
            var look = LookOf(o.Id);
            var c = ToScreen(o.Center);
            var extent = ExtentOf(o);
            bool below = o.Center.Y < 0;
            float nameHeight = Theme.LineHeight(Theme.Heading), lineHeight = Theme.LineHeight(Theme.Small);
            float y = look.State == PlanState.Generating
                ? (below ? c.Y + Theme.S(60) : c.Y - Theme.S(60) - nameHeight - lineHeight)
                : below ? extent.Bottom + Theme.S(6) : extent.Top - Theme.S(6) - nameHeight - (look.Line != null ? lineHeight : 0);
            var nameColor = look.State == PlanState.Off ? Color.FromArgb(164, 170, 163) : Theme.Ink;
            Caption(g, o.Name, Theme.Heading, nameColor, c.X, y);
            if (look.Line != null)
            {
                var lineColor = look.State == PlanState.Generating ? Theme.AmberInk
                    : look.State == PlanState.Failed ? Theme.Stop : Theme.Muted;
                Caption(g, look.Line, Theme.Small, lineColor, c.X, y + nameHeight);
            }
        }
        g.SmoothingMode = SmoothingMode.Default;
    }

    static void Caption(Graphics g, string text, Font font, Color color, float centerX, float top)
    {
        var size = TextRenderer.MeasureText(text, font, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, text, font, new Point((int)(centerX - size.Width / 2f), (int)top), color, TextFormatFlags.NoPadding);
    }
}
