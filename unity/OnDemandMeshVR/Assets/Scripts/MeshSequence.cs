using System.Collections.Generic;

/// <summary>
/// The tokens of one mesh while it is generated, whoever generates them, and the mesh that grows with them. The edge may
/// disappear in the middle: the tokens stay, and the headset goes on from them (OnDevice), or the edge, asked again,
/// repeats them from the start: what is already here is only compared, so the mesh shown never goes back. Both choose
/// the most likely token, or draw the same random numbers from the same seed (MeshPad), hence the same sequence; should
/// they ever differ (a near-tie), the new one replaces the old from there on.
/// </summary>
public sealed class MeshSequence
{
    public readonly List<int> Ids = new List<int>();

    /// <summary>Where the random numbers of a model that samples come from: whoever goes on with the sequence needs it.</summary>
    public int Seed { get; private set; }

    /// <summary>Said by the edge before the first token. Another seed is another mesh: what is here is not part of it.</summary>
    public void Begin(int seed)
    {
        if (seed != Seed && Ids.Count > 0)
        {
            Ids.Clear();
            Growing = new GrowingMesh(Growing.Frame);
        }
        Seed = seed;
    }

    /// <summary>Nothing is missing: the last token is the end of the sequence.</summary>
    public bool Ended => Ids.Count > 0 && Ids[Ids.Count - 1] == OnDevice.MeshPadSampling.Eos;

    /// <summary>The mesh made of them so far (another object if the sequence had to be corrected).</summary>
    public GrowingMesh Growing { get; private set; } = new GrowingMesh();

    /// <summary>What the tokens are and where they go, said before the first one (asked again, the server repeats it: the
    /// pieces shown stay).</summary>
    public void Place(PiecesFrame frame)
    {
        if (Growing.Frame.Same(frame))
            return;
        Growing = new GrowingMesh(frame);
        Growing.Add(Ids.ToArray());
    }

    /// <summary>How many times a repeated token was not the one already here.</summary>
    public int Corrections { get; private set; }

    /// <summary>These tokens, from position at on, are the ones already here (or come after them).</summary>
    public bool Agrees(int at, IReadOnlyList<int> ids)
    {
        if (at > Ids.Count)
            return false;
        for (var i = 0; i < ids.Count && at + i < Ids.Count; i++)
            if (Ids[at + i] != ids[i])
                return false;
        return true;
    }

    readonly List<int> _new = new List<int>();

    /// <summary>The tokens of the sequence from position at on (0 = its beginning); returns the position after them.
    /// Whoever generates keeps its own position: one may be repeating the beginning when another takes over the end.</summary>
    public int Add(int at, IEnumerable<int> ids)
    {
        _new.Clear();
        foreach (var id in ids)
        {
            if (at < Ids.Count)
            {
                if (Ids[at] == id)
                {
                    at++;
                    continue;
                }
                Ids.RemoveRange(at, Ids.Count - at);
                Growing = new GrowingMesh(Growing.Frame);
                Growing.Add(Ids.ToArray());
                Corrections++;
            }
            Ids.Add(id);
            _new.Add(id);
            at++;
        }
        if (_new.Count > 0)
            Growing.Add(_new.ToArray());
        return at;
    }
}
