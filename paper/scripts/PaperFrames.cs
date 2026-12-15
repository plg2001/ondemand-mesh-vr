using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEngine;

/// <summary>The paper's Figure 1: the app seen by a user standing in the room, while StreamingSelfTest's scene runs with
/// the real server. app_frames.py copies this file into Assets/Editor only for the run. Command line: -paperFrames DIR.
/// The pictures are written as raw RGB (a PNG takes the editor longer, and the meshes grow meanwhile).</summary>
public static class PaperFrames
{
    static readonly double[] Times = { 1, 2.5, 5, 12 };  // seconds after the first request, and before it and at the end
    const int Width = 1920, Height = 1080;
    static double _start = -1, _loaded = -1;
    static int _next;
    static bool _first, _end;
    static string _dir;

    [InitializeOnLoadMethod]
    static void AfterReload()
    {
        var args = Environment.GetCommandLineArgs();
        var i = Array.IndexOf(args, "-paperFrames");
        if (i < 0 || !EditorApplication.isPlayingOrWillChangePlaymode)
            return;
        _dir = Path.GetFullPath(args[i + 1]);
        Directory.CreateDirectory(_dir);
        Application.logMessageReceived += (text, _, _) =>
        {
            if (_start < 0 && Regex.IsMatch(text, @"^\[Progress\] (\S+): requested"))
                _start = Time.realtimeSinceStartupAsDouble;
        };
        EditorApplication.update += Follow;
    }

    static void Follow()
    {
        if (!EditorApplication.isPlaying || _end || Camera.main == null)
            return;
        var scene = UnityEngine.Object.FindFirstObjectByType<PointCloudScene>();
        if (scene == null || scene.Objects.Count < 12)
            return;
        var now = Time.realtimeSinceStartupAsDouble;
        if (_start < 0)
        {
            _loaded = _loaded < 0 ? now : _loaded;
            if (!_first && now - _loaded > 1.5)
            {
                _first = true;
                Shoot("00.0", 0);
            }
        }
        else if (scene.Objects.All(o => o.state == SceneObject.State.MeshReady))
        {
            _end = true;
            Shoot("end", now - _start);
        }
        else if (_next < Times.Length && now - _start >= Times[_next])
            Shoot(Times[_next++].ToString("00.0", CultureInfo.InvariantCulture), now - _start);
    }

    static void Shoot(string name, double at)
    {
        var camera = Camera.main;
        var hidden = UnityEngine.Object.FindObjectsByType<HeadsetStatusPanel>(FindObjectsSortMode.None).Cast<Component>()
            .Concat(UnityEngine.Object.FindObjectsByType<ObjectLabel>(FindObjectsSortMode.None)).Select(c => c.gameObject)
            .Where(g => g.activeSelf).ToList();
        hidden.ForEach(g => g.SetActive(false));
        var cards = UnityEngine.Object.FindObjectsByType<SketchCard>(FindObjectsSortMode.None).Where(c => c.Visible).ToList();
        var turned = cards.Select(c => c.transform.rotation).ToList();
        var t = camera.transform;
        var (position, rotation, fov) = (t.position, t.rotation, camera.fieldOfView);
        t.position = new Vector3(0f, 1.62f, -1.62f);
        t.LookAt(new Vector3(0f, 0.62f, 1.6f));
        camera.fieldOfView = 54f;
        foreach (var c in cards)  // as SketchCard.LateUpdate: upright, facing the viewer
        {
            var away = c.transform.position - t.position;
            away.y = 0f;
            c.transform.rotation = Quaternion.LookRotation(away, Vector3.up);
        }
        var target = new RenderTexture(Width, Height, 24) { antiAliasing = 4 };
        var picture = new Texture2D(Width, Height, TextureFormat.RGB24, false);
        camera.targetTexture = target;
        camera.Render();
        camera.targetTexture = null;
        var active = RenderTexture.active;
        RenderTexture.active = target;
        picture.ReadPixels(new Rect(0, 0, Width, Height), 0, 0);
        RenderTexture.active = active;
        File.WriteAllBytes(Path.Combine(_dir, $"{name}.rgb"), picture.GetRawTextureData());
        File.AppendAllText(Path.Combine(_dir, "times.txt"), FormattableString.Invariant($"{name} {at:F2}\n"));
        UnityEngine.Object.Destroy(picture);
        UnityEngine.Object.Destroy(target);
        for (var k = 0; k < cards.Count; k++)
            cards[k].transform.rotation = turned[k];
        t.SetPositionAndRotation(position, rotation);
        camera.fieldOfView = fov;
        hidden.ForEach(g => g.SetActive(true));
    }
}
