// What a session is set to, for both places the model can run, and the command lines that start it: moved here from
// the old Server and Modello sul visore pages, with the same keys in EdgeControl.ini (server: link, backend, model…;
// headset: od_*), so the choices made before the new page are kept.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace EdgeControl;

sealed class SessionSettings
{
    public string Where = "headset";                    // "edge" | "headset"
    public string Label = "";                           // a name for the measure (quest.py session --label)

    // the model on the headset (quest.py ondevice push / session device)
    public string HeadsetModel = "meshpad", Backend = "gpu", EncoderOn = "gpu", Precision = "fp16", Encoder = "start";
    public bool Speculator = true, AllObjects = true;
    /// <summary>MeshPad and MeshInPainting, from the sketches: the ones with our own GPU kernels (GpuDecoder, GpuEncoder).</summary>
    public bool FromSketches => HeadsetModel == "meshpad" || HeadsetModel == "meshinpainting";
    public bool OwnKernels => FromSketches && Backend == "gpu";

    /// <summary>The model key: another model goes where it runs best, the same one stays where the user put it.</summary>
    public void ChooseHeadsetModel(string model)
    {
        if (model == HeadsetModel) return;
        HeadsetModel = model;
        RunWhereBest();
    }

    /// <summary>Where the model just chosen runs best on the headset (Quest 2, December 2026), as OnDeviceSettings.Choose
    /// in the app: the GPU with our own kernels, the CPU with Sentis'.</summary>
    public void RunWhereBest()
    {
        RunOn(FromSketches ? "gpu" : "cpu");
        EncoderOn = Backend;
    }

    /// <summary>The decoder there, its weights as they are faster (our kernels only keep fp16).</summary>
    public void RunOn(string backend)
    {
        Backend = backend;
        Precision = OwnKernels ? "fp16" : "fp32";
        if (!FromSketches) EncoderOn = backend;  // the encoder has a key of its own only with the sketches
    }

    public decimal HeadsetBudget = 300, HeadsetTokens = 4000;
    public List<string> HeadsetObjects = new List<string>();   // empty = all

    // the edge server (python -m edge.server, quest.py session usb|wifi)
    public string Link = "sim", EdgeBackend = "mock", EdgeModel = "meshanything", Variant = "", Method = "ball_pivoting";
    public string Device = "auto", EdgePrecision = "auto", Extra = "";
    public decimal Port = 8000, EdgeBudget = 300, EdgeTokens = 0, Faces = 1000, MockDelay = 2;
    public bool FacesOn, Quality = true, SaveMeshes, Advanced;
    decimal padBatch = 3, mipBatch = 8, mavBatch = 8;
    decimal mipBatchRemote = 32;  // on the other PC: with 32 objects its GPU serves the most headsets (README 9.3h)
    bool padBatchOn, mipBatchOn = true, mavBatchOn = true;
    public List<string> EdgeObjects = new List<string>();

    /// <summary>The Edge on another PC, reached with SSH (python -m edge.remote): «user@host:/folder of the repository».
    /// This PC relays it, so the link with the headset and everything else stay the same. One choice for the Edge that makes
    /// the meshes and for the one that only encodes (Splitting): the weights may be on that PC alone.</summary>
    public bool RemoteOn;
    public string RemoteHost = "";
    public bool Remote => UsesServer && RemoteOn;
    public bool RemoteHostValid => System.Text.RegularExpressions.Regex.IsMatch(RemoteHost.Trim(), @"^[^\s:@-][^\s:@]*@[^\s:@]+:\S.*$");

    public bool OnHeadset => Where == "headset";
    public string Model => OnHeadset ? HeadsetModel : EdgeBackend == "model" ? EdgeModel : EdgeBackend;
    public List<string> Objects => OnHeadset ? HeadsetObjects : EdgeObjects;

    /// <summary>Models whose server generates the objects in view together (--batch N): MeshPad, MeshAnything V2, and
    /// MeshInPainting's pass engine, which runs spec_long only.</summary>
    public bool CanBatch => EdgeBackend == "model" &&
                            (EdgeModel == "meshpad" || EdgeModel == "meshanything" || EdgeModel == "meshinpainting" && Variant != "ss_ctrl");

    /// <summary>«Insieme», each model with its own: for MeshInPainting and MeshAnything V2 it is the normal server (8 objects
    /// together), for MeshPad a choice. MeshInPainting's number is also each PC's own.</summary>
    public bool BatchOn
    {
        get => EdgeModel == "meshinpainting" ? mipBatchOn : EdgeModel == "meshanything" ? mavBatchOn : padBatchOn;
        set
        {
            if (EdgeModel == "meshinpainting") mipBatchOn = value;
            else if (EdgeModel == "meshanything") mavBatchOn = value;
            else padBatchOn = value;
        }
    }

    public decimal Batch
    {
        get => EdgeModel == "meshinpainting" ? (RemoteOn ? mipBatchRemote : mipBatch) : EdgeModel == "meshanything" ? mavBatch : padBatch;
        set
        {
            if (EdgeModel == "meshinpainting" && RemoteOn) mipBatchRemote = value;
            else if (EdgeModel == "meshinpainting") mipBatch = value;
            else if (EdgeModel == "meshanything") mavBatch = value;
            else padBatch = value;
        }
    }

    public bool Batching => CanBatch && BatchOn;

    /// <summary>With more objects than a pass carries, who arrives has its first piece at once, in the place of another
    /// (mesh_wrappers/turns.py). Off (--no-turns) = the rule before 28 December, for the session being prepared: never saved.</summary>
    public bool Turns = true;
    public bool CanTakeTurns => Batching && EdgeModel == "meshinpainting";

    /// <summary>The models whose server gives the headset its encodings (quest.py RESERVE_MODELS): those from sketches.</summary>
    static bool Encodes(string model) => model == "meshinpainting" || model == "meshpad";

    /// <summary>The headset can go on by itself when the edge is lost (quest.py session --reserve): with the server that
    /// generates together, which also gives its encodings.</summary>
    public bool CanReserve => Batching && Encodes(EdgeModel);
    bool mipReserveOn = true, padReserveOn = true;
    public bool ReserveOn
    {
        get => EdgeModel == "meshpad" ? padReserveOn : mipReserveOn;
        set
        {
            if (EdgeModel == "meshpad") padReserveOn = value;
            else mipReserveOn = value;
        }
    }

    /// <summary>With the reserve: an object that waits for its turn on a full Edge is made by the headset meanwhile (--help-from-headset).</summary>
    public bool HelpOn = true;
    public bool CanHelp => CanTakeTurns && Turns && CanReserve && ReserveOn;

    /// <summary>The model on the headset with its encoder on the Edge (quest.py session usb|wifi --split): the Edge only
    /// encodes the sketches and the headset generates every mesh.</summary>
    public bool SplitOn;
    public bool CanSplit => OnHeadset && Encodes(HeadsetModel);
    public bool Splitting => CanSplit && SplitOn;

    /// <summary>The session starts a server, on this PC or on the other one (Remote).</summary>
    public bool UsesServer => !OnHeadset || Splitting;

    /// <summary>The headset's link with the Edge in a session: not the simulator.</summary>
    public string SessionLink => Link == "usb" ? "usb" : "wifi";

    /// <summary>Where the meshes are made, for the forecast: «edge», «remote» (the Edge on another PC), «headset», or
    /// «split».</summary>
    public string MadeBy => Splitting ? "split" : Remote ? "remote" : Where;

    /// <summary>The server killed some seconds after the first object is asked for, to see the headset go on. Only for the
    /// session being prepared: never saved.</summary>
    public bool EdgeOffOn;
    public decimal EdgeOffAfter = 10;

    /// <summary>Simulated headsets that share the Edge with the real one in a session (quest.py --simulated). Never saved: the
    /// next measures would be of a busy Edge without anyone having asked for it.</summary>
    public decimal Others;
    public bool CanHaveOthers => !OnHeadset && Link != "sim";

    static List<string> List(string csv) => (csv ?? "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries).ToList();

    /// <summary>A copy the page can keep changing without touching this one (what a session was started with).</summary>
    public SessionSettings Clone()
    {
        var c = (SessionSettings)MemberwiseClone();
        c.HeadsetObjects = new List<string>(HeadsetObjects);
        c.EdgeObjects = new List<string>(EdgeObjects);
        return c;
    }

    public void Load(Settings s)
    {
        Where = s.Get("session_where", "headset") == "edge" ? "edge" : "headset";
        Label = s.Get("session_label", "");
        HeadsetModel = s.Get("od_model", "meshpad");
        RunWhereBest();
        if (s.Get("od_decoder_on", "") is "cpu" or "gpu")
        {
            Backend = s.Get("od_decoder_on", Backend);
            EncoderOn = s.Get("od_encoder_on", "") is "cpu" or "gpu" ? s.Get("od_encoder_on", "") : Backend;
            Precision = OwnKernels ? "fp16" : s.Get("od_precision", Precision);
        }
        Encoder = s.Get("od_encoder", "start") == "demand" ? "demand" : "start";  // «sul PC» was removed on 15 Dec
        Speculator = s.GetBool("od_speculator", true);
        AllObjects = s.GetBool("od_all_objects", true);
        HeadsetBudget = s.GetDecimal("od_budget", 300);
        HeadsetTokens = s.GetDecimal("od_tokens", 4000);
        HeadsetObjects = s.Get("od_objects_mode", "all") == "only" ? List(s.Get("od_objects")) : new List<string>();

        Link = s.Get("link", "sim");
        EdgeBackend = s.Get("backend", "mock");
        MockDelay = s.GetDecimal("mock_delay", 2);
        EdgeModel = s.Get("model", "meshanything");
        Variant = s.Get("variant", "");
        EdgeBudget = s.GetDecimal("budget", 300);
        padBatchOn = s.GetBool("batch_on", false);
        padBatch = s.GetDecimal("batch", 3);
        mipBatchOn = s.GetBool("mip_batch_on", true);
        mipBatch = s.GetDecimal("mip_batch", 8);
        mipBatchRemote = s.GetDecimal("mip_batch_remote", 32);
        mavBatchOn = s.GetBool("mav_batch_on", true);
        mavBatch = s.GetDecimal("mav_batch", 8);
        mipReserveOn = s.GetBool("mip_reserve", true);
        padReserveOn = s.GetBool("pad_reserve", true);
        HelpOn = s.GetBool("mip_help", true);
        SplitOn = s.GetBool("od_split", false);
        Method = s.Get("method", "ball_pivoting");
        FacesOn = s.GetBool("faces_on", false);
        Faces = s.GetDecimal("faces", 1000);
        EdgeObjects = s.Get("objects_mode", "all") == "only" ? List(s.Get("objects")) : new List<string>();
        Port = s.GetDecimal("port", 8000);
        RemoteOn = s.GetBool("edge_remote", false);
        RemoteHost = s.Get("edge_remote_host", "");
        Device = s.Get("device", "auto");
        EdgePrecision = s.Get("precision", "auto");
        EdgeTokens = s.GetDecimal("tokens", 0);
        Quality = s.GetBool("quality", true);
        SaveMeshes = s.GetBool("save_meshes", false);
        Extra = s.Get("extra", "");
        Advanced = s.GetBool("advanced", false);
    }

    public void Save(Settings s)
    {
        s.Set("session_where", Where);
        s.Set("session_label", Label);
        s.Set("od_model", HeadsetModel);
        s.Set("od_decoder_on", Backend);
        s.Set("od_encoder_on", EncoderOn);
        s.Set("od_precision", Precision);
        s.Set("od_encoder", Encoder);
        s.Set("od_speculator", Speculator);
        s.Set("od_all_objects", AllObjects);
        s.Set("od_budget", HeadsetBudget);
        s.Set("od_tokens", HeadsetTokens);
        s.Set("od_objects_mode", HeadsetObjects.Count > 0 ? "only" : "all");
        s.Set("od_objects", string.Join(",", HeadsetObjects));

        s.Set("link", Link);
        s.Set("backend", EdgeBackend);
        s.Set("mock_delay", MockDelay);
        s.Set("model", EdgeModel);
        s.Set("variant", Variant);
        s.Set("budget", EdgeBudget);
        s.Set("batch_on", padBatchOn);
        s.Set("batch", padBatch);
        s.Set("mip_batch_on", mipBatchOn);
        s.Set("mip_batch", mipBatch);
        s.Set("mip_batch_remote", mipBatchRemote);
        s.Set("mav_batch_on", mavBatchOn);
        s.Set("mav_batch", mavBatch);
        s.Set("mip_reserve", mipReserveOn);
        s.Set("pad_reserve", padReserveOn);
        s.Set("mip_help", HelpOn);
        s.Set("od_split", SplitOn);
        s.Set("method", Method);
        s.Set("faces_on", FacesOn);
        s.Set("faces", Faces);
        s.Set("objects_mode", EdgeObjects.Count > 0 ? "only" : "all");
        s.Set("objects", string.Join(",", EdgeObjects));
        s.Set("port", Port);
        s.Set("edge_remote", RemoteOn);
        s.Set("edge_remote_host", RemoteHost);
        s.Set("device", Device);
        s.Set("precision", EdgePrecision);
        s.Set("tokens", EdgeTokens);
        s.Set("quality", Quality);
        s.Set("save_meshes", SaveMeshes);
        s.Set("extra", Extra);
        s.Set("advanced", Advanced);
        s.Save();
    }

    // ------------------------------------------------------------------ edge server
    /// <summary>Options for python -m edge.server (without --host / --port, which the launcher sets).</summary>
    public List<string> ServerArgs(bool forSession, string savedMeshes = null)
    {
        var a = new List<string>();
        if (EdgeBackend == "model")
        {
            a.AddRange(new[] { "--backend", "model", "--model", EdgeModel, "--time-budget-s", Cmd.Num(EdgeBudget) });
            if (Variant.Length > 0) a.AddRange(new[] { "--variant", Variant });
            if (Device != "auto") a.AddRange(new[] { "--device", Device });
            if (EdgePrecision != "auto") a.AddRange(new[] { "--precision", EdgePrecision });
            if (EdgeTokens > 0) a.AddRange(new[] { "--max-new-tokens", Cmd.Num(EdgeTokens) });
            if (Batching) a.AddRange(new[] { "--batch", Cmd.Num(Batch) });
            if (CanTakeTurns && !Turns) a.Add("--no-turns");
        }
        else if (EdgeBackend == "classical")
        {
            a.AddRange(new[] { "--backend", "classical", "--method", Method });
            if (FacesOn) a.AddRange(new[] { "--target-faces", Cmd.Num(Faces) });
        }
        else a.AddRange(new[] { "--backend", "mock", "--mock-delay-s", Cmd.Num(MockDelay) });
        if (EdgeObjects.Count > 0) a.AddRange(new[] { "--objects", string.Join(",", EdgeObjects) });
        if (!Quality) a.Add("--no-quality");
        if (SaveMeshes && !forSession && savedMeshes != null) a.AddRange(new[] { "--save-meshes", savedMeshes });  // a session saves its own
        a.AddRange(Cmd.Split(Extra));
        return a;
    }

    static string ServerArgsOption(List<string> args) => "--server-args=" + string.Join(" ", args.Select(Cmd.PosixQuote));

    string PortText => Port.ToString(CultureInfo.InvariantCulture);

    /// <summary>quest.py with the server's port and, when it runs on another PC, how to reach that one.</summary>
    List<string> Quest(params string[] command)
    {
        var a = new List<string> { @"tools\quest\quest.py", "--port", PortText };
        if (Remote) a.AddRange(new[] { "--edge-ssh", RemoteHost.Trim() });
        a.AddRange(command);
        return a;
    }

    /// <summary>The server alone: for the Unity simulator on this PC, or for the Quest (link set by quest.py).</summary>
    public (List<string> Args, string Title) ServerCommand(string savedMeshes)
    {
        if (Link != "wifi" && Link != "usb")
            return ((Remote ? new List<string> { "-m", "edge.remote", "--ssh", RemoteHost.Trim(), "--port", PortText }
                            : new List<string> { "-m", "edge.server", "--port", PortText }).Concat(ServerArgs(false, savedMeshes)).ToList(),
                    "Server per il simulatore");
        var a = Quest(Link, "--serve");
        a.Add(ServerArgsOption(ServerArgs(false, savedMeshes)));
        return (a, Link == "wifi" ? "Server per il Quest via Wi-Fi" : "Server per il Quest via cavo USB");
    }

    /// <summary>A measured session with the server (quest.py session usb|wifi).</summary>
    public List<string> EdgeSessionCommand()
    {
        if (Splitting) return SplitSessionCommand();
        var a = Quest("session", SessionLink, ServerArgsOption(ServerArgs(true)));
        if (CanReserve && ReserveOn) a.Add("--reserve");
        if (CanHelp && HelpOn) a.Add("--help-from-headset");
        if (CanReserve && EdgeOffOn) a.Add("--edge-off-after=" + Cmd.Num(EdgeOffAfter));
        if (CanHaveOthers && Others > 0) a.Add("--simulated=" + Cmd.Num(Others));
        if (Label.Trim().Length > 0) a.Add("--label=" + Label.Trim());
        return a;
    }

    /// <summary>The model on the headset, its encoder on the Edge: the headset's own options, and a server that encodes.</summary>
    List<string> SplitSessionCommand()
    {
        // --batch: the server that gives its encodings (it generates nothing here)
        var server = new List<string> { "--backend", "model", "--model", HeadsetModel, "--time-budget-s", Cmd.Num(HeadsetBudget),
                                        "--batch", HeadsetModel == "meshpad" ? "3" : "8" };
        if (HeadsetObjects.Count > 0) server.AddRange(new[] { "--objects", string.Join(",", HeadsetObjects) });
        var a = Quest("session", SessionLink, ServerArgsOption(server), "--split", "--backend", Backend, "--precision", Precision);
        a.AddRange(new[] { "--max-new-tokens", Cmd.Num(HeadsetTokens), "--time-budget-s", Cmd.Num(HeadsetBudget) });
        if (HeadsetModel == "meshpad" && !Speculator) a.Add("--no-speculator");
        if (AllObjects) a.Add("--all-objects");  // the headset makes every mesh: all of them, wherever it looks
        if (Label.Trim().Length > 0) a.Add("--label=" + Label.Trim());
        return a;
    }

    // ------------------------------------------------------------------ headset
    /// <summary>quest.py with the headset's options (ondevice push, session device: the same options).</summary>
    public List<string> DeviceCommand(params string[] command)
    {
        var a = new List<string> { @"tools\quest\quest.py" };
        a.AddRange(command);
        a.AddRange(new[] { "--model", HeadsetModel, "--backend", Backend });
        if (EncoderOn != Backend) a.AddRange(new[] { "--encoder-backend", EncoderOn });
        a.AddRange(new[] { "--precision", Precision, "--encoder", Encoder, "--max-new-tokens", Cmd.Num(HeadsetTokens), "--time-budget-s", Cmd.Num(HeadsetBudget), "--export" });
        if (HeadsetModel == "meshpad" && !Speculator) a.Add("--no-speculator");
        if (AllObjects) a.Add("--all-objects");
        if (HeadsetObjects.Count > 0) a.AddRange(new[] { "--objects", string.Join(",", HeadsetObjects) });
        // only a session is a measure; «ondevice push» has no label
        if (command.Length > 0 && command[0] == "session" && Label.Trim().Length > 0) a.Add("--label=" + Label.Trim());
        return a;
    }

    string alignedTo;

    /// <summary>Takes the headset's settings (its ondevice.json) when they are new; true when something changed.</summary>
    public bool AlignTo(string ondeviceJson)
    {
        if (string.IsNullOrEmpty(ondeviceJson) || ondeviceJson == alignedTo) return false;
        var j = Json.Parse(ondeviceJson);
        if (j == null) return false;
        alignedTo = ondeviceJson;
        string before = Snapshot();
        string Str(string key, string fallback) => Json.Str(j, key) ?? fallback;
        if (string.Equals(Json.Str(j, "reserve"), "true", StringComparison.OrdinalIgnoreCase)) return false;  // the edge's reserve
        bool Bool(string key, bool fallback) => j.ContainsKey(key) ? string.Equals(Json.Str(j, key), "true", StringComparison.OrdinalIgnoreCase) : fallback;
        HeadsetModel = Str("model", HeadsetModel);
        RunWhereBest();  // what the app does with "auto" (quest.py without --backend)
        if (Str("backend", "") is "cpu" or "gpu")
        {
            RunOn(Str("backend", Backend));
            EncoderOn = Backend;
        }
        if (Str("encoder_backend", "") is "cpu" or "gpu") EncoderOn = Str("encoder_backend", EncoderOn);
        if (!OwnKernels && Str("precision", "") is ("fp16" or "fp32")) Precision = Str("precision", Precision);
        Encoder = Str("encoder", Encoder) == "demand" ? "demand" : "start";
        Speculator = Bool("speculator", Speculator);
        AllObjects = Bool("all_objects", false);
        if (Json.Num(j, "time_budget_s") is double budget) HeadsetBudget = (decimal)budget;
        if (Json.Num(j, "max_new_tokens") is double tokens) HeadsetTokens = (decimal)tokens;
        HeadsetObjects = j.TryGetValue("objects", out var o) && o is object[] ids ? ids.Select(x => x.ToString()).ToList() : new List<string>();
        return Snapshot() != before;
    }

    /// <summary>What a session of the page starts (quest.py and its options).</summary>
    public List<string> SessionCommand() => UsesServer ? EdgeSessionCommand() : DeviceCommand("session", "device");

    string Snapshot() => string.Join("|", HeadsetModel, Backend, EncoderOn, Precision, Encoder, Speculator, AllObjects,
                                     HeadsetBudget, HeadsetTokens, string.Join(",", HeadsetObjects));
}
