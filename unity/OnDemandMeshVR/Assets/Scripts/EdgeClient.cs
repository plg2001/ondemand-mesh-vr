using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Networking;
using Debug = UnityEngine.Debug;

/// <summary>
/// HTTP client of the edge server (edge/server.py). One instance can be shared by many objects: the server
/// reconstructs one object at a time anyway, the others wait in its queue (reported as QueueMs).
/// </summary>
public class EdgeClient
{
    /// <summary>
    /// Optional file in Application.persistentDataPath whose first line replaces the server address set in the
    /// Inspector. tools/quest/quest.py writes it on the headset, so switching between USB and Wi-Fi needs no rebuild.
    /// </summary>
    public const string ServerOverrideFile = "edge_server.txt";

    public readonly string BaseUrl;
    public readonly int TimeoutSeconds;

    public EdgeClient(string baseUrl, int timeoutSeconds = 600)
    {
        BaseUrl = baseUrl.TrimEnd('/');
        TimeoutSeconds = timeoutSeconds;
    }

    /// <summary>The address to use: the override file if present, otherwise the Inspector value.</summary>
    public static string ResolveUrl(string inspectorUrl)
    {
        var path = Path.Combine(Application.persistentDataPath, ServerOverrideFile);
        try
        {
            if (File.Exists(path))
                foreach (var raw in File.ReadAllLines(path))
                {
                    var line = raw.Trim();
                    if (line.StartsWith("http://") || line.StartsWith("https://"))
                    {
                        Debug.Log($"[EdgeClient] server address from {path}: {line}");
                        return line;
                    }
                }
        }
        catch (IOException e)
        {
            Debug.LogWarning($"[EdgeClient] cannot read {path}: {e.Message}");
        }
        return inspectorUrl;
    }

    public class Response
    {
        public bool Ok;
        public bool ConnectionFailed;  // the server could not be reached at all (off, wrong address, firewall)
        public long StatusCode;        // HTTP status of the answer (0 = no answer)
        public string Error = "";
        public byte[] Glb;             // null when the mesh was streamed (Done tells how to place its tokens' triangles)
        public StreamDone Done;
        public int BytesUp, BytesDown;
        public double RoundTripMs;
        public double ServerMs = double.NaN, QueueMs = double.NaN, InferenceMs = double.NaN;
        public string Backend = "", Model = "", ModelLabel = "";
        public int BatchMax = 1;       // objects generated together with this one, at most (server --batch; 1 = alone)

        // accuracy of the mesh against the original one, measured by the server (NaN: object without a reference)
        public double FScore = double.NaN, Precision = double.NaN, Recall = double.NaN, ChamferL2 = double.NaN;
        public double QualityMs = double.NaN;  // time of that evaluation, included in ServerMs

        /// <summary>Transfer + HTTP overhead + waiting for Unity's main thread.</summary>
        public double NetworkMs => RoundTripMs - ServerMs;
    }

    /// <summary>The answer of GET /health (filled by JsonUtility): which model, and inputs for a time estimate.</summary>
    [Serializable]
    public class Health
    {
        public string status = "";
        public string backend = "";
        public string model = "";
        public string label = "";  // model name to show, e.g. "MeshAnything V2" or "convex-hull"
        public float typical_s;    // median server time of the last meshes (mock: its delay); 0 = no idea yet
        public float budget_s;     // the server gives up on a mesh after this many seconds; 0 = never
        public string input = "";  // what the backend takes: "points", "sketch" (MeshPad) or "both" (mock); "" = older server: points
        public bool stream;        // POST /reconstruct?...&stream=1 sends the tokens while the mesh is generated (MeshInPainting, --batch)
        public int max_batch;      // requests the server generates together (--batch N): the client keeps up to N open; 0 = older server: 1
    }

    /// <summary>GET /health with a short timeout. Returns (reachable, "backend/model" or the error, the answer).</summary>
    public async Task<(bool ok, string info, Health health)> HealthAsync(int timeoutSeconds = 3)
    {
        using var request = UnityWebRequest.Get($"{BaseUrl}/health");
        request.timeout = timeoutSeconds;
        try
        {
            var op = request.SendWebRequest();
            while (!op.isDone)
                await Task.Yield();
        }
        catch (InvalidOperationException e)
        {
            return (false, e.Message, null);
        }
        if (request.result != UnityWebRequest.Result.Success)
            return (false, request.error, null);
        try
        {
            var h = JsonUtility.FromJson<Health>(request.downloadHandler.text);
            return (true, $"{h.backend}/{h.model}" + (h.max_batch > 1 ? $", up to {h.max_batch} together" : ""), h);
        }
        catch (ArgumentException)
        {
            return (true, "unknown backend", null);
        }
    }

    /// <summary>POST /reconstruct: the headset sends the object's cloud (raw float32 xyz, glTF frame).</summary>
    public Task<Response> ReconstructAsync(byte[] xyzFloat32, string objectId)
    {
        var url = $"{BaseUrl}/reconstruct?format=xyz&object_id={UnityWebRequest.EscapeURL(objectId)}";
        var request = new UnityWebRequest(url, UnityWebRequest.kHttpVerbPOST)
        {
            uploadHandler = new UploadHandlerRaw(xyzFloat32) { contentType = "application/octet-stream" },
            downloadHandler = new DownloadHandlerBuffer()
        };
        return SendAsync(request, xyzFloat32.Length);
    }

    /// <summary>POST /reconstruct?format=sketch: the headset sends the object's sketch, a PNG (MeshPad; the mock answers
    /// a unit box). The mesh comes back in the object's local frame, like the meshes made from points.</summary>
    public Task<Response> ReconstructSketchAsync(byte[] png, string objectId)
    {
        var url = $"{BaseUrl}/reconstruct?format=sketch&object_id={UnityWebRequest.EscapeURL(objectId)}";
        var request = new UnityWebRequest(url, UnityWebRequest.kHttpVerbPOST)
        {
            uploadHandler = new UploadHandlerRaw(png) { contentType = "image/png" },
            downloadHandler = new DownloadHandlerBuffer()
        };
        return SendAsync(request, png.Length);
    }

    /// <summary>POST /reconstruct?format=sketch&amp;stream=1: the tokens as they are generated, then Response.Done.
    /// onTokens runs on the main thread. A server that gives up in the middle (time budget) answers Ok = false with its
    /// status and message, after the tokens already received.</summary>
    public async Task<Response> ReconstructSketchStreamAsync(byte[] png, string objectId, Action<int[]> onTokens)
    {
        var url = $"{BaseUrl}/reconstruct?format=sketch&stream=1&object_id={UnityWebRequest.EscapeURL(objectId)}";
        var handler = new TokenDownloadHandler();
        using var request = new UnityWebRequest(url, UnityWebRequest.kHttpVerbPOST)
        {
            uploadHandler = new UploadHandlerRaw(png) { contentType = "image/png" },
            downloadHandler = handler, timeout = TimeoutSeconds
        };
        var r = new Response { BytesUp = png.Length };
        string failure = null;
        var status = 0;
        handler.Parser.Tokens += onTokens;
        handler.Parser.Done += d => r.Done = d;
        handler.Parser.Failed += (message, code) => (failure, status) = (message, code);
        var timer = Stopwatch.StartNew();
        try
        {
            var op = request.SendWebRequest();
            while (!op.isDone)
                await Task.Yield();
        }
        catch (InvalidOperationException e)
        {
            r.ConnectionFailed = true;
            r.Error = e.Message;
            return r;
        }
        timer.Stop();
        r.RoundTripMs = timer.Elapsed.TotalMilliseconds;
        r.BytesDown = (int)handler.Received;
        r.StatusCode = status != 0 ? status : request.responseCode;
        if (r.Done == null)
        {
            var detail = failure ?? ErrorDetail(handler.Parser.Rest);
            r.ConnectionFailed = failure == null && request.result == UnityWebRequest.Result.ConnectionError;
            r.Error = detail.Length > 0 ? $"HTTP {r.StatusCode}: {detail}"
                : request.result == UnityWebRequest.Result.Success ? "the server ended the stream without a mesh"
                : request.error + (r.ConnectionFailed ? UnreachableHint : "");
            return r;
        }
        var d2 = r.Done;
        r.ServerMs = d2.server_ms;
        r.QueueMs = d2.queue_ms;
        r.InferenceMs = d2.inference_ms;
        r.Backend = d2.backend;
        r.Model = d2.model;
        r.ModelLabel = d2.label;
        r.BatchMax = Math.Max(1, d2.batch_max);
        r.FScore = d2.fscore;
        r.Precision = d2.precision;
        r.Recall = d2.recall;
        r.ChamferL2 = d2.chamfer_l2;
        r.Ok = true;
        return r;
    }

    string UnreachableHint => $"\nIs the server running and reachable at {BaseUrl}? On the PC: EdgeControl.exe, page Sessione " +
                              "(or python -m edge.server).";

    async Task<Response> SendAsync(UnityWebRequest request, int bytesUp)
    {
        var r = new Response { BytesUp = bytesUp };
        using (request)
        {
            request.timeout = TimeoutSeconds;
            var timer = Stopwatch.StartNew();
            try
            {
                var op = request.SendWebRequest();
                while (!op.isDone)
                    await Task.Yield();
            }
            catch (InvalidOperationException e)  // "Insecure connection not allowed"
            {
                r.ConnectionFailed = true;
                r.Error = e.Message + "\nUnity blocks plain http:// by default: Edit > Project Settings > Player > " +
                          "Other Settings > Allow downloads over HTTP = Always allowed";
                return r;
            }
            timer.Stop();
            r.RoundTripMs = timer.Elapsed.TotalMilliseconds;
            r.StatusCode = request.responseCode;

            if (request.result != UnityWebRequest.Result.Success)
            {
                var detail = ErrorDetail(request.downloadHandler?.text);
                r.Error = detail.Length > 0 ? $"HTTP {request.responseCode}: {detail}"
                                            : $"{request.error} {request.downloadHandler?.text}";
                if (request.result == UnityWebRequest.Result.ConnectionError)
                {
                    r.ConnectionFailed = true;
                    r.Error += UnreachableHint;
                }
                return r;
            }

            var headers = new Dictionary<string, string>(
                request.GetResponseHeaders() ?? new Dictionary<string, string>(), StringComparer.OrdinalIgnoreCase);
            r.Glb = request.downloadHandler.data;
            r.BytesDown = r.Glb?.Length ?? 0;
            r.ServerMs = Number(headers, "X-Server-Ms");
            r.QueueMs = Number(headers, "X-Queue-Ms");
            r.InferenceMs = Number(headers, "X-Inference-Ms");
            r.Backend = headers.TryGetValue("X-Backend", out var b) ? b : "";
            r.Model = headers.TryGetValue("X-Model", out var m) ? m : "";
            r.ModelLabel = headers.TryGetValue("X-Model-Label", out var l) ? l : r.Model;
            r.FScore = Number(headers, "X-FScore");
            r.Precision = Number(headers, "X-Precision");
            r.Recall = Number(headers, "X-Recall");
            r.ChamferL2 = Number(headers, "X-Chamfer-L2");
            r.QualityMs = Number(headers, "X-Quality-Ms");
            var together = Number(headers, "X-Batch-Max");
            r.BatchMax = double.IsNaN(together) ? 1 : (int)together;
            r.Ok = true;
            return r;
        }
    }

    [Serializable]
    class ErrorBody  // the server's errors are JSON {"detail": "..."} (FastAPI)
    {
        public string detail = "";
    }

    /// <summary>The "detail" of a JSON error answer, "" if the body is something else.</summary>
    static string ErrorDetail(string body)
    {
        if (string.IsNullOrEmpty(body) || !body.TrimStart().StartsWith("{"))
            return "";
        try
        {
            return JsonUtility.FromJson<ErrorBody>(body)?.detail ?? "";
        }
        catch (ArgumentException)
        {
            return "";
        }
    }

    static double Number(Dictionary<string, string> headers, string name) =>
        headers.TryGetValue(name, out var v) &&
        double.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out var d) ? d : double.NaN;
}
