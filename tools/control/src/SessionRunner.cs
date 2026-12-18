// The life of the server and of the measured sessions, without a form: the server alone (python -m edge.server, or
// quest.py wifi|usb --serve), a session with the server (quest.py session usb|wifi) or with the model on the headset
// (quest.py session device), its end (Enter: quest.py copies the results and writes the summary) or its discarding
// (the processes killed, its folder deleted). Moved here from the old Server page; the messages are the same.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Management;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace EdgeControl;

sealed class SessionRunner
{
    public enum Phase { Idle, ServerOnly, Running, Ending }

    readonly MainForm app;
    bool ending, discarding, listening;
    DateTime endAsked;

    public SessionRunner(MainForm app)
    {
        this.app = app;
        var saved = new SessionSettings();
        saved.Load(app.Settings);
        Port = (int)saved.Port;
        app.ConsoleOf(ConsoleKind.Session).Line += OnSessionLine;
        app.ConsoleOf(ConsoleKind.Session).Line += ForgetRefusedPassword;
        app.ConsoleOf(ConsoleKind.Server).Line += ForgetRefusedPassword;
    }

    /// <summary>Something started, ended or learnt its folder: the pages and the rail look again.</summary>
    public event Action Changed;

    public Phase State => app.IsRunning(ConsoleKind.Session) ? (ending ? Phase.Ending : Phase.Running)
                        : app.IsRunning(ConsoleKind.Server) ? Phase.ServerOnly : Phase.Idle;

    /// <summary>«Termina e salva» and «Annulla» can be pressed: while the session runs, and again when its saving takes
    /// longer than usual (an Enter that got lost, a headset that does not answer), or only closing the window would be left.</summary>
    public bool CanEnd => CanEndAfter(State, discarding, DateTime.Now - endAsked);

    internal const double SlowSavingSeconds = 20;

    internal static bool CanEndAfter(Phase state, bool discarding, TimeSpan asked) =>
        state == Phase.Running || (state == Phase.Ending && !discarding && asked.TotalSeconds > SlowSavingSeconds);

    /// <summary>«Termina e salva» can be pressed: as <see cref="CanEnd"/>, but only once quest.py waits for its Enter. Before,
    /// an Enter waits in the pipe and ends the session the moment it starts: on 15 Dec a second click on «Avvia sessione»
    /// (the same place as «Termina e salva») ended one 0.7 s after the app had been started.</summary>
    public bool CanSave => CanSaveAfter(State, discarding, DateTime.Now - endAsked, listening);

    internal static bool CanSaveAfter(Phase state, bool discarding, TimeSpan asked, bool listening) =>
        listening && CanEndAfter(state, discarding, asked);

    /// <summary>The line quest.py prints when it starts waiting for the Enter that ends the session.</summary>
    internal const string WaitsForEnter = "Press Enter here to end the session";

    /// <summary>The folder of the running session (quest.py prints it at the start), null before.</summary>
    public string SessionDir { get; private set; }

    /// <summary>The folder of the last session saved (quest.py prints it at the end).</summary>
    public string LastSessionDir { get; private set; }

    /// <summary>The running (or last) session is one of a model on the headset: no server.</summary>
    public bool DeviceSession { get; private set; }

    public DateTime Started { get; private set; }

    /// <summary>The server being started loads a generative model (it takes a while).</summary>
    public bool LoadsModel { get; private set; }

    /// <summary>The choices the running (or last) session or server was started with.</summary>
    public SessionSettings Current { get; private set; }

    /// <summary>The app's fps quest.py printed last ("app fps 72"), empty before.</summary>
    public string Fps { get; private set; } = "";

    /// <summary>The port of the server: the one chosen, or the one of the server started.</summary>
    public int Port { get; private set; }

    public string BaseUrl => $"http://127.0.0.1:{Port}";

    /// <summary>The port chosen on the page; while nothing runs the monitor follows it.</summary>
    public void UsePort(int port)
    {
        Port = port;
        if (!app.IsRunning(ConsoleKind.Server) && !app.IsRunning(ConsoleKind.Session)) app.Monitors.BaseUrl = BaseUrl;
    }

    /// <summary>While a session runs: elapsed time, the app's fps, the requests (with the server).</summary>
    public string Text
    {
        get
        {
            if (!app.IsRunning(ConsoleKind.Session)) return "";
            if (ending) return "salvataggio…";
            var task = app.TaskOf(ConsoleKind.Session);
            var rows = app.Requests.Count(r => r.Epoch >= ToEpoch(Started) - 2);
            return Format.Duration(task.Elapsed) + (Fps.Length > 0 ? $", {Fps} fps" : "") +
                   (DeviceSession ? ", sul visore" : $", {Format.Count(rows, "richiesta", "richieste")}");
        }
    }

    static double ToEpoch(DateTime local) => (local.ToUniversalTime() - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds;

    void Info(string text) => MessageBox.Show(app, text, "EdgeControl", MessageBoxButtons.OK, MessageBoxIcon.Information);

    void OnChanged() => Changed?.Invoke();

    // ------------------------------------------------------------------ the Edge on another PC
    string password, passwordOf;  // typed once, kept in memory only while the window is open

    /// <summary>What edge.remote needs to reach the other PC: the password, asked the first time. False = not started.</summary>
    bool RemoteReady(SessionSettings s, out Dictionary<string, string> environment)
    {
        environment = null;
        if (!s.Remote) return true;
        if (!s.RemoteHostValid)
        {
            Info("Scrivi il PC remoto così: utente@indirizzo:/cartella/ondemand-mesh-vr");
            return false;
        }
        var host = s.RemoteHost.Trim();
        var target = host.Substring(0, host.IndexOf(':'));
        if (password == null || passwordOf != target)
        {
            var typed = PasswordDialog.Ask(app, target);
            if (typed == null) return false;
            password = typed;
            passwordOf = target;
        }
        environment = new Dictionary<string, string> { ["EDGE_SSH_PASSWORD"] = password };
        return true;
    }

    internal static bool RefusesPassword(string line) =>
        line.Contains("Permission denied (") || line.StartsWith("[remote] docker cannot be used");

    void ForgetRefusedPassword(string line)
    {
        if (RefusesPassword(line)) password = null;
    }

    // ------------------------------------------------------------------ the server alone
    public async Task StartServer(SessionSettings s)
    {
        if (app.IsRunning(ConsoleKind.Server) || app.IsRunning(ConsoleKind.Session)) return;
        if (s.Link == "usb" && app.Headset.State != "device")
        {
            Info("Per il collegamento via cavo il visore deve essere collegato con il cavo USB e autorizzato " +
                 "(nel visore: «Consenti debug USB»).");
            return;
        }
        if (!RemoteReady(s, out var environment)) return;
        Port = (int)s.Port;
        app.Monitors.BaseUrl = BaseUrl;
        if (app.Server.Up || Native.ListeningPid(Port) != 0)
        {
            if (!await StopOutsideServer("Prima di avviarne uno nuovo va fermato quello già acceso.", true)) return;
        }
        var (args, title) = s.ServerCommand(Repo.SavedMeshes);
        LoadsModel = s.EdgeBackend == "model";
        Current = s.Clone();
        app.RunPython(ConsoleKind.Server, title, args, null, environment);
        OnChanged();
    }

    public async Task StopServer()
    {
        if (app.IsRunning(ConsoleKind.Server))
        {
            app.Stop(ConsoleKind.Server);
            return;
        }
        if (app.IsRunning(ConsoleKind.Session))
        {
            Info("Il server fa parte della sessione di misura: per fermarlo usa «Termina e salva».");
            return;
        }
        if (app.Server.Up) await StopOutsideServer("Fermare il server?", true);
        OnChanged();
    }

    /// <summary>Stops the process listening on the port (a server started outside this app). True if the port is free.</summary>
    async Task<bool> StopOutsideServer(string reason, bool ask)
    {
        int port = Port, pid = Native.ListeningPid(port);
        if (pid == 0) return true;
        string name = "?";
        try { name = Process.GetProcessById(pid).ProcessName + ".exe"; } catch (Exception) { /* gone */ }
        var commandLine = await Task.Run(() => CommandLineOf(pid));
        var shortLine = commandLine.Length > 220 ? commandLine.Substring(0, 220) + "…" : commandLine;
        bool looksLikeServer = commandLine.Contains("edge.server") || commandLine.Contains("edge.remote") || commandLine.Contains("quest.py");
        if (ask && MessageBox.Show(app,
                $"{reason}\n\nLa porta {port} è usata da un programma avviato fuori da questa app:\n{name} (PID {pid})\n{shortLine}\n\n" +
                (looksLikeServer ? "Fermarlo?" : "ATTENZIONE: non sembra il server Edge. Fermarlo comunque?"),
                "EdgeControl", MessageBoxButtons.YesNo, looksLikeServer ? MessageBoxIcon.Question : MessageBoxIcon.Warning) != DialogResult.Yes)
            return false;
        try
        {
            Process.GetProcessById(pid).Kill();
        }
        catch (Exception e)
        {
            Info($"Non riesco a fermarlo: {e.Message}");
            return false;
        }
        app.Log($"{ConsoleTab.Stopped}fermato {name} (PID {pid}) che usava la porta {port}");
        bool free = await WaitPortFree(port, 8000);
        app.Monitors.KickServer();
        return free;
    }

    static string CommandLineOf(int pid)
    {
        try
        {
            using var searcher = new ManagementObjectSearcher($"SELECT CommandLine FROM Win32_Process WHERE ProcessId = {pid}");
            foreach (ManagementObject o in searcher.Get()) return o["CommandLine"] as string ?? "";
        }
        catch (Exception)
        {
            // WMI unavailable
        }
        return "";
    }

    static async Task<bool> WaitPortFree(int port, int timeoutMs)
    {
        var until = DateTime.Now.AddMilliseconds(timeoutMs);
        while (Native.ListeningPid(port) != 0)
        {
            if (DateTime.Now > until) return false;
            await Task.Delay(150);
        }
        return true;
    }

    // ------------------------------------------------------------------ the measured session
    /// <summary>A measured session where the choices say: with the server (quest.py session usb|wifi) or with the
    /// model on the headset (quest.py session device, which copies what is missing with these settings).</summary>
    public async Task StartSession(SessionSettings s)
    {
        if (app.IsRunning(ConsoleKind.Session)) return;
        if (!s.OnHeadset && s.Link != "wifi" && s.Link != "usb")
        {
            Info("La sessione di misura si fa con il visore: in «Chi usa il server» scegli «Quest via Wi-Fi» o «Quest via cavo USB».");
            return;
        }
        if (app.Headset.State != "device")
        {
            Info(!s.UsesServer
                ? "Collega il visore con il cavo USB e autorizzalo: la sessione registra gli fps attraverso il cavo."
                : "Collega il visore con il cavo USB e autorizzalo: la sessione registra gli fps attraverso il cavo, " +
                  "anche quando le richieste passano dal Wi-Fi.");
            return;
        }
        if (app.Headset.Installed == false)
        {
            Info("L'app non è installata sul visore: installala dalla pagina Visore.");
            return;
        }
        if (!RemoteReady(s, out var environment)) return;
        if (s.UsesServer)
        {
            Port = (int)s.Port;
            if (app.IsRunning(ConsoleKind.Server))
            {
                if (MessageBox.Show(app, "Il server avviato da questa pagina verrà fermato: la sessione ne avvia uno suo, con le " +
                                         "stesse impostazioni, che salva log e mesh nella cartella della sessione.",
                                    "EdgeControl", MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK)
                    return;
                app.Stop(ConsoleKind.Server);
                if (!await WaitPortFree(Port, 10000))
                {
                    Info("Il server non si è ancora fermato: riprova tra qualche secondo.");
                    return;
                }
            }
            else if (app.Server.Up || Native.ListeningPid(Port) != 0)
            {
                var answer = MessageBox.Show(app,
                    "È acceso un server avviato fuori da questa app.\n\n" +
                    "Sì = fermalo: la sessione ne avvia uno suo, con le impostazioni di questa pagina\n" +
                    "No = usalo così com'è (le sue mesh non finiscono nella cartella della sessione)\n" +
                    "Annulla = non iniziare", "EdgeControl", MessageBoxButtons.YesNoCancel, MessageBoxIcon.Question);
                if (answer == DialogResult.Cancel) return;
                if (answer == DialogResult.Yes && !await StopOutsideServer("", false)) return;
            }
            app.Monitors.BaseUrl = BaseUrl;
        }
        LoadsModel = s.Splitting || !s.OnHeadset && s.EdgeBackend == "model";
        DeviceSession = s.OnHeadset;
        Current = s.Clone();
        Started = DateTime.Now;
        Fps = "";
        ending = discarding = listening = false;
        LastSessionDir = SessionDir = null;
        app.RunPython(ConsoleKind.Session, s.OnHeadset ? "Sessione sul visore" : "Sessione di misura", s.SessionCommand(), SessionFinished,
                      environment);
        OnChanged();
    }

    /// <summary>The Enter that ends the session: quest.py copies the results and writes the summary.</summary>
    public void End()
    {
        if (!CanSave) return;
        ending = true;
        endAsked = DateTime.Now;
        app.ConsoleOf(ConsoleKind.Session).Write("[EdgeControl] Invio: fine della sessione\n");
        app.SendLine(ConsoleKind.Session, "");
        app.ShowConsole(ConsoleKind.Session);
        OnChanged();
    }

    /// <summary>Stops the session (quest.py, its server, adb) and deletes its folder: nothing of it is kept.</summary>
    public void Discard()
    {
        if (!CanEnd) return;
        if (MessageBox.Show(app, "Terminare la sessione senza salvare?\n\nLa sua cartella" +
                                 (SessionDir != null ? $" ({Path.GetFileName(SessionDir)})" : "") +
                                 " viene cancellata: richieste, mesh e fps registrati finora.",
                            "EdgeControl", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes)
            return;
        ending = discarding = true;
        app.ConsoleOf(ConsoleKind.Session).Write("[EdgeControl] fine della sessione senza salvare\n");
        app.ShowConsole(ConsoleKind.Session);
        app.TaskOf(ConsoleKind.Session)?.Kill();
        OnChanged();
    }

    /// <summary>Deletes the folder of a discarded session; the killed processes may hold its files for a moment.</summary>
    async void DeleteSessionDir(string dir)
    {
        var console = app.ConsoleOf(ConsoleKind.Session);
        string root = Path.GetFullPath(Path.Combine(app.Repo.Root, "benchmarks", "results", "quest")) + Path.DirectorySeparatorChar;
        if (dir == null || !Path.GetFullPath(dir).StartsWith(root, StringComparison.OrdinalIgnoreCase) || !Directory.Exists(dir))
        {
            console.Write("[EdgeControl] nessuna cartella della sessione da cancellare\n");
            return;
        }
        for (int attempt = 0; ; attempt++)
        {
            try
            {
                Directory.Delete(dir, true);
                console.Write($"[EdgeControl] cancellata {dir}\n");
                app.ResultsPage.Reload(null);
                return;
            }
            catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException)
            {
                if (attempt == 10)
                {
                    console.Write($"[EdgeControl] non riesco a cancellare {dir}: {ex.Message}\n");
                    return;
                }
                await Task.Delay(500);
            }
        }
    }

    void OnSessionLine(string line)
    {
        if (line.StartsWith("session folder: "))
        {
            SessionDir = line.Substring("session folder: ".Length).Trim();
            OnChanged();
        }
        var fps = Regex.Match(line, @"app fps (\S+)");
        if (fps.Success) Fps = fps.Groups[1].Value;
        if (line.StartsWith("saved in ")) LastSessionDir = line.Substring("saved in ".Length).Trim();
        if (!listening && line.StartsWith(WaitsForEnter))
        {
            listening = true;
            OnChanged();
        }
    }

    void SessionFinished(RunningTask task)
    {
        ending = false;
        if (discarding)
        {
            discarding = false;
            LastSessionDir = null;
            DeleteSessionDir(SessionDir);
        }
        app.Monitors.BaseUrl = BaseUrl;
        if (LastSessionDir != null && Directory.Exists(LastSessionDir)) app.ResultsPage.Reload(LastSessionDir);
        OnChanged();
        app.SessionEnded();
    }
}
