// The fields of the session page: a line of text and a number, in the same frame as the keys (KeySwitch) they stand beside.
// The number has a key on each side, - and +, and says its unit itself: "300 s", "59 simulati", "nessuno" for 0.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Windows.Forms;

namespace EdgeControl;

/// <summary>A text box without its own border inside the frame of the keys; the frame darkens while one writes.</summary>
abstract class Field : Control
{
    /// <summary>As tall as a compact KeySwitch, so that a row of both is straight.</summary>
    public static int Tall => Theme.S(28) + 1;

    public readonly TextBox Box;

    protected Field(int width)
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                 ControlStyles.ResizeRedraw, true);
        SetStyle(ControlStyles.Selectable, false);  // the box inside takes the focus
        Font = Theme.Ui;
        Margin = new Padding(0, 0, Theme.S(8), 0);
        Box = new TextBox { BorderStyle = BorderStyle.None, Font = Theme.Ui, ForeColor = Theme.Ink, BackColor = Theme.Sheet };
        Box.Enter += (s, e) => Invalidate();
        Box.Leave += (s, e) => Invalidate();
        Controls.Add(Box);
        Size = new Size(Theme.S(width), Tall);
    }

    /// <summary>The space at each side of the text.</summary>
    protected virtual int Side => Theme.S(8);

    protected override void OnLayout(LayoutEventArgs e)
    {
        base.OnLayout(e);
        if (Box == null) return;  // Font, set by the constructor, already asks for a layout
        Box.SetBounds(Side, (Height - Box.Height) / 2, Math.Max(1, Width - 2 * Side), Box.Height);
    }

    protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }

    protected virtual void PaintKeys(Graphics g, GraphicsPath frame) { }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.Clear(Theme.BackOf(this));
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using var frame = Theme.Round(new RectangleF(0.5f, 0.5f, Width - 2, Height - 2), Theme.S(3));
        g.FillPath(Brushes.White, frame);
        PaintKeys(g, frame);
        using var pen = new Pen(Box.Focused ? Theme.Ink : Enabled ? Theme.Rule : Theme.RuleSoft);
        g.DrawPath(pen, frame);
    }
}

/// <summary>A line of text.</summary>
sealed class TextField : Field
{
    public TextField(int width, string cue = null) : base(width)
    {
        Box.TextChanged += (s, e) => OnTextChanged(e);
        if (cue != null) Box.HandleCreated += (s, e) => Native.SendMessage(Box.Handle, Native.EM_SETCUEBANNER, (IntPtr)1, cue);
    }

    public override string Text
    {
        get => Box.Text;
        set { if (Box.Text != value) Box.Text = value; }
    }
}

/// <summary>A number between two keys, - and + (held down they go on, then faster; also the up and down arrows and the
/// wheel). A click on the number writes another: it counts as soon as it is a valid one.</summary>
sealed class NumberField : Field
{
    readonly decimal step;
    readonly int decimals;
    readonly string unit, zero;
    readonly Timer hold = new Timer();
    decimal value;
    int hover, held, repeats;  // -1 = the minus key, 1 = the plus key, 0 = neither
    bool writing, showing;

    public readonly decimal Minimum, Maximum;
    public event EventHandler ValueChanged;

    /// <summary>unit: after the number while nobody writes in it, or around it ("dopo {0} s"); zero: what 0 is called ("mai").</summary>
    public NumberField(decimal min, decimal max, decimal value, int width, decimal step = 1, string unit = null, string zero = null,
                       int decimals = 0) : base(width)
    {
        Minimum = min;
        Maximum = max;
        this.step = step;
        this.unit = unit;
        this.zero = zero;
        this.decimals = decimals;
        this.value = Clamp(value);
        Box.TextAlign = HorizontalAlignment.Center;
        Box.Enter += (s, e) =>
        {
            writing = true;
            ShowValue();
            if (IsHandleCreated) BeginInvoke((Action)Box.SelectAll);  // after the click has put the caret
        };
        Box.Leave += (s, e) => { writing = false; ShowValue(); };
        Box.TextChanged += (s, e) => { if (writing && !showing) Write(Box.Text); };
        Box.KeyDown += (s, e) =>
        {
            if (e.KeyCode is not (Keys.Up or Keys.Down or Keys.Enter)) return;
            e.Handled = e.SuppressKeyPress = true;
            if (e.KeyCode == Keys.Enter) ShowValue();
            else Go(e.KeyCode == Keys.Up ? 1 : -1);
            Box.SelectAll();
        };
        Box.MouseWheel += (s, e) =>
        {
            ((HandledMouseEventArgs)e).Handled = true;
            if (e.Delta != 0) Go(Math.Sign(e.Delta));
        };
        hold.Tick += (s, e) =>
        {
            hold.Interval = 60;
            Go(held, ++repeats > 15 ? 5 : 1);
        };
        ShowValue();
    }

    protected override int Side => KeyWidth + Theme.S(2);
    static int KeyWidth => Theme.S(24);

    public decimal Value
    {
        get => value;
        set
        {
            value = Clamp(value);
            if (value == this.value) return;
            this.value = value;
            ShowValue();
            Invalidate();
            ValueChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    /// <summary>What is read while nobody writes: "300 s", "nessuno".</summary>
    public string Shown => value == 0 && zero != null ? zero : unit == null ? Plain : unit.Contains("{0}") ? string.Format(unit, Plain) : Plain + " " + unit;

    string Plain => value.ToString("F" + decimals, CultureInfo.CurrentCulture);

    decimal Clamp(decimal v) => Math.Max(Minimum, Math.Min(Maximum, Math.Round(v, decimals)));

    /// <summary>A number within the limits, with a comma or a point; else null (it is still being written).</summary>
    decimal? Parse(string text) =>
        decimal.TryParse(text.Trim().Replace(',', '.'), NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out var v) &&
        v >= Minimum && v <= Maximum ? v : null;

    /// <summary>The number as it is being written (the text stays as it is); false when it is not a valid one yet.</summary>
    public bool Write(string text)
    {
        if (Parse(text) is not decimal v) return false;
        v = Clamp(v);
        if (v == value) return true;
        value = v;
        Invalidate();
        ValueChanged?.Invoke(this, EventArgs.Empty);
        return true;
    }

    void ShowValue()
    {
        showing = true;
        Box.Text = writing ? Plain : Shown;
        showing = false;
    }

    /// <summary>To the next multiple of the step, up or down.</summary>
    public void Go(int direction, int times = 1)
    {
        var by = step * times;
        Value = direction > 0 ? Math.Floor(value / by) * by + by : Math.Ceiling(value / by) * by - by;
    }

    int KeyAt(Point p) => p.X < KeyWidth ? -1 : p.X >= Width - KeyWidth ? 1 : 0;
    bool Works(int key) => Enabled && (key < 0 ? value > Minimum : value < Maximum);

    protected override void OnMouseMove(MouseEventArgs e)
    {
        var over = KeyAt(e.Location);
        if (over != hover)
        {
            hover = over;
            Cursor = over != 0 ? Cursors.Hand : Cursors.IBeam;
            Invalidate();
        }
        base.OnMouseMove(e);
    }

    protected override void OnMouseLeave(EventArgs e) { hover = 0; Invalidate(); base.OnMouseLeave(e); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (e.Button != MouseButtons.Left) return;
        held = KeyAt(e.Location);
        if (held == 0)
        {
            Box.Focus();
            return;
        }
        Go(held);
        repeats = 0;
        hold.Interval = 400;
        hold.Start();
    }

    void Release() { hold.Stop(); held = 0; }
    protected override void OnMouseUp(MouseEventArgs e) { Release(); base.OnMouseUp(e); }
    protected override void OnMouseCaptureChanged(EventArgs e) { if (!Capture) Release(); base.OnMouseCaptureChanged(e); }
    protected override void OnVisibleChanged(EventArgs e) { if (!Visible) Release(); base.OnVisibleChanged(e); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) hold.Dispose();
        base.Dispose(disposing);
    }

    protected override void PaintKeys(Graphics g, GraphicsPath frame)
    {
        var clip = g.Clip;
        g.SetClip(frame);
        foreach (var key in new[] { -1, 1 })
        {
            var box = new Rectangle(key < 0 ? 0 : Width - 1 - KeyWidth, 0, KeyWidth, Height);
            using (var back = new SolidBrush(hover == key && Works(key) ? Theme.Cabinet : Color.FromArgb(244, 245, 242)))
                g.FillRectangle(back, box);
        }
        g.Clip = clip;
        g.SmoothingMode = SmoothingMode.None;
        using (var rule = new Pen(Theme.RuleSoft))
        {
            g.DrawLine(rule, KeyWidth, 1, KeyWidth, Height - 3);
            g.DrawLine(rule, Width - 1 - KeyWidth, 1, Width - 1 - KeyWidth, Height - 3);
        }
        int arm = Theme.S(4), thick = Theme.S(1), cy = (Height - 1) / 2;
        foreach (var key in new[] { -1, 1 })
        {
            int cx = key < 0 ? KeyWidth / 2 : Width - 1 - KeyWidth + KeyWidth / 2;
            using var ink = new SolidBrush(Works(key) ? Theme.Ink : Theme.Spent);
            g.FillRectangle(ink, cx - arm, cy, 2 * arm + thick, thick);
            if (key > 0) g.FillRectangle(ink, cx, cy - arm, thick, 2 * arm + thick);
        }
        g.SmoothingMode = SmoothingMode.AntiAlias;
    }
}
