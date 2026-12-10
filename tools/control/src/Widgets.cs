// The controls of the session page that the cabinet did not have: a row of keys (one of them pressed, like the
// selector keys of an instrument), a big readout with its unit, and a small meter for an F-score.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

/// <summary>A choice of a combo or a key: the value the scripts get and the text people read.</summary>
sealed class Choice
{
    public readonly string Value, Text, Short;
    public Choice(string value, string text, string shortText = null) { Value = value; Text = text; Short = shortText ?? text; }
    public override string ToString() => Text;
}

/// <summary>Keys side by side, exactly one pressed (graphite with white text). Locked: shown, not clickable.</summary>
sealed class KeySwitch : Control
{
    readonly List<Choice> keys;
    readonly HashSet<string> hidden = new HashSet<string>();
    readonly List<(string Value, Rectangle Box)> boxes = new List<(string, Rectangle)>();
    string value, hover;
    bool locked, compact, shortTexts;

    public event Action<string> Changed;

    public KeySwitch(params Choice[] keys)
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw | ControlStyles.Selectable, true);
        this.keys = keys.ToList();
        value = keys.Length > 0 ? keys[0].Value : null;
        Font = Theme.Key;
        Cursor = Cursors.Hand;
        Margin = new Padding(0, 0, Theme.S(6), 0);
        Layout();
    }

    /// <summary>The pressed key; an unknown value is ignored. Raises Changed when it changes.</summary>
    public string Value
    {
        get => value;
        set
        {
            if (value == this.value || keys.All(k => k.Value != value)) return;
            this.value = value;
            Invalidate();
            Changed?.Invoke(value);
        }
    }

    public bool Locked
    {
        get => locked;
        set
        {
            locked = value;
            Cursor = value ? Cursors.Default : Cursors.Hand;
            Invalidate();
        }
    }

    /// <summary>What a click on that key does (nothing while locked).</summary>
    public void ClickKey(string key)
    {
        if (!locked && Enabled) Value = key;
    }

    /// <summary>Smaller letters and keys, for a narrow window.</summary>
    public bool Compact
    {
        get => compact;
        set
        {
            if (compact == value) return;
            compact = value;
            Font = value ? Theme.KeySmall : Theme.Key;
            Layout();
            Invalidate();
        }
    }

    /// <summary>The keys' short names (Choice.Short), for a very narrow window.</summary>
    public bool ShortTexts
    {
        get => shortTexts;
        set
        {
            if (shortTexts == value) return;
            shortTexts = value;
            Layout();
            Invalidate();
        }
    }

    int Pad(bool small) => Theme.S(small ? 12 : 18);

    string TextOf(Choice k, bool shortText) => shortText ? k.Short : k.Text;

    /// <summary>The width the switch takes, normal or compact, with the full or the short names.</summary>
    public int WidthWith(bool small, bool shortText = false) =>
        keys.Where(k => !hidden.Contains(k.Value))
            .Sum(k => TextRenderer.MeasureText(TextOf(k, shortText), small ? Theme.KeySmall : Theme.Key, Size.Empty,
                                               TextFormatFlags.NoPadding).Width + Pad(small)) + 1;

    public void SetKeyVisible(string key, bool visible)
    {
        if (visible ? !hidden.Remove(key) : !hidden.Add(key)) return;
        Layout();
        Invalidate();
    }

    public void SetKeyText(string key, string text)
    {
        var i = keys.FindIndex(k => k.Value == key);
        if (i < 0 || keys[i].Text == text) return;
        keys[i] = new Choice(key, text, text);
        Layout();
        Invalidate();
    }

    new void Layout()
    {
        boxes.Clear();
        int x = 0, h = Math.Max(Theme.S(28), Theme.LineHeight(Font) + Theme.S(12));
        foreach (var k in keys.Where(k => !hidden.Contains(k.Value)))
        {
            var w = TextRenderer.MeasureText(TextOf(k, shortTexts), Font, Size.Empty, TextFormatFlags.NoPadding).Width + Pad(compact);
            boxes.Add((k.Value, new Rectangle(x, 0, w, h)));
            x += w;
        }
        Size = new Size(Math.Max(1, x + 1), h + 1);
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        var over = boxes.FirstOrDefault(b => b.Box.Contains(e.Location)).Value;
        if (over != hover) { hover = over; Invalidate(); }
        base.OnMouseMove(e);
    }

    protected override void OnMouseLeave(EventArgs e) { hover = null; Invalidate(); base.OnMouseLeave(e); }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        var hit = boxes.FirstOrDefault(b => b.Box.Contains(e.Location)).Value;
        if (hit != null && e.Button == MouseButtons.Left) ClickKey(hit);
        base.OnMouseUp(e);
    }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        var visible = boxes.Select(b => b.Value).ToList();
        var i = visible.IndexOf(value);
        if (e.KeyCode == Keys.Right && i + 1 < visible.Count) ClickKey(visible[i + 1]);
        if (e.KeyCode == Keys.Left && i > 0) ClickKey(visible[i - 1]);
        base.OnKeyDown(e);
    }

    protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
    protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }
    protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }

    static Color Fade(Color c, bool faded) =>
        faded ? Color.FromArgb(c.R + (255 - c.R) * 22 / 100, c.G + (255 - c.G) * 22 / 100, c.B + (255 - c.B) * 22 / 100) : c;

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        var parent = Theme.BackOf(this);
        g.Clear(parent);
        if (boxes.Count == 0) return;
        bool faded = locked || !Enabled;
        var outer = new Rectangle(0, 0, boxes[boxes.Count - 1].Box.Right, boxes[0].Box.Height);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var path = Theme.Round(new RectangleF(0.5f, 0.5f, outer.Width - 1, outer.Height - 1), Theme.S(3)))
        {
            using (var back = new SolidBrush(Fade(Color.FromArgb(244, 245, 242), faded))) g.FillPath(back, path);
            var clip = g.Clip;
            g.SetClip(path);
            foreach (var (key, box) in boxes)
            {
                var pressed = key == value;
                var fill = pressed ? Fade(Theme.Ink, faded)
                    : hover == key && !faded ? Theme.CabinetLight : Color.Empty;
                if (fill != Color.Empty)
                    using (var b = new SolidBrush(fill)) g.FillRectangle(b, box);
            }
            g.Clip = clip;
            using (var rule = new Pen(Fade(Theme.Rule, faded)))
            {
                for (int i = 1; i < boxes.Count; i++)
                    g.DrawLine(rule, boxes[i].Box.X, 1, boxes[i].Box.X, outer.Height - 2);
                g.DrawPath(rule, path);
            }
        }
        g.SmoothingMode = SmoothingMode.Default;
        foreach (var (key, box) in boxes)
        {
            var pressed = key == value;
            var text = TextOf(keys.First(k => k.Value == key), shortTexts);
            var ink = pressed ? Color.White : Fade(Color.FromArgb(58, 65, 67), faded);
            TextRenderer.DrawText(g, text, Font, box, ink, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter |
                                                              TextFormatFlags.SingleLine | TextFormatFlags.NoPadding);
        }
        if (Focused && ShowFocusCues)
        {
            var box = boxes.FirstOrDefault(b => b.Value == value).Box;
            if (box.Width > 0) ControlPaint.DrawFocusRectangle(g, Rectangle.Inflate(box, -Theme.S(3), -Theme.S(3)));
        }
    }
}

/// <summary>A number read at a glance: the value big, its unit small beside it, a caption under it.</summary>
sealed class Readout : Control
{
    readonly string caption;
    readonly Font valueFont;
    string value = "–", unit;

    public Readout(string caption, Font font = null)
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
        this.caption = caption;
        valueFont = font ?? Theme.Big;
        Margin = new Padding(0, 0, Theme.S(26), 0);
        Measure();
    }

    /// <summary>The value as shown ("21,9"); unit null for none.</summary>
    public void Set(string value, string unit = null)
    {
        if (value == this.value && unit == this.unit) return;
        this.value = string.IsNullOrEmpty(value) ? "–" : value;
        this.unit = unit;
        Measure();
        Invalidate();
    }

    Font UnitFont => valueFont == Theme.Big ? Theme.Heading : Theme.Small;

    void Measure()
    {
        var v = TextRenderer.MeasureText(value, valueFont, Size.Empty, TextFormatFlags.NoPadding);
        var u = string.IsNullOrEmpty(unit) ? Size.Empty : TextRenderer.MeasureText(unit, UnitFont, Size.Empty, TextFormatFlags.NoPadding);
        var c = TextRenderer.MeasureText(caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
        Size = new Size(Math.Max(v.Width + (u.Width > 0 ? u.Width + Theme.S(3) : 0), c.Width) + Theme.S(2),
                        v.Height + c.Height + Theme.S(2));
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        var back = Theme.BackOf(this);
        g.Clear(back);
        var v = TextRenderer.MeasureText(value, valueFont, Size.Empty, TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, value, valueFont, new Point(0, 0), Theme.Ink, back, TextFormatFlags.NoPadding);
        if (!string.IsNullOrEmpty(unit))
        {
            var u = TextRenderer.MeasureText(unit, UnitFont, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, unit, UnitFont, new Point(v.Width + Theme.S(3), v.Height - u.Height - Theme.S(2)),
                                  Theme.Muted, back, TextFormatFlags.NoPadding);
        }
        TextRenderer.DrawText(g, caption, Theme.Small, new Point(0, v.Height + Theme.S(1)), Theme.Muted, back,
                              TextFormatFlags.NoPadding);
    }
}

/// <summary>A value between 0 and 1 as a thin bar with its label after it ("F 0,39").</summary>
sealed class MeterBar : Control
{
    double value;
    string label = "";

    public MeterBar()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        Size = new Size(Theme.S(110), Theme.S(18));
        Font = Theme.Strong;
    }

    public double Value
    {
        get => value;
        set { this.value = Math.Max(0, Math.Min(1, value)); Invalidate(); }
    }

    public string Label
    {
        get => label;
        set { label = value ?? ""; Invalidate(); }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        var back = Theme.BackOf(this);
        g.Clear(back);
        var text = TextRenderer.MeasureText(label, Font, Size.Empty, TextFormatFlags.NoPadding);
        var barWidth = Math.Max(0, Width - text.Width - Theme.S(8));
        var bar = new Rectangle(0, (Height - Theme.S(5)) / 2, barWidth, Theme.S(5));
        using (var track = new SolidBrush(Theme.Track)) g.FillRectangle(track, bar);
        using (var ink = new SolidBrush(Theme.Ink))
            g.FillRectangle(ink, new Rectangle(bar.X, bar.Y, (int)Math.Round(bar.Width * value), bar.Height));
        TextRenderer.DrawText(g, label, Font, new Point(Width - text.Width, (Height - text.Height) / 2), Theme.Ink, back,
                              TextFormatFlags.NoPadding);
    }
}
