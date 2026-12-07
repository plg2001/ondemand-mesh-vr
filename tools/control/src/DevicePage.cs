// The page of the models that run on the headset itself (no server): which model and how (Sentis backend, weights in
// memory, where the sketches or the points are encoded, speculator, limits), the package on this PC and on the headset,
// and the measured session of such a run. It runs models\export_ondevice.py and tools\quest\quest.py ondevice / session
// device. MeshPad generates from the objects' sketches, MeshAnything V2 and FastMesh from their points (normals and the
// server's 8192 rows computed on the headset, or everything computed here with "calcolati sul PC").
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

sealed class DevicePage : Page
{
    public override string NavText => "Sul visore";

    static readonly Choice[] Models =
    {
        new Choice("meshpad", "MeshPad"), new Choice("meshinpainting", "MeshInPainting"),
        new Choice("meshanything", "MeshAnything V2"), new Choice("fastmesh", "FastMesh"),
    };
    static readonly Choice[] Backends = { new Choice("gpu", "GPU"), new Choice("cpu", "CPU") };
    static readonly Choice[] Precisions = { new Choice("fp16", "fp16"), new Choice("fp32", "fp32") };
    static readonly Choice[] Encoders =
    {
        new Choice("start", "sul visore, all'avvio"), new Choice("demand", "sul visore, a ogni richiesta"),
        new Choice("pc", "calcolati sul PC"),
    };

    readonly ToolTip tips = new ToolTip { AutoPopDelay = 20000, InitialDelay = 400 };
    readonly Dictionary<string, Label> values = new Dictionary<string, Label>();
    ComboBox cbModel, cbBackend, cbPrecision, cbEncoder;
    CheckBox chkSpeculator, chkSync, chkUnseen;
    Label lblInput;
    RadioButton rbAll, rbOnly;
    readonly List<CheckBox> objectChecks = new List<CheckBox>();
    NumericUpDown nBudget, nTokens;
    FlatButton btnClear, btnSessionStart, btnSessionEnd, btnSessionDiscard, btnSessionResults;
    Label lblSession;
    bool loading = true;

    public DevicePage(MainForm app) : base(app)
    {
        Build();
        LoadSettings();
        loading = false;
    }

    void Build()
    {
        // which model, and how it runs
        cbModel = Make.Combo(136, Models.Cast<object>().ToArray());
        cbBackend = Make.Combo(70, Backends.Cast<object>().ToArray());
        cbPrecision = Make.Combo(70, Precisions.Cast<object>().ToArray());
        cbEncoder = Make.Combo(190, Encoders.Cast<object>().ToArray());
        chkSpeculator = Make.Check("speculatore", true);
        chkSync = Make.Check("lettura sincrona");
        nBudget = Make.Number(10, 7200, 300, 60);
        nTokens = Make.Number(100, 10083, 4000, 66);
        Label Name(string text)
        {
            var l = Make.Inline(text, Theme.Muted);
            l.Width = Theme.S(78);
            l.AutoSize = false;
            return l;
        }
        lblInput = Name("Schizzi");
        var how = Make.Section("Modello",
            Make.Row(Name("Modello"), cbModel),
            Make.Row(Name("Calcolo"), cbBackend, Make.Inline("pesi", Theme.Muted), cbPrecision),
            Make.Row(lblInput, cbEncoder),
            Make.Row(Name(""), chkSpeculator, chkSync),
            Make.Row(Name("Limiti"), nBudget, Make.Inline("s", Theme.Muted), nTokens, Make.Inline("token", Theme.Muted)));
        tips.SetToolTip(cbBackend, "Dove Sentis esegue le reti sul visore: GPU (compute shader, condivisa con il disegno della scena) o CPU.");
        tips.SetToolTip(chkSpeculator, "Lo speculatore di MeshPad indovina y e z di ogni vertice insieme alla x: circa 2,7 token per passo invece di 1.");
        tips.SetToolTip(nBudget, "Rinuncia a una mesh dopo questi secondi (anche tra un tentativo e l'altro).");
        tips.SetToolTip(nTokens, "Token al massimo per una mesh (i due modelli ne ammettono 10083; la cache cresce di 0,19 MB a token).");
        tips.SetToolTip(chkSync, "Attende la GPU nel thread principale invece che al frame successivo: generazione più veloce, " +
                                 "ma l'app trattiene i frame fino a circa 50 ms (fps più bassi).");

        // which objects: the first tries on the headset are short (minutes per object; long sessions give nausea)
        rbAll = Make.Radio("Tutti");
        rbOnly = Make.Radio("Solo questi:");
        var objectsGrid = new TableLayoutPanel
        {
            ColumnCount = 2, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, BackColor = Color.Transparent,
            Margin = new Padding(Theme.S(19), 0, 0, Theme.S(2)),
        };
        foreach (var o in App.Repo.SceneObjects())
        {
            var check = Make.Check(o.Label.Length > 0 ? o.Label : o.Id);
            check.Margin = new Padding(0, Theme.S(1), Theme.S(10), Theme.S(1));
            check.Tag = o;
            tips.SetToolTip(check, o.Id);
            objectChecks.Add(check);
            objectsGrid.Controls.Add(check);
        }
        chkUnseen = Make.Check("anche senza guardarli");
        chkUnseen.Margin = new Padding(0, Theme.S(6), 0, 0);
        tips.SetToolTip(chkUnseen, "--all-objects: l'app li genera tutti uno dopo l'altro, ovunque guardi il visore " +
                                   "(si può appoggiare); altrimenti solo quelli inquadrati, come nella tesi.");
        var which = Make.Section("Quali oggetti", rbAll, rbOnly, objectsGrid, chkUnseen);
        tips.SetToolTip(rbOnly, "--objects: l'app genera solo questi (e all'avvio codifica solo i loro schizzi); gli altri restano schizzi.");

        // the package here and on the headset
        var grid = new TableLayoutPanel { ColumnCount = 2, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, BackColor = Color.Transparent, Margin = Padding.Empty };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        foreach (var key in new[] { "Su questo PC", "Sul visore", "App" })
        {
            var name = Make.Label(key, Theme.Ui, Theme.Muted);
            name.Margin = new Padding(0, Theme.S(3), Theme.S(18), Theme.S(3));
            var value = Make.Label("–", Theme.Ui, Theme.Ink, 380);
            value.Margin = new Padding(0, Theme.S(3), 0, Theme.S(3));
            values[key] = value;
            grid.Controls.Add(name);
            grid.Controls.Add(value);
        }
        btnClear = new FlatButton("Togli dal visore");
        btnClear.Click += (s, e) => Clear();
        tips.SetToolTip(btnClear, "quest.py ondevice clear: cancella dal visore i file di tutti i modelli copiati (MeshPad 1,9 GB, MeshInPainting 1,5 GB, MeshAnything V2 1 GB, FastMesh 1,7 GB).");
        var buttons = Make.Row(btnClear);
        buttons.Margin = new Padding(0, Theme.S(10), 0, 0);
        var state = Make.Section("Pacchetto", grid, buttons);

        // the measured session
        btnSessionStart = new FlatButton("Sessione sul visore", Look.Start);
        btnSessionEnd = new FlatButton("Termina e salva", Look.Stop);
        btnSessionDiscard = new FlatButton("Termina senza salvare");
        btnSessionResults = new FlatButton("Riassunto", Look.Link) { Visible = false };
        btnSessionStart.Click += (s, e) => StartSession();
        btnSessionEnd.Click += (s, e) => App.ServerPage.EndSession();
        btnSessionDiscard.Click += (s, e) => App.ServerPage.DiscardSession();
        btnSessionResults.Click += (s, e) =>
        {
            App.ShowPage(App.ResultsPage);
            App.ResultsPage.Reload(App.ServerPage.LastSessionDir);
        };
        tips.SetToolTip(btnSessionStart, "quest.py session device --export: prepara il pacchetto su questo PC se manca (un minuto), copia sul visore quello che manca del modello, scrive le impostazioni " +
                                         "qui a sinistra, riavvia l'app e registra gli fps attraverso il cavo; con «Termina e salva» " +
                                         @"copia tempi e mesh generate in benchmarks\results\quest\ e scrive summary.md con l'accuratezza.");
        lblSession = Make.Inline("", Theme.Muted);
        var actions = Make.Band(Make.Row(btnSessionStart, btnSessionEnd, btnSessionDiscard, btnSessionResults, lblSession));

        var root = Make.Column(
            (Make.Columns((how, 40), (which, 22), (state, 38)), 0),
            (actions, 0),
            (new Panel { BackColor = Color.Transparent }, 100));
        Install(root, 940, 330);

        cbModel.SelectedIndexChanged += (s, e) => ApplyModel();
        foreach (var combo in new[] { cbModel, cbBackend, cbPrecision, cbEncoder })
            combo.SelectedIndexChanged += (s, e) => Changed();
        foreach (var check in new[] { chkSpeculator, chkSync, chkUnseen })
            check.CheckedChanged += (s, e) => Changed();
        foreach (var number in new[] { nBudget, nTokens })
            number.ValueChanged += (s, e) => Changed();
        foreach (var radio in new[] { rbAll, rbOnly })  // exclusive only within one container: these are in two rows
            radio.CheckedChanged += (s, e) =>
            {
                if (!((RadioButton)s).Checked) return;
                foreach (var other in new[] { rbAll, rbOnly })
                    if (other != s) other.Checked = false;
                Changed();
            };
        foreach (var check in objectChecks)
            check.CheckedChanged += (s, e) =>
            {
                if (!loading && ((CheckBox)s).Checked) rbOnly.Checked = true;
                Changed();
            };
    }

    List<string> SelectedObjects() => objectChecks.Where(c => c.Checked).Select(c => ((SceneObject)c.Tag).Id).ToList();

    static string Value(ComboBox combo) => combo.SelectedItem is Choice c ? c.Value : "";

    static void SelectValue(ComboBox combo, string value)
    {
        for (int i = 0; i < combo.Items.Count; i++)
            if (combo.Items[i] is Choice c && c.Value == value)
            {
                combo.SelectedIndex = i;
                return;
            }
    }

    string Model => Value(cbModel);
    bool IsMeshPad => Model == "meshpad";
    bool FromSketches => Model == "meshpad" || Model == "meshinpainting";
    string PackageDir => App.Repo.At("checkpoints", "ondevice", Model);

    static string ModelName(string model) => Models.FirstOrDefault(m => m.Value == model)?.ToString() ?? model;

    /// <summary>What depends on the model: the name of the input row, the speculator (MeshPad only), the tooltips.</summary>
    void ApplyModel()
    {
        var meshpad = IsMeshPad;
        var mip = Model == "meshinpainting";
        lblInput.Text = FromSketches ? "Schizzi" : "Nuvole";
        chkSpeculator.Visible = meshpad;  // MeshInPainting spec_long: always on (its decoder never learnt y and z)
        var fastmesh = Model == "fastmesh";
        tips.SetToolTip(cbPrecision, (fastmesh
                                         ? "Pesi del decoder, della rifinitura e della rete delle facce in memoria: fp16 (1,1 GB, convertiti a ogni uso) o fp32 (2,2 GB). " +
                                           "I due encoder restano in fp16 (0,7 GB)."
                                         : mip
                                         ? "Pesi del decoder Llama e dello speculatore in memoria: fp16 (0,35 GB, convertiti a ogni uso) o fp32 (0,7 GB). " +
                                           "L'encoder resta in fp16 (in fp32 sarebbe 2,5 GB)."
                                         : "Pesi del decoder in memoria: fp16 (0,6 GB, convertiti a ogni uso) o fp32 (1,3 GB, più veloci). " +
                                           (meshpad ? "L'encoder resta in fp16 (in fp32 sarebbe 2,5 GB)." : "L'encoder resta in fp16 (0,35 GB).")));
        tips.SetToolTip(cbEncoder, FromSketches
            ? "All'avvio: l'encoder RADIO (1,3 GB) codifica gli schizzi di tutti gli oggetti, poi viene liberato. " +
              "A ogni richiesta: resta in memoria con il decoder e il tempo per oggetto lo comprende. " +
              "Sul PC: i token degli schizzi della scena calcolati qui e copiati sul visore, nessun encoder sul visore."
            : "All'avvio: il visore stima le normali dei punti di ogni oggetto, ne prende 8192 come il server e " +
              (fastmesh ? "i due encoder (0,7 GB) li codificano, poi vengono liberati. " : "l'encoder (0,35 GB) li codifica, poi viene liberato. ") +
              "A ogni richiesta: lo stesso quando l'oggetto è chiesto, con " + (fastmesh ? "gli encoder" : "l'encoder") + " in memoria. " +
              "Sul PC: i token calcolati qui dall'ingresso che prepara il server (normali di Open3D), nessun encoder sul visore.");
    }

    /// <summary>The package written by export_ondevice.py on this PC: (id, GB, written at), or null.</summary>
    (string Id, double Gb, DateTime When, bool HasScene)? LocalPackage()
    {
        var manifest = Path.Combine(PackageDir, "manifest.json");
        if (!File.Exists(manifest)) return null;
        var m = Json.Parse(File.ReadAllText(manifest));
        if (m == null) return null;
        double bytes = 0;
        if (m.TryGetValue("files", out var f) && f is Dictionary<string, object> files)
            foreach (var entry in files.Values.OfType<Dictionary<string, object>>())
                bytes += Json.Num(entry, "bytes") ?? 0;
        var scene = m.TryGetValue("conditions", out var c) && c is Dictionary<string, object> cond && cond.ContainsKey("demo_room");
        return (Json.Str(m, "id"), bytes / (1 << 30), File.GetLastWriteTime(manifest), scene);
    }

    /// <summary>How the model runs, as quest.py ondevice push and session device take it (the same options).</summary>
    List<string> SettingsArgs(params string[] command)
    {
        var a = new List<string> { @"tools\quest\quest.py" };
        a.AddRange(command);
        a.AddRange(new[] { "--model", Model, "--backend", Value(cbBackend), "--precision", Value(cbPrecision),
                           "--encoder", Value(cbEncoder), "--max-new-tokens", Cmd.Num(nTokens.Value),
                           "--time-budget-s", Cmd.Num(nBudget.Value), "--export" });
        if (IsMeshPad && !chkSpeculator.Checked) a.Add("--no-speculator");
        if (chkSync.Checked) a.Add("--sync-readback");
        if (chkUnseen.Checked) a.Add("--all-objects");
        if (rbOnly.Checked && SelectedObjects().Count > 0) a.AddRange(new[] { "--objects", string.Join(",", SelectedObjects()) });
        return a;
    }

    void Quest(string title, string action)
    {
        App.RunPython(ConsoleKind.Commands, title, new[] { @"tools\quest\quest.py", "ondevice", action }, done => App.Monitors.KickHeadset());
    }

    void Clear()
    {
        if (MessageBox.Show(App, "Cancellare dal visore i file dei modelli copiati (MeshPad 1,9 GB, MeshInPainting 1,5 GB, MeshAnything V2 1 GB, FastMesh 1,7 GB)?\n\nL'app torna " +
                                 "al server Edge; per usare di nuovo un modello sul visore vanno ricopiati.", "EdgeControl", MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        Quest("Modello tolto dal visore", "clear");
    }

    void StartSession()
    {
        if (App.IsRunning(ConsoleKind.Session)) return;
        if (App.Headset.State != "device")
        {
            MessageBox.Show(App, "Collega il visore con il cavo USB e autorizzalo: la sessione registra gli fps attraverso il cavo.",
                            "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        if (rbOnly.Checked && SelectedObjects().Count == 0)
        {
            MessageBox.Show(App, "Scegli almeno un oggetto, oppure «Tutti».", "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        SaveSettings();
        App.ServerPage.StartDeviceSession(SettingsArgs("session", "device"));  // copies what is missing, with these settings
        StatusChanged();
    }

    void Changed()
    {
        if (loading) return;
        SaveSettings();
        StatusChanged();
    }

    public override void StatusChanged()
    {
        if (loading) return;
        Make.FadeUnselected(rbAll, rbOnly, objectChecks);
        var h = App.Headset;
        bool device = h.State == "device", commandsFree = !App.IsRunning(ConsoleKind.Commands), session = App.IsRunning(ConsoleKind.Session);
        var local = LocalPackage();
        Set("Su questo PC", local == null ? "da preparare (pesi del modello in checkpoints)"
            : $"{local.Value.Gb:0.00} GB del {local.Value.When:dd/MM HH:mm}" + (local.Value.HasScene ? ", con i token della scena" : ""));
        var active = Json.Parse(h.OnDevice ?? "");
        if (device && !session && active != null && h.OnDevice != alignedTo)
            AlignToHeadset(active, h.OnDevice);
        string onHeadset, appText;
        if (!device) onHeadset = appText = "–";
        else
        {
            var copied = h.PackageId(Model);
            onHeadset = string.IsNullOrEmpty(copied) ? (h.OnDevicePackages.Count == 0 ? "nessun modello copiato" : "non copiato")
                : local != null && copied != local.Value.Id ? "copiato, diverso da quello di questo PC" : "copiato";
            var activeModel = Json.Str(active, "model");
            appText = active == null ? "chiede le mesh al server Edge"
                : $"genera da sola: {ModelName(activeModel)}, {Json.Str(active, "backend")?.ToUpperInvariant()} " +
                  $"{Json.Str(active, "precision")}, encoder {Json.Str(active, "encoder")}" +
                  (activeModel == "meshpad" && Json.Str(active, "speculator") == "False" ? ", senza speculatore" : "") + OnlyText(active);
        }
        Set("Sul visore", onHeadset, onHeadset.StartsWith("copiato, diverso") ? Theme.AmberInk : (Color?)null);
        Set("App", appText, active != null ? Theme.Go : (Color?)null);
        btnClear.Enabled = device && commandsFree && !session && h.OnDevicePackages.Count > 0;
        btnSessionStart.Enabled = !session && device;
        btnSessionEnd.Enabled = btnSessionDiscard.Enabled = session && App.ServerPage.DeviceSession && !App.ServerPage.SessionEnding;
        btnSessionResults.Visible = !session && App.ServerPage.LastSessionDir != null && Directory.Exists(App.ServerPage.LastSessionDir) &&
                                    App.ServerPage.LastSessionDir.EndsWith("_device", StringComparison.OrdinalIgnoreCase);
        var text = session && App.ServerPage.DeviceSession ? App.ServerPage.SessionText : "";
        if (lblSession.Text != text) lblSession.Text = text;
    }

    string alignedTo;  // the headset's ondevice.json the page was last aligned to

    /// <summary>The page shows what the headset runs: when its ondevice.json changes (a session, quest.py ondevice
    /// push from elsewhere), the page's choices follow it, so starting a session keeps the same configuration.</summary>
    void AlignToHeadset(Dictionary<string, object> active, string raw)
    {
        alignedTo = raw;
        loading = true;
        try
        {
            string Str(string key, string fallback) => Json.Str(active, key) ?? fallback;
            bool Bool(string key, bool fallback) => active.ContainsKey(key) ? Str(key, "").ToLowerInvariant() == "true" : fallback;
            SelectValue(cbModel, Str("model", Model));
            SelectValue(cbBackend, Str("backend", Value(cbBackend)));
            SelectValue(cbPrecision, Str("precision", Value(cbPrecision)));
            SelectValue(cbEncoder, Str("encoder", Value(cbEncoder)));
            chkSpeculator.Checked = Bool("speculator", chkSpeculator.Checked);
            chkSync.Checked = Bool("sync_readback", chkSync.Checked);
            chkUnseen.Checked = Bool("all_objects", false);
            var budget = Json.Num(active, "time_budget_s");
            if (budget != null) nBudget.Value = Math.Max(nBudget.Minimum, Math.Min(nBudget.Maximum, (decimal)budget.Value));
            var tokens = Json.Num(active, "max_new_tokens");
            if (tokens != null) nTokens.Value = Math.Max(nTokens.Minimum, Math.Min(nTokens.Maximum, (decimal)tokens.Value));
            var chosen = new HashSet<string>(active.TryGetValue("objects", out var o) && o is object[] list
                ? list.Select(x => x?.ToString()) : Enumerable.Empty<string>());
            foreach (var check in objectChecks) check.Checked = chosen.Contains(((SceneObject)check.Tag).Id);
            (chosen.Count > 0 ? rbOnly : rbAll).Checked = true;
            ApplyModel();
        }
        finally
        {
            loading = false;
        }
        SaveSettings();
    }

    /// <summary>", solo box_01, lamp_01" when ondevice.json names some objects.</summary>
    static string OnlyText(Dictionary<string, object> active) =>
        active != null && active.TryGetValue("objects", out var o) && o is object[] list && list.Length > 0
            ? ", solo " + string.Join(", ", list.Select(x => Convert.ToString(x, CultureInfo.InvariantCulture))) : "";

    void Set(string key, string text, Color? color = null)
    {
        var label = values[key];
        if (label.Text != text) label.Text = text;
        label.ForeColor = color ?? Theme.Ink;
    }

    /// <summary>The rail entry: lamp and lines of the model on the headset.</summary>
    public (Color Lamp, bool Blink, string[] Lines) Rail()
    {
        var h = App.Headset;
        if (h.State != "device") return (Color.Empty, false, new[] { "cavo non collegato", "" });
        var active = Json.Parse(h.OnDevice ?? "");
        if (active == null)
            return (Color.Empty, false, new[] { "app sul server Edge", h.OnDevicePackages.Count == 0 ? "nessun modello copiato" : "modello copiato" });
        var line = $"{Json.Str(active, "model")}, {Json.Str(active, "backend")?.ToUpperInvariant()} {Json.Str(active, "precision")}";
        return (Theme.LampGo, false, new[] { line, App.IsRunning(ConsoleKind.Session) && App.ServerPage.DeviceSession ? "sessione di misura" : "l'app genera da sola" });
    }

    void LoadSettings()
    {
        var s = App.Settings;
        SelectValue(cbModel, s.Get("od_model", "meshpad"));
        SelectValue(cbBackend, s.Get("od_backend", "gpu"));
        SelectValue(cbPrecision, s.Get("od_precision", "fp16"));
        SelectValue(cbEncoder, s.Get("od_encoder", "start"));
        chkSpeculator.Checked = s.GetBool("od_speculator", true);
        chkSync.Checked = s.GetBool("od_sync", false);
        chkUnseen.Checked = s.GetBool("od_all_objects", true);
        nBudget.Value = Math.Max(nBudget.Minimum, Math.Min(nBudget.Maximum, s.GetDecimal("od_budget", 300)));
        nTokens.Value = Math.Max(nTokens.Minimum, Math.Min(nTokens.Maximum, s.GetDecimal("od_tokens", 4000)));
        var chosen = new HashSet<string>(s.Get("od_objects", "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries));
        foreach (var check in objectChecks) check.Checked = chosen.Contains(((SceneObject)check.Tag).Id);
        (s.Get("od_objects_mode", "all") == "only" && chosen.Count > 0 ? rbOnly : rbAll).Checked = true;
        if (objectChecks.Count == 0) rbOnly.Enabled = false;
        ApplyModel();
    }

    public void SaveSettings()
    {
        var s = App.Settings;
        s.Set("od_model", Model);
        s.Set("od_backend", Value(cbBackend));
        s.Set("od_precision", Value(cbPrecision));
        s.Set("od_encoder", Value(cbEncoder));
        s.Set("od_speculator", chkSpeculator.Checked);
        s.Set("od_sync", chkSync.Checked);
        s.Set("od_all_objects", chkUnseen.Checked);
        s.Set("od_budget", nBudget.Value);
        s.Set("od_tokens", nTokens.Value);
        s.Set("od_objects_mode", rbOnly.Checked ? "only" : "all");
        s.Set("od_objects", string.Join(",", SelectedObjects()));
        s.Save();
    }
}
