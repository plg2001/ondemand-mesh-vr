// The headset page: the Quest read at a glance (battery, temperature, free memory and space, the frame rate while a
// session runs), how it is connected, which app version and which server it uses, the models copied to it; on the right
// what can be done with it: install, start, restart, close the app, point it at a server, live logs, copy its CSVs,
// remove the models. It replaced tools\quest\check_headset.bat, install_app.bat, show_logs.bat and pull_results.bat.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace EdgeControl;

sealed class HeadsetPage : Page
{
    public override string NavText => "Visore";

    static readonly CultureInfo It = CultureInfo.GetCultureInfo("it-IT");

    readonly Dictionary<string, Label> values = new Dictionary<string, Label>();
    readonly ToolTip tips = new ToolTip { AutoPopDelay = 15000, InitialDelay = 400 };
    Label lblName, lblState, lblDetail, lblApk, lblApkHint;
    Readout rBattery, rTemp, rMemory, rStorage, rFps;
    PackageList packages;
    FlatButton btnPrepare, btnInstall, btnPickApk, btnStartApp, btnRestartApp, btnStopApp, btnRefresh, btnCheck, btnLinkWifi,
               btnLinkUsb, btnLinkOther, btnLogs, btnStopLogs, btnPull, btnClear;
    TextBox tbOther;
    string apk;

    public HeadsetPage(MainForm app) : base(app)
    {
        apk = App.Settings.Get("apk", "");
        if (apk.Length == 0 || !File.Exists(apk)) apk = App.Repo.DefaultApk;
        Build();
    }

    void Build()
    {
        // the headset at a glance
        lblName = Make.Label("Quest", Theme.Display, Theme.Ink);
        lblName.Margin = new Padding(0, 0, Theme.S(16), 0);
        lblState = Make.Label("", Theme.Strong, Theme.Muted);
        lblState.Margin = new Padding(0, Theme.S(13), 0, 0);
        lblDetail = Make.Label("", Theme.Small, Theme.Muted);
        lblDetail.Margin = new Padding(0, 0, 0, Theme.S(14));
        rBattery = new Readout("batteria");
        rTemp = new Readout("temperatura");
        rMemory = new Readout("memoria libera");
        rStorage = new Readout("spazio libero");
        rFps = new Readout("fps dell'app");
        tips.SetToolTip(rTemp, "La temperatura della batteria (dumpsys battery).");
        tips.SetToolTip(rFps, "Durante una sessione: gli fps dell'app (VrApi), contro i 72 che il visore deve tenere.");
        var readouts = Make.Row(rBattery, rTemp, rMemory, rStorage, rFps);
        readouts.Margin = new Padding(0, 0, 0, Theme.S(16));

        var grid = new TableLayoutPanel { ColumnCount = 2, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, BackColor = Color.Transparent, Margin = Padding.Empty };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        foreach (var key in new[] { "Collegamento", "App", "Server dell'app", "Tunnel USB" })
        {
            var name = Make.Label(key, Theme.Ui, Theme.Muted);
            name.Margin = new Padding(0, Theme.S(3), Theme.S(18), Theme.S(3));
            var value = Make.Label("–", Theme.Ui, Theme.Ink, 420);
            value.Margin = new Padding(0, Theme.S(3), 0, Theme.S(3));
            values[key] = value;
            grid.Controls.Add(name);
            grid.Controls.Add(value);
        }
        var modelsTitle = Make.Label("Modelli sul visore", Theme.Name, Theme.Ink);
        modelsTitle.Margin = new Padding(0, Theme.S(18), 0, Theme.S(6));
        packages = new PackageList { Width = Theme.S(440) };
        var state = Make.Stack(Make.Row(lblName, lblState), lblDetail, readouts, grid, modelsTitle, packages);
        state.Margin = new Padding(0, 0, Theme.S(36), 0);

        // what can be done with it
        lblApk = Make.Label("", Theme.Ui, Theme.Ink, 420);
        lblApkHint = Make.Label("", Theme.Ui, Theme.AmberInk, 420);
        btnPrepare = new FlatButton("Prepara il visore", Look.Start);
        btnPrepare.Click += (s, e) => Prepare();
        tips.SetToolTip(btnPrepare, "quest.py prepare: installa l'APK e copia tutti i modelli di questo PC (per un visore nuovo; " +
                                    "qualche minuto).");
        btnInstall = new FlatButton("Installa e avvia");
        btnPickApk = new FlatButton("Altro APK…");
        btnStartApp = new FlatButton("Avvia");
        btnRestartApp = new FlatButton("Riavvia");
        btnStopApp = new FlatButton("Chiudi");
        btnInstall.Click += (s, e) => Install();
        btnPickApk.Click += (s, e) => PickApk();
        btnStartApp.Click += (s, e) => AppAction("Avvio dell'app", StartCommand());
        btnRestartApp.Click += (s, e) => AppAction("Riavvio dell'app", $"am force-stop {App.Monitors.Package}", StartCommand());
        btnStopApp.Click += (s, e) => AppAction("Chiusura dell'app", $"am force-stop {App.Monitors.Package}");
        tips.SetToolTip(btnInstall, "quest.py install --run: installa l'APK (circa un minuto) e avvia l'app.");
        var appSection = Make.Section("App sul visore", lblApk, lblApkHint, Make.Row(btnPrepare, btnInstall, btnPickApk),
                                      Make.Row(btnStartApp, btnRestartApp, btnStopApp));

        btnLinkWifi = new FlatButton("Wi-Fi di questo PC");
        btnLinkUsb = new FlatButton("Cavo USB");
        btnLinkOther = new FlatButton("Imposta");
        tbOther = Make.Text(190, App.Settings.Get("other_server", ""), "http://192.168.1.50:8000");
        btnLinkWifi.Click += (s, e) => LinkWifi();
        btnLinkUsb.Click += (s, e) => Quest("Collegamento via cavo USB", "usb");
        btnLinkOther.Click += (s, e) => LinkOther();
        tips.SetToolTip(btnLinkWifi, "quest.py wifi: scrive sul visore l'indirizzo di questo PC (edge_server.txt) e toglie il tunnel USB. " +
                                     "Se l'app generava le mesh da sola, torna al server.");
        tips.SetToolTip(btnLinkUsb, "quest.py usb: tunnel attraverso il cavo (adb reverse); l'app torna all'indirizzo predefinito 127.0.0.1. " +
                                    "Se generava le mesh da sola, torna al server.");
        tips.SetToolTip(btnLinkOther, "Scrive sul visore l'indirizzo di un server su un altro PC (per esempio quello del laboratorio). " +
                                      "Se l'app generava le mesh da sola, torna al server.");
        var linkSection = Make.Section("Dove l'app cerca il server",
            Make.Row(btnLinkWifi, btnLinkUsb), Make.Row(Make.Inline("Altro PC"), tbOther, btnLinkOther));

        btnRefresh = new FlatButton("Aggiorna");
        btnCheck = new FlatButton("Controllo completo");
        btnLogs = new FlatButton("Log Unity dal vivo");
        btnStopLogs = new FlatButton("Ferma il log");
        btnPull = new FlatButton("Copia i CSV");
        btnClear = new FlatButton("Togli i modelli dal visore");
        btnRefresh.Click += (s, e) => App.Monitors.KickHeadset();
        btnCheck.Click += (s, e) => Quest("Controllo del visore", "check");
        btnLogs.Click += (s, e) =>
        {
            App.ConsoleOf(ConsoleKind.Logs).Clear();
            App.RunPython(ConsoleKind.Logs, "Log Unity del visore", new[] { @"tools\quest\quest.py", "logs" });
        };
        btnStopLogs.Click += (s, e) => App.Stop(ConsoleKind.Logs);
        btnPull.Click += (s, e) => Pull(App);
        btnClear.Click += (s, e) => Clear();
        tips.SetToolTip(btnCheck, "quest.py check: autorizzazione, versione di Android, app, indirizzo, tunnel, server.");
        tips.SetToolTip(btnLogs, "quest.py logs: la Console di Unity dell'app sul visore, dal vivo, nella scheda «Log visore».");
        tips.SetToolTip(btnPull, @"quest.py pull: edge_timings.csv e ondemand_events.csv dal visore a benchmarks\results\quest\<data_ora>\.");
        tips.SetToolTip(btnClear, "quest.py ondevice clear: cancella dal visore i file di tutti i modelli copiati " +
                                  "(MeshPad 1,9 GB, MeshInPainting 1,5 GB, MeshAnything V2 1 GB, FastMesh 1,7 GB).");
        var tools = Make.Section("Altro", Make.Row(btnRefresh, btnCheck), Make.Row(btnLogs, btnStopLogs), Make.Row(btnPull, btnClear));

        var right = Make.Stack(appSection, linkSection, tools);
        var root = Make.Column((Make.Columns((state, 56), (right, 44)), 0), (new Panel { BackColor = Color.Transparent }, 100));
        Install(root, 940, 420);
    }

    string StartCommand() => $"monkey -p {App.Monitors.Package} -c android.intent.category.LAUNCHER 1";

    /// <summary>A quest.py command in the Commands console (with the port of the session page).</summary>
    void Quest(string title, string command, params string[] extra)
    {
        var args = new List<string> { @"tools\quest\quest.py", "--port", App.Runner.Port.ToString(CultureInfo.InvariantCulture), command };
        args.AddRange(extra);
        App.RunPython(ConsoleKind.Commands, title, args, done => App.Monitors.KickHeadset());
    }

    void Install()
    {
        if (!File.Exists(apk))
        {
            MessageBox.Show(App, $"APK non trovato:\n{apk}\n\nCostruiscilo in Unity: Tools > Quest > Prepare and build APK.",
                            "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        var extra = apk.Equals(App.Repo.DefaultApk, StringComparison.OrdinalIgnoreCase) ? new string[0] : new[] { "--apk", apk };
        Quest("Installazione dell'app", "install", new[] { "--run" }.Concat(extra).ToArray());
    }

    void Prepare()
    {
        if (!File.Exists(apk))
        {
            Install();  // says the APK is missing and how to build it
            return;
        }
        var extra = apk.Equals(App.Repo.DefaultApk, StringComparison.OrdinalIgnoreCase) ? new string[0] : new[] { "--apk", apk };
        Quest("Preparazione del visore", "prepare", extra);
    }

    void PickApk()
    {
        using var dialog = new OpenFileDialog { Filter = "App Android (*.apk)|*.apk", FileName = apk };
        try { dialog.InitialDirectory = Path.GetDirectoryName(apk); } catch (Exception) { /* default folder */ }
        if (dialog.ShowDialog(App) != DialogResult.OK) return;
        apk = dialog.FileName;
        App.Settings.Set("apk", apk.Equals(App.Repo.DefaultApk, StringComparison.OrdinalIgnoreCase) ? "" : apk);
        App.Settings.Save();
        StatusChanged();
    }

    void LinkWifi() => Quest("Collegamento via Wi-Fi", "wifi");

    void LinkOther()
    {
        var m = Regex.Match(tbOther.Text.Trim(), @"^(?:https?://)?([^/:\s]+)(?::(\d+))?/?$");
        if (!m.Success)
        {
            MessageBox.Show(App, "Scrivi l'indirizzo del server, per esempio http://192.168.1.50:8000", "EdgeControl");
            return;
        }
        App.Settings.Set("other_server", tbOther.Text.Trim());
        App.Settings.Save();
        var port = m.Groups[2].Success ? m.Groups[2].Value : "8000";
        var args = new List<string> { @"tools\quest\quest.py", "--port", port, "wifi", "--ip", m.Groups[1].Value };
        App.RunPython(ConsoleKind.Commands, "Server su un altro PC", args, done => App.Monitors.KickHeadset());
    }

    void Clear()
    {
        if (MessageBox.Show(App, "Cancellare dal visore i file dei modelli copiati (MeshPad 1,9 GB, MeshInPainting 1,5 GB, MeshAnything V2 1 GB, FastMesh 1,7 GB)?\n\nL'app torna " +
                                 "al server Edge; per usare di nuovo un modello sul visore vanno ricopiati.", "EdgeControl", MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        App.RunPython(ConsoleKind.Commands, "Modelli tolti dal visore", new[] { @"tools\quest\quest.py", "ondevice", "clear" },
                      done => App.Monitors.KickHeadset());
    }

    /// <summary>quest.py pull: the app's CSVs to benchmarks\results\quest\&lt;timestamp&gt;\ (also from the Results page).</summary>
    public static void Pull(MainForm app)
    {
        app.RunPython(ConsoleKind.Commands, "Copia dei CSV dal visore", new[] { @"tools\quest\quest.py", "pull" },
                      done => app.ResultsPage.Reload());
    }

    /// <summary>adb shell commands on the headset, run by the panel itself and echoed in the Commands console.</summary>
    async void AppAction(string title, params string[] commands)
    {
        var adb = App.Monitors.Adb;
        var serial = App.Headset.Serial;
        if (adb == null || App.Headset.State != "device" || string.IsNullOrEmpty(App.Monitors.Package)) return;
        App.Log($"{ConsoleTab.Started}{title}");
        App.ShowConsole(ConsoleKind.Commands);
        foreach (var command in commands)
        {
            var args = $"-s {serial} shell {command}";
            App.Log($"{ConsoleTab.Command}adb {args}");
            var (code, output, error) = await Task.Run(() => adb.Run(args, 20000));
            var text = (output + error).Trim();
            if (text.Length > 0) App.Log(text);
            if (code != 0)
            {
                App.Log($"{ConsoleTab.Failed}{title}: errore (codice {code})\n");
                return;
            }
        }
        App.Log($"{ConsoleTab.Ok}{title}: fatto\n");
        await Task.Delay(1500);  // the app needs a moment before pidof sees it
        App.Monitors.KickHeadset();
    }

    public override void StatusChanged()
    {
        var h = App.Headset;
        bool device = h.State == "device";
        string connection;
        switch (h.State)
        {
            case "device": connection = "col cavo USB"; break;
            case "unauthorized": connection = "da autorizzare: nel visore accetta «Consenti debug USB»"; break;
            case "offline": connection = "offline: scollega e ricollega il cavo"; break;
            case "noadb": connection = "adb non trovato: in Unity Hub aggiungi il modulo Android Build Support"; break;
            case "none": connection = "cavo non collegato"; break;
            case "starting": connection = "controllo…"; break;
            default: connection = "adb non risponde"; break;
        }
        var color = device ? Theme.Go : h.State == "none" || h.State == "starting" ? Theme.Muted : Theme.AmberInk;
        SetLabel(lblName, device && !string.IsNullOrEmpty(h.Model) ? h.Model : "Quest", device ? Theme.Ink : Theme.Faint);
        SetLabel(lblState, connection, color);
        SetLabel(lblDetail, device ? string.Join(", ", new[] { $"Android {h.Android} (API {h.Api})", h.WifiIp != null ? $"Wi-Fi {h.WifiIp}" : "Wi-Fi spento" })
                                   : "", Theme.Muted);
        rBattery.Set(device && h.BatteryLevel.HasValue ? h.BatteryLevel.Value.ToString(It) : null, h.Charging ? "% in carica" : "%");
        rTemp.Set(device && h.TempC.HasValue ? h.TempC.Value.ToString("0.0", It) : null, "°C");
        rMemory.Set(device && h.MemFreeMb.HasValue ? (h.MemFreeMb.Value / 1024.0).ToString("0.0", It) : null, "GB");
        rStorage.Set(device && h.StorageFreeGb.HasValue ? h.StorageFreeGb.Value.ToString(h.StorageFreeGb < 10 ? "0.0" : "0", It) : null, "GB");
        var fps = App.SessionPage.LiveFps;
        rFps.Set(fps.HasValue ? fps.Value.ToString(It) : null, "fps");
        rFps.Visible = fps.HasValue;

        Set("Collegamento", device ? (string.IsNullOrEmpty(h.Reverse) ? "cavo USB" : "cavo USB, tunnel acceso") : connection,
            device ? Theme.Go : color);
        string appText = "–";
        if (device && h.Installed.HasValue)
            appText = h.Installed == false ? "non installata"
                : (h.Running == true ? "aperta" : "chiusa") + (h.Updated.HasValue ? $", installata il {h.Updated:dd/MM HH:mm}" : "") +
                  (h.Running == true && h.AppRssMb.HasValue ? $", {(h.AppRssMb.Value / 1024.0).ToString("0.0", It)} GB in memoria" : "");
        Set("App", appText);
        var active = Json.Parse(h.OnDevice ?? "");
        bool reserve = active != null && string.Equals(Json.Str(active, "reserve"), "true", StringComparison.OrdinalIgnoreCase);
        Set("Server dell'app", !device || h.Override == null ? "–" : string.IsNullOrEmpty(h.OnDevice) || reserve
            ? (h.Override.Length > 0 ? h.Override : "http://127.0.0.1:8000") : "nessuno: genera da sola");
        Set("Tunnel USB", !device ? "–" : string.IsNullOrEmpty(h.Reverse) ? "spento" : "acceso");

        // the models copied to the headset, the one the app runs lit
        var rows = new List<(string Name, string Size, string Note, bool Active)>();
        if (device)
            foreach (var model in h.OnDevicePackages.Keys.Union(h.OnDeviceSizesMb.Keys).OrderBy(m => m))
            {
                bool on = active != null && Json.Str(active, "model") == model;
                var size = h.OnDeviceSizesMb.TryGetValue(model, out var mb) ? (mb / 1024.0).ToString("0.0", It) + " GB" : "";
                var note = on ? $"{(reserve ? "riserva" : "attivo")}, {Json.Str(active, "backend")?.ToUpperInvariant()} {Json.Str(active, "precision")}" : "";
                rows.Add((SessionPage.ModelName(model), size, note, on));
            }
        packages.Rows = rows;
        packages.Empty = device ? "nessun modello copiato" : "–";
        packages.Invalidate();

        bool apkExists = File.Exists(apk);
        var apkName = apk.Equals(App.Repo.DefaultApk, StringComparison.OrdinalIgnoreCase) ? "APK" : Path.GetFileName(apk);
        lblApk.Text = apkExists ? $"{apkName} del {File.GetLastWriteTime(apk):dd/MM/yyyy HH:mm}"
                                : "APK non trovato: in Unity, Tools > Quest > Prepare and build APK";
        tips.SetToolTip(lblApk, App.Display(apk));
        string hint = "";
        if (device && apkExists && h.Installed == true && h.Updated.HasValue && File.GetLastWriteTime(apk) > h.Updated.Value.AddMinutes(2))
            hint = "più recente di quella installata";
        lblApkHint.Text = hint;
        lblApkHint.Visible = hint.Length > 0;

        bool commandsFree = !App.IsRunning(ConsoleKind.Commands), session = App.IsRunning(ConsoleKind.Session);
        btnInstall.Enabled = btnPrepare.Enabled = device && apkExists && commandsFree && !session;
        bool canDrive = device && h.Installed == true && App.Monitors.Package != null;
        btnStartApp.Enabled = canDrive && h.Running != true;
        btnRestartApp.Enabled = canDrive;
        btnStopApp.Enabled = canDrive && h.Running == true;
        btnCheck.Enabled = commandsFree && h.State != "noadb";
        btnLinkWifi.Enabled = btnLinkUsb.Enabled = btnLinkOther.Enabled = device && commandsFree && !session;
        btnLogs.Enabled = device && !App.IsRunning(ConsoleKind.Logs);
        btnStopLogs.Enabled = App.IsRunning(ConsoleKind.Logs);
        btnPull.Enabled = device && commandsFree;
        btnClear.Enabled = device && commandsFree && !session && h.OnDevicePackages.Count > 0;
    }

    static void SetLabel(Label label, string text, Color color)
    {
        if (label.Text != text) label.Text = text;
        label.ForeColor = color;
    }

    void Set(string key, string text, Color? color = null) => SetLabel(values[key], text, color ?? Theme.Ink);

    /// <summary>The models copied to the headset: a lamp (green = the one the app runs), the name, the size.</summary>
    sealed class PackageList : Control
    {
        public List<(string Name, string Size, string Note, bool Active)> Rows = new List<(string, string, string, bool)>();
        public string Empty = "–";

        public PackageList()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            Height = Theme.S(26) * 4;
            Margin = Padding.Empty;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            var back = Theme.BackOf(this);
            g.Clear(back);
            var flags = TextFormatFlags.NoPadding | TextFormatFlags.SingleLine | TextFormatFlags.VerticalCenter;
            int row = Theme.S(26);
            if (Rows.Count == 0)
            {
                TextRenderer.DrawText(g, Empty, Theme.Ui, new Rectangle(0, 0, Width, row), Theme.Muted, back, flags);
                return;
            }
            int y = 0, lamp = Theme.S(10), nameX = Theme.S(20), sizeX = Theme.S(190), noteX = Theme.S(260);
            foreach (var (name, size, note, active) in Rows)
            {
                Lamp.Draw(g, new Rectangle(0, y + (row - lamp) / 2, lamp, lamp), active ? Theme.LampGo : Color.Empty);
                TextRenderer.DrawText(g, name, Theme.Heading, new Rectangle(nameX, y, sizeX - nameX, row), Theme.Ink, back, flags);
                TextRenderer.DrawText(g, size, Theme.Ui, new Rectangle(sizeX, y, noteX - sizeX, row), Theme.Muted, back, flags);
                TextRenderer.DrawText(g, note, Theme.Ui, new Rectangle(noteX, y, Width - noteX, row), Theme.Go, back, flags);
                y += row;
            }
        }
    }
}
