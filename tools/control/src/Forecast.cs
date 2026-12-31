// How long each object took the last time: the most recent saved session with the same model in the same place (on
// the headset with the same Sentis backend, or with the Edge server). From the session's summary.json when it has one,
// else from its CSVs: ondevice_timings.csv (cumulative on the headset: cut to the session's own window, as the report
// does) or edge_requests.csv (the server's log of that session only).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace EdgeControl;

static class Forecast
{
    /// <summary>Seconds per object id; empty when no saved session matches.</summary>
    public static Dictionary<string, double> For(Repo repo, string model, string where, string backend) =>
        Last(repo, model, where, backend).Seconds;

    /// <summary>The session the forecast comes from (null when none) and its seconds per object.</summary>
    public static (string Dir, Dictionary<string, double> Seconds) Last(Repo repo, string model, string where, string backend) =>
        Last(repo.QuestResults, model, where, backend);

    internal static (string Dir, Dictionary<string, double> Seconds) Last(string root, string model, string where, string backend)
    {
        if (Directory.Exists(root))
            foreach (var dir in Directory.GetDirectories(root).OrderByDescending(Path.GetFileName, StringComparer.Ordinal))
            {
                Dictionary<string, double> found = null;
                try { found = Of(dir, model, where, backend); }
                catch (Exception) { /* a folder being written, or damaged: the next one */ }
                if (found != null && found.Count > 0) return (dir, found);
            }
        return (null, new Dictionary<string, double>());
    }

    /// <summary>"auto": the app chose.</summary>
    static bool Same(string ran, string wanted) => ran == wanted || ran == "auto";

    static Dictionary<string, double> Of(string dir, string model, string where, string backend)
    {
        var session = SessionFiles.ReadJson(Path.Combine(dir, "session.json"));
        if (session == null) return null;
        if (session.ContainsKey("simulated")) return null;  // other headsets shared the Edge: other times
        bool onHeadset = Json.Str(session, "link") == "device";
        if (onHeadset != (where == "headset")) return null;
        bool remote = string.Equals(Json.Str(session, "server_remote"), "true", StringComparison.OrdinalIgnoreCase);
        if (where == "edge" && remote || where == "remote" && !remote) return null;  // another GPU: other times
        bool split = session.TryGetValue("reserve", out var kept) && kept is Dictionary<string, object> reserve &&
                     string.Equals(Json.Str(reserve, "split"), "true", StringComparison.OrdinalIgnoreCase);
        if (split != (where == "split")) return null;  // the Edge encoded and the headset generated: other times
        var times = new Dictionary<string, double>();

        var summary = SessionFiles.ReadJson(Path.Combine(dir, "summary.json"));
        if (summary != null)
        {
            if (Json.Str(summary, "model") != model || onHeadset && !Same(Json.Str(summary, "backend"), backend)) return null;
            if (summary.TryGetValue("objects", out var list) && list is object[] objects)
                foreach (var o in objects.OfType<Dictionary<string, object>>())
                    if (Json.Str(o, "id") is string id && Json.Num(o, "seconds") is double seconds && seconds > 0 &&
                        !o.ContainsKey("shared") && Json.Str(o, "by") != "help") times[id] = seconds;  // shared: made for another request, perhaps ready
            return times;
        }

        if (onHeadset)
        {
            var cfg = session.TryGetValue("ondevice", out var c) ? c as Dictionary<string, object> : null;
            if (cfg != null && (Json.Str(cfg, "model") != model || !Same(Json.Str(cfg, "backend"), backend))) return null;
            foreach (var (_, r) in SessionFiles.InWindow(Path.Combine(dir, "ondevice_timings.csv"), session))
            {
                if (SessionFiles.Get(r, "model") != model || !Same(SessionFiles.Get(r, "backend"), backend)) continue;
                if (SessionFiles.Number(SessionFiles.Get(r, "total_ms")) is double ms && ms > 0)
                    times[SessionFiles.Get(r, "object")] = ms / 1000;  // the last attempt
            }
            return times;
        }

        var args = (Json.Str(session, "server_args") ?? "").Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries).ToList();
        var option = model == "mock" || model == "classical" ? "--backend" : "--model";
        int at = args.IndexOf(option);
        if (at < 0 || at + 1 >= args.Count || args[at + 1] != model) return null;
        foreach (var r in SessionFiles.Rows(Path.Combine(dir, "edge_requests.csv")))
            if (SessionFiles.Get(r, "status") == "ok" && string.IsNullOrEmpty(SessionFiles.Get(r, "made_for")) &&
                SessionFiles.Number(SessionFiles.Get(r, "server_ms")) is double ms && ms > 0)
                times[SessionFiles.Get(r, "object_id")] = ms / 1000;
        return times;
    }
}
