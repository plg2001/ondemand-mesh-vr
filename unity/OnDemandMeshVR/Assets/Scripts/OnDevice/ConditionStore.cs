using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace OnDevice
{
    /// <summary>
    /// What the edge's encoder made of each sketch (POST /condition, fp16), kept in persistentDataPath/ondevice/conditions:
    /// with it the headset can generate an object without the edge, also when the app starts and the edge is already
    /// gone. One file per sketch and weights: package_sha1.f16.
    /// Next to them what the headset's own encoder made (package_sha1_cpu.f32, or _gpu: the values as they came out, so
    /// the meshes are the same): a sketch is encoded once, not at every start (10 s each on the Quest 2, with the app at
    /// 24 fps meanwhile).
    /// </summary>
    public static class ConditionStore
    {
        static string PathOf(string package, byte[] sketch, string ending = ".f16")
        {
            using var sha = SHA1.Create();
            var name = new StringBuilder(package).Append('_');
            foreach (var b in sha.ComputeHash(sketch))
                name.Append(b.ToString("x2"));
            return CsvLog.PathOf(Path.Combine("ondevice", "conditions", name.Append(ending).ToString()));
        }

        /// <summary>The condition embeddings of a sketch, or null if they are not here.</summary>
        public static float[] Load(string package, byte[] sketch)
        {
            try
            {
                var path = PathOf(package, sketch);
                if (!File.Exists(path))
                    return null;
                var bytes = File.ReadAllBytes(path);
                return SafetensorsFile.HalfToFloat(bytes, bytes.Length / 2);
            }
            catch (IOException e)
            {
                Debug.LogWarning($"[OnDevice] cannot read a condition: {e.Message}");
                return null;
            }
        }

        static string Own(string backend) => $"_{backend}.f32";

        /// <summary>What this headset's encoder made of the sketch in an earlier run on the same backend, or null.</summary>
        public static float[] LoadOwn(string package, string backend, byte[] sketch)
        {
            if (string.IsNullOrEmpty(package))
                return null;  // a package without an id: its weights cannot be told from others
            try
            {
                var path = PathOf(package, sketch, Own(backend));
                if (!File.Exists(path))
                    return null;
                var bytes = File.ReadAllBytes(path);
                if (bytes.Length == 0 || bytes.Length % 4 != 0)
                    return null;
                var cond = new float[bytes.Length / 4];
                Buffer.BlockCopy(bytes, 0, cond, 0, bytes.Length);
                return cond;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                Debug.LogWarning($"[OnDevice] cannot read a condition: {e.Message}");
                return null;
            }
        }

        /// <summary>Keeps it; under another name until it is whole, as the app can be closed at any moment.</summary>
        public static void SaveOwn(string package, string backend, byte[] sketch, float[] cond)
        {
            if (string.IsNullOrEmpty(package))
                return;
            try
            {
                var path = PathOf(package, sketch, Own(backend));
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                var bytes = new byte[cond.Length * 4];
                Buffer.BlockCopy(cond, 0, bytes, 0, bytes.Length);
                File.WriteAllBytes(path + ".part", bytes);
                if (File.Exists(path))
                    File.Delete(path);
                File.Move(path + ".part", path);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                Debug.LogWarning($"[OnDevice] cannot save a condition: {e.Message}");
            }
        }

        public static void Save(string package, byte[] sketch, byte[] fp16)
        {
            try
            {
                var path = PathOf(package, sketch);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                File.WriteAllBytes(path, fp16);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                Debug.LogWarning($"[OnDevice] cannot save a condition: {e.Message}");
            }
        }
    }
}
