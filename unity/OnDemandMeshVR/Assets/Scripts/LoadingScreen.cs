using System.Collections.Generic;
using System.Globalization;
using System.Text;
using TMPro;
using UnityEngine;

/// <summary>
/// What the app is waiting for at start, in front of the user until the objects can be served: the steps (the room read
/// on the headset, the edge server reached, its model loaded, the room's sketches prepared on it; or the model loaded on
/// the headset), the one in progress with what it is doing, why it takes time, for how long, and a bar (its progress
/// when known, a moving segment otherwise). PointCloudScene fills it (Show) and ends it (Finish: the last message for a
/// moment, then the panel goes away). The panel stays in the world and follows the view lazily: a panel nailed to
/// the head is uncomfortable to read.
/// </summary>
public class LoadingScreen : MonoBehaviour
{
    public enum StepState { Pending, Current, Done, Failed }

    public struct Step
    {
        public string Title;
        public StepState State;
        public string Detail;   // Current/Failed: what it is doing now (or the error)
        public string Note;     // Current: a log line of the server, small and grey
        public string Why;      // Current: why the user waits for it
        public double Seconds;  // Current: since it started; Done: how long it took; < 0: not shown
        public float Progress;  // Current: 0..1; < 0: unknown
    }

    const float Width = 0.84f, MinHeight = 0.30f, Distance = 1.25f, BarHeight = 0.012f, Margin = 0.04f;
    static readonly Color Amber = new Color(1f, 0.84f, 0.38f), Green = new Color(0.45f, 0.86f, 0.45f);

    Transform _head, _background, _barBack, _barFill;
    Material _fillMaterial;
    TextMeshPro _text;
    float _progress = -1f, _closeAt = -1f;
    bool _finished;

    /// <summary>A panel 1.25 m in front of this camera.</summary>
    public static LoadingScreen Create(Camera camera)
    {
        var root = new GameObject("Loading Screen");
        var screen = root.AddComponent<LoadingScreen>();
        screen._head = camera.transform;
        var template = Resources.Load<Material>("StatusPanelBackground");  // URP Unlit, always in the build
        screen._background = Quad(root.transform, "Background", template, new Color(0.05f, 0.06f, 0.09f), 0f);
        screen._barBack = Quad(root.transform, "Bar", template, new Color(0.22f, 0.24f, 0.28f), -0.002f);
        screen._barFill = Quad(root.transform, "Bar fill", template, Amber, -0.004f);
        screen._fillMaterial = screen._barFill.GetComponent<MeshRenderer>().sharedMaterial;

        var textGo = new GameObject("Text");
        textGo.transform.SetParent(root.transform, false);
        textGo.transform.localPosition = new Vector3(0f, 0f, -0.006f);
        var text = screen._text = textGo.AddComponent<TextMeshPro>();
        text.rectTransform.sizeDelta = new Vector2(Width, MinHeight);
        text.fontSize = 0.26f;  // 3D TextMeshPro: 1 = 0.1 m em height
        text.alignment = TextAlignmentOptions.TopLeft;
        text.textWrappingMode = TextWrappingModes.Normal;
        text.overflowMode = TextOverflowModes.Overflow;
        text.color = Color.white;
        text.richText = true;
        text.text = "";
        screen.Place(1f);
        return screen;
    }

    static Transform Quad(Transform parent, string name, Material template, Color color, float z)
    {
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
        quad.name = name;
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

    /// <summary>The title line (with the seconds since the app started) and the steps.</summary>
    public void Show(string title, double seconds, IReadOnlyList<Step> steps, string footer = "")
    {
        if (_finished || _text == null)
            return;
        var blink = Mathf.Repeat(Time.unscaledTime, 1f) < 0.6f;  // the step in progress, called 4 times a second
        var sb = new StringBuilder();
        sb.Append("<size=125%><b>").Append(title).Append("</b></size>");
        if (seconds >= 0)
            sb.Append("<pos=86%><color=#9aa3ad>").Append(Seconds(seconds)).Append("</color>");
        sb.Append("\n<size=40%> </size>\n");
        _progress = -2f;  // no bar unless a step is in progress
        foreach (var step in steps)
        {
            var (mark, colour) = step.State switch
            {
                StepState.Done => ("#73db73", "#c8ced4"),
                StepState.Current => (blink ? "#ffd760" : "#7a6a3a", "#ffffff"),
                StepState.Failed => ("#ff6060", "#ff8a8a"),
                _ => ("#4a5058", "#6f7780")
            };
            sb.Append("<color=").Append(mark).Append(">•</color>  <color=").Append(colour).Append('>')
              .Append(step.State == StepState.Current ? "<b>" + step.Title + "</b>" : step.Title).Append("</color>");
            if (step.Seconds >= (step.State == StepState.Done ? 0.1 : 0) && step.State != StepState.Pending)  // not for an instant
                sb.Append("<pos=86%><color=#9aa3ad>").Append(Seconds(step.Seconds)).Append("</color>");
            sb.Append('\n');
            if (step.State == StepState.Current || step.State == StepState.Failed)
            {
                if (!string.IsNullOrEmpty(step.Detail))
                    sb.Append("<indent=6%><size=88%><color=")
                      .Append(step.State == StepState.Failed ? "#ff8a8a" : "#ffd760").Append('>')
                      .Append(step.Detail).Append("</color></size></indent>\n");
                if (!string.IsNullOrEmpty(step.Note))
                    sb.Append("<indent=6%><size=70%><color=#7d8690>").Append(step.Note).Append("</color></size></indent>\n");
                if (!string.IsNullOrEmpty(step.Why))
                    sb.Append("<indent=6%><size=80%><color=#aeb6bf>").Append(step.Why).Append("</color></size></indent>\n");
                if (step.State == StepState.Current)
                    _progress = step.Progress;
            }
        }
        if (!string.IsNullOrEmpty(footer))
            sb.Append("<size=40%> </size>\n<size=82%><color=#9aa3ad>").Append(footer).Append("</color></size>\n");
        SetText(sb.ToString());
    }

    /// <summary>The last message (everything ready, in green) for a moment, then the panel goes away.</summary>
    public void Finish(string title, IReadOnlyList<Step> steps, float seconds = 1.5f)
    {
        if (_finished)
            return;
        Show(title, -1, steps);
        _finished = true;
        _progress = 1f;
        if (_fillMaterial != null && _fillMaterial.HasProperty("_BaseColor"))
            _fillMaterial.SetColor("_BaseColor", Green);
        _closeAt = Time.unscaledTime + seconds;
    }

    static string Seconds(double s) => s < 10 ? s.ToString("0.0", CultureInfo.InvariantCulture) + " s"
        : s < 120 ? s.ToString("0", CultureInfo.InvariantCulture) + " s"
        : $"{(int)(s / 60)} min {(int)(s % 60):00} s";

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
        if (_closeAt > 0 && Time.unscaledTime >= _closeAt)
        {
            Destroy(gameObject);
            return;
        }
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
        else  // unknown: a segment that runs along the bar, so the user sees the app is alive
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
