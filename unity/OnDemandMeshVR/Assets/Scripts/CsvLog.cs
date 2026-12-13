using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

/// <summary>
/// Rows appended to the app's CSV files in Application.persistentDataPath (quest.py pulls them). A file written by
/// another version of the app has other columns: it is put aside as *_old.csv instead of getting rows that do not match
/// its header.
/// </summary>
public static class CsvLog
{
    /// <summary>Another folder instead of persistentDataPath (the self-test); null = persistentDataPath.</summary>
    public static string Folder;

    static readonly HashSet<string> Announced = new HashSet<string>();

    public static string Now => DateTime.Now.ToString("yyyy-MM-ddTHH:mm:ss.fff", CultureInfo.InvariantCulture);

    public static string PathOf(string file) => Path.Combine(Folder ?? Application.persistentDataPath, file);

    public static void Append(string file, string header, string row)
    {
        var path = PathOf(file);
        try
        {
            if (File.Exists(path) && FirstLine(path) != header)
                File.Move(path, PathOf($"{Path.GetFileNameWithoutExtension(file)}_{DateTime.Now:yyyyMMdd_HHmmss}_old.csv"));
            var isNew = !File.Exists(path);
            using (var w = new StreamWriter(path, append: true))
            {
                if (isNew)
                    w.WriteLine(header);
                w.WriteLine(row);
            }
            if (Announced.Add(file))
                Debug.Log($"[CsvLog] rows appended to {path}");
        }
        catch (IOException e)
        {
            Debug.LogWarning($"[CsvLog] cannot write {path}: {e.Message}");
        }
    }

    static string FirstLine(string path)
    {
        using var r = new StreamReader(path);
        return r.ReadLine() ?? "";
    }
}
