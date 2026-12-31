// The session page: where the model runs (the Edge server or the headset by itself), which model and how, which objects
// (clicked on the room seen from above), then one «Avvia sessione». It takes the place of the old Server and Modello sul
// visore pages: their options are here, the session's life is SessionRunner's. While a session runs the page follows
// it, after it the page sums it up.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

sealed class SessionPage : Page
{
    public override string NavText => "Sessione";

    static readonly CultureInfo It = CultureInfo.GetCultureInfo("it-IT");

    static readonly Choice[] Places = { new Choice("edge", "Server Edge", "Edge"), new Choice("headset", "Visore da solo", "Visore") };
    static readonly Choice[] Models =
    {
        new Choice("meshpad", "MeshPad"), new Choice("meshinpainting", "MeshInPainting"), new Choice("fastmesh", "FastMesh"),
        new Choice("meshanything", "MeshAnything V2", "MeshAnything"), new Choice("other", "Altro…"),
    };
    static readonly Choice[] Others =
    {
        new Choice("meshinpainting_pc", "MeshInPainting punti"), new Choice("treemeshgpt", "TreeMeshGPT"),
        new Choice("classical", "Metodo classico"), new Choice("mock", "Finto"),
    };
    /// <summary>The models of «Altro»: the Edge runs them with --backend model.</summary>
    static bool IsOtherModel(string model) => model == "treemeshgpt" || model == "meshinpainting_pc";
    static readonly Choice[] Methods =
    {
        new Choice("ball_pivoting", "Ball Pivoting"), new Choice("poisson", "Poisson"), new Choice("alpha", "Alpha shape"),
        new Choice("hull", "Involucro convesso"),
    };
    static readonly Choice[] Links = { new Choice("wifi", "Wi-Fi"), new Choice("usb", "Cavo USB"), new Choice("sim", "Simulatore") };
    static readonly Choice[] EdgePcs = { new Choice("here", "Questo PC"), new Choice("remote", "PC remoto") };
    static readonly Choice[] Backends = { new Choice("cpu", "CPU"), new Choice("gpu", "GPU") };
    static readonly Choice[] Precisions = { new Choice("fp32", "fp32"), new Choice("fp16", "fp16") };
    static readonly Choice[] Encoders = { new Choice("start", "all'avvio"), new Choice("demand", "a ogni richiesta") };

    /// <summary>A model's name as people read it.</summary>
    public static string ModelName(string model) => model switch
    {
        "meshpad" => "MeshPad", "meshinpainting" => "MeshInPainting", "fastmesh" => "FastMesh", "meshanything" => "MeshAnything V2",
        "treemeshgpt" => "TreeMeshGPT", "meshinpainting_pc" => "MeshInPainting punti", "classical" => "metodo classico", "mock" => "finto", _ => model ?? "",
    };

    /// <summary>"MeshInPainting sul visore", "MeshPad sull'Edge": what a session runs.</summary>
    public static string Describe(SessionSettings s) =>
        s == null ? "" : s.OnHeadset ? $"{ModelName(s.HeadsetModel)} sul visore"
        : s.EdgeBackend == "classical" ? $"{Methods.FirstOrDefault(m => m.Value == s.Method)?.Text ?? s.Method} sull'Edge"
        : $"{ModelName(s.Model)} sull'Edge" + (s.Remote ? " remoto" : "");

    /// <summary>"CPU fp32" on the headset, the link with the Edge.</summary>
    public static string HowText(SessionSettings s) =>
        s == null ? "" : s.Splitting ? "encoding sull'Edge" + (s.Remote ? " remoto" : "") : s.OnHeadset ? $"{s.Backend.ToUpperInvariant()} {s.Precision}"
        : Links.FirstOrDefault(l => l.Value == s.Link)?.Text ?? s.Link;

    readonly SessionSettings choices = new SessionSettings();
    readonly RoomScene scene;
    readonly List<string> allIds;
    readonly Dictionary<string, string> names;
    HashSet<string> chosenHeadset = new HashSet<string>(), chosenEdge = new HashSet<string>();
    readonly ToolTip tips = new ToolTip { AutoPopDelay = 20000, InitialDelay = 400 };
    readonly Dictionary<string, (string Dir, Dictionary<string, double> Seconds)> forecasts =
        new Dictionary<string, (string, Dictionary<string, double>)>();
    string lastOther = "mock", forecastsFor;
    SessionReport forecastReport;        // the session the forecast comes from
    bool loading = true;

    // the row of keys
    SetupRow setup;
    KeySwitch keyPlace, keyModel, keyBackend, keyPrecision, keyLink;
    SetupField fieldCompute, fieldLink;
    FlatButton btnServer, btnStart, btnCancel, btnEnd;
    Label lblRun;

    // the room
    Panel roomColumn;
    RoomPlan plan;
    Label roomInfo;
    FlowLayoutPanel legendBefore, legendLive, fallbackList;
    readonly List<CheckBox> fallbackChecks = new List<CheckBox>();

    // the options, the forecast
    Panel side, before;
    FlowLayoutPanel optHeadset, optEdge;
    NumberField nOdBudget, nOdTokens, nDelay, nBudget, nTokens, nBatch, nFaces, nPort, nEdgeOff, nOthers;
    KeySwitch keyEdgePc, keyBatch, keyTurns, keyReserve, keyHelp, keyEncoder, keyOther, keyMethod, keyEncoding, keyEncoderOn, keySplitLink, keySplitPc;
    Label lblEncoder, lblPackage, lblServer;
    CheckBox chkSpeculator, chkUnseen, chkFaces, chkQuality, chkSave;
    ComboBox cbDevice, cbEdgePrecision, cbVariant;
    TextField tbExtra, tbLabel, tbRemote, tbSplitRemote;
    Label lblUpTo;
    Control rowOther, rowMethod, rowFaces, rowDelay, rowLimits, rowBatch, rowTurns, rowEdgeOff, rowReserve, rowHelp, rowOthers, rowEncoding, rowSplitPc, rowSplitLink, rowEncoder;
    Disclosure lnkAdvanced;
    FlowLayoutPanel advanced;
    ForecastView forecast;

    // during a session, and after it
    Panel live, after;
    NowView now;
    StripChart chart;
    int penFps, penCpu, penGpu, penPc;
    Label lblStale;
    Readout gTemp, gFree, gBattery, gApp;
    ReadyList ready, readyAfter;
    SummaryView summary;
    readonly Timer liveTimer = new Timer { Interval = 500 };
    SessionLive session;                 // the running (or replayed) session
    SessionSettings sessionChoices;      // what it runs
    string sessionDir, seenSavedDir;
    Dictionary<string, double> sessionExpected = new Dictionary<string, double>();
    readonly Dictionary<string, string> meshInRoom = new Dictionary<string, string>();   // id -> mesh file drawn there
    double lastFpsAdded = double.NegativeInfinity, lastPcAdded = double.NegativeInfinity, replayFirst;
    bool showAfter, replaying, blink;
    double? replayRssMb;

    public SessionPage(MainForm app) : base(app)
    {
        Padding = Padding.Empty;
        AutoScroll = false;
        scene = RoomScene.Load(app.Repo);
        var listed = app.Repo.SceneObjects();
        allIds = scene != null ? scene.Objects.Select(o => o.Id).ToList() : listed.Select(o => o.Id).ToList();
        names = scene != null ? scene.Objects.ToDictionary(o => o.Id, o => o.Name)
                              : listed.ToDictionary(o => o.Id, o => o.Label.Length > 0 ? o.Label : o.Id);
        Build();
        LoadChoices();
        loading = false;
        ShowChoices(true);
    }

    /// <summary>The choices of the page (what «Avvia sessione» starts).</summary>
    public SessionSettings Choices => choices;

    HashSet<string> Chosen => choices.OnHeadset ? chosenHeadset : chosenEdge;

    string NameOf(string id) => names.TryGetValue(id, out var n) ? n : id;

    // ------------------------------------------------------------------ layout
    void Build()
    {
        // the row of keys: where, which model, how; the actions on the right
        setup = new SetupRow();
        keyPlace = new KeySwitch(Places);
        keyModel = new KeySwitch(Models);
        keyBackend = new KeySwitch(Backends);
        keyPrecision = new KeySwitch(Precisions);
        keyLink = new KeySwitch(Links);
        setup.Add("Dove gira il modello", keyPlace);
        setup.Add("Modello", keyModel);
        fieldCompute = setup.Add("Decoder", keyBackend, keyPrecision);
        fieldLink = setup.Add("Collegamento", keyLink);
        tips.SetToolTip(keyBackend, "Dove gira il decoder sul visore. Scegliendo il modello si mette dove è più veloce.");
        tips.SetToolTip(keyPrecision, "Pesi del decoder in memoria sul visore: fp32 o fp16 (metà memoria, convertiti a ogni uso).");
        tips.SetToolTip(keyLink, "Come l'app raggiunge il server: Wi-Fi, cavo USB (adb reverse) o il simulatore Unity su questo PC.");

        btnServer = new FlatButton("Avvia solo il server");
        btnStart = new FlatButton("Avvia sessione", Look.Start);
        btnCancel = new FlatButton("Annulla");
        btnEnd = new FlatButton("Termina e salva", Look.Stop);
        lblRun = Make.Label("", Theme.Ui, Theme.Muted);
        foreach (var b in new Control[] { lblRun, btnServer, btnStart, btnCancel, btnEnd })
        {
            b.Margin = new Padding(Theme.S(10), 0, 0, 0);
            setup.Actions.Controls.Add(b);
        }
        lblRun.Margin = new Padding(Theme.S(10), Theme.S(7), 0, 0);
        btnServer.Click += async (s, e) => await ServerButton();
        btnStart.Click += async (s, e) => await StartSession();
        btnCancel.Click += (s, e) => App.Runner.Discard();
        btnEnd.Click += (s, e) => App.Runner.End();
        tips.SetToolTip(btnCancel, "Ferma la sessione senza salvare: la sua cartella in benchmarks\\results\\quest viene cancellata.");
        tips.SetToolTip(btnEnd, "Ferma la sessione, copia tempi, mesh e fps in benchmarks\\results\\quest\\ e scrive il riassunto.");

        // the room on the left
        roomColumn = new Panel { Dock = DockStyle.Left, BackColor = Theme.Sheet, Padding = Theme.P(22, 12, 16, 6) };
        roomColumn.Paint += (s, e) =>
        {
            using var pen = new Pen(Theme.RuleSoft);
            e.Graphics.DrawLine(pen, roomColumn.Width - 1, 0, roomColumn.Width - 1, roomColumn.Height);
        };
        roomColumn.Resize += (s, e) => roomColumn.Invalidate();  // its right edge moves with it
        var roomTitle = Make.Label("Stanza", Theme.Name, Theme.Ink);
        roomTitle.Margin = new Padding(0, 0, Theme.S(12), 0);
        roomInfo = Make.Label("", Theme.Small, Theme.Muted);
        roomInfo.Margin = new Padding(0, Theme.S(4), Theme.S(14), 0);
        var all = new FlatButton("tutti", Look.Link);
        var none = new FlatButton("nessuno", Look.Link);
        all.Margin = none.Margin = new Padding(0, Theme.S(1), Theme.S(12), 0);
        all.Click += (s, e) => ChooseAll(true);
        none.Click += (s, e) => ChooseAll(false);
        var roomHead = Make.Row(roomTitle, roomInfo, all, none);
        roomHead.Dock = DockStyle.Top;
        roomHead.Margin = Padding.Empty;
        legendBefore = Make.Row(new LegendItem(Theme.Ink, "scelto"), new LegendItem(Theme.Spent, "non scelto"));
        legendLive = Make.Row(new LegendItem(Theme.LampGo, "mesh pronta"), new LegendItem(Theme.LampAmber, "in generazione"),
                              new LegendItem(Theme.Sheet, "in coda", outline: true), new LegendItem(Theme.Stop, "non riuscito"),
                              new LegendItem(Theme.Spent, "non scelto"));
        var legend = new Panel { Dock = DockStyle.Bottom, Height = Theme.S(22), BackColor = Theme.Sheet };
        legendBefore.Location = legendLive.Location = new Point(0, Theme.S(4));
        legendLive.Visible = false;
        legend.Controls.Add(legendBefore);
        legend.Controls.Add(legendLive);
        if (scene != null)
        {
            plan = new RoomPlan { Dock = DockStyle.Fill, Scene = scene, Selecting = true };
            plan.Toggled += Toggle;
            roomColumn.Controls.Add(plan);
        }
        else
        {
            // no scene.json: the objects as a list, as the old pages had them
            fallbackList = Make.Stack();
            fallbackList.Dock = DockStyle.Fill;
            fallbackList.AutoScroll = true;
            foreach (var id in allIds)
            {
                var check = Make.Check(NameOf(id));
                check.Tag = id;
                check.CheckedChanged += (s, e) => { if (!loading) Toggle((string)((CheckBox)s).Tag); };
                fallbackChecks.Add(check);
                fallbackList.Controls.Add(check);
            }
            roomColumn.Controls.Add(fallbackList);
        }
        roomColumn.Controls.Add(legend);
        roomColumn.Controls.Add(roomHead);
        (plan ?? (Control)fallbackList).BringToFront();

        // options and forecast on the right
        side = new Panel { Dock = DockStyle.Fill, BackColor = Theme.Sheet, Padding = Theme.P(22, 12, 22, 6) };
        before = new Panel { Dock = DockStyle.Fill, BackColor = Theme.Sheet };
        tbLabel = new TextField(270);
        tbLabel.TextChanged += (s, e) => { if (loading) return; choices.Label = tbLabel.Text; Save(); };
        tips.SetToolTip(tbLabel.Box, "Il nome di questa misura: finisce nella sessione, nel suo riassunto e in misure.csv.");
        var options = Make.Stack(Make.Label("Opzioni", Theme.Name, Theme.Ink), OptionRow("Etichetta", tbLabel),
                                 BuildHeadsetOptions(), BuildEdgeOptions());
        options.Dock = DockStyle.Top;
        options.Controls[0].Margin = new Padding(0, 0, 0, Theme.S(8));
        forecast = new ForecastView { Dock = DockStyle.Fill };
        before.Controls.Add(forecast);
        before.Controls.Add(options);
        forecast.BringToFront();
        side.Controls.Add(before);
        side.Controls.Add(BuildLive());
        side.Controls.Add(BuildAfter());
        liveTimer.Tick += (s, e) => Tick();

        var main = new Panel { Dock = DockStyle.Fill, BackColor = Theme.Sheet };
        main.Controls.Add(side);
        main.Controls.Add(roomColumn);
        side.BringToFront();
        main.Resize += (s, e) => FitColumns(main);
        Controls.Add(main);
        Controls.Add(setup);
        main.BringToFront();

        keyPlace.Changed += v => Choose(() => choices.Where = v, placeChanged: true);
        keyModel.Changed += v => Choose(() => SetModel(v));
        keyBackend.Changed += v => Choose(() => { choices.RunOn(v); keyPrecision.Value = choices.Precision; });
        keyPrecision.Changed += v => Choose(() => choices.Precision = v);
        keyLink.Changed += v => Choose(() => choices.Link = v);
    }

    /// <summary>The room as wide as the space under the keys allows a square plan, within the window.</summary>
    void FitColumns(Control main)
    {
        int byHeight = main.Height - Theme.S(30 + 22 + 18) + Theme.S(22 + 16);
        int width = Math.Max(Theme.S(420), Math.Min(Math.Min(Theme.S(820), (int)(byHeight * 1.25)), (int)(main.Width * 0.53)));
        if (roomColumn.Width != width) roomColumn.Width = width;
    }

    /// <summary>A caption and its controls, all centred on the height of the keys and the fields.</summary>
    Control OptionRow(string caption, params Control[] controls)
    {
        bool tall = controls.Any(c => c is KeySwitch || c is Field);
        var label = Make.Label(caption, Theme.Ui, Theme.Muted);
        label.AutoSize = false;
        label.Size = new Size(Theme.S(104), tall ? Field.Tall : Theme.S(22));
        label.TextAlign = tall ? ContentAlignment.MiddleLeft : ContentAlignment.TopLeft;
        label.Margin = new Padding(0, tall ? 0 : Theme.S(4), 0, 0);
        foreach (var c in controls)
        {
            if (c is Field field) field.Box.AccessibleName = caption;
            else if (tall && c is not KeySwitch)
                c.Margin = new Padding(c.Margin.Left, Math.Max(0, (Field.Tall - (c.AutoSize ? c.PreferredSize.Height : c.Height)) / 2), c.Margin.Right, 0);
        }
        var row = Make.Row(new Control[] { label }.Concat(controls).ToArray());
        row.Margin = new Padding(0, 0, 0, Theme.S(5));
        return row;
    }

    /// <summary>The first row of another group: some space above it.</summary>
    static Control Apart(Control row)
    {
        row.Margin = new Padding(0, Theme.S(9), 0, row.Margin.Bottom);
        return row;
    }

    static Label Unit(string text)
    {
        var l = Make.Inline(text, Theme.Muted);
        l.Margin = new Padding(0, Theme.S(4), Theme.S(12), 0);
        return l;
    }

    static Label Strong(string text)
    {
        var l = Unit(text);
        l.Font = Theme.Strong;
        l.ForeColor = Theme.Ink;
        return l;
    }

    Control BuildHeadsetOptions()
    {
        nOdBudget = new NumberField(10, 7200, 300, 116, 30, "s");
        nOdTokens = new NumberField(100, 10083, 4000, 140, 100, "token");
        keyEncoder = new KeySwitch(Encoders) { Compact = true };
        chkSpeculator = Make.Check("speculatore", true);
        chkUnseen = Make.Check("anche senza guardarli", true);
        lblPackage = Make.Label("", Theme.Ui, Theme.Muted, 400);
        lblPackage.Margin = new Padding(0, Theme.S(4), 0, 0);
        rowEncoder = OptionRow("Schizzi", keyEncoder);
        lblEncoder = (Label)rowEncoder.Controls[0];
        keyEncoding = new KeySwitch(new[] { new Choice("headset", "Visore"), new Choice("edge", "Edge") }) { Compact = true };
        keySplitLink = new KeySwitch(Links.Where(l => l.Value != "sim").ToArray()) { Compact = true };
        keyEncoderOn = new KeySwitch(Backends) { Compact = true };
        rowEncoding = OptionRow("Encoder", keyEncoding, keyEncoderOn);
        rowSplitPc = EdgePcRow(out keySplitPc, out tbSplitRemote);
        rowSplitLink = OptionRow("Collegamento", keySplitLink);
        tips.SetToolTip(keyEncoding, "Chi codifica i disegni: il visore, oppure l'Edge (--split), che li manda al visore. " +
                                     "Le mesh le genera sempre il visore.");
        tips.SetToolTip(keyEncoderOn, "Dove gira l'encoder sul visore. Scegliendo il modello si mette dove è più veloce.");
        optHeadset = Make.Stack(
            rowEncoding, rowSplitPc, rowSplitLink,
            OptionRow("Limite per mesh", nOdBudget, nOdTokens),
            rowEncoder,
            OptionRow("", chkSpeculator, chkUnseen),
            OptionRow("Pacchetto", lblPackage));
        tips.SetToolTip(nOdBudget.Box, "Rinuncia a una mesh dopo questi secondi.");
        tips.SetToolTip(nOdTokens.Box, "Token al massimo per una mesh (la cache cresce di 0,19 MB a token).");
        tips.SetToolTip(chkSpeculator, "Lo speculatore di MeshPad indovina y e z di ogni vertice insieme alla x: circa 2,7 token per passo invece di 1.");
        tips.SetToolTip(chkUnseen, "--all-objects: l'app li genera tutti uno dopo l'altro, ovunque guardi il visore; " +
                                   "spento: solo quelli inquadrati, come nella tesi.");
        nOdBudget.ValueChanged += (s, e) => Choose(() => choices.HeadsetBudget = nOdBudget.Value);
        nOdTokens.ValueChanged += (s, e) => Choose(() => choices.HeadsetTokens = nOdTokens.Value);
        keyEncoding.Changed += v => Choose(() => choices.SplitOn = v == "edge");
        keyEncoderOn.Changed += v => Choose(() => choices.EncoderOn = v);
        keySplitLink.Changed += v => Choose(() => { choices.Link = v; keyLink.Value = v; });
        keyEncoder.Changed += v => Choose(() => choices.Encoder = v);
        chkSpeculator.CheckedChanged += (s, e) => Choose(() => choices.Speculator = chkSpeculator.Checked);
        chkUnseen.CheckedChanged += (s, e) => Choose(() => choices.AllObjects = chkUnseen.Checked);
        return optHeadset;
    }

    /// <summary>«Server»: where the Edge runs and how to reach the other PC. The same choice with «Server Edge» and with
    /// «Visore da solo» when the Edge encodes: ShowChoices keeps the two rows alike.</summary>
    Control EdgePcRow(out KeySwitch key, out TextField address)
    {
        var pc = new KeySwitch(EdgePcs) { Compact = true };
        var host = new TextField(224, "utente@indirizzo:/cartella");
        tips.SetToolTip(pc, "Dove gira il server Edge: qui, oppure in Docker su un altro PC raggiunto con SSH (python -m edge.remote).");
        tips.SetToolTip(host.Box, "L'altro PC e la cartella del progetto là, per esempio utente@10.0.0.5:/home/utente/ondemand-mesh-vr.");
        pc.Changed += v => Choose(() => choices.RemoteOn = v == "remote");
        host.TextChanged += (s, e) => Choose(() => choices.RemoteHost = host.Text);
        key = pc;
        address = host;
        return OptionRow("Server", pc, host);
    }

    Control BuildEdgeOptions()
    {
        keyOther = new KeySwitch(Others) { Compact = true };
        keyMethod = new KeySwitch(Methods) { Compact = true };
        chkFaces = Make.Check("riduci a");
        chkFaces.Margin = new Padding(0, Theme.S(4), Theme.S(4), 0);
        nFaces = new NumberField(50, 200000, 1000, 150, 100, "triangoli");
        nDelay = new NumberField(0, 600, 2, 116, 0.5m, "s", decimals: 1);
        nBudget = new NumberField(10, 7200, 300, 116, 30, "s");
        nTokens = new NumberField(0, 100000, 0, 150, 100, "token", "token illimitati");
        keyBatch = new KeySwitch(new Choice("on", "Insieme"), new Choice("off", "Uno alla volta")) { Compact = true };
        lblUpTo = Unit("fino a");
        lblUpTo.Margin = new Padding(Theme.S(4), 0, Theme.S(8), 0);
        nBatch = new NumberField(1, 64, 3, 96);
        keyTurns = new KeySwitch(new Choice("on", "Iniziano subito"), new Choice("off", "Aspettano un posto")) { Compact = true };
        lblServer = Make.Label("", Theme.Ui, Theme.Go, 420);
        lblServer.Margin = new Padding(0, 0, 0, Theme.S(6));
        var rowEdgePc = EdgePcRow(out keyEdgePc, out tbRemote);
        rowOther = OptionRow("Altro", keyOther);
        rowMethod = OptionRow("Metodo", keyMethod);
        rowFaces = OptionRow("", chkFaces, nFaces);
        rowDelay = OptionRow("Attesa", nDelay);
        rowLimits = OptionRow("Limite per mesh", nBudget, nTokens);
        rowBatch = OptionRow("Oggetti", keyBatch, lblUpTo, nBatch);
        rowTurns = OptionRow("Quelli in più", keyTurns);
        keyReserve = new KeySwitch(new Choice("on", "Continua il visore"), new Choice("off", "Si aspetta")) { Compact = true };
        rowReserve = OptionRow("Se cade l'Edge", keyReserve);
        keyHelp = new KeySwitch(new Choice("on", "Aiuta il visore"), new Choice("off", "Si aspetta")) { Compact = true };
        rowHelp = OptionRow("Se è pieno", keyHelp);
        nOthers = new NumberField(0, 64, 0, 150, 1, "simulati", "nessuno");
        rowOthers = Apart(OptionRow("Altri visori", nOthers));
        nEdgeOff = new NumberField(0, 600, 0, 150, 5, "dopo {0} s", "mai");
        rowEdgeOff = OptionRow("Spegni l'Edge", nEdgeOff);
        tips.SetToolTip(nOthers.Box, "--simulated N: altri visori chiedono gli stessi oggetti allo stesso Edge, con i tempi delle sessioni registrate. " +
                                 "L'app si apre quando sono già al lavoro.");
        tips.SetToolTip(keyReserve, "--reserve: se l'Edge sparisce, il visore finisce le mesh dai pezzi già ricevuti (la prima volta ci copia 0,3 GB, con MeshPad 0,7).");
        tips.SetToolTip(keyHelp, "--help-from-headset: un oggetto fermo a metà perché tocca ad altri lo finisce il visore da solo, uno alla volta. Così anche i simulati.");
        tips.SetToolTip(nEdgeOff.Box, "--edge-off-after: il server viene chiuso davvero, tanti secondi dopo la prima richiesta. Vale solo per la prossima sessione.");
        tips.SetToolTip(nBudget.Box, "Rinuncia a una mesh dopo questi secondi.");
        tips.SetToolTip(nTokens.Box, "Tronca la generazione dopo N token (mesh parziali). 0 = nessun limite.");
        tips.SetToolTip(keyBatch, "--batch N: gli oggetti in vista sono generati insieme, un solo passaggio del decoder per tutti.");
        tips.SetToolTip(keyTurns, "Quando gli oggetti chiesti sono più dei posti. Iniziano subito: il primo pezzo arriva subito, al posto di un altro " +
                                  "oggetto che si ferma e riprende dopo. Aspettano un posto (--no-turns): cominciano quando un altro è finito.");
        tips.SetToolTip(keyOther, "TreeMeshGPT (dai punti), un metodo classico con Open3D (decimi di secondo) o il finto " +
                                  "(l'involucro convesso dopo l'attesa scelta, per provare l'app).");

        lnkAdvanced = new Disclosure("Avanzate");
        lnkAdvanced.Margin = new Padding(0, Theme.S(2), 0, Theme.S(2));
        lnkAdvanced.Click += (s, e) => ToggleAdvanced(!advanced.Visible);
        nPort = new NumberField(1024, 65535, 8000, 116);
        cbDevice = Make.Combo(66, "auto", "cuda", "cpu");
        cbEdgePrecision = Make.Combo(88, "auto", "fp32", "fp16", "bf16", "fp16-full", "bf16-full");
        cbVariant = Make.Combo(104);
        chkQuality = Make.Check("misura l'accuratezza", true);
        chkSave = Make.Check("salva le mesh");
        tbExtra = new TextField(196, "altre opzioni di edge.server");
        var copy = new FlatButton("Copia il comando", Look.Link);
        var docs = new FlatButton("API", Look.Link);
        copy.Click += (s, e) => Clipboard.SetText(Cmd.Join(new[] { @".venv\Scripts\python.exe" }.Concat(ServerLine())));
        docs.Click += (s, e) => Shell.Open(App.Monitors.BaseUrl + "/docs");
        copy.MouseEnter += (s, e) => tips.SetToolTip(copy, Cmd.Join(new[] { @".venv\Scripts\python.exe" }.Concat(ServerLine())));
        tips.SetToolTip(docs, "Documentazione interattiva delle API del server (/docs), nel browser.");
        tips.SetToolTip(chkSave, @"--save-meshes benchmarks\results\edge_meshes (solo il server avviato da solo: una sessione salva le sue)");
        tips.SetToolTip(tbExtra.Box, "Opzioni in più per python -m edge.server, per esempio --scene altra_scena.");
        advanced = Make.Stack(
            OptionRow("Porta", nPort, Unit("dispositivo"), cbDevice),
            OptionRow("Precisione", cbEdgePrecision, Unit("variante"), cbVariant),
            OptionRow("", chkQuality, chkSave),
            OptionRow("", tbExtra, copy, docs));
        advanced.Visible = false;
        optEdge = Make.Stack(lblServer, rowEdgePc, rowOther, rowMethod, rowFaces, rowDelay, rowLimits, rowBatch, rowTurns, rowReserve, rowHelp, rowOthers, rowEdgeOff, lnkAdvanced, advanced);

        keyOther.Changed += v => Choose(() => { lastOther = v; SetModel("other"); });
        keyMethod.Changed += v => Choose(() => choices.Method = v);
        chkFaces.CheckedChanged += (s, e) => Choose(() => choices.FacesOn = chkFaces.Checked);
        nFaces.ValueChanged += (s, e) => Choose(() => { choices.Faces = nFaces.Value; if (!loading) chkFaces.Checked = true; });
        nDelay.ValueChanged += (s, e) => Choose(() => choices.MockDelay = nDelay.Value);
        nBudget.ValueChanged += (s, e) => Choose(() => choices.EdgeBudget = nBudget.Value);
        nTokens.ValueChanged += (s, e) => Choose(() => choices.EdgeTokens = nTokens.Value);
        keyBatch.Changed += v => Choose(() => choices.BatchOn = v == "on");
        keyTurns.Changed += v => Choose(() => choices.Turns = v == "on");
        keyReserve.Changed += v => Choose(() => choices.ReserveOn = v == "on");
        keyHelp.Changed += v => Choose(() => choices.HelpOn = v == "on");
        nEdgeOff.ValueChanged += (s, e) => Choose(() => { choices.EdgeOffOn = nEdgeOff.Value > 0; if (choices.EdgeOffOn) choices.EdgeOffAfter = nEdgeOff.Value; });
        nBatch.ValueChanged += (s, e) => Choose(() => choices.Batch = nBatch.Value);
        nOthers.ValueChanged += (s, e) => Choose(() => choices.Others = nOthers.Value);
        nPort.ValueChanged += (s, e) => Choose(() => { choices.Port = nPort.Value; App.Runner.UsePort((int)nPort.Value); });
        cbDevice.SelectedIndexChanged += (s, e) => Choose(() => choices.Device = cbDevice.SelectedItem?.ToString() ?? "auto");
        cbEdgePrecision.SelectedIndexChanged += (s, e) => Choose(() => choices.EdgePrecision = cbEdgePrecision.SelectedItem?.ToString() ?? "auto");
        cbVariant.SelectedIndexChanged += (s, e) => Choose(() => choices.Variant = (cbVariant.SelectedItem as Choice)?.Value ?? "");
        chkQuality.CheckedChanged += (s, e) => Choose(() => choices.Quality = chkQuality.Checked);
        chkSave.CheckedChanged += (s, e) => Choose(() => choices.SaveMeshes = chkSave.Checked);
        tbExtra.TextChanged += (s, e) => Choose(() => choices.Extra = tbExtra.Text);
        return optEdge;
    }

    List<string> ServerLine() => choices.ServerCommand(Repo.SavedMeshes).Args;

    void ToggleAdvanced(bool show)
    {
        advanced.Visible = show;
        lnkAdvanced.Open = show;
        if (!loading)
        {
            choices.Advanced = show;
            Save();
        }
    }

    // ------------------------------------------------------------------ choices
    /// <summary>The model key: one of the four, or «Altro» with the last of the others (TreeMeshGPT, classical, mock).</summary>
    void SetModel(string key)
    {
        if (choices.OnHeadset)
        {
            if (key != "other") choices.ChooseHeadsetModel(key);
            return;
        }
        if (key != "other")
        {
            choices.EdgeBackend = "model";
            choices.EdgeModel = key;
            return;
        }
        if (IsOtherModel(lastOther))
        {
            choices.EdgeBackend = "model";
            choices.EdgeModel = lastOther;
        }
        else choices.EdgeBackend = lastOther;
    }

    static string OtherOf(SessionSettings s) =>
        s.EdgeBackend == "mock" ? "mock" : s.EdgeBackend == "classical" ? "classical" : IsOtherModel(s.EdgeModel) ? s.EdgeModel : null;

    /// <summary>A control changed a choice: keep it, save it, show what depends on it.</summary>
    void Choose(Action change, bool placeChanged = false)
    {
        if (loading) return;
        LeaveAfter();
        change();
        Save();
        ShowChoices(placeChanged);
    }

    public void Save()
    {
        choices.Save(App.Settings);
        App.Settings.Set("edge_other", lastOther);
        App.Settings.Save();
    }

    void LoadChoices()
    {
        choices.Load(App.Settings);
        lastOther = OtherOf(choices) ?? App.Settings.Get("edge_other", "mock");
        if (Others.All(o => o.Value != lastOther)) lastOther = "mock";
        chosenHeadset = ChosenOf(choices.HeadsetObjects);
        chosenEdge = ChosenOf(choices.EdgeObjects);
        ApplyChoices();
        ToggleAdvanced(choices.Advanced);
        App.Runner.UsePort((int)choices.Port);
    }

    HashSet<string> ChosenOf(List<string> ids)
    {
        var known = ids.Where(allIds.Contains).ToList();
        return new HashSet<string>(known.Count > 0 ? known : allIds);
    }

    static decimal Clamp(NumberField n, decimal v) => Math.Max(n.Minimum, Math.Min(n.Maximum, v));

    static void SelectText(ComboBox combo, string value)
    {
        for (int i = 0; i < combo.Items.Count; i++)
            if ((combo.Items[i] is Choice c ? c.Value : combo.Items[i].ToString()) == value)
            {
                combo.SelectedIndex = i;
                return;
            }
        if (combo.Items.Count > 0) combo.SelectedIndex = 0;
    }

    /// <summary>The choices into the controls (at the start, and when the headset's settings are taken).</summary>
    void ApplyChoices()
    {
        bool was = loading;
        loading = true;
        try
        {
            keyPlace.Value = choices.Where;
            keyBackend.Value = choices.Backend;
            keyEncoderOn.Value = choices.EncoderOn;
            keyPrecision.Value = choices.Precision;
            keyLink.Value = choices.Link;
            nOdBudget.Value = Clamp(nOdBudget, choices.HeadsetBudget);
            nOdTokens.Value = Clamp(nOdTokens, choices.HeadsetTokens);
            keyEncoder.Value = choices.Encoder;
            chkSpeculator.Checked = choices.Speculator;
            chkUnseen.Checked = choices.AllObjects;
            keyOther.Value = lastOther;
            keyMethod.Value = choices.Method;
            chkFaces.Checked = choices.FacesOn;
            nFaces.Value = Clamp(nFaces, choices.Faces);
            nDelay.Value = Clamp(nDelay, choices.MockDelay);
            nBudget.Value = Clamp(nBudget, choices.EdgeBudget);
            nTokens.Value = Clamp(nTokens, choices.EdgeTokens);
            keyBatch.Value = choices.BatchOn ? "on" : "off";
            nBatch.Value = Clamp(nBatch, choices.Batch);
            keyEncoding.Value = choices.SplitOn ? "edge" : "headset";
            keySplitLink.Value = choices.SessionLink;
            keyReserve.Value = choices.ReserveOn ? "on" : "off";
            nPort.Value = Clamp(nPort, choices.Port);
            SelectText(cbDevice, choices.Device);
            SelectText(cbEdgePrecision, choices.EdgePrecision);
            chkQuality.Checked = choices.Quality;
            chkSave.Checked = choices.SaveMeshes;
            tbExtra.Text = choices.Extra;
            tbLabel.Text = choices.Label;
        }
        finally
        {
            loading = was;
        }
    }

    // ------------------------------------------------------------------ objects
    void Toggle(string id)
    {
        if (App.Runner.State == SessionRunner.Phase.Running || App.Runner.State == SessionRunner.Phase.Ending) return;
        var chosen = Chosen;
        if (!chosen.Remove(id)) chosen.Add(id);
        StoreChosen();
    }

    void ChooseAll(bool all)
    {
        if (App.Runner.State == SessionRunner.Phase.Running || App.Runner.State == SessionRunner.Phase.Ending) return;
        var chosen = Chosen;
        chosen.Clear();
        if (all) chosen.UnionWith(allIds);
        StoreChosen();
    }

    /// <summary>The chosen objects into the choices: all of them = no --objects; in the scene's order.</summary>
    void StoreChosen()
    {
        LeaveAfter();
        var chosen = Chosen;
        var list = chosen.Count == allIds.Count ? new List<string>() : allIds.Where(chosen.Contains).ToList();
        if (choices.OnHeadset) choices.HeadsetObjects = list;
        else choices.EdgeObjects = list;
        Save();
        ShowChoices(false);
    }

    // ------------------------------------------------------------------ actions
    void Info(string text) => MessageBox.Show(App, text, "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Information);

    bool ObjectsChosen()
    {
        if (Chosen.Count > 0) return true;
        Info("Scegli almeno un oggetto: cliccalo nella stanza, oppure «tutti».");
        return false;
    }

    async System.Threading.Tasks.Task StartSession()
    {
        if (App.IsRunning(ConsoleKind.Session) || !ObjectsChosen()) return;
        Save();
        var started = choices.Clone();
        nEdgeOff.Value = 0;  // a planned outage is for this session only
        await App.Runner.StartSession(started);
    }

    /// <summary>«Avvia solo il server» (simulator, free use) or, when one is on, «Ferma il server».</summary>
    async System.Threading.Tasks.Task ServerButton()
    {
        if (App.IsRunning(ConsoleKind.Server) || App.ServerOwner == "outside")
        {
            await App.Runner.StopServer();
            return;
        }
        if (App.IsRunning(ConsoleKind.Session) || !ObjectsChosen()) return;
        Save();
        await App.Runner.StartServer(choices.Clone());
    }

    // ------------------------------------------------------------------ status
    public override void Showing()
    {
        forecasts.Clear();
        ShowChoices(false);
    }

    public override void StatusChanged()
    {
        if (loading) return;
        AlignToHeadset();
        UpdatePhase();
        UpdateActions();
        if (choices.OnHeadset)
        {
            var text = PackageText(out bool differs);
            if (lblPackage.Text != text) lblPackage.Text = text;
            lblPackage.ForeColor = differs ? Theme.AmberInk : Theme.Muted;
        }
        else
        {
            var text = ServerText();
            if (lblServer.Text != text) lblServer.Text = text;
            lblServer.Visible = text.Length > 0;
        }
        if (App.Runner.LastSessionDir != forecastsFor)
        {
            forecastsFor = App.Runner.LastSessionDir;
            forecasts.Clear();
            UpdateForecast();
        }
    }

    /// <summary>The page takes the headset's settings when they change (a session, ondevice push from elsewhere), so
    /// that a new session keeps what the headset runs.</summary>
    void AlignToHeadset()
    {
        var h = App.Headset;
        if (replaying || App.Settings.Given || h.State != "device" || App.IsRunning(ConsoleKind.Session) || string.IsNullOrEmpty(h.OnDevice)) return;
        if (!choices.AlignTo(h.OnDevice)) return;
        chosenHeadset = ChosenOf(choices.HeadsetObjects);
        ApplyChoices();
        Save();
        ShowChoices(false);
    }

    void UpdateEnd()
    {
        btnCancel.Enabled = App.Runner.CanEnd || replaying;
        btnEnd.Enabled = App.Runner.CanSave || replaying;
    }

    void UpdateActions()
    {
        var phase = App.Runner.State;
        bool running = LiveShown;
        foreach (var k in new[] { keyPlace, keyModel, keyBackend, keyPrecision, keyLink }) k.Locked = running;
        if (plan != null) plan.Selecting = !running;
        foreach (var c in fallbackChecks) c.Enabled = !running;
        before.Enabled = !running;
        bool serverOn = App.IsRunning(ConsoleKind.Server) || App.ServerOwner == "outside";
        btnServer.Visible = !running && !choices.OnHeadset;
        if (btnServer.Visible)
        {
            var text = serverOn ? "Ferma il server" : "Avvia solo il server";
            if (btnServer.Text != text)
            {
                btnServer.Text = text;
                btnServer.Look = serverOn ? Look.Stop : Look.Plain;
            }
        }
        btnStart.Visible = !running;
        btnCancel.Visible = btnEnd.Visible = running;
        UpdateEnd();
        var run = phase == SessionRunner.Phase.Ending ? "salvataggio…" : "";
        if (lblRun.Text != run) lblRun.Text = run;
        lblRun.Visible = run.Length > 0;
        tips.SetToolTip(btnStart, Cmd.Join(new[] { @".venv\Scripts\python.exe" }.Concat(
            choices.SessionCommand())));
        tips.SetToolTip(btnServer, serverOn ? "" : Cmd.Join(new[] { @".venv\Scripts\python.exe" }.Concat(ServerLine())));
        setup.PerformLayout();
    }

    /// <summary>"acceso: MeshPad, 3 richieste" while a server answers (or starts) and no session runs.</summary>
    string ServerText()
    {
        if (App.IsRunning(ConsoleKind.Session)) return "";
        var s = App.Server;
        if (s.Up) return $"Server acceso: {s.Describe()}, {Format.Count(s.Served, "richiesta", "richieste")}" +
                         (App.ServerOwner == "outside" ? ", avviato fuori dall'app" : "");
        if (App.IsRunning(ConsoleKind.Server))
            return $"Server in avvio da {Format.Duration(App.TaskOf(ConsoleKind.Server).Elapsed)}" +
                   (App.Runner.LoadsModel ? ", caricamento del modello" : "");
        return "";
    }

    (string Id, double Gb, DateTime When)? packageCache;
    DateTime packageStamp;
    string packageModel;

    /// <summary>The headset model's package on this PC (export_ondevice.py) and on the headset.</summary>
    string PackageText(out bool differs)
    {
        differs = false;
        var manifest = App.Repo.At("checkpoints", "ondevice", choices.HeadsetModel, "manifest.json");
        var stamp = File.Exists(manifest) ? File.GetLastWriteTime(manifest) : DateTime.MinValue;
        if (stamp != packageStamp || packageModel != choices.HeadsetModel)
        {
            packageStamp = stamp;
            packageModel = choices.HeadsetModel;
            packageCache = null;
            var m = stamp == DateTime.MinValue ? null : Json.Parse(File.ReadAllText(manifest));
            if (m != null)
            {
                double bytes = 0;
                if (m.TryGetValue("files", out var f) && f is Dictionary<string, object> files)
                    foreach (var entry in files.Values.OfType<Dictionary<string, object>>()) bytes += Json.Num(entry, "bytes") ?? 0;
                packageCache = (Json.Str(m, "id"), bytes / (1 << 30), stamp);
            }
        }
        var parts = new List<string>
        {
            packageCache == null ? "sul PC da preparare" : $"sul PC {packageCache.Value.Gb.ToString("0.00", It)} GB del {packageCache.Value.When:dd/MM}",
        };
        var h = App.Headset;
        if (h.State == "device")
        {
            var copied = h.PackageId(choices.HeadsetModel);
            differs = !string.IsNullOrEmpty(copied) && packageCache != null && copied != packageCache.Value.Id;
            parts.Add(string.IsNullOrEmpty(copied) ? "sul visore da copiare" : differs ? "sul visore diverso" : "copiato sul visore");
        }
        return string.Join(", ", parts);
    }

    /// <summary>What depends on the choices: the keys shown, the options, the room, the forecast.</summary>
    void ShowChoices(bool placeChanged)
    {
        if (replaying) return;  // the replayed session's keys stay
        bool headset = choices.OnHeadset;
        // the model key: the place's model; «Altro» only on the Edge, with the name of the other chosen
        keyModel.SetKeyVisible("other", !headset);
        var other = OtherOf(choices);
        keyModel.SetKeyText("other", !headset && other != null ? (other == "classical" ? "Classico" : other == "meshinpainting_pc" ? "MIP punti" : Others.First(o => o.Value == other).Text) : "Altro…");
        bool was = loading;
        loading = true;
        keyModel.Value = headset ? choices.HeadsetModel : other != null ? "other" : choices.EdgeModel;
        keyBatch.Value = choices.BatchOn ? "on" : "off";  // the model's own
        nBatch.Value = Clamp(nBatch, choices.Batch);
        keyTurns.Value = choices.Turns ? "on" : "off";
        keyReserve.Value = choices.ReserveOn ? "on" : "off";
        keyHelp.Value = choices.HelpOn ? "on" : "off";
        loading = was;
        fieldCompute.Shown = headset;
        fieldLink.Shown = !headset;

        // the options of the place
        optHeadset.Visible = headset;
        optEdge.Visible = !headset;
        bool sketches = choices.HeadsetModel == "meshpad" || choices.HeadsetModel == "meshinpainting";
        lblEncoder.Text = sketches ? "Schizzi" : "Nuvole";
        keyPrecision.Visible = !choices.OwnKernels;  // they only have fp16
        was = loading;
        loading = true;
        keyBackend.Value = choices.Backend;
        keyPrecision.Value = choices.Precision;
        keyEncoderOn.Value = choices.EncoderOn;
        loading = was;
        keyEncoderOn.Visible = !choices.Splitting;
        chkSpeculator.Visible = choices.HeadsetModel == "meshpad";  // MeshInPainting's is always on
        rowOther.Visible = !headset && other != null;
        rowMethod.Visible = rowFaces.Visible = choices.EdgeBackend == "classical";
        rowDelay.Visible = choices.EdgeBackend == "mock";
        rowLimits.Visible = choices.EdgeBackend == "model";
        rowBatch.Visible = choices.CanBatch;
        lblUpTo.Visible = nBatch.Visible = choices.BatchOn;
        rowTurns.Visible = choices.CanTakeTurns;
        rowHelp.Visible = choices.CanHelp;
        rowReserve.Visible = rowEdgeOff.Visible = choices.CanReserve;
        rowOthers.Visible = choices.CanHaveOthers;
        rowEncoding.Visible = choices.CanSplit;
        rowSplitPc.Visible = rowSplitLink.Visible = choices.Splitting;
        rowEncoder.Visible = !choices.Splitting;  // the Edge encodes the sketches, before the room opens
        was = loading;
        loading = true;
        keySplitLink.Value = choices.SessionLink;
        foreach (var pc in new[] { keyEdgePc, keySplitPc }) pc.Value = choices.RemoteOn ? "remote" : "here";
        foreach (var host in new[] { tbRemote, tbSplitRemote })
        {
            host.Text = choices.RemoteHost;
            host.Visible = choices.RemoteOn;
        }
        loading = was;
        nFaces.Enabled = chkFaces.Checked;
        FillVariants();
        cbDevice.Enabled = cbEdgePrecision.Enabled = cbVariant.Enabled = choices.EdgeBackend == "model";

        // the room
        var chosen = Chosen;
        if (plan != null && !LiveShown && !showAfter)
            foreach (var id in allIds) plan.SetState(id, chosen.Contains(id) ? PlanState.Chosen : PlanState.Off);
        bool was2 = loading;
        loading = true;
        foreach (var c in fallbackChecks) c.Checked = chosen.Contains((string)c.Tag);
        loading = was2;
        roomInfo.Text = scene != null
            ? $"{scene.Name}, {Format.Count(allIds.Count, "oggetto", "oggetti")}, {chosen.Count} " + (chosen.Count == 1 ? "scelto" : "scelti")
            : $"{chosen.Count} di {allIds.Count} scelti";

        UpdateForecast();
        if (placeChanged) setup.PerformLayout();
        StatusChanged();
    }

    void FillVariants()
    {
        var model = choices.EdgeModel;
        var current = choices.Variant;
        bool was = loading;
        loading = true;
        cbVariant.Items.Clear();
        cbVariant.Items.Add(new Choice("", "predefinita"));
        if (model == "fastmesh") cbVariant.Items.AddRange(new object[] { new Choice("V1K", "V1K"), new Choice("V4K", "V4K") });
        if (model == "treemeshgpt") cbVariant.Items.AddRange(new object[] { new Choice("7bit", "7bit"), new Choice("9bit", "9bit") });
        if (model == "meshinpainting") cbVariant.Items.AddRange(new object[] { new Choice("spec_long", "spec_long"), new Choice("ss_ctrl", "ss_ctrl") });
        SelectText(cbVariant, current);
        loading = was;
        var now = (cbVariant.SelectedItem as Choice)?.Value ?? "";
        if (now != choices.Variant)
        {
            choices.Variant = now;
            if (!loading) Save();
        }
    }

    /// <summary>The forecast of the chosen objects, from the last session with the same model in the same place.</summary>
    void UpdateForecast()
    {
        var key = $"{choices.MadeBy}|{choices.Model}|{(choices.OnHeadset ? choices.Backend : "")}";
        if (!forecasts.TryGetValue(key, out var last))
            forecasts[key] = last = Forecast.Last(App.Repo, choices.Model, choices.MadeBy, choices.OnHeadset ? choices.Backend : "");
        DateTime when = DateTime.MinValue;
        var folder = last.Dir == null ? "" : Path.GetFileName(last.Dir);
        bool dated = folder.Length >= 15 && DateTime.TryParseExact(folder.Substring(0, 15), "yyyyMMdd_HHmmss", CultureInfo.InvariantCulture,
                                                                     DateTimeStyles.None, out when);
        forecast.Source = last.Dir == null ? "nessuna sessione con questo modello" : dated ? $"dalla sessione del {when:dd/MM HH:mm}" : folder;
        forecast.Rows = allIds.Where(Chosen.Contains)
                              .Select(id => (NameOf(id), last.Seconds.TryGetValue(id, out var s) ? s : (double?)null)).ToList();
        if (last.Dir != null && forecastReport?.Dir != last.Dir) forecastReport = SessionReport.Load(last.Dir);
        forecast.Total = last.Dir == null ? null : forecastReport.TotalOf(Chosen.Where(last.Seconds.ContainsKey).ToList());
        forecast.Invalidate();
    }

    /// <summary>The seconds the object took the last time with these choices (null when unknown): Task 15's live bar.</summary>
    public double? Expected(string id)
    {
        var key = $"{choices.MadeBy}|{choices.Model}|{(choices.OnHeadset ? choices.Backend : "")}";
        return forecasts.TryGetValue(key, out var last) && last.Seconds.TryGetValue(id, out var s) ? s : (double?)null;
    }

    // ------------------------------------------------------------------ during and after a session
    /// <summary>The app's last frame rate while a session runs (for the Visore page), null otherwise.</summary>
    public int? LiveFps => !replaying && session != null && LiveShown && session.Fps.Count > 0 && !session.HeadsetStale
        ? session.Fps[session.Fps.Count - 1].Fps : (int?)null;

    /// <summary>A session runs (or a saved one is replayed): the page follows it.</summary>
    bool LiveShown => replaying || App.Runner.State == SessionRunner.Phase.Running || App.Runner.State == SessionRunner.Phase.Ending;

    Control BuildLive()
    {
        live = new Panel { Dock = DockStyle.Fill, BackColor = Theme.Sheet, Visible = false };
        now = new NowView { Dock = DockStyle.Top };
        var gapNow = new Panel { Dock = DockStyle.Top, Height = Theme.S(14), BackColor = Theme.Sheet };

        var title = Make.Label("Visore", Theme.Name, Theme.Ink);
        title.Margin = new Padding(0, 0, Theme.S(10), 0);
        var span = Make.Label("ultimi 3 minuti", Theme.Small, Theme.Muted);
        span.Margin = new Padding(0, Theme.S(5), Theme.S(16), 0);
        lblStale = Make.Label("", Theme.Strong, Theme.Stop);
        lblStale.Margin = new Padding(0, Theme.S(3), 0, 0);
        var head = Make.Row(title, span, lblStale);
        head.Dock = DockStyle.Top;
        chart = new StripChart(180, 2) { Dock = DockStyle.Top, Height = Theme.S(150), BackColor = Theme.Sheet };
        penFps = chart.AddPen("fps", Theme.Go, 0, 0, 80, "fps");
        chart.Threshold(0, 72, "72");
        penCpu = chart.AddPen("CPU", Theme.Ink, 1, 0, 100, "%");
        penGpu = chart.AddPen("GPU", Theme.PenGpu, 1, 0, 100, "%");
        penPc = chart.AddPen("PC", Theme.Muted, 1, 0, 100, "%");
        gTemp = new Readout("temperatura", Theme.Medium);
        gFree = new Readout("memoria libera", Theme.Medium);
        gBattery = new Readout("batteria", Theme.Medium);
        gApp = new Readout("memoria dell'app", Theme.Medium);
        var gauges = Make.Row(gTemp, gFree, gBattery, gApp);
        gauges.Dock = DockStyle.Top;
        gauges.Padding = new Padding(0, Theme.S(6), 0, 0);
        tips.SetToolTip(chart, "fps dell'app (VrApi) contro i 72 che il visore deve tenere; uso di CPU e GPU del visore; " +
                               "con il server Edge anche la GPU di questo PC (PC).");
        var gapReady = new Panel { Dock = DockStyle.Top, Height = Theme.S(14), BackColor = Theme.Sheet };
        ready = new ReadyList { Dock = DockStyle.Fill };
        // docked from the top in this order, the list takes the rest
        foreach (var c in new Control[] { ready, gapReady, gauges, chart, head, gapNow, now }) live.Controls.Add(c);
        return live;
    }

    Control BuildAfter()
    {
        after = new Panel { Dock = DockStyle.Fill, BackColor = Theme.Sheet, Visible = false };
        summary = new SummaryView { Dock = DockStyle.Top };
        var results = new FlatButton("Apri in Risultati");
        var again = new FlatButton("Nuova sessione");
        results.Click += (s, e) =>
        {
            App.ShowPage(App.ResultsPage);
            App.ResultsPage.Reload(seenSavedDir);
        };
        again.Click += (s, e) => NewSession();
        var buttons = Make.Row(results, again);
        buttons.Dock = DockStyle.Top;
        buttons.Padding = new Padding(0, Theme.S(4), 0, Theme.S(10));
        readyAfter = new ReadyList { Dock = DockStyle.Fill };
        foreach (var c in new Control[] { readyAfter, buttons, summary }) after.Controls.Add(c);
        return after;
    }

    /// <summary>Which of the three states the right column shows, and the session the page follows.</summary>
    void UpdatePhase()
    {
        if (!replaying)
        {
            var runner = App.Runner;
            bool running = runner.State == SessionRunner.Phase.Running || runner.State == SessionRunner.Phase.Ending;
            if (running)
            {
                if (session == null && runner.SessionDir != null) StartLive(runner.SessionDir, runner.Current);
                showAfter = false;
            }
            else
            {
                bool wasLive = session != null;
                if (wasLive) StopLive();
                var saved = runner.LastSessionDir;
                if (saved != null && saved != seenSavedDir && Directory.Exists(saved)) ShowAfter(saved);
                else if (wasLive && !showAfter)
                {
                    // ended without saving («Annulla», or quest.py stopped): the room goes back to the choices
                    ClearRoom();
                    ShowChoices(false);
                }
            }
        }
        bool liveShown = LiveShown;
        before.Visible = !liveShown && !showAfter;
        live.Visible = liveShown;
        after.Visible = !liveShown && showAfter;
        legendBefore.Visible = before.Visible;
        legendLive.Visible = !before.Visible;
        if (liveShown && !liveTimer.Enabled) liveTimer.Start();
        if (!liveShown && liveTimer.Enabled) liveTimer.Stop();
        if (liveShown && session == null) ShowWaiting();
    }

    void StartLive(string dir, SessionSettings settings)
    {
        sessionChoices = settings ?? choices.Clone();
        sessionDir = dir;
        session = new SessionLive(dir, App.Monitors.Package, IdsOf(sessionChoices));
        sessionExpected = Forecast.Last(App.Repo, sessionChoices.Model, sessionChoices.MadeBy,
                                        sessionChoices.OnHeadset ? sessionChoices.Backend : "").Seconds;
        chart.Clear();
        lastFpsAdded = lastPcAdded = double.NegativeInfinity;
        ClearRoom();
        ready.Steps = !sessionChoices.OnHeadset;
        Tick();
    }

    void StopLive()
    {
        session?.Poll();
        if (session != null) UpdateLive();
        session = null;
    }

    List<string> IdsOf(SessionSettings s) => s.Objects.Count > 0 ? s.Objects.Where(allIds.Contains).ToList() : allIds.ToList();

    void ClearRoom()
    {
        if (plan != null)
            foreach (var id in meshInRoom.Keys.ToList()) plan.SetMesh(id, null);
        meshInRoom.Clear();
    }

    void NewSession()
    {
        showAfter = false;
        ClearRoom();
        ShowChoices(false);
    }

    /// <summary>A choice changed while the last session's summary is shown: the page is getting ready for the next.</summary>
    void LeaveAfter()
    {
        if (!showAfter) return;
        showAfter = false;
        ClearRoom();
    }

    /// <summary>Objects of the scene the Edge has still to encode: the headset's room opens when they are done.</summary>
    int ObjectsLeft => !replaying && sessionChoices?.UsesServer == true && App.Server.Up && App.Server.Health != null &&
                        Json.Num(App.Server.Health, "preparing") is double n ? (int)n : 0;

    /// <summary>Beside «in attesa» and «tutte pronte»: the simulated headsets go from room to room until the session is ended, so
    /// nobody has to wait for them.</summary>
    internal static string OthersState(int others, bool ready) =>
        others <= 0 ? ""
        : !ready ? "al lavoro: " + Format.Count(others, "visore simulato", "visori simulati")
        : "puoi terminare, " + (others == 1 ? "l'altro visore continua" : "gli altri visori continuano");

    /// <summary>ready: every object chosen has its mesh, or failed.</summary>
    void ShowWaiting(bool ready = false)
    {
        now.Waiting = true;
        now.Title = ready ? "tutte pronte" : "in attesa";
        int left = ObjectsLeft;
        bool clouds = left > 0 && Json.Str(App.Server.Health, "input") == "points";
        now.State = left <= 0 ? OthersState((int)(sessionChoices?.Others ?? 0), ready)
                                 : clouds ? Format.Count(left, "nuvola da codificare", "nuvole da codificare")
                                            : Format.Count(left, "schizzo da codificare", "schizzi da codificare");
        now.Readings = new (string, string, string)[0];
        now.Progress = -1;
        now.Invalidate();
    }

    void Tick()
    {
        UpdateEnd();  // a saving that takes too long: the buttons come back
        if (session == null) return;
        if (!replaying) session.Poll();
        blink = !blink;
        UpdateLive();
    }

    /// <summary>The server's own count of the object it is generating (/health "current"), on the Edge: with other headsets it
    /// may be one of theirs.</summary>
    (string Id, double? Elapsed, int? Steps) ServerCurrent()
    {
        if (sessionChoices?.Others > 0) return (null, null, null);
        if (replaying || sessionChoices == null || sessionChoices.OnHeadset || !App.Server.Up || App.Server.Health == null) return (null, null, null);
        if (!App.Server.Health.TryGetValue("current", out var c) || !(c is Dictionary<string, object> cur)) return (null, null, null);
        return (Json.Str(cur, "object"), Json.Num(cur, "elapsed_s"), Json.Num(cur, "steps") is double n ? (int)n : (int?)null);
    }

    /// <summary>The server's last row for an object in this session (the Edge): triangles, F-score, the mesh it saved.</summary>
    RequestRow ServerRow(string id)
    {
        if (replaying || sessionChoices == null || sessionChoices.OnHeadset) return null;
        var since = (App.Runner.Started.ToUniversalTime() - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds - 2;
        return App.Requests.LastOrDefault(r => r.Object == id && r.Status == "ok" && r.Epoch >= since && !r.Simulated);
    }

    static double? Num(string text) =>
        double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : (double?)null;

    string MeshPathOf(LiveObject o, RequestRow row)
    {
        var dir = sessionDir ?? "";
        if (!string.IsNullOrEmpty(o?.Mesh))
        {
            var path = Path.Combine(dir, o.Mesh.Replace('/', Path.DirectorySeparatorChar));
            if (File.Exists(path)) return path;
        }
        if (row != null && row.MeshFile.Length > 0)
        {
            var path = Path.Combine(dir, "meshes", row.MeshFile);
            if (File.Exists(path)) return path;
        }
        return null;
    }

    void PutMesh(string id, string path)
    {
        if (plan == null || path == null || (meshInRoom.TryGetValue(id, out var shown) && shown == path)) return;
        try
        {
            plan.SetMesh(id, MeshData.Load(path));
            meshInRoom[id] = path;
        }
        catch (Exception ex) when (ex is IOException || ex is InvalidDataException || ex is FormatException || ex is ArgumentException ||
                                   ex is IndexOutOfRangeException || ex is KeyNotFoundException || ex is InvalidCastException)
        {
            meshInRoom[id] = path;  // unreadable: the room keeps its points
        }
    }

    void UpdateLive()
    {
        var s = sessionChoices;
        var o = session;
        if (s == null || o == null) return;
        var ids = IdsOf(s);

        // the object being generated; of several made together by the Edge, the one that has waited longest
        var making = o.Generating;
        bool together = making.Count > 1;
        var current = together ? making[0] : o.Current;
        var (serverId, serverElapsed, serverSteps) = together ? (null, null, null) : ServerCurrent();
        string id = current?.Id ?? serverId;
        double elapsed = serverId != null && serverId == id && serverElapsed.HasValue ? serverElapsed.Value : o.ElapsedOf(current);
        int? tokens = current?.Tokens, steps = serverId != null && serverId == id ? serverSteps ?? current?.Steps : current?.Steps;
        if (id == null)
            ShowWaiting(ids.Count > 0 && ids.All(x => o.Objects.TryGetValue(x, out var lo) && (lo.State == "done" || lo.State == "failed")));
        else
        {
            now.Waiting = false;
            now.Title = NameOf(id) + (together ? $" e altri {making.Count - 1}" : "");
            now.State = current != null && current.OnHeadset && !s.OnHeadset ? "sul visore, senza Edge" : "in generazione";
            now.Lit = blink || replaying;
            // a mesh the headset took over: its own speed, without the Edge's part and the wait in between
            double working = current != null && current.OnHeadset && current.Seconds is double own ? own : elapsed;
            string Per(double? count) => count is double c && c > 0 && working > 0 ? (c / working).ToString("0.0", It) : "–";
            string StepMs(int? n) => n is int k && k > 0 ? (working * 1000 / k).ToString("0", It) : "–";
            now.Readings = s.OnHeadset || (current != null && current.OnHeadset)
                ? new[]
                {
                    (Numbers.Seconds(elapsed), "s", "dall'inizio"), (tokens?.ToString(It) ?? "–", "", "token scritti"),
                    (Per(tokens - (current?.EdgeTokens ?? 0)), "token/s", "velocità"), (StepMs(steps), "ms", "per passo"),
                }
                : together || o.FirstMedian.HasValue  // the Edge makes several at once and sends them piece by piece
                ? new[]
                {
                    (Numbers.Seconds(elapsed), "s", "dall'inizio"), (making.Count.ToString(It), "", "insieme"),
                    (o.FirstMedian is double piece ? Numbers.Piece(piece) : "–", "s", "primo pezzo"),
                }
                : new[]
                {
                    (Numbers.Seconds(elapsed), "s", "dall'inizio"), (steps?.ToString(It) ?? "–", "", "passi del server"),
                    (Per(steps), "passi/s", "velocità"), (StepMs(steps), "ms", "per passo"),
                };
            var expected = sessionExpected.TryGetValue(id, out var e) ? e : (double?)null;
            now.Progress = expected > 0 ? elapsed / expected.Value : -1;
            now.ProgressText = expected.HasValue ? $"l'ultima volta {Numbers.Duration(expected.Value)}" : "";
            now.Invalidate();
        }

        // the room
        var rows = new List<ReadyList.Row>();
        var waiting = new List<string>();
        foreach (var x in allIds)
        {
            if (!ids.Contains(x))
            {
                plan?.SetState(x, PlanState.Off);
                continue;
            }
            o.Objects.TryGetValue(x, out var lo);
            var row = ServerRow(x);
            var state = lo?.State ?? "queued";
            if (x == serverId && state == "queued") state = "generating";
            switch (state)
            {
                case "done":
                    var fscore = lo.FScore ?? (row != null ? Num(row.FScore) : null);
                    var mesh = MeshPathOf(lo, row);
                    PutMesh(x, mesh);
                    plan?.SetState(x, PlanState.Done, (lo.Seconds.HasValue ? Numbers.Seconds(lo.Seconds.Value) + " s" : "pronta") +
                                                      (fscore.HasValue ? "   F " + fscore.Value.ToString("0.00", It) : ""));
                    rows.Add(new ReadyList.Row
                    {
                        Id = x, Name = NameOf(x), MeshPath = mesh, Seconds = lo.Seconds, FScore = fscore, Tokens = lo.Tokens,
                        Steps = lo.Steps ?? (row != null && Num(row.Steps) is double st ? (int)st : (int?)null),
                        Triangles = lo.Triangles ?? (row != null && Num(row.Triangles) is double tr ? (int)tr : (int?)null),
                    });
                    break;
                case "failed":
                    plan?.SetState(x, PlanState.Failed, "non riuscita");
                    rows.Add(new ReadyList.Row { Id = x, Name = NameOf(x), Failed = true, Error = lo.Error, Seconds = lo.Seconds });
                    break;
                case "generating":
                    var ex = sessionExpected.TryGetValue(x, out var v) ? v : 0;
                    var so = x == id ? elapsed : o.ElapsedOf(lo);
                    plan?.SetState(x, PlanState.Generating, $"{Numbers.Seconds(so)} s", ex > 0 ? so / ex : -1);
                    break;
                default:
                    plan?.SetState(x, PlanState.Queued, "in coda");
                    waiting.Add(NameOf(x));
                    break;
            }
        }
        var order = ids.Where(x => o.Objects.TryGetValue(x, out var lo) && lo.Done.HasValue)
                       .OrderBy(x => o.Objects[x].Done.Value).ToList();
        ready.Rows = rows.OrderBy(r => order.IndexOf(r.Id) < 0 ? int.MaxValue : order.IndexOf(r.Id)).ToList();
        ready.Count = $"{rows.Count(r => !r.Failed)} di {ids.Count}";
        ready.Waiting = waiting;
        ready.Invalidate();

        // the headset's traces and gauges
        foreach (var f in o.Fps.Where(f => f.Epoch > lastFpsAdded).ToList())
        {
            chart.Add(penFps, f.Epoch, f.Fps);
            chart.Add(penCpu, f.Epoch, f.Cpu * 100);
            chart.Add(penGpu, f.Epoch, f.Gpu * 100);
            lastFpsAdded = f.Epoch;
        }
        if (!replaying && !s.OnHeadset && !s.Remote && App.Pc.HasGpu && o.Now - lastPcAdded >= 2)
        {
            chart.Add(penPc, o.Now, App.Pc.GpuUtil);
            lastPcAdded = o.Now;
        }
        var last = o.Fps.Count > 0 ? o.Fps[o.Fps.Count - 1] : null;
        gTemp.Set(last != null && last.TempC > 0 ? last.TempC.ToString("0", It) : "–", "°C");
        gFree.Set(last != null && last.FreeMb > 0 ? (last.FreeMb / 1024.0).ToString("0.0", It) : "–", "GB");
        gBattery.Set(App.Headset.BatteryLevel?.ToString(It) ?? "–", "%");
        double? appMb = replaying ? replayRssMb : App.Headset.AppRssMb;
        gApp.Set(appMb is double mb ? (mb / 1024.0).ToString("0.0", It) : "–", "GB");
        bool starting = s.UsesServer && (!App.Server.Up || ObjectsLeft > 0);  // the app starts after the Edge
        var stale = !replaying && !starting && o.HeadsetStale ? "il visore non risponde" : "";
        if (lblStale.Text != stale) lblStale.Text = stale;
    }

    /// <summary>A saved session: its numbers (summary.json when it has one, else what the page followed), its meshes in
    /// the room and in the list.</summary>
    void ShowAfter(string dir)
    {
        seenSavedDir = dir;
        showAfter = true;
        sessionDir = dir;
        var data = File.Exists(Path.Combine(dir, "summary.json")) ? Json.Parse(File.ReadAllText(Path.Combine(dir, "summary.json"))) : null;
        var settings = sessionChoices ?? App.Runner.Current ?? choices;
        var ids = IdsOf(settings);
        var rows = new List<ReadyList.Row>();
        if (data != null && data.TryGetValue("objects", out var list) && list is object[] objects)
            foreach (var item in objects.OfType<Dictionary<string, object>>())
            {
                var x = Json.Str(item, "id") ?? "";
                var mesh = Json.Str(item, "mesh");
                var path = mesh != null ? Path.Combine(dir, mesh.Replace('/', Path.DirectorySeparatorChar)) : null;
                int? Int(string key) => Json.Num(item, key) is double v ? (int)v : (int?)null;
                rows.Add(new ReadyList.Row
                {
                    Id = x, Name = NameOf(x), MeshPath = path != null && File.Exists(path) ? path : null, Seconds = Json.Num(item, "seconds"),
                    FScore = Json.Num(item, "fscore"), Tokens = Int("tokens"), Steps = Int("steps"), Triangles = Int("triangles"),
                });
            }
        else rows.AddRange(ready.Rows.Where(r => !r.Failed));
        foreach (var r in rows)
        {
            PutMesh(r.Id, r.MeshPath);
            plan?.SetState(r.Id, PlanState.Done, (r.Seconds.HasValue ? Numbers.Seconds(r.Seconds.Value) + " s" : "pronta") +
                                                (r.FScore.HasValue ? "   F " + r.FScore.Value.ToString("0.00", It) : ""));
        }
        foreach (var x in allIds.Where(x => rows.All(r => r.Id != x)))
            plan?.SetState(x, ids.Contains(x) ? PlanState.Failed : PlanState.Off, ids.Contains(x) ? "non pronta" : null);

        var seconds = rows.Where(r => r.Seconds.HasValue).Select(r => r.Seconds.Value).OrderBy(v => v).ToList();
        double? median = seconds.Count == 0 ? (double?)null
            : seconds.Count % 2 == 1 ? seconds[seconds.Count / 2] : (seconds[seconds.Count / 2 - 1] + seconds[seconds.Count / 2]) / 2;
        var report = SessionReport.Load(dir);
        summary.Folder = Path.GetFileName(dir);
        var readings = new List<(string, string, string)>
        {
            ($"{rows.Count} di {Math.Max(rows.Count, ids.Count)}", "", "pronte"),
            (report.TotalS is double total ? Numbers.Duration(total) : "–", "", "in tutto"),
            (median.HasValue ? Numbers.Seconds(median.Value) : "–", "s", "mediana per oggetto"),
        };
        if (report.FirstS is double piece) readings.Add((Numbers.Piece(piece), "s", "primo pezzo"));
        readings.Add((report.FpsGenerating.HasValue ? report.FpsGenerating.Value.ToString("0", It) : "–", "fps", "mentre genera"));
        summary.Readings = readings.ToArray();
        summary.Invalidate();
        readyAfter.Rows = rows;
        readyAfter.Count = $"{rows.Count} di {Math.Max(rows.Count, ids.Count)}";
        readyAfter.Steps = !settings.OnHeadset;
        readyAfter.Waiting = new List<string>();
        readyAfter.Invalidate();
    }

    /// <summary>EdgeControl.exe --snapshot DIR --replay SESSION [fraction]: the page as it was at that moment of a saved
    /// session on the headset, or after it when the fraction is above 1 (nothing is started, nothing is saved).</summary>
    public void ShowReplay(string dir, double fraction)
    {
        var json = Json.Parse(File.ReadAllText(Path.Combine(dir, "session.json"))) ?? new Dictionary<string, object>();
        var cfg = json.TryGetValue("ondevice", out var c) ? c as Dictionary<string, object> : null;
        var s = choices.Clone();
        s.Where = cfg != null ? "headset" : "edge";
        s.SplitOn = false;
        s.Others = json.TryGetValue("simulated", out var crowd) && crowd is Dictionary<string, object> others
            ? (decimal)(Json.Num(others, "headsets") ?? 0) : 0;
        if (cfg == null && json.TryGetValue("reserve", out var r) && r is Dictionary<string, object> reserve &&
            string.Equals(Json.Str(reserve, "split"), "true", StringComparison.OrdinalIgnoreCase))
        {
            s.Where = "headset";
            s.SplitOn = true;
            s.HeadsetModel = Json.Str(reserve, "model") ?? "meshinpainting";
        }
        if (cfg != null)
        {
            s.HeadsetModel = Json.Str(cfg, "model") ?? s.HeadsetModel;
            s.Backend = Json.Str(cfg, "backend") ?? s.Backend;
            s.Precision = Json.Str(cfg, "precision") ?? s.Precision;
            s.HeadsetObjects = cfg.TryGetValue("objects", out var list) && list is object[] ids ? ids.Select(x => x.ToString()).ToList() : new List<string>();
        }
        if (fraction > 1)  // after the session: its summary
        {
            sessionChoices = s;
            ShowAfter(dir);
            UpdatePhase();
            return;
        }
        replaying = true;
        loading = true;
        keyPlace.Value = s.Where;
        keyModel.Value = s.HeadsetModel;
        keyBackend.Value = s.Backend;
        keyPrecision.Value = s.Precision;
        fieldCompute.Shown = s.OnHeadset;
        fieldLink.Shown = !s.OnHeadset;
        keyModel.SetKeyVisible("other", !s.OnHeadset);
        loading = false;
        sessionChoices = s;
        sessionDir = dir;
        session = SessionLive.Replay(dir, fraction);
        replayFirst = session.Objects.Values.Where(o => o.Requested.HasValue).Select(o => o.Requested.Value).DefaultIfEmpty(session.Now).Min();
        var saved = Path.Combine(dir, "summary.json");
        if (File.Exists(saved)) replayRssMb = Json.Num(Json.Parse(File.ReadAllText(saved)), "app_rss_mb");
        sessionExpected = Forecast.Last(App.Repo, s.Model, s.MadeBy, s.OnHeadset ? s.Backend : "").Seconds;
        ready.Steps = !s.OnHeadset;
        UpdatePhase();
        UpdateActions();
        UpdateLive();
    }

    /// <summary>The rail's entry: what runs and how far it is, or what «Avvia sessione» would start.</summary>
    public (Color Lamp, bool Blink, string[] Lines) Rail()
    {
        if (LiveShown && sessionChoices != null)
        {
            var ids = IdsOf(sessionChoices);
            int done = session == null ? 0 : ids.Count(x => session.Objects.TryGetValue(x, out var o) && o.State == "done");
            var elapsed = replaying ? TimeSpan.FromSeconds(session.Now - replayFirst) : DateTime.Now - App.Runner.Started;
            var state = App.Runner.State == SessionRunner.Phase.Ending ? "salvataggio…"
                : $"{done} di {ids.Count} pronte, {(int)elapsed.TotalMinutes:00}:{elapsed.Seconds:00}";
            bool loadingServer = !replaying && sessionChoices.UsesServer && !App.Server.Up;
            return (loadingServer ? Theme.LampAmber : Theme.LampGo, loadingServer && Theme.Blinks,
                    new[] { Describe(sessionChoices), loadingServer ? $"server in avvio, {(int)elapsed.TotalMinutes:00}:{elapsed.Seconds:00}" : state });
        }
        if (App.IsRunning(ConsoleKind.Server) && !App.Server.Up)
            return (Theme.LampAmber, Theme.Blinks, new[] { Describe(App.Runner.Current ?? choices),
                    $"server in avvio da {Format.Duration(App.TaskOf(ConsoleKind.Server).Elapsed)}" });
        if (App.Server.Up)
            return (Theme.LampGo, false, new[] { App.IsRunning(ConsoleKind.Server) && App.Runner.Current != null ? Describe(App.Runner.Current)
                                                 : App.Server.Describe(),
                    "server acceso, " + Format.Count(App.Server.Served, "richiesta", "richieste") +
                    (App.ServerOwner == "outside" ? ", da fuori" : "") });
        return (Color.Empty, false, new[] { Describe(choices), $"{HowText(choices)}, pronta" });
    }

    // ------------------------------------------------------------------ the pieces drawn by hand
    /// <summary>The row of keys at the top: the fields from the left, the actions on the right (aligned with the keys).
    /// When the window is too narrow the keys get smaller (level 1), then take their short names (level 2).</summary>
    internal sealed class SetupRow : Panel
    {
        public readonly List<SetupField> Fields = new List<SetupField>();
        public readonly FlowLayoutPanel Actions = Make.Row();
        bool busy;

        public int Level { get; private set; }

        public SetupRow()
        {
            Dock = DockStyle.Top;
            Height = Theme.S(74);
            BackColor = Theme.Sheet;
            SetStyle(ControlStyles.ResizeRedraw, true);
            Controls.Add(Actions);
        }

        public SetupField Add(string caption, params KeySwitch[] keys)
        {
            var field = new SetupField(caption, keys);
            Fields.Add(field);
            Controls.Add(field);
            return field;
        }

        static int Gap(int level) => Theme.S(level >= 2 ? 12 : 18);

        public int Need(int level) => Theme.S(20) + Fields.Where(f => f.Shown).Sum(f => f.WidthAt(level) + Gap(level)) +
                                      Actions.GetPreferredSize(Size.Empty).Width + Theme.S(20);

        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            if (Width <= 0 || busy) return;
            busy = true;
            try
            {
                int level = 0;
                while (level < 2 && Need(level) > Width) level++;
                Level = level;
                foreach (var f in Fields) f.Level = level;  // every field, also the ones added or shown later
                int x = Theme.S(20), bottom = 0;
                foreach (var f in Fields.Where(f => f.Shown))
                {
                    f.Arrange();
                    f.Location = new Point(x, (Height - f.Height) / 2);
                    x += f.Width + Gap(level);
                    bottom = Math.Max(bottom, f.Bottom);
                }
                var a = Actions.GetPreferredSize(Size.Empty);
                Actions.Bounds = new Rectangle(Width - a.Width - Theme.S(20), Math.Max(0, bottom - a.Height), a.Width, a.Height);
            }
            finally
            {
                busy = false;
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            using var pen = new Pen(Theme.RuleSoft);
            e.Graphics.DrawLine(pen, 0, Height - 1, Width, Height - 1);
        }
    }

    /// <summary>A small caption over one or two key switches.</summary>
    internal sealed class SetupField : Control
    {
        readonly string caption;
        readonly KeySwitch[] keys;
        bool shown = true;

        public SetupField(string caption, KeySwitch[] keys)
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            this.caption = caption;
            this.keys = keys;
            foreach (var k in keys)
            {
                k.Margin = Padding.Empty;
                Controls.Add(k);
            }
            Arrange();
        }

        /// <summary>Shown in the row (Visible also depends on the parents, which are hidden before the window is).</summary>
        public bool Shown
        {
            get => shown;
            set
            {
                if (shown == value) return;
                shown = value;
                Visible = value;
            }
        }

        /// <summary>0 normal, 1 smaller keys, 2 smaller keys with their short names.</summary>
        public int Level
        {
            set
            {
                foreach (var k in keys)
                {
                    k.Compact = value >= 1;
                    k.ShortTexts = value >= 2;
                }
                Arrange();
            }
        }

        static int CaptionHeight => Theme.LineHeight(Theme.Small) + Theme.S(5);

        int CaptionWidth => TextRenderer.MeasureText(caption, Theme.Small, Size.Empty, TextFormatFlags.NoPadding).Width;

        public int WidthAt(int level) =>
            Math.Max(CaptionWidth, keys.Sum(k => k.WidthWith(level >= 1, level >= 2)) + Theme.S(6) * (keys.Length - 1));

        public void Arrange()
        {
            int x = 0, h = 0;
            foreach (var k in keys)
            {
                k.Location = new Point(x, CaptionHeight);
                x += k.Width + Theme.S(6);
                h = Math.Max(h, k.Height);
            }
            Size = new Size(Math.Max(CaptionWidth, x - Theme.S(6)), CaptionHeight + h);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var back = Theme.BackOf(this);
            e.Graphics.Clear(back);
            TextRenderer.DrawText(e.Graphics, caption, Theme.Small, Point.Empty, Theme.Muted, back, TextFormatFlags.NoPadding);
        }
    }

    /// <summary>A swatch and its meaning, under the room.</summary>
    sealed class LegendItem : Control
    {
        readonly Color color;
        readonly bool outline;
        readonly string text;

        public LegendItem(Color color, string text, bool outline = false)
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
            this.color = color;
            this.text = text;
            this.outline = outline;
            var t = TextRenderer.MeasureText(text, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            Size = new Size(Theme.S(16) + t.Width, Math.Max(Theme.S(14), t.Height));
            Margin = new Padding(0, 0, Theme.S(18), 0);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            var back = Theme.BackOf(this);
            g.Clear(back);
            int d = Theme.S(10);
            var box = new Rectangle(0, (Height - d) / 2, d, d);
            using (var b = new SolidBrush(color)) g.FillRectangle(b, box);
            if (outline)
                using (var p = new Pen(Theme.Ink, Math.Max(1.5f, Theme.Scale * 1.5f)))
                    g.DrawRectangle(p, box.X + 1, box.Y + 1, box.Width - 2, box.Height - 2);
            var t = TextRenderer.MeasureText(text, Theme.Small, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, text, Theme.Small, new Point(Theme.S(16), (Height - t.Height) / 2), Theme.Muted, back,
                                  TextFormatFlags.NoPadding);
        }
    }

    /// <summary>How long each chosen object took the last time, as bars, and the total: what to expect from the session.</summary>
    sealed class ForecastView : Control
    {
        public string Source = "";
        public List<(string Name, double? Seconds)> Rows = new List<(string, double?)>();
        public double? Total;   // less than the sum when the Edge made them together

        public ForecastView()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw, true);
            BackColor = Theme.Sheet;
        }

        static string Seconds(double s) => s < 100 ? s.ToString("0.0", It) + " s" : Format.Duration(TimeSpan.FromSeconds(s)).Replace('.', ',');

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.Clear(Theme.Sheet);
            int y = Theme.S(10);
            var head = TextRenderer.MeasureText("Previsione", Theme.Name, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, "Previsione", Theme.Name, new Point(0, y), Theme.Ink, Theme.Sheet, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, Source, Theme.Small, new Point(head.Width + Theme.S(10), y + head.Height - Theme.LineHeight(Theme.Small) - Theme.S(1)),
                                  Theme.Muted, Theme.Sheet, TextFormatFlags.NoPadding);
            y += head.Height + Theme.S(10);
            if (Rows.Count == 0) return;
            int tall = Theme.S(24), totalHeight = Theme.S(34);
            int columns = y + Rows.Count * tall + totalHeight <= Height ? 1 : 2;
            int perColumn = (Rows.Count + columns - 1) / columns;
            int rowHeight = Math.Max(Theme.S(17), Math.Min(tall, (Height - y - totalHeight) / perColumn));  // closer with every option open
            bool fit = y + perColumn * rowHeight + totalHeight <= Height;  // else the total alone, never some of the objects
            int gap = Theme.S(24), columnWidth = (Width - gap * (columns - 1)) / columns;
            double max = Rows.Max(r => r.Seconds ?? 0);
            var nameWidth = Math.Min(Theme.S(120), columnWidth / 3);
            string Value(double? s) => s is double v ? Seconds(v) : "–";
            var valueWidth = Rows.Select(r => Value(r.Seconds)).Append("000,0 s")  // "2:08 min" is wider: it was cut to "2:08 ..."
                .Max(t => TextRenderer.MeasureText(t, Theme.Strong, Size.Empty, TextFormatFlags.NoPadding).Width);
            for (int i = 0; fit && i < Rows.Count; i++)
            {
                int column = i / perColumn, row = i % perColumn;
                int x = column * (columnWidth + gap), top = y + row * rowHeight;
                var (name, seconds) = Rows[i];
                var middle = TextFormatFlags.NoPadding | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis;
                TextRenderer.DrawText(g, name, Theme.Ui, new Rectangle(x, top, nameWidth, rowHeight), Theme.Ink, Theme.Sheet, middle);
                var bar = new Rectangle(x + nameWidth + Theme.S(8), top + (rowHeight - Theme.S(5)) / 2,
                                        Math.Max(0, columnWidth - nameWidth - valueWidth - Theme.S(16)), Theme.S(5));
                using (var track = new SolidBrush(Theme.Track)) g.FillRectangle(track, bar);
                if (seconds is double s && max > 0)
                    using (var ink = new SolidBrush(Theme.MeshInk))
                        g.FillRectangle(ink, new Rectangle(bar.X, bar.Y, (int)Math.Round(bar.Width * s / max), bar.Height));
                TextRenderer.DrawText(g, Value(seconds), Theme.Strong,
                                      new Rectangle(x + columnWidth - valueWidth, top, valueWidth, rowHeight),
                                      seconds.HasValue ? Theme.Ink : Theme.Faint, Theme.Sheet, middle | TextFormatFlags.Right);
            }
            var known = Rows.Where(r => r.Seconds.HasValue).ToList();
            if (known.Count == 0) return;
            int totalTop = fit ? y + perColumn * rowHeight + Theme.S(6) : y;
            using (var rule = new Pen(Theme.RuleSoft)) g.DrawLine(rule, 0, totalTop, Width, totalTop);
            var total = Total ?? known.Sum(r => r.Seconds.Value);
            var label = known.Count == Rows.Count ? "in tutto" : $"in tutto, {known.Count} di {Rows.Count}";
            TextRenderer.DrawText(g, label, Theme.Ui, new Point(0, totalTop + Theme.S(8)), Theme.Muted, Theme.Sheet, TextFormatFlags.NoPadding);
            var text = Seconds(total);
            var size = TextRenderer.MeasureText(text, Theme.Medium, Size.Empty, TextFormatFlags.NoPadding);
            TextRenderer.DrawText(g, text, Theme.Medium, new Point(Width - size.Width, totalTop + Theme.S(5)), Theme.Ink, Theme.Sheet,
                                  TextFormatFlags.NoPadding);
        }
    }
}
