using System.Collections.Generic;
using System.Globalization;
using System.Text;
using TMPro;
using UnityEngine;

/// <summary>
/// The start's log in front of the user, in the loading space (LoadingSpace) until the room can be served: one line per
/// thing loaded (file, size, parameters, device, precision) with its time, grouped by where it happens (the headset, the
/// edge server); the line in progress with its count (decoder layers, CUDA graphs, sketches) and a bar (its progress when
/// counted, a moving segment otherwise). PointCloudScene fills it (Show) and ends it (Finish: the total, a green bar;
/// Close when the room appears). The panel stays in the world and follows the view lazily: a panel nailed to the head
/// is uncomfortable to read.
/// </summary>
public class LoadingScreen : MonoBehaviour
{
    public enum StepState { Pending, Current, Done, Failed }

    /// <summary>One thing loaded.</summary>
    public struct Line
    {
        public string Text;      // what: file, size, parameters, device, precision
        public StepState State;
        public double Seconds;   // Done: how long it took; Current: so far; < 0: not shown
        public int Done, Total;  // Current: counted progress (layers, graphs, sketches); Total 0 = not counted
        public string Note;      // Current or Failed: one more short line (a rate, an error)
    }

    /// <summary>Where it happens: the headset, the edge server.</summary>
    public struct Section
    {
        public string Title;
        public List<Line> Lines;
    }

    const float Width = 1.22f, MinHeight = 0.30f, Distance = 1.5f, BarHeight = 0.010f, Margin = 0.05f;
    static readonly Color Amber = new Color(1f, 0.84f, 0.38f), Green = new Color(0.45f, 0.86f, 0.45f);
    static readonly CultureInfo En = CultureInfo.InvariantCulture;

    Transform _head, _background, _barBack, _barFill;
    Material _fillMaterial;
    TextMeshPro _text;
    float _progress = -2f;
    bool _finished;

    /// <summary>A panel in front of this camera, every part of it on this layer (the loading space draws only it).</summary>
    public static LoadingScreen Create(Camera camera, int layer)
    {
        var root = new GameObject("Loading Screen") { layer = layer };
        var screen = root.AddComponent<LoadingScreen>();
        screen._head = camera.transform;
        var template = Resources.Load<Material>("StatusPanelBackground");  // URP Unlit, always in the build
        screen._background = Quad(root.transform, "Background", template, new Color(0.045f, 0.052f, 0.066f), 0f, layer);
        screen._barBack = Quad(root.transform, "Bar", template, new Color(0.20f, 0.22f, 0.26f), -0.002f, layer);
        screen._barFill = Quad(root.transform, "Bar fill", template, Amber, -0.004f, layer);
        screen._fillMaterial = screen._barFill.GetComponent<MeshRenderer>().sharedMaterial;

        var textGo = new GameObject("Text") { layer = layer };
        textGo.transform.SetParent(root.transform, false);
        textGo.transform.localPosition = new Vector3(0f, 0f, -0.006f);
        var text = screen._text = textGo.AddComponent<TextMeshPro>();
        text.rectTransform.sizeDelta = new Vector2(Width, MinHeight);
        text.fontSize = 0.26f;  // 3D TextMeshPro: 1 = 0.1 m em height (about 1 degree at 1.5 m)
        text.alignment = TextAlignmentOptions.TopLeft;
        text.textWrappingMode = TextWrappingModes.Normal;
        text.overflowMode = TextOverflowModes.Overflow;
        text.color = Color.white;
        text.richText = true;
        text.text = "";
        screen.Place(1f);
        return screen;
    }

    static Transform Quad(Transform parent, string name, Material template, Color color, float z, int layer)
    {
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
        quad.name = name;
        quad.layer = layer;
        Destroy(quad.GetComponent<Collider>());
        quad.transform.SetParent(parent, false);
        quad.transform.localPosition = new Vector3(0f, 0f, z);
        var renderer = quad.GetComponent<MeshRenderer>();
        if (template != null)
        {
            var material = new Material(template);
            if (material.HasProperty("_BaseColor"))
                material.SetColor("_BaseColor", color);
            renderer.sharedMaterial = material;
        }
        renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        renderer.receiveShadows = false;
        return quad.transform;
    }

    /// <summary>The title (with the seconds since the app started), the configuration line and the sections.</summary>
    public void Show(string title, string subtitle, double seconds, IReadOnlyList<Section> sections)
    {
        if (_finished || _text == null)
            return;
        SetText(Compose(Plain(title), subtitle, seconds, sections, Mathf.Repeat(Time.unscaledTime, 1f) < 0.6f));
    }

    /// <summary>The start is over: the last state of every line, the title in green (amber for a warning) and a full
    /// bar. The panel stays until Close (the room appears).</summary>
    public void Finish(string title, string subtitle, IReadOnlyList<Section> sections, bool warning = false)
    {
        if (_finished || _text == null)
            return;
        SetText(Compose($"<color={(warning ? "#ffd760" : "#86e086")}>{Plain(title)}</color>", subtitle, -1, sections, true));
        _finished = true;
        _progress = 1f;
        if (_fillMaterial != null && _fillMaterial.HasProperty("_BaseColor"))
            _fillMaterial.SetColor("_BaseColor", warning ? Amber : Green);
    }

    public void Close()
    {
        if (this != null)
            Destroy(gameObject);
    }

    /// <summary>The panel's rich text. title: already markup.</summary>
    string Compose(string title, string subtitle, double seconds, IReadOnlyList<Section> sections, bool blink)
    {
        var sb = new StringBuilder();
        sb.Append("<size=115%><b>").Append(title).Append("</b></size>");
        if (seconds >= 0)
            sb.Append("<pos=88%><color=#9aa3ad>").Append(Seconds(seconds)).Append("</color>");
        sb.Append('\n');
        if (!string.IsNullOrEmpty(subtitle))
            sb.Append("<size=78%><color=#8b95a0>").Append(Plain(subtitle)).Append("</color></size>\n");
        var progress = -2f;  // no bar unless a line is in progress
        foreach (var section in sections)
        {
            if (section.Lines == null || section.Lines.Count == 0)
                continue;
            sb.Append("<size=70%> </size>\n<size=72%><color=#6f7b87><b><cspace=0.04em>").Append(Plain(section.Title))
              .Append("</cspace></b></color></size>\n<size=30%> </size>\n");
            foreach (var line in section.Lines)
            {
                var (mark, colour) = line.State switch
                {
                    StepState.Done => ("#73db73", "#c3cad1"),
                    StepState.Current => (blink ? "#ffd760" : "#7a6a3a", "#ffffff"),
                    StepState.Failed => ("#ff6060", "#ff8a8a"),
                    _ => ("#3f454c", "#5f6770")
                };
                sb.Append("<color=").Append(mark).Append(">•</color><indent=2.6%><width=85%><color=").Append(colour)
                  .Append('>').Append(Plain(line.Text)).Append("</color></width>");
                if (line.State != StepState.Pending && line.Seconds >= 0.05)  // an instant shows no time
                    sb.Append("<pos=88%><color=#9aa3ad>").Append(Seconds(line.Seconds)).Append("</color>");
                sb.Append("</indent>\n");
                if (line.State != StepState.Current && line.State != StepState.Failed)
                    continue;
                var extra = new List<string>();
                if (line.State == StepState.Current && line.Total > 0)
                    extra.Add(string.Format(En, "{0}/{1} · {2:0} %", line.Done, line.Total, 100.0 * line.Done / line.Total));
                if (!string.IsNullOrEmpty(line.Note))
                    extra.Add(line.Note);
                if (extra.Count > 0)
                    sb.Append("<indent=2.6%><size=82%><color=").Append(line.State == StepState.Failed ? "#ff8a8a" : "#ffd760")
                      .Append('>').Append(Plain(string.Join("  ·  ", extra))).Append("</color></size></indent>\n<size=22%> </size>\n");
                if (line.State == StepState.Current)
                    progress = line.Total > 0 ? Mathf.Clamp01((float)line.Done / line.Total) : Mathf.Max(progress, -1f);
            }
        }
        _progress = progress;
        return sb.ToString();
    }

    /// <summary>Text from the server or the files, shown as it is (no rich text inside it).</summary>
    static string Plain(string text) => string.IsNullOrEmpty(text) ? "" : "<noparse>" + text + "</noparse>";

    /// <summary>Seconds as a log shows them: 0.4 s, 12.3 s, 2 min 05 s.</summary>
    public static string Seconds(double s) => s < 100 ? s.ToString("0.0", En) + " s"
        : $"{(int)(s / 60)} min {(int)(s % 60):00} s";

    /// <summary>Bytes in powers of 1024: 572 KB, 288 MB, 1.18 GB.</summary>
    public static string Size(long bytes) => bytes >= 1L << 30 ? (bytes / (double)(1L << 30)).ToString("0.00", En) + " GB"
        : bytes >= 1L << 20 ? (bytes / (double)(1L << 20)).ToString("0", En) + " MB"
        : (bytes / 1024.0).ToString("0", En) + " KB";

    void SetText(string text)
    {
        _text.text = text;
        _text.ForceMeshUpdate();
        var height = Mathf.Max(MinHeight, _text.preferredHeight);
        _text.rectTransform.sizeDelta = new Vector2(Width, height);
        var total = height + 2 * Margin + BarHeight + Margin;
        var top = total / 2f;
        _text.transform.localPosition = new Vector3(0f, top - Margin - height / 2f, -0.006f);
        _background.localScale = new Vector3(Width + 2 * Margin, total, 1f);
        var barY = -top + Margin + BarHeight / 2f;
        _barBack.localPosition = new Vector3(0f, barY, -0.002f);
        _barBack.localScale = new Vector3(Width, BarHeight, 1f);
        _barFill.localPosition = new Vector3(0f, barY, -0.004f);
    }

    void LateUpdate()
    {
        if (_head == null)
            return;
        Place(1f - Mathf.Exp(-3f * Time.unscaledDeltaTime));
        UpdateBar();
    }

    /// <summary>Moves the panel towards its place in front of the eyes (t = 1: at once).</summary>
    void Place(float t)
    {
        if (_head == null)
            return;
        var forward = _head.forward;
        var target = _head.position + forward * Distance - _head.up * 0.05f;
        transform.position = Vector3.Lerp(transform.position, target, t);
        var look = transform.position - _head.position;
        if (look.sqrMagnitude > 1e-6f)
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(look, _head.up), t);
    }

    void UpdateBar()
    {
        if (_barFill == null)
            return;
        var visible = _progress > -2f;
        _barBack.gameObject.SetActive(visible);
        _barFill.gameObject.SetActive(visible);
        if (!visible)
            return;
        float from, to;
        if (_progress >= 0f)
            (from, to) = (0f, Mathf.Clamp01(_progress));
        else  // not counted: a segment that runs along the bar
        {
            var x = Mathf.Repeat(Time.unscaledTime * 0.45f, 1.3f) - 0.3f;
            (from, to) = (Mathf.Clamp01(x), Mathf.Clamp01(x + 0.3f));
        }
        var width = Mathf.Max(0.0005f, (to - from) * Width);
        var p = _barFill.localPosition;
        _barFill.localPosition = new Vector3(-Width / 2f + from * Width + width / 2f, p.y, p.z);
        _barFill.localScale = new Vector3(width, BarHeight, 1f);
    }
}
