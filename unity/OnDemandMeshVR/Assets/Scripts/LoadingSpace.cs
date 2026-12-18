using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Where the app starts, before the room: a dark space with a floor grid and the loading screen. Meanwhile the camera
/// draws only the loading layer, so nothing of the room (floor, sky, objects, hands) is drawn, whatever is created during
/// the start. Leave fades to black, gives the camera back its view, removes the space and fades in: the room appears,
/// and only then do its objects start (the callback). A camera never stays blind: OnDestroy gives its view back too.
/// </summary>
public class LoadingSpace : MonoBehaviour
{
    public const int Layer = 5;  // the built-in "UI" layer: nothing of the room is on it
    const float FadeOut = 0.35f, FadeIn = 0.6f, GridMetres = 16f;
    const int GridPixels = 1024;  // 64 px per metre: a line every metre, a fainter one every half metre
    static readonly Color32 Background = new Color32(7, 8, 10, 255);

    Camera _camera;
    int _mask;
    CameraClearFlags _clear;
    Color _background;
    (bool on, Color color, FogMode mode, float density) _fog;  // the room's fog (grey): given back with the view
    bool _restored;
    GameObject _grid;
    Texture2D _gridTexture;
    Material _fade;
    GameObject _fadeQuad;

    public bool Leaving { get; private set; }

    /// <summary>The camera sees only the loading layer, on a dark background, with a grid on the floor (at floorY).</summary>
    public static LoadingSpace Enter(Camera camera, float floorY)
    {
        var space = new GameObject("Loading Space") { layer = Layer }.AddComponent<LoadingSpace>();
        space._camera = camera;
        space._mask = camera.cullingMask;
        space._clear = camera.clearFlags;
        space._background = camera.backgroundColor;
        camera.cullingMask = 1 << Layer;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = Background;
        // the room's grey fog would light the far floor: here it has the background's colour, so the grid fades into it
        space._fog = (RenderSettings.fog, RenderSettings.fogColor, RenderSettings.fogMode, RenderSettings.fogDensity);
        RenderSettings.fog = true;
        RenderSettings.fogColor = Background;
        RenderSettings.fogMode = FogMode.ExponentialSquared;
        RenderSettings.fogDensity = 0.16f;
        space.MakeGrid(floorY);
        space.PlaceGrid();
        space.MakeFade(camera);
        return space;
    }

    /// <summary>Fades to black, shows the room (onRoom is called with the room drawn, still under the black), fades in.</summary>
    public void Leave(Action onRoom)
    {
        if (Leaving)
            return;
        Leaving = true;
        StartCoroutine(LeaveRoutine(onRoom));
    }

    IEnumerator LeaveRoutine(Action onRoom)
    {
        if (_fadeQuad != null)
        {
            _fadeQuad.SetActive(true);
            yield return Fade(0f, 1f, FadeOut);
        }
        Restore();
        if (_grid != null)
            Destroy(_grid);
        onRoom?.Invoke();
        if (_fadeQuad != null)
        {
            yield return null;  // one frame of black with the room behind: its shaders get ready under it
            yield return Fade(1f, 0f, FadeIn);
        }
        Destroy(gameObject);
    }

    IEnumerator Fade(float from, float to, float seconds)
    {
        // at most 1/30 s a frame: a slow one (the room's first) must not skip the fade
        for (var t = 0f; t < seconds; t += Mathf.Min(Time.unscaledDeltaTime, 1f / 30f))
        {
            SetAlpha(Mathf.Lerp(from, to, Mathf.SmoothStep(0f, 1f, t / seconds)));
            yield return null;
        }
        SetAlpha(to);
    }

    void SetAlpha(float alpha)
    {
        if (_fade != null && _fade.HasProperty("_BaseColor"))
            _fade.SetColor("_BaseColor", new Color(0f, 0f, 0f, alpha));
    }

    void LateUpdate() => PlaceGrid();

    /// <summary>The grid under the head, moved by whole metres: its lines stay where they are in the world, while the
    /// distance at which it fades is counted from the user (who may be tracked only some frames after the start).</summary>
    void PlaceGrid()
    {
        if (_grid == null || _camera == null)
            return;
        var head = _camera.transform.position;
        _grid.transform.position = new Vector3(Mathf.Round(head.x), _grid.transform.position.y, Mathf.Round(head.z));
    }

    void Restore()
    {
        if (_restored)
            return;
        _restored = true;
        (RenderSettings.fog, RenderSettings.fogColor, RenderSettings.fogMode, RenderSettings.fogDensity) = _fog;
        if (_camera == null)
            return;
        _camera.cullingMask = _mask;
        _camera.clearFlags = _clear;
        _camera.backgroundColor = _background;
    }

    void OnDestroy()
    {
        Restore();
        if (_grid != null)
            Destroy(_grid);
        if (_fadeQuad != null)
            Destroy(_fadeQuad);
        if (_gridTexture != null)
            Destroy(_gridTexture);
    }

    /// <summary>A 16 m square on the floor: lines every metre (one through its centre) and half metre that fade into the
    /// background with the distance (baked in the texture: the material stays the opaque URP Unlit of the panels).</summary>
    void MakeGrid(float floorY)
    {
        var template = Resources.Load<Material>("StatusPanelBackground");
        if (template == null)
            return;
        _gridTexture = new Texture2D(GridPixels, GridPixels, TextureFormat.RGB24, true)
        {
            name = "Loading grid", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear, anisoLevel = 8
        };
        var pixels = new Color32[GridPixels * GridPixels];
        const float perMetre = GridPixels / GridMetres;
        var major = new float[GridPixels];  // per column (and row): distance in pixels to the nearest line
        var minor = new float[GridPixels];
        for (var i = 0; i < GridPixels; i++)
        {
            major[i] = Line(i + 0.5f, perMetre);
            minor[i] = Line(i + 0.5f, perMetre / 2f);
        }
        var ink = new Color32(60, 67, 78, 255);
        for (var y = 0; y < GridPixels; y++)
        for (var x = 0; x < GridPixels; x++)
        {
            var line = Mathf.Max(Mathf.Clamp01(1.6f - Mathf.Min(major[x], major[y])),
                                 Mathf.Clamp01(1.1f - Mathf.Min(minor[x], minor[y])) * 0.4f);
            if (line <= 0f)
            {
                pixels[y * GridPixels + x] = Background;
                continue;
            }
            float dx = x + 0.5f - GridPixels / 2f, dy = y + 0.5f - GridPixels / 2f;
            var metres = Mathf.Sqrt(dx * dx + dy * dy) / perMetre;  // from the centre
            line *= 1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(1.0f, 5.5f, metres));  // gone well before the edge
            pixels[y * GridPixels + x] = Color32.Lerp(Background, ink, line);
        }
        _gridTexture.SetPixels32(pixels);
        _gridTexture.Apply(true, true);

        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
        quad.name = "Loading grid";
        quad.layer = Layer;
        Destroy(quad.GetComponent<Collider>());
        quad.transform.position = new Vector3(0f, floorY, 0f);
        quad.transform.rotation = Quaternion.Euler(90f, 0f, 0f);  // facing up
        quad.transform.localScale = new Vector3(GridMetres, GridMetres, 1f);
        var material = new Material(template);
        if (material.HasProperty("_BaseColor"))
            material.SetColor("_BaseColor", Color.white);
        if (material.HasProperty("_BaseMap"))
            material.SetTexture("_BaseMap", _gridTexture);
        var renderer = quad.GetComponent<MeshRenderer>();
        renderer.sharedMaterial = material;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        renderer.receiveShadows = false;
        _grid = quad;
    }

    /// <summary>Distance in pixels from p to the nearest line of a grid with this spacing.</summary>
    static float Line(float p, float spacing)
    {
        var d = Mathf.Repeat(p, spacing);
        return Mathf.Min(d, spacing - d);
    }

    /// <summary>A black quad just in front of the eyes, transparent until Leave (Resources/FadeOverlay: URP Unlit,
    /// transparent; without it the room simply appears).</summary>
    void MakeFade(Camera camera)
    {
        var template = Resources.Load<Material>("FadeOverlay");
        if (template == null)
            return;
        _fade = new Material(template) { renderQueue = (int)RenderQueue.Overlay };
        if (_fade.HasProperty("_ZTest"))
            _fade.SetFloat("_ZTest", (float)CompareFunction.Always);
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
        quad.name = "Fade";
        quad.layer = Layer;
        Destroy(quad.GetComponent<Collider>());
        quad.transform.SetParent(camera.transform, false);
        var distance = Mathf.Max(0.1f, camera.nearClipPlane * 2f);  // never cut by the near plane (0.01 m on the headset)
        quad.transform.localPosition = new Vector3(0f, 0f, distance);
        quad.transform.localScale = new Vector3(10f * distance, 10f * distance, 1f);  // ±79° around the view
        var renderer = quad.GetComponent<MeshRenderer>();
        renderer.sharedMaterial = _fade;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        renderer.receiveShadows = false;
        SetAlpha(0f);
        quad.SetActive(false);
        _fadeQuad = quad;
    }
}
