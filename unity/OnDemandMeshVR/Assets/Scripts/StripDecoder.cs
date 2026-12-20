using System.Collections.Generic;

/// <summary>
/// The tokens of MeshInPainting, MeshPad and MeshAnything V2 (one vocabulary) turned into triangles one token at a time,
/// for a mesh shown while it is generated (GrowingMesh). Same rules as MeshPad's loop_detokenize (OnDevice/MeshPadSampling.Detokenize) and as its Python twin
/// models/mesh_wrappers/ondevice.py StripDecoder: a strip is 3 vertices and then one more vertex per triangle, "&"
/// starts a new strip, and a break (a strip ended before 3 whole vertices, a special token) stops it for good.
/// </summary>
public sealed class StripDecoder
{
    const int Bos = 0, Eos = 1, Pad = 2, Separator = 131, Discrete = 128;

    /// <summary>9 floats per triangle, in the model's frame (glTF axes, coordinates in [-0.5, 0.5)).</summary>
    public readonly List<float> Triangles = new List<float>();

    readonly float[] _strip = new float[6];  // the strip's last two whole vertices
    readonly float[] _vertex = new float[3];  // the vertex being read
    int _coordinates;                         // coordinates of this strip so far
    bool _started, _stopped;

    /// <summary>Takes a raw token id in the order they are generated (the bos a sequence starts with is implicit; MeshPad
    /// and MeshAnything V2 generate theirs: skipped); true when it completes a triangle.</summary>
    public bool Add(int token)
    {
        if (_stopped)
            return false;
        var first = !_started;
        _started = true;
        if (token == Bos || token == Eos || token == Pad)
        {
            _stopped = !first || token != Bos;
            return false;
        }
        if (token == Separator)
        {
            _stopped = _coordinates < 9 || _coordinates % 3 != 0;
            _coordinates = 0;
            return false;
        }
        var axis = _coordinates % 3;
        _vertex[axis] = (float)((token - 3) / (double)Discrete - 0.5);
        _coordinates++;
        if (axis != 2)
            return false;
        var whole = _coordinates / 3;  // whole vertices of the strip, this one included
        var complete = whole >= 3;
        if (complete)
        {
            Triangles.AddRange(_strip);
            Triangles.Add(_vertex[0]);
            Triangles.Add(_vertex[1]);
            Triangles.Add(_vertex[2]);
            _strip[0] = _strip[3];  // the next triangle takes the last two vertices
            _strip[1] = _strip[4];
            _strip[2] = _strip[5];
        }
        var at = whole == 1 ? 0 : 3;
        _strip[at] = _vertex[0];
        _strip[at + 1] = _vertex[1];
        _strip[at + 2] = _vertex[2];
        return complete;
    }
}
