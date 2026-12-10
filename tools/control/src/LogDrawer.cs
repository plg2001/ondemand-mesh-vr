// The console in a drawer at the bottom of the window. Closed it is one dark line with the last thing that happened
// (red when it went wrong); a click opens it to the console of before (tabs, command line), dragging its line resizes
// it, another click closes it.
using System;
using System.Drawing;
using System.Windows.Forms;

namespace EdgeControl;

sealed class LogDrawer : Panel
{
    sealed class Strip : Control
    {
        public string Time = "", Text_ = "", Count = "";
        public bool Error, Open;

        public Strip()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Dock = DockStyle.Top;
            Height = Theme.S(32);
            Cursor = Cursors.Hand;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.Clear(Error ? Color.FromArgb(92, 31, 27) : Theme.ConsoleBg);
            var tab = TextRenderer.MeasureText("Log", Theme.Heading, Size.Empty, TextFormatFlags.NoPadding);
            var tabBox = new Rectangle(0, 0, tab.Width + Theme.S(28), Height);
            using (var bar = new SolidBrush(Theme.ConsoleBar)) g.FillRectangle(bar, tabBox);
            TextRenderer.DrawText(g, "Log", Theme.Heading, tabBox, Theme.ConsoleBright,
                                  TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            int x = tabBox.Right + Theme.S(14);
            var middle = TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis;
            if (Time.Length > 0)
            {
                var t = TextRenderer.MeasureText(Time, Theme.Mono, Size.Empty, TextFormatFlags.NoPadding);
                TextRenderer.DrawText(g, Time, Theme.Mono, new Rectangle(x, 0, t.Width, Height), Theme.ConsoleDim, middle);
                x += t.Width + Theme.S(12);
            }
            var right = $"{Count}   {(Open ? "▼" : "▲")}";
            var r = TextRenderer.MeasureText(right, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, Text_, Theme.Mono, new Rectangle(x, 0, Math.Max(0, Width - x - r.Width - Theme.S(28)), Height),
                                  Error ? Color.FromArgb(255, 205, 199) : Theme.ConsoleText, middle);
            TextRenderer.DrawText(g, right, Theme.Small, new Rectangle(Width - r.Width - Theme.S(14), 0, r.Width, Height),
                                  Theme.ConsoleDim, middle);
        }
    }

    readonly Strip strip = new Strip();
    readonly Control console;
    int openHeight, lines;
    bool open;
    Point? pressedAt;
    int pressedHeight;

    public LogDrawer(Control console, int openHeight, bool open)
    {
        Dock = DockStyle.Bottom;
        BackColor = Theme.ConsoleBg;
        this.console = console;
        this.openHeight = Math.Max(Theme.S(140), openHeight);
        console.Dock = DockStyle.Fill;
        Controls.Add(console);
        Controls.Add(strip);
        strip.MouseDown += (s, e) => { pressedAt = Cursor.Position; pressedHeight = Height; };
        strip.MouseMove += (s, e) =>
        {
            if (pressedAt == null || !this.open || e.Button != MouseButtons.Left) return;
            var dy = pressedAt.Value.Y - Cursor.Position.Y;
            if (Math.Abs(dy) < Theme.S(4)) return;
            int max = Parent != null ? Parent.Height - Theme.S(300) : Theme.S(600);
            Height = Math.Max(Theme.S(140), Math.Min(max, pressedHeight + dy));
            this.openHeight = Height;
        };
        strip.MouseUp += (s, e) =>
        {
            var moved = pressedAt != null && Math.Abs(pressedAt.Value.Y - Cursor.Position.Y) >= Theme.S(4);
            pressedAt = null;
            if (!moved) Open = !Open;
        };
        Open = open;
    }

    /// <summary>The height it opens to (remembered between sessions of the panel).</summary>
    public int OpenHeight => openHeight;

    public bool Open
    {
        get => open;
        set
        {
            open = value;
            strip.Open = value;
            console.Visible = value;
            Height = value ? openHeight : strip.Height;
            strip.Invalidate();
        }
    }

    /// <summary>The line shown while closed: the last thing that happened.</summary>
    public void Show(string time, string text, bool error)
    {
        strip.Time = time ?? "";
        strip.Text_ = (text ?? "").Trim();
        strip.Error = error;
        strip.Invalidate();
    }

    /// <summary>One more line in the consoles (the count at the right of the strip).</summary>
    public void CountLine()
    {
        lines++;
        strip.Count = lines == 1 ? "1 riga" : $"{lines} righe";
        strip.Invalidate();
    }
}
