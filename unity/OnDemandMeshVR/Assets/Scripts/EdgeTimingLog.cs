using System.Globalization;

/// <summary>Per-request timings of the headset side: one Console line and one CSV row per reconstruction.</summary>
public static class EdgeTimingLog
{
    public struct Row
    {
        public string Label, Source, Backend, Model;
        public int PointsSent, BytesUp, BytesDown, Triangles;
        public double PrepareMs, RoundTripMs, ServerMs, QueueMs, InferenceMs, NetworkMs, LoadMs, TotalMs;
        public double FirstMs;  // from the request to the first piece shown (streamed mesh); TotalMs without streaming
    }

    public static Row From(string label, string source, int pointsSent, EdgeClient.Response r, int triangles,
                           double loadMs, double prepareMs, double totalMs, double firstMs = double.NaN) => new Row
    {
        Label = label, Source = source, Backend = r.Backend, Model = r.Model,
        PointsSent = pointsSent, BytesUp = r.BytesUp, BytesDown = r.BytesDown, Triangles = triangles,
        PrepareMs = prepareMs, RoundTripMs = r.RoundTripMs, ServerMs = r.ServerMs, QueueMs = r.QueueMs,
        InferenceMs = r.InferenceMs, NetworkMs = r.NetworkMs, LoadMs = loadMs, TotalMs = totalMs,
        FirstMs = double.IsNaN(firstMs) ? totalMs : firstMs
    };

    public static string Describe(Row t) =>
        $"{t.Label}: {t.PointsSent} points ({t.BytesUp / 1024f:F1} KB up) -> {t.Triangles} triangles " +
        $"({t.BytesDown / 1024f:F1} KB down) | round trip {t.RoundTripMs:F0} ms = server {t.ServerMs:F0} ms " +
        $"(queue {t.QueueMs:F0}, inference {t.InferenceMs:F0}) + network/HTTP {t.NetworkMs:F0} ms | " +
        $"glb load {t.LoadMs:F0} ms | total {t.TotalMs:F0} ms{(t.FirstMs < t.TotalMs ? $", first piece {t.FirstMs:F0} ms" : "")} " +
        $"[{t.Backend}/{t.Model}]";

    /// <summary>Appends to edge_timings.csv in Application.persistentDataPath.</summary>
    public static void Append(Row t)
    {
        var inv = CultureInfo.InvariantCulture;
        CsvLog.Append("edge_timings.csv",
            "timestamp,label,source,backend,model,points_sent,bytes_up,bytes_down,triangles," +
            "prepare_ms,round_trip_ms,server_ms,queue_ms,inference_ms,network_ms,load_ms,total_ms,first_ms",
            string.Join(",", CsvLog.Now, t.Label, t.Source, t.Backend, t.Model,
                t.PointsSent.ToString(inv), t.BytesUp.ToString(inv), t.BytesDown.ToString(inv),
                t.Triangles.ToString(inv), t.PrepareMs.ToString("F1", inv), t.RoundTripMs.ToString("F1", inv),
                t.ServerMs.ToString("F1", inv), t.QueueMs.ToString("F1", inv), t.InferenceMs.ToString("F1", inv),
                t.NetworkMs.ToString("F1", inv), t.LoadMs.ToString("F1", inv), t.TotalMs.ToString("F1", inv),
                t.FirstMs.ToString("F1", inv)));
    }

    /// <summary>One on-demand event: an object came into view and its mesh is now shown.</summary>
    public struct OnDemandEvent
    {
        public string ObjectId, Source;          // Source: "edge" (new request), "reserve" (finished, or made, by the headset
                                                 // because the edge was lost), "help" (because it was full), "device" or "cache" (kept in memory)
        public double VisibleToMeshMs;           // what the user waits: from "in view" to "mesh shown"
        public double WaitedMs;                  // part of it spent waiting for the previous object's request
        public double RoundTripMs, ServerMs, LoadMs;
        public double VisibleToFirstMs;          // from "in view" to the first piece of a streamed mesh (else the mesh)
        public int Triangles, BytesDown, ObjectsInView, MeshesShown;
    }

    /// <summary>A mesh the headset took over from the edge (reserve_events.csv; reason: lost, full or split): tokens made by each, how long the
    /// edge had been silent when it was given up (full: how long the object had stood still), the wait for the headset's turn (one mesh at a time), the time to the
    /// headset's first new tokens, and from there to the mesh.</summary>
    public static void AppendReserve(string objectId, int edgeTokens, int deviceTokens, double silentMs, double turnMs,
                                     double restartMs, double restMs, double stepMs, double heldMs, double longestHoldMs, string reason)
    {
        var inv = CultureInfo.InvariantCulture;
        CsvLog.Append("reserve_events.csv",
            "timestamp,object,edge_tokens,device_tokens,silent_ms,turn_ms,restart_ms,rest_ms,step_ms_p50,held_ms,longest_hold_ms,reason",
            string.Join(",", CsvLog.Now, objectId, edgeTokens.ToString(inv), deviceTokens.ToString(inv),
                silentMs.ToString("F1", inv), turnMs.ToString("F1", inv), restartMs.ToString("F1", inv),
                restMs.ToString("F1", inv), stepMs.ToString("F1", inv), heldMs.ToString("F1", inv),
                longestHoldMs.ToString("F1", inv), reason));
    }

    /// <summary>Appends to ondemand_events.csv in Application.persistentDataPath.</summary>
    public static void AppendOnDemand(OnDemandEvent e)
    {
        var inv = CultureInfo.InvariantCulture;
        CsvLog.Append("ondemand_events.csv",
            "timestamp,object,source,visible_to_mesh_ms,waited_ms,round_trip_ms,server_ms,load_ms," +
            "triangles,bytes_down,objects_in_view,meshes_shown,visible_to_first_ms",
            string.Join(",", CsvLog.Now, e.ObjectId, e.Source,
                e.VisibleToMeshMs.ToString("F1", inv), e.WaitedMs.ToString("F1", inv),
                e.RoundTripMs.ToString("F1", inv), e.ServerMs.ToString("F1", inv), e.LoadMs.ToString("F1", inv),
                e.Triangles.ToString(inv), e.BytesDown.ToString(inv), e.ObjectsInView.ToString(inv),
                e.MeshesShown.ToString(inv), e.VisibleToFirstMs.ToString("F1", inv)));
    }
}
