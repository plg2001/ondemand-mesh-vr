using System.Diagnostics;
using System.Threading.Tasks;
using GLTFast;
using UnityEngine;
using Debug = UnityEngine.Debug;

/// <summary>
/// Loads a .glb that is already in memory (the body of the edge server's answer) as a child of this GameObject, in
/// its local frame, and logs how long it took. The GltfImport stays alive while its mesh is shown: disposing it
/// frees the mesh. Used by SceneObject (one per scene object) and by PointCloudScene's warm-up. ShowMesh shows a
/// mesh built in the app instead (the model running on the headset, the tokens streamed by the edge), which it then
/// owns; ShowGrowing one that is still being generated.
/// </summary>
public class RuntimeMeshLoader : MonoBehaviour
{
    [Tooltip("Material applied to every loaded mesh (the generated meshes have no material). Use MeshGrey, " +
             "with Render Face = Both: the generated faces are not consistently oriented.")]
    public Material overrideMaterial;

    /// <summary>Milliseconds of the last successful load: glb parsing + GameObject creation + material.</summary>
    public double LastLoadMs { get; private set; }

    /// <summary>Triangles of the mesh currently shown (0 if none).</summary>
    public int LastTriangles { get; private set; }

    /// <summary>Vertices of the mesh currently shown (0 if none).</summary>
    public int LastVertices { get; private set; }

    /// <summary>What draws the mesh shown now, null if there is none (the status panel draws the same mesh).</summary>
    public MeshFilter Shown
    {
        get
        {
            if (_shownOf != _current)
                (_shownOf, _shown) = (_current, _current != null ? _current.GetComponentInChildren<MeshFilter>() : null);
            return _shown;
        }
    }

    GameObject _current, _shownOf;
    MeshFilter _shown;
    GltfImport _currentImport;  // owns the meshes of _current: disposing it frees them
    Mesh _ownedMesh;            // or a mesh built in the app (ShowMesh), destroyed with it

    void OnDestroy()
    {
        _currentImport?.Dispose();
        if (_ownedMesh != null)
            Destroy(_ownedMesh);
    }

    /// <summary>Shows a mesh that is still growing (GrowingMesh adds triangles to it) until ShowMesh or Clear takes its
    /// place; takes it over. Called after each update: only the first one changes the scene.</summary>
    public void ShowGrowing(Mesh mesh, int triangles)
    {
        if (_ownedMesh != mesh)
        {
            var root = new GameObject("GrowingMesh");
            root.transform.SetParent(transform, false);
            root.AddComponent<MeshFilter>().sharedMesh = mesh;
            var r = root.AddComponent<MeshRenderer>();
            if (overrideMaterial != null)
                r.sharedMaterial = overrideMaterial;
            Clear();
            _current = root;
            _ownedMesh = mesh;
        }
        LastTriangles = triangles;
        LastVertices = mesh.vertexCount;
    }

    /// <summary>Shows a mesh built in the app (generated on the headset, or from the edge's tokens) instead of the
    /// current one; takes it over.</summary>
    public void ShowMesh(Mesh mesh, string label)
    {
        var timer = Stopwatch.StartNew();
        var root = new GameObject("GeneratedMesh");
        root.transform.SetParent(transform, false);
        root.AddComponent<MeshFilter>().sharedMesh = mesh;
        var r = root.AddComponent<MeshRenderer>();
        if (overrideMaterial != null)
            r.sharedMaterial = overrideMaterial;
        Clear();
        _current = root;
        _ownedMesh = mesh;
        timer.Stop();
        LastLoadMs = timer.Elapsed.TotalMilliseconds;
        LastTriangles = (int)(mesh.GetIndexCount(0) / 3);
        LastVertices = mesh.vertexCount;
        Debug.Log($"[RuntimeMeshLoader] shown '{label}' (built in the app): {LastLoadMs:F1} ms, {LastTriangles} triangles");
    }

    /// <summary>Loads a .glb that is already in memory, e.g. the body of the edge server's answer.</summary>
    public async Task<bool> LoadFromBytes(byte[] glb, string label)
    {
        var timer = Stopwatch.StartNew();
        var gltf = new GltfImport();
        if (!await gltf.Load(glb))
        {
            Debug.LogError($"[RuntimeMeshLoader] invalid glb for '{label}' ({glb.Length} bytes)");
            gltf.Dispose();
            return false;
        }
        return await Show(gltf, label, timer);
    }

    /// <summary>Removes the mesh currently shown and frees its memory.</summary>
    public void Clear()
    {
        if (_current != null)
            Destroy(_current);
        _currentImport?.Dispose();
        if (_ownedMesh != null)
            Destroy(_ownedMesh);
        _current = null;
        _currentImport = null;
        _ownedMesh = null;
        LastTriangles = LastVertices = 0;
    }

    async Task<bool> Show(GltfImport gltf, string label, Stopwatch timer)
    {
        var parseMs = timer.Elapsed.TotalMilliseconds;
        if (this == null)  // Play mode stopped while we were loading
        {
            gltf.Dispose();
            return false;
        }
        var root = new GameObject("GeneratedMesh");
        root.SetActive(false);  // it may take some frames: not drawn together with what it replaces
        root.transform.SetParent(transform, false);
        if (!await gltf.InstantiateMainSceneAsync(root.transform))
        {
            Debug.LogError($"[RuntimeMeshLoader] instantiate failed for '{label}'");
            Destroy(root);
            gltf.Dispose();
            return false;
        }
        if (this == null)
        {
            gltf.Dispose();
            return false;
        }

        if (overrideMaterial != null)
            foreach (var r in root.GetComponentsInChildren<MeshRenderer>(true))  // it is not active yet
                r.sharedMaterial = overrideMaterial;

        // replace the previous mesh only now, so it stays visible while the new one is loading
        Clear();
        root.SetActive(true);
        _current = root;
        _currentImport = gltf;

        timer.Stop();
        LastLoadMs = timer.Elapsed.TotalMilliseconds;
        (LastTriangles, LastVertices) = CountGeometry(root);
        Debug.Log($"[RuntimeMeshLoader] loaded '{label}': parse {parseMs:F0} ms, total {LastLoadMs:F0} ms, " +
                  $"{LastTriangles} triangles");
        return true;
    }

    static (int triangles, int vertices) CountGeometry(GameObject root)
    {
        long indices = 0, vertices = 0;
        foreach (var f in root.GetComponentsInChildren<MeshFilter>(true))
        {
            var mesh = f.sharedMesh;
            if (mesh == null) continue;
            vertices += mesh.vertexCount;
            for (var i = 0; i < mesh.subMeshCount; i++)
                indices += mesh.GetIndexCount(i);
        }
        return ((int)(indices / 3), (int)vertices);
    }
}
