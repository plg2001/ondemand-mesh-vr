// The headset's traces as a chart recorder draws them: lanes on faint graph paper, one pen per measure, the last
// minutes only, the current value written at the end of each pen in its colour.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

sealed class StripChart : Control
{
    sealed class Pen
    {
        public string Name, Unit;
        public Color Color;
        public int Lane;
        public double Min, Max;
        public readonly List<(double t, double v)> Points = new List<(double, double)>();
    }

    readonly double window;
    readonly int lanes;
    readonly List<Pen> pens = new List<Pen>();
    readonly Dictionary<int, (double Value, string Label)> thresholds = new Dictionary<int, (double, string)>();

    public StripChart(double windowSeconds, int lanes)
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        window = windowSeconds;
        this.lanes = Math.Max(1, lanes);
        Font = Theme.Small;
    }

    /// <summary>A pen drawn in a lane between min and max; returns its index for Add.</summary>
    public int AddPen(string name, Color color, int lane, double min, double max, string unit)
    {
        pens.Add(new Pen { Name = name, Color = color, Lane = lane, Min = min, Max = max, Unit = unit });
        return pens.Count - 1;
    }

    /// <summary>A dashed line across a lane (the 72 fps the headset must hold), with its label at the end.</summary>
    public void Threshold(int lane, double value, string label)
    {
        thresholds[lane] = (value, label);
        Invalidate();
    }

    /// <summary>A sample (epoch seconds); samples older than the window before the newest are dropped.</summary>
    public void Add(int pen, double epoch, double value)
    {
        var points = pens[pen].Points;
        points.Add((epoch, value));
        var newest = pens.SelectMany(p => p.Points).Max(p => p.t);
        foreach (var p in pens)
            p.Points.RemoveAll(x => x.t < newest - window);
        Invalidate();
    }

    public IReadOnlyList<(double t, double v)> PointsOf(int pen) => pens[pen].Points;

    public void Clear()
    {
        foreach (var p in pens) p.Points.Clear();
        Invalidate();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(Theme.BackOf(this));
        Draw(e.Graphics);
    }

    /// <summary>The whole chart in the control's size (also used to draw it into a bitmap).</summary>
    public void Draw(Graphics g)
    {
        int tagWidth = Theme.S(86), axis = Theme.LineHeight(Font) + Theme.S(2), gap = Theme.S(14);
        int plotRight = Math.Max(Theme.S(40), Width - tagWidth);
        int laneHeight = Math.Max(Theme.S(20), (Height - axis - gap * (lanes - 1)) / lanes);
        var all = pens.SelectMany(p => p.Points).ToList();
        double now = all.Count > 0 ? all.Max(p => p.t) : 0;
        float X(double t) => (float)(plotRight * (1 - (now - t) / window));

        using var minor = new System.Drawing.Pen(Theme.PaperGrid);
        using var major = new System.Drawing.Pen(Theme.PaperGridStrong);
        for (int lane = 0; lane < lanes; lane++)
        {
            int top = lane * (laneHeight + gap);
            int ticks = (int)Math.Round(window / 15);
            for (int i = 0; i <= ticks; i++)
            {
                float x = (float)(plotRight * i / (double)ticks);
                g.DrawLine(i % 4 == 0 ? major : minor, x, top, x, top + laneHeight);
            }
            for (int i = 0; i <= 4; i++)
            {
                float y = top + laneHeight * i / 4f;
                g.DrawLine(i % 2 == 0 ? major : minor, 0, y, plotRight, y);
            }
        }

        g.SmoothingMode = SmoothingMode.AntiAlias;
        var tags = new List<(float y, string text, Color color)>();
        foreach (var lane in thresholds)
        {
            var pen = pens.FirstOrDefault(p => p.Lane == lane.Key);
            if (pen == null) continue;
            int top = lane.Key * (laneHeight + gap);
            float y = top + laneHeight - (float)((lane.Value.Value - pen.Min) / (pen.Max - pen.Min)) * laneHeight;
            using var dash = new System.Drawing.Pen(Color.FromArgb(150, pen.Color)) { DashPattern = new[] { 4f, 3f } };
            g.DrawLine(dash, 0, y, plotRight, y);
            TextRenderer.DrawText(g, lane.Value.Label, Font, new Point(plotRight + Theme.S(6), (int)y - Theme.LineHeight(Font) / 2),
                                  pen.Color, TextFormatFlags.NoPadding);
        }
        foreach (var pen in pens)
        {
            if (pen.Points.Count == 0) continue;
            int top = pen.Lane * (laneHeight + gap);
            float Y(double v) => top + laneHeight - (float)((Math.Max(pen.Min, Math.Min(pen.Max, v)) - pen.Min) / (pen.Max - pen.Min)) * laneHeight;
            using var line = new System.Drawing.Pen(pen.Color, Theme.S(2) * 0.9f) { LineJoin = LineJoin.Round };
            if (pen.Points.Count > 1)
                g.DrawLines(line, pen.Points.Select(p => new PointF(X(p.t), Y(p.v))).ToArray());
            var last = pen.Points[pen.Points.Count - 1];
            var name = string.IsNullOrEmpty(pen.Name) || pen.Name == pen.Unit ? "" : pen.Name + " ";
            tags.Add((Y(last.v), $"{name}{Math.Round(last.v).ToString(CultureInfo.CurrentCulture)} {pen.Unit}".TrimEnd(), pen.Color));
        }
        g.SmoothingMode = SmoothingMode.Default;

        // value tags at the end of the pens, nudged apart when two pens end close to each other
        var tagHeight = Theme.LineHeight(Theme.Strong);
        float lastY = float.NegativeInfinity;
        foreach (var tag in tags.OrderBy(t => t.y))
        {
            var y = Math.Max(tag.y - tagHeight / 2f, lastY + tagHeight);
            TextRenderer.DrawText(g, tag.text, Theme.Strong, new Point(plotRight + Theme.S(6), (int)y), tag.color, TextFormatFlags.NoPadding);
            lastY = y;
        }

        int minutes = (int)Math.Round(window / 60);
        for (int m = minutes; m >= 0; m--)
        {
            string text = m == 0 ? "ora" : m == minutes ? $"{m} min fa" : $"{m} min";
            var size = TextRenderer.MeasureText(text, Font, Size.Empty, TextFormatFlags.NoPadding);
            float x = (float)(plotRight * (1 - m * 60 / window));
            int left = m == minutes ? 0 : m == 0 ? (int)x - size.Width : (int)x - size.Width / 2;
            TextRenderer.DrawText(g, text, Font, new Point(left, Height - size.Height), Theme.Faint, TextFormatFlags.NoPadding);
        }
    }
}
