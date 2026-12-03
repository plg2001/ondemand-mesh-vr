// The results of the measured sessions (benchmarks\results\quest): list, summary.md preview, regenerate. The list can be
// filtered by model, where the meshes were generated (headset, Edge over Wi-Fi or USB), objects and day, from what each
// session.json says (server options or the model on the headset).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace EdgeControl;

sealed class ResultsPage : Page
{
    public override string NavText => "Risultati";

    /// <summary>What a session folder holds, read once: when, where the meshes came from, which model, which objects.</summary>
    sealed class Session
    {
        public string Dir;
        public DateTime? When;
        public string Where = "";        // device | wifi | usb | "" (unknown)
        public string Model = "unknown"; // meshpad | meshinpainting | meshanything | fastmesh | treemeshgpt | classical | mock | other | unknown
        public string Detail = "";       // the list's Modello column
        public string Objects = "tutti"; // "tutti", or the objects it was limited to
        public bool HasSummary;
    }

    static readonly (string Key, string Text)[] ModelNames =
    {
        ("meshpad", "MeshPad"), ("meshinpainting", "MeshInPainting"), ("meshanything", "MeshAnything V2"), ("fastmesh", "FastMesh"), ("treemeshgpt", "TreeMeshGPT"),
        ("classical", "metodi classici"), ("mock", "finto (mock)"), ("other", "server su un altro PC"), ("unknown", "non registrato"),
    };
    static readonly (string Key, string Text)[] WhereNames =
        { ("device", "sul visore"), ("wifi", "Edge, Wi-Fi"), ("usb", "Edge, cavo USB") };

    SmoothListView list;
    RichTextBox preview;
    FlatButton btnFolder, btnSummary, btnRegenerate, btnPull, btnDelete;
    ComboBox cbModel, cbWhere, cbObjects, cbDay;
    Label lblCount;
    List<Session> sessions = new List<Session>();
    bool loaded, filling;

    public ResultsPage(MainForm app) : base(app) => Build();

    void Build()
    {
        cbModel = Make.Combo(150);
        cbWhere = Make.Combo(116);
        cbObjects = Make.Combo(116);
        cbDay = Make.Combo(100);
        lblCount = Make.Inline("", Theme.Muted);
        foreach (var combo in new[] { cbModel, cbWhere, cbObjects, cbDay })
            combo.SelectedIndexChanged += (s, e) =>
            {
                if (filling) return;
                SaveFilters();
                Fill(Selected);
            };
        var filters = Make.Row(Make.Inline("Modello", Theme.Muted), cbModel, Make.Inline("Dove", Theme.Muted), cbWhere,
                               Make.Inline("Oggetti", Theme.Muted), cbObjects, Make.Inline("Giorno", Theme.Muted), cbDay, lblCount);
        filters.Margin = new Padding(0, 0, 0, Theme.S(8));

        list = new SmoothListView { Dock = DockStyle.Fill, CheckBoxes = true };  // the boxes choose what «Cancella» deletes
        foreach (var (title, width) in new[] { ("Data", 112), ("Dove", 82), ("Modello", 172), ("Oggetti", 80), ("Riassunto", 62) })
            list.Columns.Add(title, Theme.S(width));
        list.SelectedIndexChanged += (s, e) => ShowSelected();
        list.ItemChecked += (s, e) => { if (!filling) UpdateDelete(); };
        list.DoubleClick += (s, e) => { if (Selected != null) Shell.Open(Selected); };
        // the preview is a text box with a white margin of its own, inside the same thin frame as the list
        preview = new RichTextBox
        {
            Dock = DockStyle.Fill, ReadOnly = true, BorderStyle = BorderStyle.None, BackColor = Theme.Sheet, Font = Theme.Mono,
            WordWrap = false, DetectUrls = false, ScrollBars = RichTextBoxScrollBars.Both,
        };
        var previewHost = new Panel { BackColor = Theme.Sheet, Padding = Theme.P(10, 8, 0, 0) };
        previewHost.Controls.Add(preview);
        var listFrame = Make.Framed(list);
        listFrame.Margin = Theme.P(0, 0, 12, 0);
        var previewFrame = Make.Framed(previewHost);
        previewFrame.Margin = Theme.P(0, 0, 10, 0);
        var body = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1, BackColor = Color.Transparent, Margin = Padding.Empty };
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, Theme.S(540)));
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        body.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        body.Controls.Add(listFrame, 0, 0);
        body.Controls.Add(previewFrame, 1, 0);

        btnFolder = new FlatButton("Apri la cartella");
        btnSummary = new FlatButton("Apri summary.md");
        btnRegenerate = new FlatButton("Rigenera il riassunto");
        btnPull = new FlatButton("Copia i CSV dal visore");
        var btnAll = new FlatButton("Tutte le sessioni", Look.Link);
        var btnReload = new FlatButton("Aggiorna");
        btnDelete = new FlatButton("Cancella");
        btnDelete.Click += (s, e) => DeleteChecked();
        btnFolder.Click += (s, e) => { if (Selected != null) Shell.Open(Selected); };
        btnSummary.Click += (s, e) => { if (Selected != null) Shell.Open(Path.Combine(Selected, "summary.md")); };
        btnRegenerate.Click += (s, e) => Regenerate();
        btnPull.Click += (s, e) => HeadsetPage.Pull(App);
        btnAll.Click += (s, e) =>
        {
            Directory.CreateDirectory(App.Repo.QuestResults);
            Shell.Open(App.Repo.QuestResults);
        };
        btnReload.Click += (s, e) => Reload(Selected);
        // what acts on the selected session, then what does not
        btnRegenerate.Margin = new Padding(0, 0, Theme.S(24), Theme.S(6));
        btnPull.Margin = new Padding(0, 0, Theme.S(24), Theme.S(6));
        var actions = Make.Row(btnFolder, btnSummary, btnRegenerate, btnDelete, btnPull, btnReload, btnAll);
        actions.Margin = new Padding(0, Theme.S(10), 0, 0);

        var root = Make.Column(
            (filters, 0),
            (body, 100),
            (actions, 0));
        Install(root, 900, 280);
    }

    string Selected => list.SelectedItems.Count > 0 ? list.SelectedItems[0].Tag as string : null;

    public override void Showing()
    {
        if (!loaded) Reload();
    }

    /// <summary>Reads the folders again; selects the given one (or keeps the selection). A session asked for by name
    /// that the filters would hide (the one just measured) clears them.</summary>
    public void Reload(string select = null)
    {
        loaded = true;
        select ??= Selected;
        // the objects' names: today's scene, and the point-cloud scene before 18 November (archived)
        var labels = new Dictionary<string, string>
        {
            ["sphere_01"] = "sfera", ["bunny_01"] = "coniglio", ["cat_01"] = "gatto", ["puppet_01"] = "pupazzo",
            ["wand_01"] = "bacchetta",
        };
        foreach (var o in App.Repo.SceneObjects().Where(o => o.Label.Length > 0)) labels[o.Id] = o.Label;
        sessions = (Directory.Exists(App.Repo.QuestResults)
                ? Directory.GetDirectories(App.Repo.QuestResults).OrderByDescending(Path.GetFileName, StringComparer.Ordinal)
                : Enumerable.Empty<string>())
            .Select(d => Read(d, labels)).ToList();
        FillFilters();
        var wanted = select != null ? sessions.FirstOrDefault(s => s.Dir.Equals(select, StringComparison.OrdinalIgnoreCase)) : null;
        if (wanted != null && !Passes(wanted))
        {
            filling = true;
            foreach (var combo in new[] { cbModel, cbWhere, cbObjects, cbDay }) combo.SelectedIndex = 0;
            filling = false;
            SaveFilters();
        }
        Fill(select);
        App.SessionsChanged();
    }

    /// <summary>The list: the sessions that pass the filters, newest first.</summary>
    void Fill(string select)
    {
        var checkedDirs = new HashSet<string>(Checked, StringComparer.OrdinalIgnoreCase);
        var shown = sessions.Where(Passes).ToList();
        filling = true;
        list.BeginUpdate();
        try
        {
            list.Items.Clear();
            foreach (var s in shown)
            {
                var item = new ListViewItem(new[]
                {
                    s.When?.ToString("dd/MM/yyyy HH:mm") ?? Path.GetFileName(s.Dir),
                    WhereNames.FirstOrDefault(w => w.Key == s.Where).Text ?? "–",
                    s.Detail, s.Objects, s.HasSummary ? "sì" : "–",
                })
                {
                    Tag = s.Dir, ToolTipText = s.Dir, Checked = checkedDirs.Contains(s.Dir),
                };
                list.Items.Add(item);
                if (select != null && s.Dir.Equals(select, StringComparison.OrdinalIgnoreCase)) item.Selected = true;
            }
            if (list.SelectedItems.Count == 0 && list.Items.Count > 0) list.Items[0].Selected = true;
        }
        finally
        {
            list.EndUpdate();
            filling = false;
        }
        lblCount.Text = shown.Count == sessions.Count ? $"{sessions.Count} sessioni" : $"{shown.Count} di {sessions.Count} sessioni";
        if (list.SelectedItems.Count > 0) list.SelectedItems[0].EnsureVisible();
        ShowSelected();
        UpdateDelete();
    }

    static string Value(ComboBox combo) => combo.SelectedItem is Choice c ? c.Value : "";

    bool Passes(Session s) =>
        (Value(cbModel) == "" || s.Model == Value(cbModel)) &&
        (Value(cbWhere) == "" || s.Where == Value(cbWhere)) &&
        (Value(cbObjects) == "" || s.Objects == Value(cbObjects)) &&
        (Value(cbDay) == "" || s.When?.ToString("yyyy-MM-dd") == Value(cbDay));

    /// <summary>Each menu offers only what the sessions have; the choice is kept (and remembered between runs).</summary>
    void FillFilters()
    {
        var st = App.Settings;
        filling = true;
        void Set(ComboBox combo, string all, IEnumerable<Choice> choices, string remembered)
        {
            var keep = combo.Items.Count > 0 ? Value(combo) : remembered;
            combo.Items.Clear();
            combo.Items.Add(new Choice("", all));
            foreach (var c in choices) combo.Items.Add(c);
            var index = combo.Items.Cast<Choice>().ToList().FindIndex(c => c.Value == keep);
            combo.SelectedIndex = Math.Max(0, index);
        }
        var models = new HashSet<string>(sessions.Select(s => s.Model));
        Set(cbModel, "tutti", ModelNames.Where(m => models.Contains(m.Key)).Select(m => new Choice(m.Key, m.Text)),
            st.Get("res_model"));
        var wheres = new HashSet<string>(sessions.Select(s => s.Where));
        Set(cbWhere, "ovunque", WhereNames.Where(w => wheres.Contains(w.Key)).Select(w => new Choice(w.Key, w.Text)),
            st.Get("res_where"));
        var objects = sessions.Select(s => s.Objects).Distinct().OrderBy(o => o == "tutti" ? "" : o, StringComparer.CurrentCulture);
        Set(cbObjects, "qualsiasi", objects.Select(o => new Choice(o, o == "tutti" ? "tutti gli oggetti" : "solo " + o)),
            st.Get("res_objects"));
        var days = sessions.Where(s => s.When != null).Select(s => s.When.Value.Date).Distinct().OrderByDescending(d => d);
        Set(cbDay, "qualsiasi", days.Select(d => new Choice(d.ToString("yyyy-MM-dd"), d.ToString("dd/MM/yyyy"))),
            st.Get("res_day"));
        filling = false;
    }

    void SaveFilters()
    {
        var st = App.Settings;
        st.Set("res_model", Value(cbModel));
        st.Set("res_where", Value(cbWhere));
        st.Set("res_objects", Value(cbObjects));
        st.Set("res_day", Value(cbDay));
        st.Save();
    }

    List<string> Checked => list.CheckedItems.Cast<ListViewItem>().Select(i => (string)i.Tag).ToList();

    void UpdateDelete()
    {
        int n = list.CheckedItems.Count;
        btnDelete.Text = n > 0 ? $"Cancella ({n})" : "Cancella";
        btnDelete.Enabled = n > 0 && !App.IsRunning(ConsoleKind.Session);  // the running session's folder is in the list
    }

    /// <summary>Moves the checked session folders to the Recycle Bin, after a confirmation.</summary>
    void DeleteChecked()
    {
        var dirs = Checked;
        if (dirs.Count == 0 || App.IsRunning(ConsoleKind.Session)) return;
        var names = string.Join("\n", dirs.Take(12).Select(d => "  " + Path.GetFileName(d))) +
                    (dirs.Count > 12 ? $"\n  … e altre {dirs.Count - 12}" : "");
        if (MessageBox.Show(App, $"Cancellare {(dirs.Count == 1 ? "questa sessione" : $"queste {dirs.Count} sessioni")}?\n\n{names}\n\n" +
                                 "Le cartelle vanno nel Cestino di Windows.",
                            "EdgeControl", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
            return;
        var root = Path.GetFullPath(App.Repo.QuestResults).TrimEnd('\\') + "\\";
        var failed = new List<string>();
        foreach (var dir in dirs)
        {
            try
            {
                if (!Path.GetFullPath(dir).StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;  // only session folders
                Microsoft.VisualBasic.FileIO.FileSystem.DeleteDirectory(dir, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs,
                                                                        Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin);
            }
            catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException || ex is OperationCanceledException)
            {
                failed.Add($"{Path.GetFileName(dir)}: {ex.Message}");
            }
        }
        App.Log($"Risultati: {dirs.Count - failed.Count} sessioni nel Cestino" + (failed.Count > 0 ? $", {failed.Count} non cancellate" : ""));
        Reload();
        if (failed.Count > 0)
            MessageBox.Show(App, "Non cancellate:\n\n" + string.Join("\n", failed), "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    static string ModelText(string key) => ModelNames.FirstOrDefault(m => m.Key == key).Text ?? key;

    /// <summary>A session folder: its time from the name, the rest from session.json (the server's options, or the model on
    /// the headset); folders without it (the first sessions) only tell the link by their name.</summary>
    static Session Read(string dir, Dictionary<string, string> labels)
    {
        var name = Path.GetFileName(dir);
        var s = new Session { Dir = dir, HasSummary = File.Exists(Path.Combine(dir, "summary.md")) };
        if (DateTime.TryParseExact(name.Length >= 15 ? name.Substring(0, 15) : name, "yyyyMMdd_HHmmss",
                                   CultureInfo.InvariantCulture, DateTimeStyles.None, out var t))
            s.When = t;
        s.Where = name.EndsWith("_wifi") ? "wifi" : name.EndsWith("_usb") ? "usb" : name.EndsWith("_device") ? "device" : "";
        string ObjectsOf(IEnumerable<string> ids)
        {
            var list = ids.Select(i => i.Trim()).Where(i => i.Length > 0).ToList();
            return list.Count == 0 ? "tutti" : string.Join(", ", list.Select(i => labels.TryGetValue(i, out var l) ? l : i));
        }
        var path = Path.Combine(dir, "session.json");
        var json = File.Exists(path) ? Json.Parse(File.ReadAllText(path)) : null;
        if (json == null)
        {
            s.Detail = "solo CSV del visore";
            return s;
        }
        var link = Json.Str(json, "link");
        if (!string.IsNullOrEmpty(link)) s.Where = link;
        if (json.TryGetValue("ondevice", out var od) && od is Dictionary<string, object> device)
        {
            s.Model = Json.Str(device, "model") ?? "unknown";
            s.Detail = $"{ModelText(s.Model)}, {Json.Str(device, "backend")?.ToUpperInvariant()} {Json.Str(device, "precision")}" +
                       (Json.Str(device, "encoder") == "pc" ? ", token dal PC" : "") +
                       (s.Model == "meshpad" && Json.Str(device, "speculator") == "False" ? ", senza speculatore" : "");
            s.Objects = ObjectsOf(device.TryGetValue("objects", out var o) && o is object[] ids
                                      ? ids.Select(x => Convert.ToString(x, CultureInfo.InvariantCulture)) : new string[0]);
            return s;
        }
        var args = Json.Str(json, "server_args") ?? "";
        if (args.Contains("another PC"))
        {
            s.Model = "other";
            s.Detail = ModelText("other");
            return s;
        }
        var parts = Cmd.Split(args);
        string Option(string option)
        {
            int i = parts.IndexOf(option);
            return i >= 0 && i + 1 < parts.Count ? parts[i + 1] : null;
        }
        var backend = Option("--backend") ?? "mock";
        if (backend == "model")
        {
            s.Model = Option("--model") ?? "unknown";
            s.Detail = ModelText(s.Model) + (Option("--batch") is string n ? $", insieme fino a {n}" : "") +
                       (Option("--device") == "cpu" ? ", server su CPU" : "");
        }
        else if (backend == "classical")
        {
            s.Model = "classical";
            s.Detail = "classico: " + (Option("--method") ?? "ball_pivoting");
        }
        else
        {
            s.Model = "mock";
            s.Detail = "finto, " + (Option("--mock-delay-s") ?? "0") + " s";
        }
        s.Objects = ObjectsOf((Option("--objects") ?? "").Split(','));
        return s;
    }

    void ShowSelected()
    {
        var dir = Selected;
        btnFolder.Enabled = dir != null;
        var summary = dir == null ? null : Path.Combine(dir, "summary.md");
        btnSummary.Enabled = summary != null && File.Exists(summary);
        btnRegenerate.Enabled = dir != null && !App.IsRunning(ConsoleKind.Commands);
        preview.Clear();
        if (dir == null) return;
        if (!File.Exists(summary))
        {
            preview.Text = "Nessun summary.md.\n\n" +
                           string.Join("\n", Directory.GetFileSystemEntries(dir).Select(Path.GetFileName));
            return;
        }
        // a light rendering of the markdown: headings in bold, the rest as it is (tables stay aligned)
        foreach (var line in File.ReadAllLines(summary))
        {
            var heading = line.StartsWith("#");
            preview.SelectionFont = heading ? Theme.MonoBold : Theme.Mono;
            preview.SelectionColor = Theme.Ink;
            preview.AppendText(line.Replace("**", "") + "\n");
        }
        preview.Select(0, 0);
        preview.ScrollToCaret();
    }

    void Regenerate()
    {
        var dir = Selected;
        if (dir == null) return;
        App.RunPython(ConsoleKind.Commands, "Riassunto della sessione", new[] { "-m", "benchmarks.quest_report", dir },
                      done => Reload(dir));
    }

    public override void StatusChanged()
    {
        btnRegenerate.Enabled = Selected != null && !App.IsRunning(ConsoleKind.Commands);
        btnPull.Enabled = App.Headset.State == "device" && !App.IsRunning(ConsoleKind.Commands);
        UpdateDelete();
    }
}
