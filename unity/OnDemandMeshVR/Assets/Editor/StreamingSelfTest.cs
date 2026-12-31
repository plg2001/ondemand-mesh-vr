using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using OnDevice;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

/// <summary>
/// Checks the mesh shown while it is generated (README 9.3b) without a headset, in batch mode (Unity closed; exit code
/// 0 = passed):
///   Unity.exe -batchmode -projectPath unity/OnDemandMeshVR -executeMethod StreamingSelfTest.RunFromCommandLine
/// StripDecoder against MeshPad's detokenizer on MeshInPainting's real sequences and on random ones, the server's lines
/// split at any byte, the growing mesh, the CSVs of an older app put aside;
///   ... -executeMethod StreamingSelfTest.RunSceneFromCommandLine -streamServer URL -streamOutput DIR
///     -streamExpect growing|shared|whole|partial|restart|reserve|help|return|split|device [-streamMeshes DIR -streamPackage DIR
///     -streamModel meshinpainting|meshpad|meshanything|fastmesh (the model here; the first two for reserve, return, split)
///     -streamClose ID,ID (pictures from close by)]
/// the app itself: SampleScene in Play mode against a running server, with every object in view (see Scene).
/// </summary>
public static class StreamingSelfTest
{
    static readonly List<string> Failures = new List<string>();

    static void Check(bool ok, string what)
    {
        if (ok)
            return;
        Failures.Add(what);
        Debug.LogError($"[StreamingSelfTest] FAILED: {what}");
    }

    [MenuItem("Tools/On-device/Self-test streaming")]
    static void Menu() => Run();

    public static void RunFromCommandLine()
    {
        var ok = false;
        try
        {
            ok = Run();
        }
        catch (Exception e)
        {
            Debug.LogError($"[StreamingSelfTest] {e}");
        }
        EditorApplication.Exit(ok ? 0 : 1);
    }

    static bool Run()
    {
        Failures.Clear();
        Strips();
        Lines();
        Growing();
        Placed();
        Dots();
        Clouds();
        Sequences();
        Turns();
        Draws();
        Weights();
        Csv();
        Debug.Log($"[StreamingSelfTest] SELFTEST {(Failures.Count == 0 ? "PASSED" : $"FAILED: {Failures.Count}")}");
        return Failures.Count == 0;
    }

    // ------------------------------------------------------------------ tokens -> triangles
    static float[] Reference(IReadOnlyList<int> raw)
    {
        // as the app ends a generation: the implicit bos first, specials -1, coordinates shifted
        var sequence = new List<int> { MeshPadSampling.Bos };
        sequence.AddRange(raw);
        sequence.Add(MeshPadSampling.Eos);
        var tri = MeshPadSampling.Detokenize(MeshPadSampling.MeshTokens(sequence, sequence.Count + 2), out _);
        var first = 0;  // a first strip of fewer than 3 vertices: Detokenize returns a triangle of its start values
        while (first < raw.Count && raw[first] > 2 && raw[first] < 131)
            first++;
        return first < 9 ? new float[0] : tri;
    }

    /// <summary>The tokens MeshInPainting generated for demo_room's 12 objects.</summary>
    static List<List<int>> RealSequences()
    {
        var file = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "..",
            "benchmarks/results/analisi_passaggi_20261211/exp3/generations.json"));
        var sequences = new List<List<int>>();
        if (File.Exists(file))  // {"chair_01": {"tokens": [39, 116, ...], ...}, ...}
            foreach (Match m in Regex.Matches(File.ReadAllText(file), "\"tokens\":\\s*\\[([0-9,\\s]+)\\]"))
                sequences.Add(m.Groups[1].Value.Split(',').Select(s => int.Parse(s.Trim())).ToList());
        Check(sequences.Count == 12, $"real sequences: {sequences.Count}, 12 expected ({file})");
        return sequences;
    }

    static void Strips()
    {
        var sequences = RealSequences();
        var rng = new System.Random(0);
        for (var i = 0; i < 60; i++)
        {
            var s = new List<int>();
            for (var strip = 0; strip < rng.Next(1, 9); strip++)
            {
                var n = rng.NextDouble() < 0.85 ? 3 * rng.Next(3, 9) : rng.Next(1, 20);
                for (var k = 0; k < n; k++)
                    s.Add(rng.Next(3, 131));
                s.Add(131);
            }
            if (rng.NextDouble() < 0.3)
                s.Insert(rng.Next(0, s.Count), 2);
            s.Add(1);
            sequences.Add(s);
        }
        var bad = 0;
        foreach (var s in sequences)
            foreach (var length in new[] { s.Count, rng.Next(0, s.Count + 1), rng.Next(0, s.Count + 1) })
            {
                var prefix = s.GetRange(0, length);
                var decoder = new StripDecoder();
                var completed = prefix.Count(t => decoder.Add(t));
                if (!decoder.Triangles.SequenceEqual(Reference(prefix)) || completed * 9 != decoder.Triangles.Count)
                    bad++;
            }
        Check(bad == 0, $"StripDecoder differs from Detokenize on {bad} of {3 * sequences.Count} sequences");
    }

    // ------------------------------------------------------------------ the server's lines
    static void Lines()
    {
        const string text =
            "{\"start\": {\"pieces\": \"vertices\", \"centre\": [0.5, 0.0, -0.25], \"scale\": 1.25}}\n" +
            "{\"wait\": 2}\n{\"t\": [39, 116, 9, 63]}\n{\"t\": [1]}\n" +
            "{\"done\": {\"server_ms\": 1234.5, \"queue_ms\": 1.5, \"inference_ms\": 1200.0, \"label\": \"MeshInPainting\", " +
            "\"tokens\": 5, \"steps\": 2, \"triangles\": 12, \"vertices\": 8, \"raw_triangles\": 14, \"centre\": [0.1, -0.2, 0.3], " +
            "\"scale\": 1.01, \"truncated\": false, \"batch_max\": 3, \"first_triangle_ms\": 401.1, \"fscore\": 0.36, \"glb\": \"Z2xURg==\"}}\n";
        var bytes = Encoding.UTF8.GetBytes(text);
        var rng = new System.Random(1);
        for (var trial = 0; trial < 20; trial++)
        {
            var parser = new StreamParser();
            var log = new List<string>();
            parser.Started += s => log.Add(FormattableString.Invariant($"start {s.pieces} {s.centre[0]} {s.centre[2]} {s.scale}"));
            parser.Tokens += ids => log.Add("t " + string.Join(",", ids));
            parser.Waiting += n => log.Add($"wait {n}");
            parser.Done += d => log.Add(FormattableString.Invariant(
                $"done {d.server_ms} {d.triangles} {d.raw_triangles} {d.centre.Length} {d.scale} {d.fscore} {double.IsNaN(d.recall)} {Encoding.ASCII.GetString(Convert.FromBase64String(d.glb))}"));
            parser.Failed += (e, s) => log.Add($"error {s} {e}");
            for (var at = 0; at < bytes.Length;)  // any split, as the network delivers them
            {
                var n = Math.Min(bytes.Length - at, rng.Next(1, 40));
                var chunk = new byte[n];
                Array.Copy(bytes, at, chunk, 0, n);
                parser.Feed(chunk, n);
                at += n;
            }
            var want = new[] { "start vertices 0.5 -0.25 1.25", "wait 2", "t 39,116,9,63", "t 1", "done 1234.5 12 14 3 1.01 0.36 True glTF" };
            Check(log.SequenceEqual(want), $"lines: {string.Join(" | ", log)}");
            if (Failures.Count > 0)
                return;
        }
        var sketch = new StreamParser();  // a sketch's first line only says the seed: its strips are in the model's frame
        StreamStart first = null;
        sketch.Started += s => first = s;
        var seeded = Encoding.UTF8.GetBytes("{\"start\": {\"seed\": 2}}\n");
        sketch.Feed(seeded, seeded.Length);
        Check(first != null && first.seed == 2 && PiecesFrame.Of(first).Same(PiecesFrame.Model), $"a sketch's start: {first?.seed}, {first?.pieces}, {first?.scale}");

        var failing = new StreamParser();
        string failure = null;
        failing.Failed += (e, s) => failure = $"{s} {e}";
        var line = Encoding.UTF8.GetBytes("{\"error\": \"time budget of 60 s exceeded (caffè)\", \"status\": 504}\n");
        var cut = Array.IndexOf(line, (byte)0xC3) + 1;  // in the middle of the two bytes of è
        failing.Feed(line, cut);
        failing.Feed(line.Skip(cut).ToArray(), line.Length - cut);
        Check(failure == "504 time budget of 60 s exceeded (caffè)", $"error line: {failure}");
        var http = new StreamParser();
        var refused = Encoding.UTF8.GetBytes("{\"detail\": \"object 'a' is not served by this server\"}");
        http.Feed(refused, refused.Length);
        Check(http.Rest.Contains("not served"), $"an HTTP error's body: {http.Rest}");
    }

    // ------------------------------------------------------------------ the mesh that grows
    static void Growing()
    {
        var g = new GrowingMesh();
        Check(!g.Update(0) && g.Mesh == null, "an empty growing mesh was shown");
        g.Add(new[] { 39, 116, 9, 63, 116, 9 });
        Check(!g.Update(1), "shown before its first triangle");
        g.Add(new[] { 63, 4, 9 });  // the third vertex
        Check(g.Update(2) && g.Triangles == 1 && g.Mesh.vertexCount == 3 && g.Tokens == 9, "first triangle not shown");
        g.Add(new[] { 39, 4, 9 });
        Check(!g.Update(2.05), "updated twice within 100 ms");
        Check(g.Update(2.11) && g.Mesh.vertexCount == 6, "second triangle not shown");
        var v = g.Mesh.vertices;
        // model frame -> Unity: x negated (the coordinates are (token - 3) / 128 - 0.5)
        Check(Mathf.Abs(v[0].x + ((39 - 3) / 128f - 0.5f)) < 1e-6f && Mathf.Abs(v[0].y - ((116 - 3) / 128f - 0.5f)) < 1e-6f,
              $"first vertex {v[0]}");
        UnityEngine.Object.DestroyImmediate(g.Mesh);

        // a triangle without area, and one already there turned the other way: neither is part of the mesh
        var g2 = new GrowingMesh();
        int[] p = { 10, 10, 10 }, q = { 10, 10, 20 }, r = { 10, 20, 10 }, line = { 10, 10, 40 };
        const int separator = 131;
        g2.Add(p.Concat(q).Concat(line).Append(separator).Concat(p).Concat(q).Concat(r).Append(separator)
                .Concat(q).Concat(p).Concat(r).ToArray());
        Check(g2.Update(0) && g2.Triangles == 1 && g2.Decoder.Triangles.Count == 27, $"{g2.Triangles} triangles kept of 3, 1 expected");
        Check(g2.Finished(1, new double[3], 1).Length == 0 && g2.Finished(2, new double[3], 1).Length == 9, "triangles beyond the server's");
        UnityEngine.Object.DestroyImmediate(g2.Mesh);

        // a whole mesh, a pass at a time: at the end the vertices, faces and normals of the server's clean-up of it
        foreach (var tokens in RealSequences())
        {
            var growing = new GrowingMesh();
            var now = 0.0;
            for (var at = 0; at < tokens.Count; at += 3)
            {
                growing.Add(tokens.GetRange(at, Math.Min(3, tokens.Count - at)).ToArray());
                growing.Update(now += 0.035);
            }
            growing.Update(double.PositiveInfinity);
            var raw = growing.Decoder.Triangles.ToArray();
            var (corners, faces) = FastMeshMesh.Clean(raw, Enumerable.Range(0, raw.Length / 3).ToList());
            var want = FastMeshMesh.Soup(corners, faces);
            Check(growing.Finished(raw.Length / 9, new double[3], 1).Zip(want, (x, y) => Math.Abs(x - y)).All(e => e < 1e-6) &&
                  growing.Triangles == faces.Length / 3, $"{growing.Triangles} triangles kept, {faces.Length / 3} expected");
            var finished = OnDeviceReconstructor.BuildMesh(want, true);
            Check(growing.Mesh.triangles.SequenceEqual(finished.triangles) && growing.Tokens == tokens.Count,
                  $"growing mesh: {growing.Mesh.triangles.Length / 3} faces, {finished.triangles.Length / 3} expected");
            Check(Near(growing.Mesh.vertices, finished.vertices) && Near(growing.Mesh.normals, finished.normals),
                  "the growing mesh differs from the finished one");
            UnityEngine.Object.DestroyImmediate(growing.Mesh);
            UnityEngine.Object.DestroyImmediate(finished);
        }
    }

    /// <summary>From points: the pieces are from the first one where the finished mesh will be, and the bos that MeshPad and
    /// MeshAnything V2 generate first does not stop them.</summary>
    static void Placed()
    {
        var frame = new PiecesFrame { Centre = new[] { 0.1, -0.2, 0.3 }, Scale = 1.5 };
        foreach (var tokens in RealSequences().Take(3))
        {
            var growing = new GrowingMesh(frame);
            growing.Add(new[] { 0 });
            growing.Add(tokens.ToArray());
            growing.Update(0);
            var finished = OnDeviceReconstructor.BuildMesh(growing.Finished(int.MaxValue, frame.Centre, frame.Scale), true);
            Check(growing.Triangles > 10 && Near(growing.Mesh.vertices, finished.vertices) && Near(growing.Mesh.normals, finished.normals),
                  $"{growing.Triangles} pieces are not where the finished mesh is");
            Check(growing.Mesh.vertices.All(v => growing.Mesh.bounds.Contains(v)), "pieces out of the mesh's bounds: they would not be drawn");
            UnityEngine.Object.DestroyImmediate(growing.Mesh);
            UnityEngine.Object.DestroyImmediate(finished);
        }
        var sequence = new MeshSequence();
        sequence.Place(frame);
        sequence.Add(0, new[] { 10, 10, 10, 20, 10, 10, 10, 20, 10 });
        sequence.Growing.Update(0);
        var shown = sequence.Growing;
        sequence.Place(new PiecesFrame { Centre = new[] { 0.1, -0.2, 0.3 }, Scale = 1.5 });  // asked again: the server repeats it
        Check(sequence.Growing == shown && shown.Triangles == 1, "the pieces shown were thrown away when the server repeated where they go");
        UnityEngine.Object.DestroyImmediate(shown.Mesh);
    }

    /// <summary>FastMesh's tokens: its vertices as dots, each as soon as its token arrives.</summary>
    static void Dots()
    {
        var rng = new System.Random(2);
        var tokens = new List<int> { 0 };
        for (var block = 0; block < 40; block++)
        {
            tokens.Add(rng.Next(3, 515));
            for (var k = rng.Next(1, 5); k > 0; k--)
                tokens.Add(rng.Next(515, 4611));
        }
        tokens.Add(1);
        var want = FastMeshMesh.Vertices(MeshPadSampling.MeshTokens(tokens, tokens.Count + 2));
        var frame = new PiecesFrame { Vertices = true, Centre = new[] { 0.0, 0.25, 0.0 }, Scale = 2 };
        var growing = new GrowingMesh(frame);
        var now = 0.0;
        var before = 0;
        foreach (var t in tokens)
        {
            growing.Add(new[] { t });
            growing.Update(now += 1);
            Check(growing.Vertices >= before, "vertices lost");
            before = growing.Vertices;
        }
        Check(growing.Any && growing.Triangles == 0 && growing.Vertices == want.Length / 3 && growing.Mesh.vertexCount == 2 * want.Length,
              $"{growing.Vertices} vertices shown, {want.Length / 3} expected");
        var v = growing.Mesh.vertices;
        var off = 0;
        for (var i = 0; i < growing.Vertices; i++)
        {
            var centre = Vector3.zero;
            for (var k = 0; k < 6; k++)
                centre += v[6 * i + k] / 6f;
            if ((centre - frame.Place(want[3 * i], want[3 * i + 1], want[3 * i + 2])).magnitude > 1e-5f)
                off++;
        }
        Check(off == 0, $"{off} vertices out of place");
        var (n, f) = (growing.Mesh.normals, growing.Mesh.triangles);
        for (var i = 0; i < 24; i += 3)  // faces wound as Unity wants them, seen from outside
            Check(Vector3.Dot(Vector3.Cross(v[f[i + 1]] - v[f[i]], v[f[i + 2]] - v[f[i]]), n[f[i]] + n[f[i + 1]] + n[f[i + 2]]) > 0, "a dot inside out");
        UnityEngine.Object.DestroyImmediate(growing.Mesh);
    }

    /// <summary>From points: the cloud gives way to the pieces that reach it and stays everywhere else (MeshAnything V2
    /// began the laptop with triangles of 3 mm: with the whole cloud gone at the first one, the object had vanished).</summary>
    static void Clouds()
    {
        var go = new GameObject("cloud");
        var cloud = go.AddComponent<PointCloudRenderer>();
        const float size = 0.01f;
        var drawn = new ParticleSystem.Particle[4000];
        ParticleSystem.Particle[] All() => drawn.Take(go.GetComponent<ParticleSystem>().GetParticles(drawn)).ToArray();
        int Drawn() => All().Count(q => q.startSize <= size);
        // the mesh's last vertex is marked by a larger point, of another colour; the others are dimmer and smaller meanwhile
        bool Marked(Vector3 at) => All().Count(q => q.startSize > size) == 1 && All().Any(q => q.startSize > size && (q.position - at).magnitude < 1e-5f) &&
                                   All().All(q => q.startSize > size || (q.startSize < size && q.startColor.g is > 60 and < 160));
        bool Plain() => All().All(q => q.startSize == size && q.startColor.g == 255);
        const int separator = 131;
        int[] Plate(int y) => new[] { 10, y, 10, 10, y, 120, 120, y, 10, 120, y, 120, separator };  // two triangles
        foreach (var frame in new[] { PiecesFrame.Model, new PiecesFrame { Centre = new[] { 0.1, -0.2, 0.3 }, Scale = 1.5 } })
        {
            Vector3 At(int x, int y, int z) => frame.Place((x - 3) / 128f - 0.5f, (y - 3) / 128f - 0.5f, (z - 3) / 128f - 0.5f);
            var points = new List<Vector3>();
            foreach (var y in new[] { 10, 110 })
                for (var x = 10; x <= 120; x += 11)
                    for (var z = 10; z <= 120; z += 11)
                        points.Add(At(x, y, z));  // 121 on each plate
            points.Add(At(60, 10, 60) + 0.02f * Vector3.up);    // on the lower one, for a model that is not exact
            points.Add(At(60, 10, 60) + 0.06f * Vector3.up);    // above it
            points.Add(At(10, 10, 60) + 0.05f * Vector3.right);  // beside it (x is negated)
            var all = points.Count;
            cloud.Show(points.ToArray(), null, size, Color.white);
            Check(cloud.Left == all && Drawn() == all && Plain(), $"{Drawn()} points drawn of {all}");

            var growing = new GrowingMesh(frame);
            growing.Add(new[] { 0 }.Concat(new[] { 10, 10, 10, 11, 10, 10, 10, 10, 11, separator }).ToArray());  // a crumb
            growing.Update(0);
            cloud.GiveWay(growing);
            Check(cloud.Left >= all - 4 && cloud.Left < all, $"{all - cloud.Left} points gone for a triangle of one step");
            Check(Marked(At(10, 10, 11)), "the last vertex is not marked, or the points left are as bright as before");
            growing.Add(Plate(10));
            growing.Update(1);
            cloud.GiveWay(growing);
            Check(cloud.Left == 123 && Drawn() == 123, $"{cloud.Left} points left over a plate, {Drawn()} drawn, 123 expected");
            growing.Add(Plate(110));
            growing.Update(2);
            cloud.GiveWay(growing);
            Check(cloud.Left == 2 && Drawn() == 2, $"{cloud.Left} points left, {Drawn()} drawn, 2 expected");
            Check(Marked(At(120, 110, 120)), "the mark did not follow the last vertex");
            cloud.Unmark();  // nobody writes the mesh any more: the server gave up, or was lost
            Check(cloud.Left == 2 && All().Length == 2 && All().All(q => q.startSize < size), "the mark stayed, or points left with it");

            var again = new GrowingMesh(frame);  // some tokens changed: the mesh starts over, without the lower plate
            again.Add(Plate(110));
            again.Update(3);
            cloud.GiveWay(again);
            Check(cloud.Left == 124, $"{cloud.Left} points left after a correction, 124 expected");
            cloud.Visible = false;
            Check(cloud.Left == 0, "points counted while hidden");
            cloud.Restore();
            Check(cloud.Left == all && Drawn() == all && cloud.Visible && Plain(), $"{cloud.Left} points of {all} back, or not as they were");
            UnityEngine.Object.DestroyImmediate(growing.Mesh);
            UnityEngine.Object.DestroyImmediate(again.Mesh);

            // FastMesh: a dot among the points would not be seen, so it takes those around it
            var dots = new GrowingMesh(new PiecesFrame { Vertices = true });
            dots.Add(new[] { 0, 3, 515 });  // the first vertex of the first block: the grid's corner
            dots.Update(0);
            var corner = new Vector3(0.5f, -0.5f, -0.5f);
            cloud.Show(new[] { corner, corner + 0.06f * Vector3.up, corner + 0.1f * Vector3.up }, null, size, Color.white);
            cloud.GiveWay(dots);
            Check(cloud.Left == 1 && Drawn() == 1 && Marked(corner), $"{cloud.Left} points left around a dot, 1 expected, or no mark on it");
            UnityEngine.Object.DestroyImmediate(dots.Mesh);
        }

        // a triangle too small for Unity to give it a normal reaches what is at it, not everything
        var tiny = new GrowingMesh(new PiecesFrame { Scale = 0.1 });
        tiny.Add(new[] { 10, 10, 10, 11, 10, 10, 10, 10, 11, separator });
        tiny.Update(0);
        cloud.Show(new[] { tiny.Head, tiny.Head + Vector3.right }, null, size, Color.white);
        cloud.GiveWay(tiny);
        Check(tiny.Mesh.normals[0] == Vector3.zero && cloud.Left == 1, $"{cloud.Left} points left by a triangle without a normal, 1 expected");
        UnityEngine.Object.DestroyImmediate(tiny.Mesh);

        // real meshes, a pass at a time, over a cloud of their own points: every point goes, each in its turn
        foreach (var tokens in RealSequences())
        {
            var whole = new GrowingMesh();
            whole.Add(tokens.ToArray());
            whole.Update(0);
            var v = whole.Mesh.vertices;
            var points = Enumerable.Range(0, v.Length / 3).Select(i => (v[3 * i] + v[3 * i + 1] + v[3 * i + 2]) / 3).ToArray();
            cloud.Show(points, null, size, Color.white);
            var growing = new GrowingMesh();
            int before = points.Length, back = 0, early = 0;
            for (var at = 0; at < tokens.Count; at += 3)
            {
                growing.Add(tokens.GetRange(at, Math.Min(3, tokens.Count - at)).ToArray());
                if (!growing.Update(at))
                    continue;
                cloud.GiveWay(growing);
                back += cloud.Left > before ? 1 : 0;
                before = cloud.Left;
                early += cloud.Left == 0 && growing.Triangles < whole.Triangles / 2 ? 1 : 0;
            }
            Check(cloud.Left == 0 && Drawn() == 0 && back == 0 && early == 0,
                  $"{cloud.Left} of {points.Length} points left under a whole mesh, {Drawn()} drawn, {back} times some came back, {early} too early");
            UnityEngine.Object.DestroyImmediate(whole.Mesh);
            UnityEngine.Object.DestroyImmediate(growing.Mesh);
        }
        UnityEngine.Object.DestroyImmediate(go);
    }

    // ------------------------------------------------------------------ a mesh passed from one generator to another
    static void Turns()
    {
        var s = new MeshSequence();
        s.Add(0, new[] { 5, 6, 7, 8 });
        Check(s.Agrees(2, new[] { 7, 8, 9 }) && s.Agrees(4, new[] { 1 }) && s.Agrees(1, new[] { 6 }), "tokens that continue the sequence are refused");
        Check(!s.Agrees(2, new[] { 7, 9 }) && !s.Agrees(5, new[] { 1 }), "tokens of another sequence are taken for this one's");
        // an object stands still from its last tokens on, once the server says that it waits
        var (handle, parser) = (new StreamHandle(), new StreamParser());
        parser.Tokens += ids => handle.Heard(ids.Length);
        parser.Waiting += _ => handle.Waits();
        void Say(string line) => parser.Feed(Encoding.UTF8.GetBytes(line + "\n"), line.Length + 1);
        Say("{\"wait\": 3}");
        Check(handle.StillSince < 0, "an object that has not begun counts as left half-way");
        Say("{\"t\": [5, 6]}");
        Check(handle.StillSince < 0, "an object that grows counts as still");
        Say("{\"wait\": 3}");
        var since = handle.StillSince;
        Say("{\"wait\": 3}");
        Check(since >= 0 && since == handle.StillSince, "an object that waits does not count as still since its last tokens");
        Say("{\"t\": [7]}");
        Check(handle.StillSince < 0, "an object that goes on still counts as waiting");
        Check(handle.Name.Length == 12 && handle.Name != new StreamHandle().Name, "two requests with the same name");
    }

    static void Sequences()
    {
        foreach (var tokens in RealSequences())
        {
            var whole = new GrowingMesh();
            whole.Add(tokens.ToArray());
            whole.Update(0);
            var s = new MeshSequence();
            var half = tokens.Count / 6 * 3;
            s.Add(0, tokens.GetRange(0, half));
            s.Growing.Update(0);
            var (mesh, shown) = (s.Growing, s.Growing.Triangles);
            // the edge asked again: the same tokens, a few at a time; lost again before it got to the end
            for (var at = 0; at < half - 10;)
                at = s.Add(at, tokens.GetRange(at, Math.Min(7, half - 10 - at)));
            Check(s.Growing == mesh && !s.Growing.Update(1) && s.Growing.Triangles == shown && s.Ids.Count == half,
                  $"repeated tokens changed the mesh: {shown} -> {s.Growing.Triangles} triangles");
            s.Add(half, tokens.GetRange(half, tokens.Count - half));  // the headset goes on from the end
            s.Growing.Update(2);
            Check(s.Ids.SequenceEqual(tokens) && s.Growing.Triangles == whole.Triangles && s.Corrections == 0,
                  $"{s.Growing.Triangles} triangles after the passage, {whole.Triangles} expected");

            // placed without the server as the server places its own: the box of what its clean-up leaves
            var raw = whole.Decoder.Triangles.ToArray();
            var (corners, faces) = FastMeshMesh.Clean(raw, Enumerable.Range(0, raw.Length / 3).ToList());
            var (a, b) = (OnDeviceReconstructor.BuildMesh(s.Growing.Finished(), true),
                          OnDeviceReconstructor.BuildMesh(FastMeshMesh.Soup(corners, faces)));
            Check((a.bounds.center - b.bounds.center).magnitude < 1e-4f && (a.bounds.size - b.bounds.size).magnitude < 1e-4f,
                  $"finished here: box {a.bounds}, {b.bounds} expected");
            UnityEngine.Object.DestroyImmediate(a);
            UnityEngine.Object.DestroyImmediate(b);
            UnityEngine.Object.DestroyImmediate(whole.Mesh);
            UnityEngine.Object.DestroyImmediate(s.Growing.Mesh);
        }
        var c = new MeshSequence();  // a near-tie: the second generator chose another token
        c.Add(0, new[] { 10, 10, 10, 20, 10, 10, 10, 20, 10, 30, 30, 30 });
        c.Add(0, new[] { 10, 10, 10, 20, 10, 10, 10, 40, 10 });
        Check(c.Corrections == 1 && c.Ids.SequenceEqual(new[] { 10, 10, 10, 20, 10, 10, 10, 40, 10 }) &&
              c.Growing.Update(0) && c.Growing.Triangles == 1, $"corrected sequence: {string.Join(",", c.Ids)}");
        UnityEngine.Object.DestroyImmediate(c.Growing.Mesh);
        Check(new GrowingMesh().Finished().Length == 0, "a mesh out of nothing");

        var again = new MeshSequence();  // MeshPad samples: the edge that is back says with which seed
        again.Begin(1);
        again.Add(0, new[] { 10, 10, 10, 20, 10, 10, 10, 40, 10 });
        again.Begin(1);
        Check(again.Seed == 1 && again.Ids.Count == 9 && again.Corrections == 0, $"the same seed: {again.Ids.Count} tokens left of 9");
        again.Begin(0);  // another mesh: nothing of the one before belongs to it
        Check(again.Seed == 0 && again.Ids.Count == 0 && !again.Growing.Update(0), $"another seed: {again.Ids.Count} tokens left");
    }

    // ------------------------------------------------------------------ a sampled mesh passed from the edge to the headset
    /// <summary>The headset goes on with the random numbers the edge would have drawn: one for each of its passes, which are
    /// told from the tokens (an x brings y and z, a special token comes alone).</summary>
    static void Draws()
    {
        for (ulong seed = 0; seed < 3; seed++)
        {
            var (all, late) = (new MeshPadSampling.SplitMix64(seed), new MeshPadSampling.SplitMix64(seed));
            for (var i = 0; i < 1000; i++)
                all.Next();
            late.Skip(990);
            late.Skip(10);
            Check(all.Next() == late.Next(), $"seed {seed}: another number after 1000 skipped");
        }
        // bos | x y z | sep | x y z (its z looks like a separator) | eos
        var tokens = new[] { 0, 10, 11, 12, 131, 13, 14, 131, 1 };
        Check(MeshPadSampling.PassesOf(tokens) == 5 && MeshPadSampling.PassesOf(tokens, false) == 9 &&
              MeshPadSampling.PassesOf(Array.Empty<int>()) == 0, $"{MeshPadSampling.PassesOf(tokens)} passes, 5 expected");
    }

    /// <summary>The identity of a package's weights, the same as the server's (tests/test_ondevice.py has the same example).</summary>
    static void Weights()
    {
        string Of(string source) => MeshPadRuntime.WeightsOf(Newtonsoft.Json.Linq.JToken.Parse(source));
        var (a, b, c) = (new string('a', 64), new string('b', 64), new string('c', 64));
        var id = Of($"{{\"speculator.pth\": \"{b}\", \"addition.pth\": \"{a}\", \"radio\": \"{c}\"}}");
        Check(id == "e1f4d4a400a99dee", $"weights {id}");
        Check(Of($"{{\"radio\": \"{c}\", \"speculator.pth\": null}}") == "" && Of("{}") == "" && MeshPadRuntime.WeightsOf(null) == "",
              "weights of a package that does not say them");

        // the reserve goes on from the server's tokens: only with the same model and the same weights
        bool Fits(string health) => OnDeviceReconstructor.SameModel("meshpad", "f58c", JsonUtility.FromJson<EdgeClient.Health>(health));
        Check(Fits("{\"model\": \"meshpad\", \"weights\": \"f58c\"}") && Fits("{\"model\": \"meshpad\"}"),
              "the server of the reserve's model, also one that does not say its weights, is refused");
        Check(!Fits("{\"model\": \"meshpad\", \"weights\": \"0000\"}"), "a server with other weights is taken for the reserve's");
        Check(!Fits("{\"model\": \"meshinpainting\"}"), "a server with another model is taken for the reserve's");
    }

    static bool Near(Vector3[] a, Vector3[] b) =>
        a.Length == b.Length && a.Zip(b, (x, y) => (x - y).magnitude).All(d => d < 1e-4f);

    // ------------------------------------------------------------------ CSVs of an older app
    static void Csv()
    {
        var folder = Path.Combine(Path.GetTempPath(), "streaming_selftest_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try
        {
            CsvLog.Folder = folder;
            File.WriteAllText(Path.Combine(folder, "edge_timings.csv"), "timestamp,label\n2026-12-01,old\n");
            CsvLog.Append("edge_timings.csv", "timestamp,label,first_ms", "2026-12-12,new,401.0");
            CsvLog.Append("edge_timings.csv", "timestamp,label,first_ms", "2026-12-12,new2,402.0");
            var now = File.ReadAllLines(Path.Combine(folder, "edge_timings.csv"));
            var old = Directory.GetFiles(folder, "*_old.csv");
            Check(now.Length == 3 && now[0] == "timestamp,label,first_ms" && now[2].StartsWith("2026-12-12,new2"),
                  $"csv: {string.Join(" / ", now)}");
            Check(old.Length == 1 && File.ReadAllText(old[0]).Contains("2026-12-01,old"), "the old csv was not put aside");
        }
        finally
        {
            CsvLog.Folder = null;
            Directory.Delete(folder, true);
        }
    }

    // ------------------------------------------------------------------ the app against a server
    const string ServerKey = "StreamingSelfTest.server", ExpectKey = "StreamingSelfTest.expect",
                 OutputKey = "StreamingSelfTest.output", MeshesKey = "StreamingSelfTest.meshes", WorkersKey = "StreamingSelfTest.workers", SettleKey = "StreamingSelfTest.settle",
                 CloseKey = "StreamingSelfTest.close", ObjectsKey = "StreamingSelfTest.objects",
                 ModelKey = "StreamingSelfTest.model";
    const double GiveUpSeconds = 400, QuietSeconds = 12;  // no object is asked for again in the last QuietSeconds
    static readonly double[] PictureTimes = { 0.6, 1.5, 3, 6, 10, 15, 20, 30 };  // seconds after the first request

    /// <summary>
    /// Opens SampleScene with a plain camera that sees every object instead of the XR rig, and enters Play mode; Follow
    /// then watches the app (the objects are asked for as on the headset, up to the server's max_batch together):
    ///  - growing (edge.server with any model): every mesh appears piece by piece, never loses a triangle and ends equal to
    ///    the server's .glb of the same sketch or cloud, asked for afterwards without streaming (objects the server was
    ///    not given, --objects, are left out);
    ///  - shared (whoever runs the test has another client ask for the same objects some seconds before): as growing, but the
    ///    server makes each mesh once for both (edge/sharing.py): one that is finished comes in one go, one on its way with
    ///    all its pieces so far, then it goes on growing; there must be some of each;
    ///  - whole (a server that does not stream, as the mock): the meshes arrive whole, as before;
    ///  - partial (--time-budget-s too short for some objects): their pieces stay, marked incomplete, and they are not
    ///    asked for again;
    ///  - restart (whoever runs the test stops the server in the middle and starts it again): the objects it was making
    ///    keep their pieces, are asked for again when it answers, and end as with growing;
    ///  - reserve (whoever runs the test stops the server in the middle for good): the model of -streamPackage goes on
    ///    here, on the CPU as on the headset, from the pieces the server had sent, and makes the objects it had not
    ///    begun; every mesh ends equal to the server's .glb in -streamMeshes (*_object.glb of an earlier run). MeshPad
    ///    samples: the server's fp16 and the fp32 here may draw another token at a near-tie, and that mesh is another one
    ///    (counted; not one of them equal = failed);
    ///  - help (a server with few places, taking turns, e.g. --batch 1 or 2): the model here finishes by itself some of the
    ///    objects that wait for their turn, while the server makes the others; every mesh ends equal to the server's;
    ///  - split: the server only encodes; the model here generates every mesh, without receiving a token.
    ///  - return: as reserve, but the server is started again while the model here is generating, and makes the rest.
    /// -streamObjects ID,ID: the objects the model here serves (device: box_01,lamp_01 unless given; reserve, return and
    /// split: all unless given; the server's --objects must be the same), as quest.py writes them; -streamAllObjects: split, «anche senza guardarli» (device always has it);
    /// -streamLookAway: the camera turned away from every object, so that only all_objects can have them made.
    /// DIR gets the app's CSVs and "[Progress]" lines, a table of the times and pictures of the scene meanwhile.
    /// </summary>
    public static void RunSceneFromCommandLine()
    {
        var args = Environment.GetCommandLineArgs();
        string Arg(string name, string fallback)
        {
            var i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
        }
        var output = Path.GetFullPath(Arg("-streamOutput", Path.Combine(Application.dataPath, "..", "Logs", "streaming")));
        Directory.CreateDirectory(output);
        SessionState.SetString(ServerKey, Arg("-streamServer", "http://127.0.0.1:8000"));  // survives the domain reload
        SessionState.SetString(ExpectKey, Arg("-streamExpect", "growing"));
        SessionState.SetString(OutputKey, output);
        SessionState.SetString(MeshesKey, Arg("-streamMeshes", ""));
        SessionState.SetString(CloseKey, Arg("-streamClose", ""));
        SessionState.SetFloat(SettleKey, float.Parse(Arg("-streamSettle", "15"), CultureInfo.InvariantCulture));
        SessionState.SetInt(WorkersKey, int.Parse(Arg("-streamWorkers", "0")));
        var split = Arg("-streamExpect", "growing") == "split";
        var objects = Arg("-streamObjects", Arg("-streamExpect", "growing") == "device" ? "box_01,lamp_01" : "")
            .Split(',', StringSplitOptions.RemoveEmptyEntries);
        SessionState.SetString(ObjectsKey, string.Join(",", objects));
        SessionState.SetString(ModelKey, Arg("-streamModel", "meshinpainting"));
        if (Arg("-streamExpect", "growing") == "device")  // the model here makes everything, without a server
            File.WriteAllText(Path.Combine(output, OnDeviceSettings.FileName), JsonUtility.ToJson(new OnDeviceSettings
            {
                model = Arg("-streamModel", "meshinpainting"), package = Path.GetFullPath(Arg("-streamPackage", "")),
                backend = Arg("-streamBackend", "cpu"), precision = "auto",  // cpu fp32, gpu fp16
                max_new_tokens = int.Parse(Arg("-streamTokens", "4000")), encoder = "start", attempts = 1, all_objects = true, objects = objects,
                frame_ms = float.Parse(Arg("-streamFrameMs", "4"), CultureInfo.InvariantCulture)
            }));
        if (Arg("-streamExpect", "growing") is "reserve" or "help" or "return" or "split")  // as quest.py writes it on the headset
            File.WriteAllText(Path.Combine(output, OnDeviceSettings.FileName), JsonUtility.ToJson(new OnDeviceSettings
            {
                reserve = true, help = Arg("-streamExpect", "") == "help", split = split, model = Arg("-streamModel", "meshinpainting"), package = Path.GetFullPath(Arg("-streamPackage", "")),
                backend = "cpu", precision = "fp32", encoder = "edge", attempts = Arg("-streamModel", "") == "meshpad" ? 3 : 1, objects = objects,
                all_objects = split && Array.IndexOf(args, "-streamAllObjects") >= 0,
                frame_ms = float.Parse(Arg("-streamFrameMs", "4"), CultureInfo.InvariantCulture)
            }));

        EditorSceneManager.OpenScene("Assets/Scenes/SampleScene.unity");
        foreach (var root in UnityEngine.SceneManagement.SceneManager.GetActiveScene().GetRootGameObjects())
            if (root.name == "XR Device Simulator" || root.GetComponentsInChildren<Camera>(true).Length > 0)
                UnityEngine.Object.DestroyImmediate(root);
        var camera = new GameObject("Test camera") { tag = "MainCamera" }.AddComponent<Camera>();
        camera.transform.position = new Vector3(0f, 3.4f, -7.5f);
        // the room is around the origin: from behind it, looking out, no object is in view
        camera.transform.LookAt(Array.IndexOf(args, "-streamLookAway") >= 0 ? new Vector3(0f, 3.4f, -20f) : new Vector3(0f, 0.4f, 0f));
        camera.fieldOfView = 55f;
        var scene = UnityEngine.Object.FindFirstObjectByType<PointCloudScene>();
        scene.serverUrl = SessionState.GetString(ServerKey, "");
        scene.mode = PointCloudScene.Mode.Manual;  // Follow turns it to OnDemand when the editor has settled
        scene.warmUpMeshLoading = false;  // glTFast's first load blocks the editor for seconds (the headset for 55 ms)
        EditorApplication.EnterPlaymode();  // the scene as it is now, not saved
    }

    /// <summary>What was seen of an object.</summary>
    sealed class Track
    {
        public int Requests, Growths, Triangles;  // requests sent, times the growing mesh got more triangles, how many
        public double First = double.NaN, End = double.NaN;  // seconds after the first request of the scene
        public bool Shrank, PlaceholderOver;      // it lost triangles; the sketch was visible together with the mesh
        public int Cloud = -1, CloudAtFirst;      // points shown while the mesh grows: now, and with its first piece
        public bool CloudGrew;                    // some came back
    }

    static readonly Dictionary<string, Track> Tracks = new Dictionary<string, Track>();
    static readonly List<string> ProgressLines = new List<string>();
    static PointCloudScene _scene;
    static double _playing = -1, _start = -1, _settled = -1;
    static int _picture;
    static Task _comparing;
    static readonly List<float> Loading = new List<float>();  // ms, before the first object is asked for (device)
    static readonly List<float> Frames = new List<float>();  // ms, while the model here generates (reserve)
    static int _lastFrame;
    static RenderTexture _drawn;

    [InitializeOnLoadMethod]
    static void AfterReload()
    {
        if (SessionState.GetString(ServerKey, "").Length == 0 || !EditorApplication.isPlayingOrWillChangePlaymode)
            return;
        CsvLog.Folder = SessionState.GetString(OutputKey, "");  // not the editor's own CSVs
        if (SessionState.GetInt(WorkersKey, 0) > 0)  // the headset's: 3 cores for the app, one of them the main thread's
            Unity.Jobs.LowLevel.Unsafe.JobsUtility.JobWorkerCount = SessionState.GetInt(WorkersKey, 0);
        PointCloudIO.SecondsPerFile = 0.4f;  // 25 files: the second /health answers with half of the scene loaded
        QualitySettings.vSyncCount = 0;
        Application.targetFrameRate = 72;  // the headset's: thousands of frames a second would take the server's GPU
        Application.logMessageReceived += (text, _, _) =>
        {
            if (!text.StartsWith("[Progress] "))
                return;
            // as `adb logcat -v time` prints it: quest.py's ProgressPrinter can read these lines
            ProgressLines.Add(DateTime.Now.ToString("MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture) + " I/Unity   (    1): " + text);
            var m = Regex.Match(text, @"^\[Progress\] (\S+): requested");
            if (!m.Success)
                return;
            var t = TrackOf(m.Groups[1].Value);
            t.Requests++;
            t.End = double.NaN;
        };
        EditorApplication.update += Follow;
    }

    static Track TrackOf(string id)
    {
        if (!Tracks.TryGetValue(id, out var t))
            Tracks[id] = t = new Track();
        return t;
    }

    static void Follow()
    {
        if (!EditorApplication.isPlaying)
            return;
        try
        {
            if (_comparing != null)
            {
                if (_comparing.IsCompleted)
                {
                    if (_comparing.Exception != null)
                        Check(false, $"comparing with the server's meshes: {_comparing.Exception.InnerException}");
                    Finish();
                }
                return;
            }
            _scene = _scene != null ? _scene : UnityEngine.Object.FindFirstObjectByType<PointCloudScene>();
            if (Expect == "device" && Time.frameCount != _lastFrame && Time.realtimeSinceStartupAsDouble > 12)
                (Tracks.Count == 0 ? Loading : Frames).Add(Time.unscaledDeltaTime * 1000);
            if (Expect == "device")
            {
                if (Time.frameCount != _lastFrame && Camera.main != null)  // the scene is drawn as on the headset: its jobs
                {                                                          // share the worker threads with the model's
                    Camera.main.targetTexture = _drawn = _drawn != null ? _drawn : new RenderTexture(1832, 1920, 24);
                    Camera.main.Render();
                    Camera.main.targetTexture = null;
                }
                _lastFrame = Time.frameCount;
            }
            if (_scene == null || _scene.Objects.Count == 0)
                return;
            var now = Time.realtimeSinceStartupAsDouble;
            if (_start < 0)
            {
                if (now > 120)
                    throw new InvalidOperationException("no object was asked for within 120 s: is the server running?");
                if (Tracks.Count == 0)
                {
                    if (_playing < 0)
                    {
                        TakePicture($"{0:00.0}s");  // the first one takes the editor a second
                        _playing = now;
                    }
                    // entering Play mode keeps this PC, hence the server on it, busy for a while
                    if (now - _playing > SessionState.GetFloat(SettleKey, 15))
                        _scene.mode = PointCloudScene.Mode.OnDemand;
                    return;
                }
                _start = now;
            }
            foreach (var o in _scene.Objects)
                Watch(o, now - _start);
            if (Time.frameCount != _lastFrame && ProgressLines.Count > 0 && ProgressLines.Any(l => l.Contains("on the headset")))
                Frames.Add(Time.unscaledDeltaTime * 1000);
            _lastFrame = Time.frameCount;
            if (_picture < PictureTimes.Length && now - _start >= PictureTimes[_picture])
                TakePicture($"{PictureTimes[_picture++]:00.0}s");
            // settled: every object has its mesh or will not be asked for again
            if (!_scene.Objects.All(o => o.state == SceneObject.State.MeshReady || NotAsked(o) ||
                                         (o.state == SceneObject.State.Failed && !o.WillRetry)))
                _settled = -1;
            else if (_settled < 0)
                _settled = now;
            if (_settled >= 0 && now - _settled > (Expect == "partial" ? QuietSeconds : 1))
            {
                TakePicture("end");
                _comparing = Expect is "growing" or "shared" or "restart" or "reserve" or "help" or "return" or "split" ||
                             (Expect == "device" && SessionState.GetString(MeshesKey, "").Length > 0) ? CompareWithServer() : Task.CompletedTask;
            }
            else if (now - _start > GiveUpSeconds)
                throw new TimeoutException($"not finished after {GiveUpSeconds} s: " + string.Join(", ",
                    _scene.Objects.Select(o => $"{o.objectId} {o.state} {o.LastError}")));
        }
        catch (Exception e)
        {
            Check(false, e.ToString());
            Finish();
        }
    }

    /// <summary>The objects that the server, or the model here, was not given (its ondevice.json objects: those it does
    /// not serve are never asked for in the split, nor out of view on the headset alone).</summary>
    static bool NotAsked(SceneObject o) => o.NotServedByChoice ||
        SessionState.GetString(ObjectsKey, "") is { Length: > 0 } served && !served.Split(',').Contains(o.objectId);

    static string Expect => SessionState.GetString(ExpectKey, "growing");

    static void Watch(SceneObject o, double now)
    {
        var t = TrackOf(o.objectId);
        var growing = o.transform.Find("GrowingMesh");
        if (growing != null)
        {
            var n = (int)(growing.GetComponent<MeshFilter>().sharedMesh.GetIndexCount(0) / 3);
            t.Shrank |= n < t.Triangles;
            if (n > t.Triangles)
                t.Growths++;
            t.Triangles = n;
            if (double.IsNaN(t.First))
                t.First = now;
            var points = PointsShown(o);
            if (t.Cloud < 0)
                t.CloudAtFirst = points;
            t.CloudGrew |= t.Cloud >= 0 && points > t.Cloud;
            t.Cloud = points;
        }
        var whole = o.transform.Find("GeneratedMesh");
        var finished = whole != null && whole.gameObject.activeSelf;  // not active: still being loaded
        // a sketch gives way to the first piece, a cloud a point at a time, and nothing of it is left with the whole mesh
        t.PlaceholderOver |= ((growing != null || finished) && o.GetComponentInChildren<SketchCard>() is { Visible: true }) ||
                             (finished && PointsShown(o) > 0);
        if (double.IsNaN(t.End) && o.state is SceneObject.State.MeshReady or SceneObject.State.Failed)
            t.End = now;
    }

    /// <summary>The last vertex of a mesh being written is marked: a particle more than the points left.</summary>
    static bool Marked(SceneObject o) => o.GetComponentInChildren<PointCloudRenderer>() is { Visible: true } cloud &&
                                         cloud.GetComponent<ParticleSystem>().particleCount > cloud.Left;

    static int PointsShown(SceneObject o) => o.GetComponentInChildren<PointCloudRenderer>() is { } cloud ? cloud.Left : 0;

    /// <summary>The meshes the app built from the tokens against the .glb of the same sketches, asked for now without
    /// streaming and loaded as the app always did: the same triangles, in the object's frame.</summary>
    static async Task CompareWithServer()
    {
        // a mesh sampled on two devices, in fp16 and in fp32
        var sampled = SessionState.GetString(ModelKey, "") == "meshpad" && Expect is "reserve" or "return" or "split";
        var (same, others) = (0, new List<string>());
        var client = new EdgeClient(_scene.EffectiveServerUrl);
        await Task.WhenAll(_scene.Objects.Where(o => !NotAsked(o)).Select(async o =>
        {
            var saved = SessionState.GetString(MeshesKey, "");
            byte[] glb;
            if (saved.Length > 0)
                glb = File.ReadAllBytes(Directory.GetFiles(saved, "????????_" + o.objectId + ".glb").Single());
            else
            {
                var r = await (o.UsesSketch ? client.ReconstructSketchAsync(o.SketchPng, o.objectId)
                                            : client.ReconstructAsync(PointCloudIO.ToBytes(o.DeviceInput.Points), o.objectId));
                if (!r.Ok)
                {
                    Check(false, $"{o.objectId}: no .glb to compare with: {r.Error}");
                    return;
                }
                glb = r.Glb;
            }
            var go = new GameObject(o.objectId + " glb");  // at the origin: the loaded mesh's frame is the object's
            var loader = go.AddComponent<RuntimeMeshLoader>();
            if (!await loader.LoadFromBytes(glb, o.objectId + " (glb)"))
            {
                Check(false, $"{o.objectId}: unreadable .glb");
                return;
            }
            var want = Triangles(go.transform);
            var got = Triangles(o.transform);
            var missing = want.Count(w => !got.Any(g => SameTriangle(w, g)));
            var equal = want.Count == o.MeshTriangles && got.Count == want.Count && missing == 0;
            var how = $"{o.objectId}: {want.Count} triangles in the .glb, {o.MeshTriangles} said, {got.Count} here, {missing} missing";
            Check(equal || sampled, how);
            if (equal)
                same++;
            else
                others.Add(how);
            UnityEngine.Object.Destroy(go);
        }));
        Debug.Log($"[StreamingSelfTest] {same} meshes equal to the server's" + (others.Count > 0 ? $", {others.Count} not:\n" + string.Join("\n", others) : ""));
        Check(same > 0, "no mesh equal to the server's");
    }

    /// <summary>Corners of the mesh shown under an object, in the object's local frame.</summary>
    static List<Vector3[]> Triangles(Transform owner)
    {
        var all = new List<Vector3[]>();
        foreach (var f in owner.Find("GeneratedMesh").GetComponentsInChildren<MeshFilter>())
        {
            var m = owner.worldToLocalMatrix * f.transform.localToWorldMatrix;
            var v = f.sharedMesh.vertices.Select(p => m.MultiplyPoint3x4(p)).ToArray();
            var i = f.sharedMesh.triangles;
            for (var k = 0; k < i.Length; k += 3)
                all.Add(new[] { v[i[k]], v[i[k + 1]], v[i[k + 2]] });
        }
        return all;
    }

    static bool SameTriangle(Vector3[] a, Vector3[] b) =>
        a.All(p => b.Any(q => (p - q).magnitude < 1e-4f)) && b.All(q => a.Any(p => (p - q).magnitude < 1e-4f));

    static void Finish()
    {
        EditorApplication.update -= Follow;
        var inv = CultureInfo.InvariantCulture;
        var output = SessionState.GetString(OutputKey, "");
        var table = new StringBuilder("object,state,requests,first_s,end_s,growths,triangles,partial,points,points_at_first,points_at_end\n");
        if (_scene != null)
            foreach (var o in _scene.Objects.Where(o => !NotAsked(o)))
            {
                var t = TrackOf(o.objectId);
                table.AppendLine(string.Join(",", o.objectId, o.state, t.Requests, t.First.ToString("F2", inv),
                    t.End.ToString("F2", inv), t.Growths, o.state == SceneObject.State.MeshReady ? o.MeshTriangles : t.Triangles,
                    o.ShowsPartialMesh, o.PointCount, t.CloudAtFirst, t.Cloud));
                // return: to the edge, then to the headset or to the edge that is back
                Check(t.Requests == 1 || (Expect is "restart" or "reserve" or "return" && t.Requests == 2), $"{o.objectId}: asked for {t.Requests} times");
                Check(!t.PlaceholderOver, $"{o.objectId}: the sketch (or the cloud) was visible together with the mesh");
                Check(!t.Shrank, $"{o.objectId}: the growing mesh lost triangles");
                if (!o.UsesSketch && t.Growths > 0)
                    Check(t.CloudAtFirst > o.PointCount / 2 && !t.CloudGrew, $"{o.objectId}: {t.CloudAtFirst} of {o.PointCount} points " +
                          $"left with the first piece{(t.CloudGrew ? ", some came back" : "")}");
                Check(!Marked(o), $"{o.objectId}: marked as if somebody were still writing it ({o.state})");
                var ready = o.state == SceneObject.State.MeshReady;
                if (Expect == "whole")
                    Check(ready && t.Growths == 0, $"{o.objectId}: {o.state}, {t.Growths} pieces from a server that does not stream");
                else if (Expect == "shared")
                    Check(ready, $"{o.objectId}: {o.state} {o.LastError}");
                else if (Expect is "growing" or "restart" or "reserve" or "help" or "return" or "split" or "device")
                    Check(ready && t.Growths > 0 && t.First < t.End, $"{o.objectId}: {o.state}, {t.Growths} pieces, first " +
                          $"{t.First:F2} s, end {t.End:F2} s");
                else
                    Check(ready || (o.LastFailure == SceneObject.Failure.TooSlow && o.ShowsPartialMesh && t.Triangles > 0 &&
                                    o.transform.Find("GrowingMesh") != null),
                          $"{o.objectId}: {o.state} {o.LastFailure}, partial {o.ShowsPartialMesh}, {t.Triangles} triangles");
            }
        else
            Check(false, "no scene");
        if (Expect == "shared" && _scene != null)
        {
            var asked = _scene.Objects.Where(o => !NotAsked(o)).Select(o => TrackOf(o.objectId)).ToList();
            var (there, grew) = (asked.Count(t => t.Growths <= 1 && t.End < 1), asked.Count(t => t.Growths > 1));
            Debug.Log($"[StreamingSelfTest] shared: {there} meshes were there already, {grew} went on growing, of {asked.Count}");
            Check(there > 0 && grew > 0, "the other client must ask some seconds before: some meshes finished, some half made");
        }
        if (Expect == "partial" && _scene != null)
            Check(_scene.Objects.Any(o => o.ShowsPartialMesh), "no object ran out of time: give the server a shorter --time-budget-s");
        if (Expect == "restart" && _scene != null)
            Check(_scene.Objects.Any(o => TrackOf(o.objectId).Requests > 1), "no object was asked for again: was the server stopped?");
        if (Expect is "reserve" or "help" or "return" or "split")
            CheckReserve(output);
        if (Expect == "device")
            foreach (var (what, frames) in new[] { ("loading and encoding", Loading), ("generating", Frames) })
                if (frames.Count > 0)
                {
                    var ms = frames.OrderBy(x => x).ToList();
                    Debug.Log(FormattableString.Invariant($"[StreamingSelfTest] {what}: {ms.Count} frames, median {ms[ms.Count / 2]:F1} ms, p95 {ms[(int)(ms.Count * 0.95)]:F1}, ") +
                              FormattableString.Invariant($"max {ms[^1]:F1}, over 20 ms {ms.Count(x => x > 20)}, {1000 * ms.Count / ms.Sum():F1} frames per second"));
                }
        if (Expect == "return" && _scene != null)
            Check(_scene.Objects.Any(o => TrackOf(o.objectId).Requests > 1 && !File.ReadAllText(Path.Combine(output, "reserve_events.csv")).Contains(o.objectId)),
                  "no interrupted mesh went back to the edge: was the server started again in time?");
        CheckCsvs(output);
        File.WriteAllText(Path.Combine(output, "objects.csv"), table.ToString());
        File.WriteAllLines(Path.Combine(output, "progress.txt"), ProgressLines);
        Debug.Log($"[StreamingSelfTest] {output}\n{table}");
        Debug.Log($"[StreamingSelfTest] SCENE ({Expect}) {(Failures.Count == 0 ? "PASSED" : $"FAILED: {Failures.Count}")}");
        SessionState.EraseString(ServerKey);
        EditorApplication.Exit(Failures.Count == 0 ? 0 : 1);
    }

    /// <summary>What the headset took over: some meshes begun by the edge, some made from nothing, and the frames drawn
    /// meanwhile (without the scene's rendering: what the generation leaves of the main thread).</summary>
    static void CheckReserve(string output)
    {
        var path = Path.Combine(output, "reserve_events.csv");
        var rows = File.Exists(path) ? File.ReadAllLines(path).Skip(1).Select(l => l.Split(',')).ToList() : new List<string[]>();
        var begun = rows.Count(r => int.Parse(r[2]) > 0);
        if (Expect == "split")
            Check(begun == 0 && rows.Count == _scene.Objects.Count(o => !NotAsked(o)), $"{rows.Count} meshes made here, {begun} of them begun by the edge");
        else if (Expect == "help")
            Check(begun > 0 && begun == rows.Count && begun < _scene.Objects.Count(o => !NotAsked(o)) && rows.All(r => r[^1] == "full"),
                  $"{rows.Count} meshes finished here, {begun} of them begun by the edge: did the server have too many places, or none?");
        else
            Check(begun > 0, "no mesh passed from the edge to the model here: was the server stopped while it was generating?");
        Debug.Log($"[StreamingSelfTest] reserve: {begun} meshes finished here, {rows.Count - begun} made here\n" +
                  (File.Exists(path) ? File.ReadAllText(path) : ""));
        if (Frames.Count == 0)
            return;
        var ms = Frames.OrderBy(x => x).ToList();
        Debug.Log(FormattableString.Invariant($"[StreamingSelfTest] reserve: {Frames.Count} frames, median {ms[ms.Count / 2]:F1} ms, ") +
                  FormattableString.Invariant($"p95 {ms[(int)(ms.Count * 0.95)]:F1}, p99 {ms[(int)(ms.Count * 0.99)]:F1}, max {ms[^1]:F1}, ") +
                  FormattableString.Invariant($"{1000 * Frames.Count / Frames.Sum():F1} frames per second"));
    }

    /// <summary>The app's CSVs: a row per mesh, with the time of its first piece (= the mesh's, when it came whole).</summary>
    static void CheckCsvs(string output)
    {
        var all = _scene == null ? 0 : _scene.Objects.Count(o => o.state == SceneObject.State.MeshReady);
        var reserve = Path.Combine(output, "reserve_events.csv");
        var here = File.Exists(reserve) ? File.ReadAllLines(reserve).Length - 1 : 0;
        foreach (var (file, first, whole) in new[] { ("edge_timings.csv", "first_ms", "total_ms"),
                                                     ("ondemand_events.csv", "visible_to_first_ms", "visible_to_mesh_ms") })
        {
            var meshes = file == "edge_timings.csv" ? Expect == "device" ? 0 : all - here : all;
            var path = Path.Combine(output, file);
            var lines = File.Exists(path) ? File.ReadAllLines(path) : Array.Empty<string>();
            if (meshes == 0 && lines.Length == 0)
                continue;
            var header = lines.Length > 0 ? lines[0].Split(',').ToList() : new List<string>();
            int a = header.IndexOf(first), b = header.IndexOf(whole);
            Check(a >= 0 && b >= 0 && lines.Length == meshes + 1, $"{file}: {lines.Length - 1} rows, {meshes} meshes; header " + string.Join(",", header));
            if (a < 0 || b < 0)
                continue;
            foreach (var row in lines.Skip(1).Select(l => l.Split(',')))
            {
                double f = double.Parse(row[a], CultureInfo.InvariantCulture), w = double.Parse(row[b], CultureInfo.InvariantCulture);
                Check(Expect == "whole" ? Math.Abs(f - w) < 1 : (f < w || Expect == "shared" && f <= w) && (f > 0 || Expect is "restart" or "return"), $"{file}: {row[1]} first {f} ms, mesh {w} ms");
            }
        }
    }

    /// <summary>The whole scene, half of it from where a user stands without panel and labels; then the panel as the user has it, and from near.</summary>
    static void TakePicture(string name)
    {
        var output = SessionState.GetString(OutputKey, "");
        var camera = Camera.main;
        Render(camera, Path.Combine(output, $"scene_{name}.png"));
        var hidden = UnityEngine.Object.FindObjectsByType<StatusPanel>(FindObjectsSortMode.None).Cast<Component>()
            .Concat(UnityEngine.Object.FindObjectsByType<ObjectLabel>(FindObjectsSortMode.None)).Select(c => c.gameObject).ToList();
        hidden.ForEach(go => go.SetActive(false));
        var t = camera.transform;
        var (position, rotation, fov) = (t.position, t.rotation, camera.fieldOfView);
        t.position = new Vector3(0f, 1.7f, -1.6f);
        t.LookAt(new Vector3(0f, 0.55f, 1.6f));
        camera.fieldOfView = 55f;
        Render(camera, Path.Combine(output, $"view_{name}.png"));
        foreach (var id in SessionState.GetString(CloseKey, "").Split(',', StringSplitOptions.RemoveEmptyEntries))
        {
            var close = _scene.Objects.FirstOrDefault(o => o.objectId == id);
            if (close == null)  // not loaded yet
                continue;
            var box = close.WorldBounds;  // seen from the middle of the room, from near
            var towards = new Vector3(-box.center.x, 0f, -box.center.z).normalized;
            t.position = box.center + towards * (1.6f * box.size.magnitude) + Vector3.up * (0.5f * box.size.magnitude);
            t.LookAt(box.center);
            camera.fieldOfView = 40f;
            Render(camera, Path.Combine(output, $"close_{id}_{name}.png"));
        }
        hidden.ForEach(go => go.SetActive(true));
        var panel = UnityEngine.Object.FindFirstObjectByType<StatusPanel>();
        if (panel != null)
        {
            void Look(string file, bool near, float open = 1f)
            {
                t.position = new Vector3(0f, 1.6f, -0.4f);
                t.rotation = Quaternion.Euler(8f, 0f, 0f);
                camera.fieldOfView = 90f;  // about the headset's
                panel.PlaceAt(t, open);
                if (near)
                {
                    t.LookAt(panel.transform.position + 0.15f * panel.transform.up);
                    camera.fieldOfView = 22f;
                }
                Render(camera, Path.Combine(output, file + ".png"));
            }
            Look($"panel_{name}", false);
            Look($"panel_near_{name}", true);
            if (name == "end")
            {
                Look("panel_folded", false, 0f);
                foreach (var (file, edge, edgeWorks, here, alert) in new[]
                         {
                             ("both", StatusPanel.Edge.Online, true, true, ""), ("offline", StatusPanel.Edge.Offline, false, true, ""),
                             ("headset", StatusPanel.Edge.NotUsed, false, true, ""), ("starting", StatusPanel.Edge.Starting, false, false, ""),
                             ("alert", StatusPanel.Edge.Online, false, false, "<color=#ff6060>chair_01: HTTP 503: the sequence does not decode</color> (retry in 5 s)")
                         })
                {
                    panel.Show(new StatusPanel.Status { Edge = edge, EdgeWorks = edgeWorks, HeadsetWorks = here, Coming = false, Model = "MeshInPainting",
                                                        Fps = 72, Temperature = 29, Alert = alert, Busy = true }, _ => (0.5f, 12));
                    Look($"panel_state_{file}", true);
                }
                const int times = 2000;  // what it costs the main thread in a frame, and whether it leaves garbage
                panel.PlaceAt(t);
                var bytes = GC.GetAllocatedBytesForCurrentThread();
                var watch = System.Diagnostics.Stopwatch.StartNew();
                for (var i = 0; i < times; i++)
                    panel.SendMessage("LateUpdate");
                Debug.Log(FormattableString.Invariant($"[StreamingSelfTest] panel: {watch.Elapsed.TotalMilliseconds / times * 1000:F1} us a frame, ") +
                          $"{(GC.GetAllocatedBytesForCurrentThread() - bytes) / times} bytes, " +
                          $"{panel.GetComponentsInChildren<Renderer>().Count(r => r.enabled)} renderers");
                // it comes along with the head: turned, looking down and moved, the panel is at the same place of the view
                var before = t.InverseTransformPoint(panel.transform.position);
                t.rotation = Quaternion.Euler(35f, 70f, 0f);
                t.position += new Vector3(0.5f, -0.3f, 0.2f);
                panel.SendMessage("LateUpdate");
                var off = Vector3.Distance(before, t.InverseTransformPoint(panel.transform.position));
                Debug.Log(FormattableString.Invariant($"[StreamingSelfTest] panel: {1000f * off:F1} mm from its place of the view after a turn"));
                Check(off < 0.001f && Mathf.Abs(before.x) < 0.001f, "the panel is not in front of the head");
            }
        }
        t.SetPositionAndRotation(position, rotation);
        camera.fieldOfView = fov;
    }

    static void Render(Camera camera, string path)
    {
        var target = new RenderTexture(1280, 720, 24);
        var picture = new Texture2D(target.width, target.height, TextureFormat.RGB24, false);
        camera.targetTexture = target;
        camera.Render();
        camera.targetTexture = null;
        var active = RenderTexture.active;
        RenderTexture.active = target;
        picture.ReadPixels(new Rect(0, 0, target.width, target.height), 0, 0);
        RenderTexture.active = active;
        File.WriteAllBytes(path, picture.EncodeToPNG());
        UnityEngine.Object.Destroy(picture);
        UnityEngine.Object.Destroy(target);
    }
}
