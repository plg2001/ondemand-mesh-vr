// A saved session drawn for the Results page: what ran where, four numbers, one row per object (preview, time as a bar,
// tokens or steps, F-score) and the app's frame rate over the session with the generation spans shaded. With two
// sessions, their comparison object by object (the two times, how many times slower, the two F-scores).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

sealed class ReportView : Control
{
    SessionReport one, other;
    Func<string, string> nameOf = id => id;
    string empty = "";

    public ReportView()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        BackColor = Theme.Sheet;
    }

    public void Show(SessionReport report, Func<string, string> names)
    {
        one = report;
        other = null;
        nameOf = names ?? (id => id);
        Invalidate();
    }

    public void Compare(SessionReport a, SessionReport b, Func<string, string> names)
    {
        one = a;
        other = b;
        nameOf = names ?? (id => id);
        Invalidate();
    }

    public void Clear(string text)
    {
        one = other = null;
        empty = text ?? "";
        Invalidate();
    }

    /// <summary>"MeshInPainting sul visore, CPU fp32", "MeshPad sull'Edge, Wi-Fi".</summary>
    public static string Describe(SessionReport r) => (r.Label.Length > 0 ? r.Label + ": " : "") + What(r);

    static string What(SessionReport r)
    {
        var model = SessionPage.ModelName(r.Model.Length > 0 ? r.Model : "?");
        if (r.OnHeadset) return $"{model} sul visore" + (r.Backend.Length > 0 ? $", {r.Backend.ToUpperInvariant()} {r.Precision}" : "");
        if (r.Split) return $"{model} sul visore, encoding sull'Edge" + (r.Remote ? " remoto" : "");
        return $"{model} sull'Edge" + (r.Remote ? " remoto" : "") +
               (r.Others == 1 ? " con un altro visore simulato" : r.Others > 1 ? $" con altri {r.Others} visori simulati" : "") +
               (r.NoTurns ? ", senza turni" : "") + (r.Link == "usb" ? ", cavo USB" : r.Link == "wifi" ? ", Wi-Fi" : "");
    }

    static readonly TextFormatFlags Line = TextFormatFlags.NoPadding | TextFormatFlags.SingleLine;
    static readonly TextFormatFlags Middle = Line | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis;

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.Clear(Theme.Sheet);
        if (one == null)
        {
            TextRenderer.DrawText(g, empty, Theme.Ui, new Point(0, 0), Theme.Muted, Theme.Sheet, Line);
            return;
        }
        if (other == null) DrawOne(g);
        else DrawCompare(g);
    }

    int Readouts(Graphics g, int y, params (string Value, string Unit, string Caption)[] readings)
    {
        int x = 0;
        foreach (var (value, unit, caption) in readings)
        {
            var v = TextRenderer.MeasureText(value, Theme.Big, Size.Empty, TextFormatFlags.NoPadding);
            var u = string.IsNullOrEmpty(unit) ? Size.Empty : TextRenderer.MeasureText(unit, Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
            var c = TextRenderer.MeasureText(caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, value, Theme.Big, new Point(x, y), Theme.Ink, Theme.Sheet, Line);
            if (u.Width > 0)
                TextRenderer.DrawText(g, unit, Theme.Heading, new Point(x + v.Width + Theme.S(3), y + v.Height - u.Height - Theme.S(2)),
                                      Theme.Muted, Theme.Sheet, Line);
            TextRenderer.DrawText(g, caption, Theme.Small, new Point(x, y + v.Height + Theme.S(1)), Theme.Muted, Theme.Sheet, Line);
            x += Math.Max(v.Width + (u.Width > 0 ? u.Width + Theme.S(3) : 0), c.Width) + Theme.S(28);
        }
        return y + Theme.LineHeight(Theme.Big) + Theme.LineHeight(Theme.Small) + Theme.S(14);
    }

    static void Bar(Graphics g, Rectangle box, double fraction, Color color)
    {
        using (var track = new SolidBrush(Theme.Track)) g.FillRectangle(track, box);
        using (var ink = new SolidBrush(color))
            g.FillRectangle(ink, new Rectangle(box.X, box.Y, (int)Math.Round(box.Width * Math.Max(0, Math.Min(1, fraction))), box.Height));
    }

    /// <summary>The moment of the first piece on a time bar.</summary>
    static void Tick(Graphics g, int x, int middle)
    {
        using var ink = new SolidBrush(Theme.AmberInk);
        g.FillRectangle(ink, x - Theme.S(1), middle - Theme.S(7), Theme.S(2), Theme.S(14));
    }

    static void TextRight(Graphics g, string text, Font font, Color color, int right, int y, int height) =>
        TextRenderer.DrawText(g, text, font, new Rectangle(right - Theme.S(200), y, Theme.S(200), height), color, Theme.Sheet,
                              Middle | TextFormatFlags.Right);

    void DrawOne(Graphics g)
    {
        var r = one;
        int y = 0;
        TextRenderer.DrawText(g, Describe(r), Theme.Medium, new Point(0, y), Theme.Ink, Theme.Sheet, Line);
        y += Theme.LineHeight(Theme.Medium) + Theme.S(2);
        var facts = new List<string>();
        if (r.Started.HasValue) facts.Add(r.Started.Value.ToString("dd/MM/yyyy HH:mm"));
        if (r.DurationS.HasValue) facts.Add("durata " + Numbers.Duration(r.DurationS.Value));
        if (r.ReadyS.HasValue) facts.Add("pronta dopo " + Numbers.Seconds(r.ReadyS.Value) + " s");
        if (r.AppRssMb.HasValue) facts.Add("app " + (r.AppRssMb.Value / 1024).ToString("0.0", Numbers.It) + " GB");
        if (r.JobThreads == 1) facts.Add("app con 1 solo thread: fps non confrontabili");
        if (!r.FromSummary && r.OnHeadset) facts.Add("F-score non calcolato");
        TextRenderer.DrawText(g, string.Join(", ", facts), Theme.Small, new Point(0, y), Theme.Muted, Theme.Sheet, Line);
        y += Theme.LineHeight(Theme.Small) + Theme.S(12);

        var median = r.Median();
        var readings = new List<(string, string, string)>
        {
            (r.Objects.Count.ToString(Numbers.It), "", r.Objects.Count == 1 ? "mesh" : "mesh pronte"),
            (r.TotalS is double total ? Numbers.Duration(total) : "–", "", "in tutto"),
            (median.HasValue ? Numbers.Seconds(median.Value) : "–", "s", "mediana per oggetto"),
        };
        if (r.FirstS is double piece) readings.Add((Numbers.Piece(piece), "s", "primo pezzo"));
        readings.Add((r.FpsGenerating.HasValue ? r.FpsGenerating.Value.ToString("0", Numbers.It) : "–", "fps",
                      "mentre genera" + (r.FpsIdle.HasValue ? $" ({r.FpsIdle.Value.ToString("0", Numbers.It)} a riposo)" : "")));
        y = Readouts(g, y, readings.ToArray());

        int timeline = r.Fps.Count > 0 ? Theme.S(118) : 0;
        int head = Theme.LineHeight(Theme.Small) + Theme.S(4);
        int available = Height - y - head - timeline - Theme.S(8);
        int rowHeight = r.Objects.Count == 0 ? Theme.S(40) : Math.Max(Theme.S(24), Math.Min(Theme.S(44), available / r.Objects.Count));
        bool thumbs = rowHeight >= Theme.S(32);
        int thumb = thumbs ? rowHeight - Theme.S(6) : 0;
        int gap = Theme.S(12), meterWidth = Theme.S(100), countWidth = Theme.S(84);
        int nameX = thumb + (thumbs ? gap : 0), nameWidth = Theme.S(130);
        int barX = nameX + nameWidth + gap, meterX = Width - meterWidth, countRight = meterX - gap, barRight = countRight - countWidth - gap;
        int valueWidth = TextRenderer.MeasureText("000,0 s", Theme.Strong, Size.Empty, TextFormatFlags.NoPadding).Width;
        var counted = r.OnHeadset ? "token" : "passi";
        TextRenderer.DrawText(g, "oggetto", Theme.Small, new Point(nameX, y), Theme.Muted, Theme.Sheet, Line);
        TextRenderer.DrawText(g, "tempo", Theme.Small, new Point(barX, y), Theme.Muted, Theme.Sheet, Line);
        if (r.FirstS.HasValue)  // the key of the tick on the bars
        {
            int keyX = barX + TextRenderer.MeasureText("tempo", Theme.Small, Size.Empty, TextFormatFlags.NoPadding).Width + Theme.S(14);
            Tick(g, keyX, y + Theme.LineHeight(Theme.Small) / 2);
            TextRenderer.DrawText(g, "primo pezzo", Theme.Small, new Point(keyX + Theme.S(8), y), Theme.Muted, Theme.Sheet, Line);
        }
        TextRight(g, counted, Theme.Small, Theme.Muted, countRight, y, Theme.LineHeight(Theme.Small));
        TextRenderer.DrawText(g, "F-score", Theme.Small, new Point(meterX, y), Theme.Muted, Theme.Sheet, Line);
        y += head;
        double max = Math.Max(1e-9, r.MaxSeconds);
        using var rule = new Pen(Theme.RuleSoft);
        int shown = Math.Max(0, Math.Min(r.Objects.Count, available / Math.Max(1, rowHeight)));
        foreach (var o in r.Objects.Take(shown))
        {
            g.DrawLine(rule, 0, y, Width, y);
            if (thumbs)
            {
                var image = MeshThumbs.Get(o.Mesh, thumb);
                if (image != null) g.DrawImage(image, 0, y + (rowHeight - thumb) / 2, thumb, thumb);
            }
            int nameHeight = Theme.LineHeight(Theme.Heading);
            bool twoLines = rowHeight >= Theme.S(34) && o.Triangles.HasValue;
            int top = twoLines ? y + (rowHeight - nameHeight - Theme.LineHeight(Theme.Small)) / 2 : y;
            TextRenderer.DrawText(g, nameOf(o.Id), Theme.Heading, new Rectangle(nameX, top, nameWidth, twoLines ? nameHeight : rowHeight),
                                  Theme.Ink, Theme.Sheet, Middle);
            if (twoLines)
                TextRenderer.DrawText(g, Format.Count(o.Triangles.Value, "triangolo", "triangoli") + (o.ByHeadset ? ", dal visore" : ""), Theme.Small,
                                      new Point(nameX, top + nameHeight), Theme.Muted, Theme.Sheet, Line);
            var barBox = new Rectangle(barX, y + (rowHeight - Theme.S(6)) / 2, Math.Max(0, barRight - barX - valueWidth - Theme.S(8)), Theme.S(6));
            Bar(g, barBox, (o.Seconds ?? 0) / max, Theme.MeshInk);
            if (o.FirstS is double firstAt) Tick(g, barBox.X + (int)Math.Round(barBox.Width * Math.Min(1, firstAt / max)), y + rowHeight / 2);
            TextRight(g, o.Seconds.HasValue ? Numbers.Seconds(o.Seconds.Value) + " s" : "–", Theme.Strong, Theme.Ink, barRight, y, rowHeight);
            var count = r.OnHeadset ? o.Tokens : o.Steps;
            TextRight(g, count.HasValue ? count.Value.ToString(Numbers.It) : "–", Theme.Strong, Theme.Ink, countRight, y, rowHeight);
            if (o.FScore is double f)
            {
                var label = f.ToString("0.00", Numbers.It);
                var size = TextRenderer.MeasureText(label, Theme.Strong, Size.Empty, TextFormatFlags.NoPadding);
                Bar(g, new Rectangle(meterX, y + (rowHeight - Theme.S(5)) / 2, Math.Max(0, meterWidth - size.Width - Theme.S(7)), Theme.S(5)), f, Theme.Ink);
                TextRight(g, label, Theme.Strong, Theme.Ink, Width, y, rowHeight);
            }
            else TextRight(g, "–", Theme.Strong, Theme.Faint, Width, y, rowHeight);
            y += rowHeight;
        }
        if (shown < r.Objects.Count)
            TextRenderer.DrawText(g, $"e altri {r.Objects.Count - shown}", Theme.Small, new Point(nameX, y + Theme.S(2)), Theme.Muted, Theme.Sheet, Line);
        if (timeline > 0) DrawTimeline(g, new Rectangle(0, Height - timeline, Width, timeline), r);
    }

    /// <summary>The app's fps over the whole session against 72, with the spans in which a mesh was being generated.</summary>
    static void DrawTimeline(Graphics g, Rectangle box, SessionReport r)
    {
        var title = TextRenderer.MeasureText("fps dell'app", Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, "fps dell'app", Theme.Heading, new Point(box.X, box.Y), Theme.Ink, Theme.Sheet, Line);
        int legendX = box.X + title.Width + Theme.S(14), swatch = Theme.S(10);
        using (var amber = new SolidBrush(Color.FromArgb(110, Theme.LampAmber)))
            g.FillRectangle(amber, legendX, box.Y + (title.Height - swatch) / 2 + Theme.S(1), swatch, swatch);
        TextRenderer.DrawText(g, "mentre genera", Theme.Small, new Point(legendX + swatch + Theme.S(6), box.Y + Theme.S(2)),
                              Theme.Muted, Theme.Sheet, Line);
        int axis = Theme.LineHeight(Theme.Small) + Theme.S(2), tag = Theme.S(52);
        var plot = new Rectangle(box.X, box.Y + title.Height + Theme.S(6), box.Width - tag, box.Height - title.Height - Theme.S(6) - axis);
        double t0 = Math.Min(r.Fps.Min(f => f.T), r.Spans.Count > 0 ? r.Spans.Min(s => s.From) : double.MaxValue);
        double t1 = Math.Max(r.Fps.Max(f => f.T), r.Spans.Count > 0 ? r.Spans.Max(s => s.To) : double.MinValue);
        t0 = Math.Min(t0, 0);
        double span = Math.Max(1, t1 - t0);
        float X(double t) => plot.X + (float)((t - t0) / span * plot.Width);
        float Y(double fps) => plot.Bottom - (float)(Math.Max(0, Math.Min(80, fps)) / 80 * plot.Height);
        using (var shade = new SolidBrush(Color.FromArgb(70, Theme.LampAmber)))
            foreach (var (from, to) in SessionReport.Joined(r.Spans))
                g.FillRectangle(shade, X(from), plot.Y, Math.Max(1, X(to) - X(from)), plot.Height);
        using (var minor = new Pen(Theme.PaperGrid))
        using (var major = new Pen(Theme.PaperGridStrong))
        {
            for (int i = 0; i <= 4; i++) g.DrawLine(i % 2 == 0 ? major : minor, plot.X, plot.Y + plot.Height * i / 4f, plot.Right, plot.Y + plot.Height * i / 4f);
            double step = span <= 240 ? 30 : span <= 900 ? 60 : 300;
            for (double t = Math.Ceiling(t0 / step) * step; t <= t1; t += step)
            {
                g.DrawLine(major, X(t), plot.Y, X(t), plot.Bottom);
                var label = t == 0 ? "0" : t % 60 == 0 ? $"{t / 60:0} min" : $"{(int)(t / 60)}:{(int)(t % 60):00}";
                var size = TextRenderer.MeasureText(label, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
                TextRenderer.DrawText(g, label, Theme.Small, new Point((int)X(t) - size.Width / 2, plot.Bottom + Theme.S(2)), Theme.Faint,
                                      Theme.Sheet, Line);
            }
        }
        var mode = g.SmoothingMode;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var dash = new Pen(Color.FromArgb(150, Theme.Go)) { DashPattern = new[] { 4f, 3f } })
            g.DrawLine(dash, plot.X, Y(72), plot.Right, Y(72));
        TextRenderer.DrawText(g, "72", Theme.Small, new Point(plot.Right + Theme.S(6), (int)Y(72) - Theme.LineHeight(Theme.Small) / 2), Theme.Go,
                              Theme.Sheet, Line);
        if (r.Fps.Count > 1)
            using (var pen = new Pen(Theme.Go, Theme.S(2) * 0.8f) { LineJoin = LineJoin.Round })
                g.DrawLines(pen, r.Fps.OrderBy(f => f.T).Select(f => new PointF(X(f.T), Y(f.Fps))).ToArray());
        g.SmoothingMode = mode;
    }

    void DrawCompare(Graphics g)
    {
        SessionReport a = one, b = other;
        int y = 0;
        TextRenderer.DrawText(g, "Confronto", Theme.Medium, new Point(0, y), Theme.Ink, Theme.Sheet, Line);
        y += Theme.LineHeight(Theme.Medium) + Theme.S(6);
        var colorA = Theme.MeshInk;
        var colorB = Theme.PenGpu;
        foreach (var (r, color) in new[] { (a, colorA), (b, colorB) })
        {
            using (var key = new SolidBrush(color)) g.FillRectangle(key, 0, y + Theme.S(4), Theme.S(10), Theme.S(10));
            var when = r.Started.HasValue ? r.Started.Value.ToString("dd/MM HH:mm") + ", " : "";
            var median = r.Median();
            var line = $"{Describe(r)}   {when}{r.Objects.Count} mesh, mediana " + (median.HasValue ? Numbers.Seconds(median.Value) + " s" : "–") +
                       (r.FirstS.HasValue ? $", primo pezzo {Numbers.Piece(r.FirstS.Value)} s" : "") +
                       (r.FpsGenerating.HasValue ? $", {r.FpsGenerating.Value.ToString("0", Numbers.It)} fps mentre genera" : "");
            TextRenderer.DrawText(g, line, Theme.Ui, new Rectangle(Theme.S(16), y, Width - Theme.S(16), Theme.LineHeight(Theme.Ui) + Theme.S(2)),
                                  Theme.Ink, Theme.Sheet, Middle);
            y += Theme.LineHeight(Theme.Ui) + Theme.S(6);
        }
        y += Theme.S(8);

        var ids = a.Objects.Select(o => o.Id).Concat(b.Objects.Select(o => o.Id)).Distinct().ToList();
        int nameWidth = Theme.S(110), gap = Theme.S(10), ratioWidth = Theme.S(56), fWidth = Theme.S(44);
        int valueWidth = TextRenderer.MeasureText("000,0 s", Theme.Strong, Size.Empty, TextFormatFlags.NoPadding).Width;
        int fBX = Width - fWidth, fAX = fBX - fWidth - gap, ratioX = fAX - ratioWidth - gap;
        int barsX = nameWidth + gap, barsWidth = ratioX - gap - barsX;
        int half = (barsWidth - gap) / 2;
        TextRenderer.DrawText(g, "oggetto", Theme.Small, new Point(0, y), Theme.Muted, Theme.Sheet, Line);
        TextRenderer.DrawText(g, "tempo", Theme.Small, new Point(barsX, y), Theme.Muted, Theme.Sheet, Line);
        foreach (var (x0, color) in new[] { (fAX, colorA), (fBX, colorB) })
        {
            var f = TextRenderer.MeasureText("F", Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            int keyX = x0 + fWidth - f.Width - Theme.S(14);
            using (var key = new SolidBrush(color)) g.FillRectangle(key, keyX, y + (f.Height - Theme.S(8)) / 2, Theme.S(8), Theme.S(8));
            TextRight(g, "F", Theme.Small, Theme.Muted, x0 + fWidth, y, Theme.LineHeight(Theme.Small));
        }
        y += Theme.LineHeight(Theme.Small) + Theme.S(4);
        double max = Math.Max(1e-9, Math.Max(a.MaxSeconds, b.MaxSeconds));
        int rowHeight = Math.Max(Theme.S(26), Math.Min(Theme.S(40), (Height - y) / Math.Max(1, ids.Count)));
        using var rule = new Pen(Theme.RuleSoft);
        foreach (var id in ids)
        {
            if (y + rowHeight > Height) break;
            g.DrawLine(rule, 0, y, Width, y);
            var oa = a.Objects.FirstOrDefault(o => o.Id == id);
            var ob = b.Objects.FirstOrDefault(o => o.Id == id);
            TextRenderer.DrawText(g, nameOf(id), Theme.Heading, new Rectangle(0, y, nameWidth, rowHeight), Theme.Ink, Theme.Sheet, Middle);
            int x = barsX;
            foreach (var (o, color) in new[] { (oa, colorA), (ob, colorB) })
            {
                var box = new Rectangle(x, y + (rowHeight - Theme.S(6)) / 2, Math.Max(0, half - valueWidth - Theme.S(6)), Theme.S(6));
                Bar(g, box, (o?.Seconds ?? 0) / max, color);
                TextRight(g, o?.Seconds is double s ? Numbers.Seconds(s) + " s" : "–", Theme.Strong, o?.Seconds != null ? Theme.Ink : Theme.Faint,
                      x + half, y, rowHeight);
                x += half + gap;
            }
            string ratio = "";
            if (oa?.Seconds is double sa && ob?.Seconds is double sb && sa > 0 && sb > 0)
                ratio = sb >= sa ? "×" + (sb / sa).ToString("0.0", Numbers.It) : "÷" + (sa / sb).ToString("0.0", Numbers.It);
            TextRight(g, ratio, Theme.Strong, Theme.Ink, ratioX + ratioWidth, y, rowHeight);
            TextRight(g, oa?.FScore is double fa ? fa.ToString("0.00", Numbers.It) : "–", Theme.Strong, oa?.FScore != null ? Theme.Ink : Theme.Faint,
                  fAX + fWidth, y, rowHeight);
            TextRight(g, ob?.FScore is double fb ? fb.ToString("0.00", Numbers.It) : "–", Theme.Strong, ob?.FScore != null ? Theme.Ink : Theme.Faint,
                  fBX + fWidth, y, rowHeight);
            y += rowHeight;
        }
    }
}
