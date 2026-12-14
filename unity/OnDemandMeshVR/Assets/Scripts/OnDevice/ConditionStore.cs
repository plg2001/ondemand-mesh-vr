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
    /// </summary>
    public static class ConditionStore
    {
        static string PathOf(string package, byte[] sketch)
        {
            using var sha = SHA1.Create();
            var name = new StringBuilder(package).Append('_');
            foreach (var b in sha.ComputeHash(sketch))
                name.Append(b.ToString("x2"));
            return CsvLog.PathOf(Path.Combine("ondevice", "conditions", name.Append(".f16").ToString()));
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
