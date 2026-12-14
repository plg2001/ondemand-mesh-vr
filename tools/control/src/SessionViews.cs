// The pieces of the session page drawn by hand while a session runs and after it: the object being generated with its
// numbers, the meshes ready with their previews, the summary of a saved session.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

static class Numbers
{
    public static readonly CultureInfo It = CultureInfo.GetCultureInfo("it-IT");

    /// <summary>"3,3" (one decimal below 100, none above).</summary>
    public static string Seconds(double s) => s < 100 ? s.ToString("0.0", It) : s.ToString("0", It);

    /// <summary>The time to a first piece, tenths of a second: "0,16", then as Seconds.</summary>
    public static string Piece(double s) => s < 1 ? s.ToString("0.00", It) : Seconds(s);

    /// <summary>"2:07 min" or "36,7 s".</summary>
    public static string Duration(double s) =>
        s < 100 ? Seconds(s) + " s" : $"{(int)(s / 60)}:{(int)(s % 60):00} min";
}

/// <summary>The object being generated: its lamp (amber, blinking), its name big and its state; four numbers read at a
/// glance; a bar of the time so far against the time it took the last time.</summary>
sealed class NowView : Control
{
    public string Title = "", State = "";
    public bool Waiting = true, Lit = true;
    public (string Value, string Unit, string Caption)[] Readings = new (string, string, string)[0];
    public double Progress = -1;      // seconds so far / the last time; -1 = no last time
    public string ProgressText = "";

    public NowView()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        BackColor = Theme.Sheet;
        Height = Theme.LineHeight(Theme.Display) + Theme.S(8) + Theme.LineHeight(Theme.Big) + Theme.LineHeight(Theme.Small) +
                 Theme.S(14) + Theme.S(6) + Theme.LineHeight(Theme.Small) + Theme.S(6);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.Clear(Theme.Sheet);
        var flags = TextFormatFlags.NoPadding | TextFormatFlags.SingleLine;
        int nameHeight = Theme.LineHeight(Theme.Display), lamp = Theme.S(12), x = 0;
        if (!Waiting)
        {
            Lamp.Draw(g, new Rectangle(0, (nameHeight - lamp) / 2 + Theme.S(1), lamp, lamp), Lit ? Theme.LampAmber : Color.Empty);
            x = lamp + Theme.S(10);
        }
        var state = TextRenderer.MeasureText(State, Theme.Strong, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, Title, Theme.Display, new Rectangle(x, 0, Math.Max(0, Width - x - state.Width - Theme.S(12)), nameHeight),
                              Waiting ? Theme.Faint : Theme.Ink, Theme.Sheet, flags | TextFormatFlags.EndEllipsis);
        TextRenderer.DrawText(g, State, Theme.Strong, new Point(Width - state.Width, nameHeight - state.Height - Theme.S(4)),
                              Waiting ? Theme.Muted : Theme.AmberInk, Theme.Sheet, flags);
        int y = nameHeight + Theme.S(8), rx = 0;
        foreach (var (value, unit, caption) in Readings)
        {
            var v = TextRenderer.MeasureText(value, Theme.Big, Size.Empty, TextFormatFlags.NoPadding);
            var u = string.IsNullOrEmpty(unit) ? Size.Empty : TextRenderer.MeasureText(unit, Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
            var c = TextRenderer.MeasureText(caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, value, Theme.Big, new Point(rx, y), Waiting ? Theme.Faint : Theme.Ink, Theme.Sheet, flags);
            if (u.Width > 0)
                TextRenderer.DrawText(g, unit, Theme.Heading, new Point(rx + v.Width + Theme.S(3), y + v.Height - u.Height - Theme.S(2)),
                                      Theme.Muted, Theme.Sheet, flags);
            TextRenderer.DrawText(g, caption, Theme.Small, new Point(rx, y + v.Height + Theme.S(1)), Theme.Muted, Theme.Sheet, flags);
            rx += Math.Max(v.Width + (u.Width > 0 ? u.Width + Theme.S(3) : 0), c.Width) + Theme.S(26);
        }
        y += Theme.LineHeight(Theme.Big) + Theme.LineHeight(Theme.Small) + Theme.S(14);
        if (Progress < 0) return;
        var bar = new Rectangle(0, y, Width, Theme.S(6));
        using (var track = new SolidBrush(Theme.Track)) g.FillRectangle(track, bar);
        using (var fill = new SolidBrush(Progress > 1 ? Theme.AmberInk : Theme.LampAmber))
            g.FillRectangle(fill, new Rectangle(bar.X, bar.Y, (int)Math.Round(bar.Width * Math.Min(1, Progress)), bar.Height));
        var text = TextRenderer.MeasureText(ProgressText, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, ProgressText, Theme.Small, new Point(Width - text.Width, bar.Bottom + Theme.S(4)), Theme.Muted, Theme.Sheet, flags);
    }
}

/// <summary>The meshes ready in the order they came: a shaded preview, name and triangles, seconds, tokens (or the
/// server's steps), the F-score as a meter; then, on one line, the objects still waiting. When they do not all fit, the
/// newest stay.</summary>
sealed class ReadyList : Control
{
    public sealed class Row
    {
        public string Id, Name, MeshPath, Error;
        public double? Seconds, FScore;
        public int? Tokens, Steps, Triangles;
        public bool Failed;
    }

    public string Title = "Pronte", Count = "";
    public List<Row> Rows = new List<Row>();
    public List<string> Waiting = new List<string>();
    public bool Steps;    // the Edge: the server's decoder steps instead of the tokens

    public ReadyList()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        BackColor = Theme.Sheet;
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.Clear(Theme.Sheet);
        var flags = TextFormatFlags.NoPadding | TextFormatFlags.SingleLine;
        var middle = flags | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis;
        var head = TextRenderer.MeasureText(Title, Theme.Name, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, Title, Theme.Name, Point.Empty, Theme.Ink, Theme.Sheet, flags);
        TextRenderer.DrawText(g, Count, Theme.Small, new Point(head.Width + Theme.S(10), head.Height - Theme.LineHeight(Theme.Small) - Theme.S(1)),
                              Theme.Muted, Theme.Sheet, flags);
        int y = head.Height + Theme.S(6);
        int waitHeight = Waiting.Count > 0 ? Theme.S(40) : 0;
        int available = Height - y - waitHeight;
        int rowHeight = Rows.Count == 0 ? Theme.S(52) : Math.Max(Theme.S(36), Math.Min(Theme.S(54), available / Rows.Count));
        int fits = Math.Max(0, available / rowHeight);
        bool cut = fits < Rows.Count;
        if (cut) fits = Math.Max(0, (available - Theme.S(24)) / rowHeight);

        int thumb = rowHeight - Theme.S(8);
        int skipped = cut ? Rows.Count - fits : 0;
        int meterWidth = Theme.S(100), tokensWidth = Theme.S(84), secondsWidth = Theme.S(70), gap = Theme.S(12);
        int meterX = Width - meterWidth, tokensX = meterX - gap - tokensWidth, secondsX = tokensX - gap - secondsWidth;
        int nameX = thumb + gap, nameWidth = Math.Max(Theme.S(40), secondsX - gap - nameX);
        using var rule = new Pen(Theme.RuleSoft);
        if (cut)
        {
            g.DrawLine(rule, 0, y, Width, y);
            TextRenderer.DrawText(g, $"e altre {skipped} prima", Theme.Small, new Rectangle(nameX, y, Width - nameX, Theme.S(24)),
                                  Theme.Muted, Theme.Sheet, middle);
            y += Theme.S(24);
        }
        foreach (var r in Rows.Skip(skipped))
        {
            g.DrawLine(rule, 0, y, Width, y);
            var image = r.MeshPath != null ? MeshThumbs.Get(r.MeshPath, thumb) : null;
            if (image != null) g.DrawImage(image, 0, y + (rowHeight - thumb) / 2, thumb, thumb);
            else
                using (var empty = new SolidBrush(Theme.Track))
                    g.FillRectangle(empty, Theme.S(4), y + (rowHeight - thumb) / 2 + Theme.S(4), thumb - Theme.S(8), thumb - Theme.S(8));
            int nameHeight = Theme.LineHeight(Theme.Heading), small = Theme.LineHeight(Theme.Small);
            int top = y + (rowHeight - nameHeight - small) / 2;
            TextRenderer.DrawText(g, r.Name, Theme.Heading, new Rectangle(nameX, top, nameWidth, nameHeight), Theme.Ink, Theme.Sheet, middle);
            var sub = r.Failed ? "non riuscito" + (string.IsNullOrEmpty(r.Error) ? "" : ": " + r.Error)
                : r.Triangles.HasValue ? Format.Count(r.Triangles.Value, "triangolo", "triangoli") : "";
            TextRenderer.DrawText(g, sub, Theme.Small, new Rectangle(nameX, top + nameHeight, Width - nameX, small),
                                  r.Failed ? Theme.Stop : Theme.Muted, Theme.Sheet, middle);
            if (!r.Failed)
            {
                Value(g, r.Seconds.HasValue ? Numbers.Seconds(r.Seconds.Value) : "–", "s", secondsX, secondsWidth, y, rowHeight);
                var count = Steps ? r.Steps : r.Tokens;
                Value(g, count.HasValue ? count.Value.ToString(Numbers.It) : "–", Steps ? "passi" : "token", tokensX, tokensWidth, y, rowHeight);
                if (r.FScore is double f)
                {
                    var label = "F " + f.ToString("0.00", Numbers.It);
                    var size = TextRenderer.MeasureText(label, Theme.Strong, Size.Empty, TextFormatFlags.NoPadding);
                    var bar = new Rectangle(meterX, y + (rowHeight - Theme.S(5)) / 2, Math.Max(0, meterWidth - size.Width - Theme.S(7)), Theme.S(5));
                    using (var track = new SolidBrush(Theme.Track)) g.FillRectangle(track, bar);
                    using (var ink = new SolidBrush(Theme.Ink))
                        g.FillRectangle(ink, new Rectangle(bar.X, bar.Y, (int)Math.Round(bar.Width * Math.Max(0, Math.Min(1, f))), bar.Height));
                    TextRenderer.DrawText(g, label, Theme.Strong, new Rectangle(Width - size.Width, y, size.Width, rowHeight), Theme.Ink,
                                          Theme.Sheet, middle);
                }
            }
            y += rowHeight;
        }
        if (Waiting.Count == 0) return;
        g.DrawLine(rule, 0, y, Width, y);
        int line = Theme.LineHeight(Theme.Heading);
        TextRenderer.DrawText(g, string.Join(", ", Waiting), Theme.Heading, new Rectangle(nameX, y + Theme.S(5), Width - nameX, line),
                              Color.FromArgb(123, 130, 126), Theme.Sheet, middle);
        TextRenderer.DrawText(g, "in coda", Theme.Small, new Point(nameX, y + Theme.S(5) + line), Theme.Faint, Theme.Sheet, flags);
    }

    static void Value(Graphics g, string value, string unit, int x, int width, int y, int height)
    {
        var u = TextRenderer.MeasureText(" " + unit, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
        var v = TextRenderer.MeasureText(value, Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
        int right = x + width;
        int baseline = y + (height + v.Height) / 2;
        TextRenderer.DrawText(g, " " + unit, Theme.Small, new Point(right - u.Width, baseline - u.Height - Theme.S(1)), Theme.Muted, Theme.Sheet,
                              TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, value, Theme.Heading, new Point(right - u.Width - v.Width, baseline - v.Height), Theme.Ink, Theme.Sheet,
                              TextFormatFlags.NoPadding);
    }
}

/// <summary>A saved session at a glance: its title and folder, then how many meshes, the time, the frame rate.</summary>
sealed class SummaryView : Control
{
    public string Title = "Sessione salvata", Folder = "";
    public (string Value, string Unit, string Caption)[] Readings = new (string, string, string)[0];

    public SummaryView()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        BackColor = Theme.Sheet;
        Height = Theme.LineHeight(Theme.Display) + Theme.S(10) + Theme.LineHeight(Theme.Big) + Theme.LineHeight(Theme.Small) + Theme.S(14);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.Clear(Theme.Sheet);
        var flags = TextFormatFlags.NoPadding | TextFormatFlags.SingleLine;
        var title = TextRenderer.MeasureText(Title, Theme.Display, Size.Empty, TextFormatFlags.NoPadding);
        Lamp.Draw(g, new Rectangle(0, (title.Height - Theme.S(12)) / 2 + Theme.S(1), Theme.S(12), Theme.S(12)), Theme.LampGo);
        int x = Theme.S(22);
        TextRenderer.DrawText(g, Title, Theme.Display, new Point(x, 0), Theme.Ink, Theme.Sheet, flags);
        TextRenderer.DrawText(g, Folder, Theme.Small, new Point(x + title.Width + Theme.S(12), title.Height - Theme.LineHeight(Theme.Small) - Theme.S(4)),
                              Theme.Muted, Theme.Sheet, flags);
        int y = title.Height + Theme.S(10), rx = 0;
        // the space between two readings: less when there are many, so that the last one stays in the page
        int WidthOf((string Value, string Unit, string Caption) r)
        {
            int v = TextRenderer.MeasureText(r.Value, Theme.Big, Size.Empty, TextFormatFlags.NoPadding).Width;
            int u = string.IsNullOrEmpty(r.Unit) ? 0 : TextRenderer.MeasureText(r.Unit, Theme.Heading, Size.Empty, TextFormatFlags.NoPadding).Width + Theme.S(3);
            return Math.Max(v + u, TextRenderer.MeasureText(r.Caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding).Width);
        }
        int space = Readings.Length < 2 ? 0 : (Width - Readings.Sum(WidthOf)) / (Readings.Length - 1);
        space = Math.Max(Theme.S(8), Math.Min(Theme.S(26), space));
        foreach (var (value, unit, caption) in Readings)
        {
            var v = TextRenderer.MeasureText(value, Theme.Big, Size.Empty, TextFormatFlags.NoPadding);
            var u = string.IsNullOrEmpty(unit) ? Size.Empty : TextRenderer.MeasureText(unit, Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
            var c = TextRenderer.MeasureText(caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, value, Theme.Big, new Point(rx, y), Theme.Ink, Theme.Sheet, flags);
            if (u.Width > 0)
                TextRenderer.DrawText(g, unit, Theme.Heading, new Point(rx + v.Width + Theme.S(3), y + v.Height - u.Height - Theme.S(2)),
                                      Theme.Muted, Theme.Sheet, flags);
            TextRenderer.DrawText(g, caption, Theme.Small, new Point(rx, y + v.Height + Theme.S(1)), Theme.Muted, Theme.Sheet, flags);
            rx += Math.Max(v.Width + (u.Width > 0 ? u.Width + Theme.S(3) : 0), c.Width) + space;
        }
    }
}
