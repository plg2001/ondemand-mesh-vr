using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

/// <summary>The first line of a mesh ({"start": {...}}): from points, what its tokens are and where they go in the object's
/// frame, (p - centre) * scale; from a sketch (MeshPad), the seed its random numbers come from.</summary>
[Serializable]
public class StreamStart
{
    public string pieces = "strips";  // or "vertices": FastMesh's, its triangles come all together at the end
    public double[] centre = { 0, 0, 0 };
    public double scale = 1;
    public int seed;
}

/// <summary>The last line of a streamed reconstruction ({"done": {...}}, edge/server.py done_line): what the .glb
/// answer says in its headers, and how to put the tokens' triangles in the mesh's frame: (p - centre) * scale, the
/// first raw_triangles of them; or the finished mesh itself, when it is not made of them. NaN = not measured.</summary>
[Serializable]
public class StreamDone
{
    public double server_ms, queue_ms, inference_ms, first_triangle_ms;
    public string backend = "", model = "", label = "";
    public int tokens, steps, triangles, vertices, raw_triangles, batch_max = 1;
    public double[] centre = { 0, 0, 0 };
    public double scale = 1;
    public bool truncated, shared;  // shared: the mesh had been made, or begun, for another request
    public double fscore = double.NaN, precision = double.NaN, recall = double.NaN, chamfer_l2 = double.NaN;
    public string glb = "";  // base64
}

/// <summary>A streamed request seen by whoever may do without it: its name for the server (POST /help), what has come so far,
/// and Stop, when its mesh is no longer wanted.</summary>
public sealed class StreamHandle
{
    public readonly string Name = Guid.NewGuid().ToString("N").Substring(0, 12);

    public bool Stopped { get; private set; }

    /// <summary>Since when (realtimeSinceStartup) the object has been waiting for its turn, after some pieces: the server says it
    /// every second in which it has no tokens for it. -1 = it is growing, or nothing has come yet.</summary>
    public double StillSince { get; private set; } = -1;

    double _grew = -1;

    public void Heard(int tokens)
    {
        if (tokens > 0)
            (_grew, StillSince) = (Time.realtimeSinceStartupAsDouble, -1);
    }

    public void Waits()
    {
        if (_grew >= 0)
            StillSince = _grew;
    }

    public void Stop() => Stopped = true;
}

/// <summary>
/// The server's answer to POST /reconstruct?...&amp;stream=1, read as it arrives: one JSON object per line, {"start": ...}
/// first (from points, and from MeshPad's sketches), {"t": [token ids]} after each decoder pass, {"wait": requests waiting} when the server is silent for a second, and
/// {"done": ...} or {"error": ..., "status": ...} at the end. Bytes may be split anywhere (in the middle of a character too).
/// </summary>
public sealed class StreamParser
{
    public event Action<StreamStart> Started;
    public event Action<int[]> Tokens;
    public event Action<int> Waiting;
    public event Action<StreamDone> Done;
    public event Action<string, int> Failed;

    /// <summary>Text after the last line: an HTTP error's body (no newline), or an answer cut short.</summary>
    public string Rest => Encoding.UTF8.GetString(_line.ToArray());

    readonly List<byte> _line = new List<byte>(4096);

    [Serializable]
    class StartLine { public StreamStart start = new StreamStart(); }

    [Serializable]
    class TokensLine { public int[] t; }

    [Serializable]
    class WaitLine { public int wait; }

    [Serializable]
    class DoneLine { public StreamDone done = new StreamDone(); }

    [Serializable]
    class ErrorLine { public string error = ""; public int status; }

    public void Feed(byte[] data, int length)
    {
        for (var i = 0; i < length; i++)
        {
            if (data[i] != (byte)'\n')
            {
                _line.Add(data[i]);
                continue;
            }
            var line = Encoding.UTF8.GetString(_line.ToArray());
            _line.Clear();
            Read(line);
        }
    }

    void Read(string line)
    {
        if (line.StartsWith("{\"t\""))  // each line has one key, the server writes it first
            Tokens?.Invoke(JsonUtility.FromJson<TokensLine>(line).t ?? Array.Empty<int>());
        else if (line.StartsWith("{\"wait\""))
            Waiting?.Invoke(JsonUtility.FromJson<WaitLine>(line).wait);
        else if (line.StartsWith("{\"start\""))
            Started?.Invoke(JsonUtility.FromJson<StartLine>(line).start);
        else if (line.StartsWith("{\"done\""))
            Done?.Invoke(JsonUtility.FromJson<DoneLine>(line).done);
        else if (line.StartsWith("{\"error\""))
        {
            var e = JsonUtility.FromJson<ErrorLine>(line);
            Failed?.Invoke(e.error, e.status);
        }
    }
}

/// <summary>The download side of a streamed request: what arrives goes straight to a StreamParser (main thread).</summary>
public sealed class TokenDownloadHandler : DownloadHandlerScript
{
    public readonly StreamParser Parser = new StreamParser();

    /// <summary>Bytes received so far.</summary>
    public long Received { get; private set; }

    public TokenDownloadHandler() : base(new byte[16384]) { }  // its own buffer: no allocation per packet

    protected override bool ReceiveData(byte[] data, int dataLength)
    {
        if (data == null || dataLength == 0)
            return true;
        Received += dataLength;
        Parser.Feed(data, dataLength);
        return true;
    }
}
