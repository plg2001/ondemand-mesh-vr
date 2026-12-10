// The room the app on the headset shows, read from its scene.json and the objects' sparse clouds (Unity
// StreamingAssets), seen from above: each object's points in the room (x, z), placed with its pose (rotation, uniform
// scale, position: glTF frame, as build_scene.py writes them).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;

namespace EdgeControl;

sealed class RoomObject
{
    public string Id = "", Name = "";
    public PointF Center;                     // position, from above: (x, z) in metres
    public PointF[] Points = new PointF[0];   // the object's cloud from above
    public double[] Rotation = { 0, 0, 0, 1 };   // quaternion x, y, z, w
    public double Scale = 1;
    public double[] Position = { 0, 0, 0 };
}

sealed class RoomScene
{
    public readonly List<RoomObject> Objects = new List<RoomObject>();
    public string Name = "";

    /// <summary>The scene of the Unity project, or null when it has no scene.json.</summary>
    public static RoomScene Load(Repo repo, string scene = "demo_room")
    {
        var dir = repo.At("unity", "OnDemandMeshVR", "Assets", "StreamingAssets", "Scenes", scene);
        var json = Path.Combine(dir, "scene.json");
        if (!File.Exists(json)) return null;
        var root = Json.Parse(File.ReadAllText(json));
        if (root == null || !(root.TryGetValue("objects", out var list) && list is object[] items)) return null;
        var labels = repo.SceneObjects(scene).ToDictionary(o => o.Id, o => o.Label);
        var room = new RoomScene { Name = scene };
        foreach (var item in items.OfType<Dictionary<string, object>>())
        {
            var o = new RoomObject { Id = Json.Str(item, "id") ?? "" };
            o.Name = labels.TryGetValue(o.Id, out var label) && label.Length > 0 ? label : o.Id;
            o.Position = Numbers(item, "position", 3) ?? o.Position;
            o.Rotation = Numbers(item, "rotation", 4) ?? o.Rotation;
            o.Scale = (Numbers(item, "scale", 3) ?? new[] { 1.0 })[0];
            o.Center = new PointF((float)o.Position[0], (float)o.Position[2]);
            var cloud = Path.Combine(dir, Json.Str(item, "points") ?? o.Id + ".xyz");
            if (File.Exists(cloud))
                o.Points = File.ReadLines(cloud).Select(ParsePoint).Where(p => p != null).Select(p => Plan(o, p)).ToArray();
            room.Objects.Add(o);
        }
        return room;
    }

    static double[] Numbers(Dictionary<string, object> item, string key, int count)
    {
        if (!item.TryGetValue(key, out var v) || !(v is object[] a) || a.Length < count) return null;
        return a.Take(count).Select(x => Convert.ToDouble(x, CultureInfo.InvariantCulture)).ToArray();
    }

    static double[] ParsePoint(string line)
    {
        var p = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
        if (p.Length < 3) return null;
        return new[] { double.Parse(p[0], CultureInfo.InvariantCulture), double.Parse(p[1], CultureInfo.InvariantCulture),
                       double.Parse(p[2], CultureInfo.InvariantCulture) };
    }

    /// <summary>A point of the object's local frame, in the room, from above (x, z).</summary>
    public static PointF Plan(RoomObject o, double[] local)
    {
        double x = o.Rotation[0], y = o.Rotation[1], z = o.Rotation[2], w = o.Rotation[3];
        double px = local[0] * o.Scale, py = local[1] * o.Scale, pz = local[2] * o.Scale;
        double wx = (1 - 2 * (y * y + z * z)) * px + 2 * (x * y - z * w) * py + 2 * (x * z + y * w) * pz;
        double wz = 2 * (x * z - y * w) * px + 2 * (y * z + x * w) * py + (1 - 2 * (x * x + y * y)) * pz;
        return new PointF((float)(wx + o.Position[0]), (float)(wz + o.Position[2]));
    }

    /// <summary>A generated mesh seen from above where its object stands: 3 points per triangle. The mesh is put in the
    /// object's local frame first (bounding box centred, longest side 1), as the app does.</summary>
    public static PointF[] PlanOf(MeshData mesh, RoomObject o)
    {
        var m = mesh.Canonical();
        var out_ = new PointF[m.Indices.Length];
        for (int i = 0; i < m.Indices.Length; i++)
        {
            int v = m.Indices[i];
            out_[i] = Plan(o, new double[] { m.Positions[3 * v], m.Positions[3 * v + 1], m.Positions[3 * v + 2] });
        }
        return out_;
    }
}
