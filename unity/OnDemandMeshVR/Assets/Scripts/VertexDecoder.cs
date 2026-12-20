using System.Collections.Generic;

/// <summary>
/// FastMesh's vertices one token at a time, for an object shown while it is generated (GrowingMesh). Same rules as
/// FastMeshMesh.Vertices on the whole sequence and as its Python twin models/mesh_wrappers/pieces.py VertexDecoder: a
/// token below 515 chooses a block of the grid, one above it a vertex inside the block. Its triangles do not exist yet:
/// one pass of the face network makes them all, after the last vertex.
/// </summary>
public sealed class VertexDecoder
{
    const int Bos = 0, Eos = 1, Pad = 2, Specials = 3, Block = 8, Offset = 16;

    /// <summary>3 floats per vertex, in the model's frame (glTF axes, coordinates in [-0.5, 0.5)).</summary>
    public readonly List<float> Vertices = new List<float>();

    int _x, _y, _z;  // the block's corner on the grid of 128 steps
    bool _stopped;

    /// <summary>Takes a raw token id in the order they are generated; true when it adds a vertex.</summary>
    public bool Add(int token)
    {
        if (_stopped || token == Bos)
            return false;
        if (token == Eos || token == Pad)
        {
            _stopped = true;
            return false;
        }
        var t = token - Specials;
        if (t < Block * Block * Block)
        {
            _x = t / (Block * Block) * Offset;
            _y = t % (Block * Block) / Block * Offset;
            _z = t % Block * Offset;
            return false;
        }
        t -= Block * Block * Block;
        Vertices.Add(At(_x + t / (Offset * Offset)));
        Vertices.Add(At(_y + t % (Offset * Offset) / Offset));
        Vertices.Add(At(_z + t % Offset));
        return true;
    }

    static float At(int k) => k / (float)(Block * Offset) - 0.5f;
}
