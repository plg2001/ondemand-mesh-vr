using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Draws an object's sparse cloud as small camera-facing points: the placeholder shown while the object has no
/// mesh, which gives way to one that grows a point at a time (GiveWay). It is a ParticleSystem with emission off and
/// motionless particles, one per point (and one on the growing mesh's last vertex): billboards work in VR stereo and
/// the renderer is frustum-culled like any other, so clouds out of view cost nothing to draw.
/// </summary>
[RequireComponent(typeof(ParticleSystem))]
public class PointCloudRenderer : MonoBehaviour
{
    ParticleSystem _ps;
    ParticleSystemRenderer _renderer;
    ParticleSystem.Particle[] _particles;
    int _left;              // the first ones are shown, the others have given way
    bool _growing, _marked;  // a mesh is taking their place; its last vertex is marked
    Color32 _color;
    float _size;
    readonly ParticleSystem.Particle[] _mark = new ParticleSystem.Particle[1];

    // What a growing mesh has not reached yet is dimmer and smaller: its pieces, grey and often thin, must stand out.
    const float LeftBrightness = 0.55f, LeftSize = 0.6f;
    // The mark, in points: from the middle of the room a triangle of a few mm cannot be seen, where it is added can.
    const float MarkSize = 2.5f;
    static readonly Color32 MarkColor = new Color32(255, 176, 32, 255);

    public bool Visible
    {
        get => _renderer != null && _renderer.enabled;
        set
        {
            if (_renderer != null)
                _renderer.enabled = value;
        }
    }

    /// <param name="localPoints">points in the parent object's local frame (Unity axes)</param>
    /// <param name="material">a particle material, e.g. Universal Render Pipeline/Particles/Unlit</param>
    /// <param name="worldPointSize">point diameter in metres, whatever the object's scale</param>
    public void Show(Vector3[] localPoints, Material material, float worldPointSize, Color color)
    {
        _ps = GetComponent<ParticleSystem>();
        var main = _ps.main;
        main.playOnAwake = false;
        main.loop = false;
        main.startSpeed = 0f;
        main.gravityModifier = 0f;
        main.simulationSpace = ParticleSystemSimulationSpace.Local;   // points follow the object
        main.scalingMode = ParticleSystemScalingMode.Hierarchy;      // ...including its scale
        main.maxParticles = localPoints.Length + 1;
        var emission = _ps.emission;
        emission.enabled = false;
        var shape = _ps.shape;
        shape.enabled = false;

        _renderer = GetComponent<ParticleSystemRenderer>();
        _renderer.renderMode = ParticleSystemRenderMode.Billboard;
        _renderer.sharedMaterial = material;
        _renderer.shadowCastingMode = ShadowCastingMode.Off;
        _renderer.receiveShadows = false;
        _renderer.sortMode = ParticleSystemSortMode.None;

        // with Hierarchy scaling the size is multiplied by the object's scale: compensate (scene objects are uniform)
        var scale = transform.lossyScale.x;
        _size = scale > 1e-6f ? worldPointSize / scale : worldPointSize;
        _color = color;
        _particles = new ParticleSystem.Particle[localPoints.Length];
        for (var i = 0; i < localPoints.Length; i++)
            _particles[i] = Point(localPoints[i], _size, _color);
        _growing = false;
        _ps.Play();
        Restore();
    }

    static ParticleSystem.Particle Point(Vector3 at, float size, Color32 color) => new ParticleSystem.Particle
    {
        position = at, startSize = size, startColor = color,
        startLifetime = 1e8f, remainingLifetime = 1e8f  // ~3 years: the points never expire
    };

    /// <summary>Shows all the points.</summary>
    public void Restore()
    {
        if (_particles == null)
            return;
        _left = _particles.Length;
        _marked = false;
        Paint(false);
        Put();
        Visible = true;
    }

    void Paint(bool growing)
    {
        if (growing == _growing)
            return;
        _growing = growing;
        var color = growing ? new Color32((byte)(_color.r * LeftBrightness), (byte)(_color.g * LeftBrightness),
                                          (byte)(_color.b * LeftBrightness), _color.a) : _color;
        for (var i = 0; i < _particles.Length; i++)
        {
            _particles[i].startColor = color;
            _particles[i].startSize = growing ? LeftSize * _size : _size;
        }
    }

    void Put()
    {
        _ps.SetParticles(_particles, _left);
        if (_marked)
            _ps.SetParticles(_mark, 1, _left);
    }

    /// <summary>Nobody is writing the growing mesh any more: its last vertex is like the others.</summary>
    public void Unmark()
    {
        if (!_marked)
            return;
        _marked = false;
        Put();
    }

    /// <summary>Points shown.</summary>
    public int Left => Visible ? _left : 0;

    /// <summary>The points that the last pieces of a growing mesh have reached are no longer shown; the others say
    /// what is still missing. Called after each of its updates.</summary>
    public void GiveWay(GrowingMesh mesh)
    {
        if (_particles == null)
            return;
        if (mesh.Begins)  // also when it starts over, because some of its tokens have changed
            _left = _particles.Length;
        Paint(true);
        for (var i = 0; i < _left;)
        {
            if (!mesh.Reaches(_particles[i].position))
            {
                i++;
                continue;
            }
            _left--;
            (_particles[i], _particles[_left]) = (_particles[_left], _particles[i]);
        }
        _mark[0] = Point(mesh.Head, MarkSize * _size, MarkColor);
        _marked = true;
        Put();
    }

    void LateUpdate()
    {
        // safety net: if anything cleared or stopped the system (editor operations), put the points back
        if (_particles == null || _ps == null || _ps.particleCount == _left + (_marked ? 1 : 0))
            return;
        if (!_ps.isPlaying)
            _ps.Play();
        Put();
    }
}
