// A measured session as the session page shows it while it runs: what quest.py writes into the session's folder
// (events.jsonl from the app's "[Progress]" lines, fps.csv from VrApi) read a little at a time, only whole lines. Also
// a saved session replayed at a moment of its own (--snapshot --replay), to draw the page without a headset.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace EdgeControl;

sealed class LiveObject
{
    public string Id = "";
    public string State = "queued";    // queued | generating | done | failed
    public double? Requested, Done;    // headset clock, epoch seconds
    public int EdgeTokens;             // of the tokens, those the Edge had sent before it was lost
    public bool OnHeadset;             // made by the headset (in an Edge session: the Edge was lost)
    public double? Seconds;            // generating: so far; done: the whole generation
    public double? First;              // seconds to the first piece of a mesh the Edge streams
    public int? Tokens, Steps, Triangles;
    public double? FScore;
    public string Mesh, Error;         // Mesh: relative to the session folder
}

sealed class FpsSample
{
    public double Epoch;
    public int Fps;
    public double Cpu, Gpu, TempC;
    public int FreeMb;
}

sealed class SessionLive
{
    readonly string dir, package;
    readonly Dictionary<string, LiveObject> objects = new Dictionary<string, LiveObject>();
    readonly List<FpsSample> fps = new List<FpsSample>();
    long eventsRead, fpsRead;
    string eventsRest = "", fpsRest = "";
    string[] fpsColumns;
    double? firstPoll, lastFpsArrival;
    double offset = double.NegativeInfinity;   // headset clock - this PC's clock, from the events as they arrive

    /// <summary>This PC's clock (epoch seconds); replaced by the checks and by Replay.</summary>
    public Func<double> Clock = () => (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds;

    public SessionLive(string dir, string package, IEnumerable<string> chosen)
    {
        this.dir = dir;
        this.package = package;
        foreach (var id in chosen ?? Enumerable.Empty<string>()) objects[id] = new LiveObject { Id = id };
    }

    public IReadOnlyDictionary<string, LiveObject> Objects => objects;
    public IReadOnlyList<FpsSample> Fps => fps;

    /// <summary>The object being generated (the last one asked for), or null.</summary>
    public LiveObject Current => objects.Values.Where(o => o.State == "generating")
                                        .OrderByDescending(o => o.Requested ?? 0).FirstOrDefault();

    /// <summary>The objects being generated, the one asked for first in front (the Edge can make several together).</summary>
    public IReadOnlyList<LiveObject> Generating => objects.Values.Where(o => o.State == "generating")
                                                          .OrderBy(o => o.Requested ?? 0).ToList();

    /// <summary>Median seconds to the first piece of the meshes streamed so far; null when none was.</summary>
    public double? FirstMedian
    {
        get
        {
            var v = objects.Values.Where(o => o.First.HasValue).Select(o => o.First.Value).OrderBy(x => x).ToList();
            return v.Count == 0 ? (double?)null : (v[(v.Count - 1) / 2] + v[v.Count / 2]) / 2;
        }
    }

    /// <summary>Now on the headset's clock (the events' clock).</summary>
    public double Now => Clock() + (double.IsNegativeInfinity(offset) ? 0 : offset);

    /// <summary>Seconds since the object was asked for (its own count while it reports one, the clock otherwise).</summary>
    public double ElapsedOf(LiveObject o)
    {
        if (o == null) return 0;
        if (o.State != "generating") return o.Seconds ?? 0;
        return o.Requested.HasValue ? Math.Max(o.Seconds ?? 0, Now - o.Requested.Value) : o.Seconds ?? 0;
    }

    /// <summary>No sample of the app's frame rate for more than 10 s (the headset sleeps, or is unplugged).</summary>
    public bool HeadsetStale => Clock() - (lastFpsArrival ?? firstPoll ?? Clock()) > 10;

    /// <summary>Reads what was appended since the last call; a line still being written waits for the next one.</summary>
    public void Poll()
    {
        var now = Clock();
        firstPoll ??= now;
        foreach (var line in NewLines(Path.Combine(dir, "events.jsonl"), ref eventsRead, ref eventsRest))
        {
            var e = Json.Parse(line);
            if (e == null) continue;
            var t = Json.Num(e, "t");
            if (t.HasValue) offset = Math.Max(offset, t.Value - now);
            Apply(e);
        }
        var fpsLines = NewLines(Path.Combine(dir, "fps.csv"), ref fpsRead, ref fpsRest);
        bool arrived = false;
        foreach (var line in fpsLines)
        {
            if (fpsColumns == null) { fpsColumns = line.Split(','); continue; }
            var sample = ParseFps(line);
            if (sample == null) continue;
            fps.Add(sample);
            arrived = true;
        }
        if (arrived) lastFpsArrival = now;
        if (fps.Count > 1200) fps.RemoveRange(0, fps.Count - 1200);
    }

    static List<string> NewLines(string path, ref long read, ref string rest)
    {
        var lines = new List<string>();
        if (!File.Exists(path)) return lines;
        try
        {
            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            if (stream.Length < read) { read = 0; rest = ""; }  // the file was started again
            stream.Seek(read, SeekOrigin.Begin);
            var bytes = new byte[stream.Length - read];
            int got = stream.Read(bytes, 0, bytes.Length);
            read += got;
            var text = rest + Encoding.UTF8.GetString(bytes, 0, got);
            int end = text.LastIndexOf('\n');
            if (end < 0) { rest = text; return lines; }
            rest = text.Substring(end + 1);
            lines.AddRange(text.Substring(0, end).Split('\n').Select(l => l.TrimEnd('\r')).Where(l => l.Length > 0));
        }
        catch (IOException)
        {
            // being written or replaced right now: the next poll reads it
        }
        return lines;
    }

    FpsSample ParseFps(string line)
    {
        var cells = line.Split(',');
        string Cell(string name)
        {
            int i = Array.IndexOf(fpsColumns, name);
            return i >= 0 && i < cells.Length ? cells[i] : null;
        }
        if (package != null && Cell("process") != package) return null;
        double Num(string name) => double.TryParse(Cell(name), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 0;
        if (!double.TryParse(Cell("headset_time"), NumberStyles.Float, CultureInfo.InvariantCulture, out var t)) return null;
        return new FpsSample { Epoch = t, Fps = (int)Num("fps"), Cpu = Num("cpu_util"), Gpu = Num("gpu_util"),
                               TempC = Num("temp_c"), FreeMb = (int)Num("free_mb") };
    }

    LiveObject Get(string id)
    {
        if (!objects.TryGetValue(id, out var o)) objects[id] = o = new LiveObject { Id = id };
        return o;
    }

    void Apply(Dictionary<string, object> e)
    {
        var id = Json.Str(e, "object");
        if (string.IsNullOrEmpty(id)) return;
        var o = Get(id);
        var t = Json.Num(e, "t");
        int? Int(string key) => Json.Num(e, key) is double v ? (int)v : (int?)null;
        switch (Json.Str(e, "event"))
        {
            case "requested":
                o.State = "generating";
                o.OnHeadset = Json.Str(e, "where") == "headset";
                o.EdgeTokens = Int("edge_tokens") ?? 0;
                o.Error = null;
                if (o.OnHeadset && Int("edge_tokens") > 0) break;  // it goes on: the same mesh, since its first request
                o.Requested = t;
                o.Seconds = o.First = null;
                o.Tokens = o.Steps = o.Triangles = null;
                break;
            case "generating":
                o.State = "generating";
                o.Seconds = Json.Num(e, "seconds") ?? o.Seconds;
                o.Tokens = Int("tokens") ?? o.Tokens;
                o.Steps = Int("steps") ?? o.Steps;
                if (!o.Requested.HasValue && t.HasValue) o.Requested = t - (o.Seconds ?? 0);
                break;
            case "first":
                o.First = Json.Num(e, "first_s") ?? o.First;
                break;
            case "done":
                o.State = "done";
                o.Done = t;
                o.Seconds = Json.Num(e, "seconds") ?? (t - o.Requested) ?? o.Seconds;
                if (o.OnHeadset && o.First.HasValue && t - o.Requested is double all) o.Seconds = all;  // the Edge's part too
                o.Tokens = Int("tokens") ?? o.Tokens;
                o.Steps = Int("steps") ?? o.Steps;
                o.Triangles = Int("triangles") ?? o.Triangles;
                o.FScore = Json.Num(e, "fscore") ?? o.FScore;
                o.Mesh = Json.Str(e, "mesh") ?? o.Mesh;
                break;
            case "failed":
                if ((Json.Str(e, "error") ?? "").Contains("the headset goes on"))  // the Edge was lost: its turn comes
                {
                    o.State = "queued";
                    break;
                }
                o.State = "failed";
                o.Done = t;
                o.Seconds = Json.Num(e, "seconds") ?? o.Seconds;
                o.Error = Json.Str(e, "error");
                break;
        }
    }

    /// <summary>A saved session as it was at a fraction of the time between its first request and its last mesh: the
    /// headset's own timings (ondevice_timings.csv) turned into events, the F-scores of summary.json when it exists; a
    /// session with the Edge: the events it recorded (events.jsonl).</summary>
    public static SessionLive Replay(string savedDir, double fraction)
    {
        var session = Json.Parse(File.ReadAllText(Path.Combine(savedDir, "session.json"))) ?? new Dictionary<string, object>();
        var package = Json.Str(session, "package");
        var cfg = session.TryGetValue("ondevice", out var c) ? c as Dictionary<string, object> : null;
        var chosen = cfg != null && cfg.TryGetValue("objects", out var list) && list is object[] ids
            ? ids.Select(x => x.ToString()).ToList() : new List<string>();
        double start = Json.Num(session, "started_pc") ?? 0, end = Json.Num(session, "ended_pc") ?? double.MaxValue;
        var offsets = session.TryGetValue("clock_offset_s", out var off) && off is Dictionary<string, object> od
            ? od.Values.OfType<double>().ToList() : new List<double>();
        double clockOffset = offsets.Count > 0 ? offsets.Average() : 0;
        var zone = TimeSpan.FromSeconds(Json.Num(session, "headset_utc_offset_s") ?? TimeZoneInfo.Local.BaseUtcOffset.TotalSeconds);

        var timings = Path.Combine(savedDir, "ondevice_timings.csv");
        bool onHeadset = (Json.Str(session, "link") ?? "device") == "device";  // an Edge session may have a reserve's timings
        var rows = onHeadset && File.Exists(timings) ? Csv.Parse(File.ReadAllText(timings)) : new List<string[]>();
        var header = rows.Count > 0 ? rows[0] : new string[0];
        string Cell(string[] r, string name) { int i = Array.IndexOf(header, name); return i >= 0 && i < r.Length ? r[i] : ""; }
        double D(string[] r, string name) => double.TryParse(Cell(r, name), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 0;
        var runs = new List<(string Id, double From, double To, string[] Row)>();
        foreach (var r in rows.Skip(1))
        {
            if (!DateTime.TryParse(Cell(r, "timestamp"), CultureInfo.InvariantCulture, DateTimeStyles.None, out var local)) continue;
            double done = (new DateTimeOffset(local, zone).ToUniversalTime() - new DateTimeOffset(1970, 1, 1, 0, 0, 0, TimeSpan.Zero)).TotalSeconds;
            if (done < start + clockOffset || done > end + clockOffset + 5) continue;
            runs.Add((Cell(r, "object"), done - D(r, "total_ms") / 1000, done, r));
        }
        var scores = new Dictionary<string, double>();
        var summary = Path.Combine(savedDir, "summary.json");
        if (File.Exists(summary) && Json.Parse(File.ReadAllText(summary)) is Dictionary<string, object> s &&
            s.TryGetValue("objects", out var objs) && objs is object[] items)
            foreach (var item in items.OfType<Dictionary<string, object>>())
                if (Json.Num(item, "fscore") is double f) scores[Json.Str(item, "id") ?? ""] = f;

        var recorded = Path.Combine(savedDir, "events.jsonl");
        var events = runs.Count == 0 && File.Exists(recorded)
            ? File.ReadAllLines(recorded).Select(Json.Parse).Where(e => e != null && Json.Num(e, "t").HasValue).ToList()
            : new List<Dictionary<string, object>>();
        double TimeOf(Dictionary<string, object> e) => Json.Num(e, "t").Value;
        double first = runs.Count > 0 ? runs.Min(x => x.From) : events.Count > 0 ? events.Min(TimeOf) : 0;
        double last = runs.Count > 0 ? runs.Max(x => x.To) : events.Count > 0 ? events.Max(TimeOf) : 0;
        double at = first + Math.Max(0, Math.Min(1, fraction)) * (last - first);
        var live = new SessionLive(savedDir, package, chosen.Count > 0 ? chosen : runs.Select(x => x.Id)) { Clock = () => at };
        live.offset = 0;
        foreach (var e in events.Where(e => TimeOf(e) <= at)) live.Apply(e);
        foreach (var (id, from, to, row) in runs)
        {
            if (from > at) continue;
            var o = live.Get(id);
            o.Requested = from;
            if (to <= at)
            {
                o.State = "done";
                o.Done = to;
                o.Seconds = to - from;
                o.Tokens = (int)D(row, "tokens");
                o.Steps = (int)D(row, "steps");
                o.Triangles = (int)D(row, "triangles");
                var mesh = Cell(row, "mesh_file");
                o.Mesh = mesh.Length > 0 && File.Exists(Path.Combine(savedDir, "meshes", mesh)) ? "meshes/" + mesh : null;
                o.FScore = scores.TryGetValue(id, out var f) ? f : (double?)null;
            }
            else
            {
                double share = (at - from) / Math.Max(1e-6, to - from);
                o.State = "generating";
                o.Seconds = at - from;
                o.Tokens = (int)(D(row, "tokens") * share);
                o.Steps = (int)(D(row, "steps") * share);
            }
        }
        var fpsPath = Path.Combine(savedDir, "fps.csv");
        if (File.Exists(fpsPath))
        {
            var lines = File.ReadAllLines(fpsPath);
            if (lines.Length > 0)
            {
                live.fpsColumns = lines[0].Split(',');
                foreach (var line in lines.Skip(1))
                {
                    var sample = live.ParseFps(line);
                    if (sample != null && sample.Epoch <= at && sample.Epoch >= at - 600) live.fps.Add(sample);
                }
            }
        }
        live.firstPoll = live.lastFpsArrival = at;
        return live;
    }
}
