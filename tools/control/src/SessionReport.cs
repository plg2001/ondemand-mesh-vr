// A saved session as the Results page draws it: what ran where, one entry per object (seconds, tokens, steps,
// triangles, F-score, the mesh file), the app's frame rate over the session and the spans in which a mesh was being
// generated. From summary.json when the session has one (quest_report writes it since 7 December), else from its CSVs
// (the app's ones are cumulative on the headset: cut to the session's own window, as the report does).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;

namespace EdgeControl;

/// <summary>Reading a session folder's files: JSON, CSV rows by column name, the session's window on the headset's clock.</summary>
static class SessionFiles
{
    public static Dictionary<string, object> ReadJson(string path)
    {
        try { return File.Exists(path) ? Json.Parse(File.ReadAllText(path)) : null; }
        catch (IOException) { return null; }
    }

    public static IEnumerable<Dictionary<string, string>> Rows(string path)
    {
        if (!File.Exists(path)) yield break;
        List<string[]> rows;
        try { rows = Csv.Parse(File.ReadAllText(path)); }
        catch (IOException) { yield break; }
        if (rows.Count == 0) yield break;
        var header = rows[0];
        foreach (var row in rows.Skip(1))
        {
            var d = new Dictionary<string, string>();
            for (int i = 0; i < header.Length && i < row.Length; i++) d[header[i]] = row[i];
            yield return d;
        }
    }

    public static string Get(Dictionary<string, string> row, string key) => row.TryGetValue(key, out var v) ? v : "";

    public static double? Number(string text) =>
        double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : (double?)null;

    public static int? Int(string text) => Number(text) is double v ? (int)v : (int?)null;

    /// <summary>The session's seconds on the headset's clock (unix time), from session.json; null without them.</summary>
    public static (double From, double To)? Window(Dictionary<string, object> session)
    {
        if (session == null) return null;
        var start = Json.Num(session, "started_pc");
        var end = Json.Num(session, "ended_pc");
        if (start == null || end == null) return null;
        double startOffset = 0, endOffset = 0;
        if (session.TryGetValue("clock_offset_s", out var o) && o is Dictionary<string, object> offsets)
        {
            startOffset = Json.Num(offsets, "start") ?? 0;
            endOffset = Json.Num(offsets, "end") ?? startOffset;
        }
        return (start.Value + startOffset - 5, end.Value + endOffset + 5);
    }

    /// <summary>An app timestamp (the headset's local time, no zone) as unix time, with the zone session.json stored.</summary>
    public static double? HeadsetEpoch(string timestamp, Dictionary<string, object> session)
    {
        if (!DateTime.TryParse(timestamp, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal,
                               out var asUtc))
            return null;
        var utcOffset = (session != null ? Json.Num(session, "headset_utc_offset_s") : null)
                        ?? TimeZoneInfo.Local.GetUtcOffset(asUtc).TotalSeconds;
        return (asUtc - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds - utcOffset;
    }

    /// <summary>The app's rows of a cumulative CSV that fall in the session's window (all of them without one).</summary>
    public static List<(double Epoch, Dictionary<string, string> Row)> InWindow(string path, Dictionary<string, object> session)
    {
        var window = Window(session);
        var rows = new List<(double, Dictionary<string, string>)>();
        foreach (var r in Rows(path))
        {
            var t = HeadsetEpoch(Get(r, "timestamp"), session);
            if (t == null) continue;
            if (window != null && (t < window.Value.From || t > window.Value.To)) continue;
            rows.Add((t.Value, r));
        }
        return rows;
    }
}

sealed class ReportObject
{
    public string Id = "", Mesh;      // Mesh: full path, null when the file is not there
    public double? Seconds, StepMs, FScore;
    public double? FirstS;            // the first piece of a mesh the Edge streamed; null when it came whole
    public int? Tokens, Steps, Triangles;
    public bool ByHeadset;            // in an Edge session: finished, or made, by the headset because the Edge was lost, or full
}

sealed class SessionReport
{
    public bool Remote;  // its Edge was another PC
    public string Dir = "", Link = "", Where = "", Model = "", Backend = "", Precision = "";
    public string Label = "", Headset = "";
    public DateTime? Started;
    public double? DurationS, ReadyS, AppRssMb, FpsGenerating, FpsIdle;
    public double? FirstS;                                                               // median over the objects
    public int? JobThreads;  // of the app: with one, a model on the headset holds the frames back (quest.py start_app)
    public bool FromSummary;
    public bool Split;   // the Edge encoded the sketches, the headset generated the meshes
    public int Others;   // simulated headsets that shared the Edge
    public bool NoTurns;  // its server had the rule before 28 December (--no-turns)
    public readonly List<ReportObject> Objects = new List<ReportObject>();
    public readonly List<(double T, int Fps)> Fps = new List<(double, int)>();           // seconds since the start
    public readonly List<(double From, double To, string Id)> Spans = new List<(double, double, string)>();  // generating, idem

    public bool OnHeadset => Where == "headset";
    public double MaxSeconds => Objects.Count == 0 ? 0 : Objects.Max(o => o.Seconds ?? 0);

    /// <summary>The seconds in which at least one of the session's meshes was being made.</summary>
    public double? TotalS => TotalOf(Objects.Select(o => o.Id).ToList());

    /// <summary>The same for some objects only: less than the sum of their times when the Edge made them together.</summary>
    public double? TotalOf(ICollection<string> ids)
    {
        var spans = Joined(Spans.Where(s => ids.Contains(s.Id)));
        if (spans.Count > 0) return spans.Sum(s => s.To - s.From);
        // no times from the app: one at a time
        var seconds = Objects.Where(o => ids.Contains(o.Id) && o.Seconds.HasValue).Select(o => o.Seconds.Value).ToList();
        return seconds.Count > 0 ? seconds.Sum() : (double?)null;
    }

    /// <summary>The spans joined where they overlap.</summary>
    public static List<(double From, double To)> Joined(IEnumerable<(double From, double To, string Id)> spans)
    {
        var joined = new List<(double From, double To)>();
        foreach (var (from, to, _) in spans.OrderBy(s => s.From))
            if (joined.Count > 0 && from <= joined[joined.Count - 1].To)
                joined[joined.Count - 1] = (joined[joined.Count - 1].From, Math.Max(joined[joined.Count - 1].To, to));
            else joined.Add((from, to));
        return joined;
    }

    public static SessionReport Load(string dir)
    {
        var r = new SessionReport { Dir = dir };
        var name = Path.GetFileName(dir) ?? "";
        if (name.Length >= 15 && DateTime.TryParseExact(name.Substring(0, 15), "yyyyMMdd_HHmmss", CultureInfo.InvariantCulture,
                                                        DateTimeStyles.None, out var when))
            r.Started = when;
        var session = SessionFiles.ReadJson(Path.Combine(dir, "session.json"));
        r.Link = Json.Str(session, "link") ?? (name.EndsWith("_device") ? "device" : name.EndsWith("_usb") ? "usb" : name.EndsWith("_wifi") ? "wifi" : "");
        r.Where = r.Link == "device" ? "headset" : "edge";
        r.Label = Json.Str(session, "label") ?? "";
        r.Remote = string.Equals(Json.Str(session, "server_remote"), "true", StringComparison.OrdinalIgnoreCase);
        r.Split = session != null && session.TryGetValue("reserve", out var kept) && kept is Dictionary<string, object> reserve &&
                  string.Equals(Json.Str(reserve, "split"), "true", StringComparison.OrdinalIgnoreCase);
        r.Headset = Json.Str(session, "headset") ?? "";
        r.NoTurns = (Json.Str(session, "server_args") ?? "").Contains("--no-turns");
        if (session != null && session.TryGetValue("simulated", out var crowd) && crowd is Dictionary<string, object> others)
            r.Others = (int)(Json.Num(others, "headsets") ?? 0);
        var cfg = session != null && session.TryGetValue("ondevice", out var c) ? c as Dictionary<string, object> : null;
        if (cfg != null)
        {
            r.Model = Json.Str(cfg, "model") ?? "";
            r.Backend = Json.Str(cfg, "backend") ?? "";
            r.Precision = Json.Str(cfg, "precision") ?? "";
        }
        else if (session != null)
        {
            var args = Cmd.Split(Json.Str(session, "server_args") ?? "");
            string Option(string option) { int i = args.IndexOf(option); return i >= 0 && i + 1 < args.Count ? args[i + 1] : null; }
            var backend = Option("--backend") ?? "mock";
            r.Model = backend == "model" ? Option("--model") ?? "" : backend;
        }
        if (session != null)
        {
            var start = Json.Num(session, "started_pc");
            var end = Json.Num(session, "ended_pc");
            if (start.HasValue && end.HasValue) r.DurationS = end - start;
        }

        var summary = SessionFiles.ReadJson(Path.Combine(dir, "summary.json"));
        if (summary != null) r.ReadSummary(summary);
        else if (r.OnHeadset) r.FromDeviceRows(session);
        else r.FromServerRows();
        r.FirstS ??= Median(r.Objects.Where(o => o.FirstS.HasValue).Select(o => o.FirstS.Value));
        r.ReadTimeline(session);
        return r;
    }

    string MeshPath(string relative)
    {
        if (string.IsNullOrEmpty(relative)) return null;
        var path = Path.Combine(Dir, relative.Replace('/', Path.DirectorySeparatorChar));
        return File.Exists(path) ? path : null;
    }

    void ReadSummary(Dictionary<string, object> s)
    {
        FromSummary = true;
        Where = Json.Str(s, "where") ?? Where;
        Link = Json.Str(s, "link") ?? Link;
        Model = Json.Str(s, "model") ?? Model;
        Backend = Json.Str(s, "backend") ?? Backend;
        Precision = Json.Str(s, "precision") ?? Precision;
        if (DateTime.TryParse(Json.Str(s, "started"), CultureInfo.InvariantCulture, DateTimeStyles.None, out var started)) Started = started;
        DurationS = Json.Num(s, "duration_s") ?? DurationS;
        ReadyS = Json.Num(s, "ready_s");
        FirstS = Json.Num(s, "first_s");
        AppRssMb = Json.Num(s, "app_rss_mb");
        JobThreads = Json.Num(s, "job_threads") is double threads ? (int)threads : (int?)null;
        if (s.TryGetValue("fps", out var f) && f is Dictionary<string, object> fps)
        {
            FpsGenerating = Json.Num(fps, "generating_median");
            FpsIdle = Json.Num(fps, "idle_median");
        }
        if (s.TryGetValue("objects", out var list) && list is object[] objects)
            foreach (var o in objects.OfType<Dictionary<string, object>>())
            {
                int? Int(string key) => Json.Num(o, key) is double v ? (int)v : (int?)null;
                Objects.Add(new ReportObject
                {
                    Id = Json.Str(o, "id") ?? "", Seconds = Json.Num(o, "seconds"), Tokens = Int("tokens"), Steps = Int("steps"),
                    StepMs = Json.Num(o, "step_ms"), Triangles = Int("triangles"), FScore = Json.Num(o, "fscore"),
                    FirstS = Json.Num(o, "first_s"), Mesh = MeshPath(Json.Str(o, "mesh")),
                    ByHeadset = Json.Str(o, "by") is "reserve" or "help",
                });
            }
        if (s.TryGetValue("reserve", out var v2) && v2 is Dictionary<string, object> reserve)
            FpsGenerating = Json.Num(reserve, "fps_median") ?? FpsGenerating;
    }

    /// <summary>The headset's own timings of the session: the last attempt of each object, in the order they ended.</summary>
    void FromDeviceRows(Dictionary<string, object> session)
    {
        var last = new Dictionary<string, (double Epoch, Dictionary<string, string> Row)>();
        foreach (var (epoch, row) in SessionFiles.InWindow(Path.Combine(Dir, "ondevice_timings.csv"), session))
        {
            if (Model.Length > 0 && SessionFiles.Get(row, "model") != Model) continue;
            last[SessionFiles.Get(row, "object")] = (epoch, row);
        }
        foreach (var (_, row) in last.Values.OrderBy(v => v.Epoch))
            Objects.Add(new ReportObject
            {
                Id = SessionFiles.Get(row, "object"), Seconds = SessionFiles.Number(SessionFiles.Get(row, "total_ms")) / 1000,
                Tokens = SessionFiles.Int(SessionFiles.Get(row, "tokens")), Steps = SessionFiles.Int(SessionFiles.Get(row, "steps")),
                StepMs = SessionFiles.Number(SessionFiles.Get(row, "step_ms_p50")), Triangles = SessionFiles.Int(SessionFiles.Get(row, "triangles")),
                Mesh = MeshPath("meshes/" + SessionFiles.Get(row, "mesh_file")),
            });
        var rss = last.Values.Select(v => SessionFiles.Number(SessionFiles.Get(v.Row, "rss_mb"))).Where(v => v.HasValue).ToList();
        if (rss.Count > 0) AppRssMb = rss.Max();
        if (last.Count > 0)
        {
            var first = last.Values.First().Row;
            Backend = Backend.Length > 0 && Backend != "auto" ? Backend : SessionFiles.Get(first, "backend");
            Precision = Precision.Length > 0 && Precision != "auto" ? Precision : SessionFiles.Get(first, "precision");
        }
    }

    /// <summary>The server's log of the session (its rows only): the meshes sent, with the server's time and F-score.</summary>
    void FromServerRows()
    {
        var last = new Dictionary<string, Dictionary<string, string>>();
        foreach (var row in SessionFiles.Rows(Path.Combine(Dir, "edge_requests.csv")))
            if (SessionFiles.Get(row, "status") == "ok") last[SessionFiles.Get(row, "object_id")] = row;
        foreach (var row in last.Values)
        {
            var mesh = SessionFiles.Get(row, "mesh_file");
            Objects.Add(new ReportObject
            {
                Id = SessionFiles.Get(row, "object_id"), Seconds = SessionFiles.Number(SessionFiles.Get(row, "server_ms")) / 1000,
                Steps = SessionFiles.Int(SessionFiles.Get(row, "decode_steps")), Triangles = SessionFiles.Int(SessionFiles.Get(row, "triangles")),
                FScore = SessionFiles.Number(SessionFiles.Get(row, "fscore")), Mesh = MeshPath(mesh.Length > 0 ? "meshes/" + mesh : null),
                FirstS = SessionFiles.Number(SessionFiles.Get(row, "first_triangle_ms")) / 1000,
            });
        }
    }

    /// <summary>The app's frame rate (fps.csv, its process only) and the generation spans, in seconds since the start.</summary>
    void ReadTimeline(Dictionary<string, object> session)
    {
        var window = SessionFiles.Window(session);
        if (window == null) return;
        double origin = window.Value.From + 5;
        var package = Json.Str(session, "package");
        foreach (var row in SessionFiles.Rows(Path.Combine(Dir, "fps.csv")))
        {
            if (package != null && SessionFiles.Get(row, "process") != package) continue;
            var t = SessionFiles.Number(SessionFiles.Get(row, "headset_time"));
            var fps = SessionFiles.Int(SessionFiles.Get(row, "fps"));
            if (t == null || fps == null || t < window.Value.From || t > window.Value.To) continue;
            Fps.Add((t.Value - origin, fps.Value));
        }
        var spansFrom = OnHeadset ? "ondevice_timings.csv" : "edge_timings.csv";
        foreach (var (epoch, row) in SessionFiles.InWindow(Path.Combine(Dir, spansFrom), session))
        {
            if (!OnHeadset && SessionFiles.Get(row, "source") != "on-demand") continue;
            var ms = SessionFiles.Number(SessionFiles.Get(row, "total_ms"));
            if (ms == null) continue;
            Spans.Add((epoch - ms.Value / 1000 - origin, epoch - origin, SessionFiles.Get(row, OnHeadset ? "object" : "label")));
        }
        if (!OnHeadset && Objects.Any(o => o.ByHeadset))  // the headset's part, when the Edge was lost, or full
            foreach (var (epoch, row) in SessionFiles.InWindow(Path.Combine(Dir, "ondevice_timings.csv"), session))
                if (SessionFiles.Number(SessionFiles.Get(row, "total_ms")) is double took)
                    Spans.Add((epoch - took / 1000 - origin, epoch - origin, SessionFiles.Get(row, "object")));
        if (FpsGenerating == null && Fps.Count > 0 && Spans.Count > 0)
        {
            bool Generating(double t) => Spans.Any(s => t >= s.From && t <= s.To);
            FpsGenerating = Median(Fps.Where(f => Generating(f.T)).Select(f => (double)f.Fps));
            FpsIdle = Median(Fps.Where(f => !Generating(f.T)).Select(f => (double)f.Fps));
        }
    }

    static double? Median(IEnumerable<double> values)
    {
        var v = values.OrderBy(x => x).ToList();
        if (v.Count == 0) return null;
        return v.Count % 2 == 1 ? v[v.Count / 2] : (v[v.Count / 2 - 1] + v[v.Count / 2]) / 2;
    }

    public double? Median() => Median(Objects.Where(o => o.Seconds.HasValue).Select(o => o.Seconds.Value));
}
