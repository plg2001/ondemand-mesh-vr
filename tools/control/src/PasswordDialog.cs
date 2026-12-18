// The password of the PC the Edge runs on (SSH), asked when a server is started there. It is never written anywhere:
// SessionRunner keeps it in memory while the window is open and hands it to edge.remote through the environment.
using System.Drawing;
using System.Windows.Forms;

namespace EdgeControl;

static class PasswordDialog
{
    /// <summary>The password typed (empty: an SSH key is enough), null when the dialog was closed.</summary>
    public static string Ask(IWin32Window owner, string target)
    {
        using var form = new Form
        {
            Text = "PC remoto", FormBorderStyle = FormBorderStyle.FixedDialog, StartPosition = FormStartPosition.CenterParent,
            MaximizeBox = false, MinimizeBox = false, ShowInTaskbar = false, BackColor = Theme.Sheet, Font = Theme.Ui,
            AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = Theme.P(18, 14, 18, 12),
        };
        var box = new TextBox { UseSystemPasswordChar = true, Width = Theme.S(260), Font = Theme.Ui, Margin = new Padding(0, Theme.S(6), 0, Theme.S(12)) };
        var ok = new Button { Text = "Collega", DialogResult = DialogResult.OK, AutoSize = true };
        var cancel = new Button { Text = "Annulla", DialogResult = DialogResult.Cancel, AutoSize = true };
        var stack = Make.Stack(Make.Label("Password di " + target, Theme.Ui, Theme.Ink), box, Make.Row(ok, cancel));
        stack.Location = new Point(form.Padding.Left, form.Padding.Top);
        form.Controls.Add(stack);
        form.AcceptButton = ok;
        form.CancelButton = cancel;
        form.Shown += (s, e) => box.Focus();
        return form.ShowDialog(owner) == DialogResult.OK ? box.Text : null;
    }
}
