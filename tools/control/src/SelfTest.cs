// EdgeControl.exe --selftest <report> [check]: the panel's checks that are logic rather than looks, run without a
// window. tests/test_control_selftest.py runs them; each line of the report is "ok <name>" or "FAIL <name>: <why>".
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace EdgeControl;

static class SelfTest
{
    sealed class Failed : Exception
    {
        public Failed(string why) : base(why) { }
    }

    static readonly List<(string Name, Action<Repo> Check)> Checks = new List<(string, Action<Repo>)>();

    /// <summary>Stops the running check with this reason when ok is false.</summary>
    public static void Expect(bool ok, string why)
    {
        if (!ok) throw new Failed(why);
    }

    static void Add(string name, Action<Repo> check) => Checks.Add((name, check));

    /// <summary>Every check of the panel, in the order they run.</summary>
    static void Register()
    {
        Add("selftest", repo => Expect(repo != null, "no project folder"));
        Add("keyswitch_value_and_event", _ =>
        {
            var keys = new KeySwitch(new Choice("edge", "Server Edge"), new Choice("headset", "Visore da solo"));
            int changes = 0;
            string last = null;
            keys.Changed += v => { changes++; last = v; };
            keys.Value = "headset";
            Expect(keys.Value == "headset" && changes == 1 && last == "headset", $"value {keys.Value}, {changes} changes");
            keys.Value = "headset";
            Expect(changes == 1, "setting the same value raised Changed");
            keys.Value = "nope";
            Expect(keys.Value == "headset" && changes == 1, "an unknown key was accepted");
        });
        Add("keyswitch_locked_ignores_clicks", _ =>
        {
            var keys = new KeySwitch(new Choice("cpu", "CPU"), new Choice("gpu", "GPU")) { Value = "cpu", Locked = true };
            keys.ClickKey("gpu");
            Expect(keys.Value == "cpu", "a locked switch changed on a click");
            keys.Locked = false;
            keys.ClickKey("gpu");
            Expect(keys.Value == "gpu", "an unlocked switch ignored a click");
        });
        Add("stripchart_keeps_the_window", _ =>
        {
            var chart = new StripChart(180, 1);
            var fps = chart.AddPen("fps", Theme.Go, 0, 0, 80, "fps");
            for (int i = 0; i < 300; i++) chart.Add(fps, 1000 + i, 72);
            var points = chart.PointsOf(fps);
            Expect(points.Count <= 181, $"{points.Count} points kept");
            Expect(points[0].t >= 1000 + 299 - 180, $"first point at {points[0].t}");
            using var bitmap = new System.Drawing.Bitmap(480, 170);
            using var g = System.Drawing.Graphics.FromImage(bitmap);
            chart.Size = bitmap.Size;
            chart.Draw(g);  // no exception with data, a threshold and its tag
        });
        Add("mesh_obj_box", repo =>
        {
            var box = MeshData.LoadObj(repo.At("benchmarks", "results", "quest", "20261204_152416_device", "meshes",
                                               "20261204_152613_box_01_a1.obj"));
            Expect(box.Triangles == 12, $"{box.Triangles} triangles");
            var c = box.Canonical();
            float lo = float.MaxValue, hi = float.MinValue, longest = 0;
            for (int axis = 0; axis < 3; axis++)
            {
                lo = float.MaxValue; hi = float.MinValue;
                for (int i = axis; i < c.Positions.Length; i += 3) { lo = Math.Min(lo, c.Positions[i]); hi = Math.Max(hi, c.Positions[i]); }
                longest = Math.Max(longest, hi - lo);
                Expect(Math.Abs(lo + hi) < 1e-4, $"axis {axis} not centred: {lo}..{hi}");
            }
            Expect(Math.Abs(longest - 1) < 1e-4, $"longest side {longest}");
        });
        Add("mesh_glb_box", repo =>
        {
            var box = MeshData.LoadGlb(repo.At("benchmarks", "results", "quest", "20261203_162048_wifi", "meshes",
                                               "858f830f_box_01.glb"));
            Expect(box.Triangles == 12, $"{box.Triangles} triangles");
        });
        Add("mesh_render_box", repo =>
        {
            var box = MeshData.LoadObj(repo.At("benchmarks", "results", "quest", "20261204_152416_device", "meshes",
                                               "20261204_152613_box_01_a1.obj"));
            using var image = MeshRender.Shade(box, 64);
            int ink = 0;
            for (int y = 0; y < image.Height; y++)
                for (int x = 0; x < image.Width; x++)
                    if (image.GetPixel(x, y).R < 250) ink++;
            Expect(image.Width == 64 && ink > 300, $"{ink} shaded pixels");
        });
        Add("room_loads_demo_room", repo =>
        {
            var room = RoomScene.Load(repo);
            Expect(room != null && room.Objects.Count == 12, $"{room?.Objects.Count} objects");
            var box = room.Objects.First(o => o.Id == "box_01");
            Expect(Math.Abs(box.Center.X) < 1e-4 && Math.Abs(box.Center.Y - 1.8f) < 1e-4, $"box at {box.Center}");
            Expect(box.Name == "scatola", $"box named {box.Name}");
            var chair = room.Objects.First(o => o.Id == "chair_01");
            Expect(Math.Abs(chair.Points[0].X - 2.0433f) < 1e-3 && Math.Abs(chair.Points[0].Y - 1.2474f) < 1e-3,
                   $"chair's first point at {chair.Points[0]}");
        });
        Add("room_missing_scene_is_null", repo => Expect(RoomScene.Load(repo, "no_such_scene") == null, "a scene from nothing"));
        Add("room_hit_test", repo =>
        {
            var plan = new RoomPlan { Size = new System.Drawing.Size(600, 560), Scene = RoomScene.Load(repo) };
            var box = plan.Scene.Objects.First(o => o.Id == "box_01");
            var at = plan.ToScreen(box.Center);
            Expect(plan.HitTest(new System.Drawing.Point((int)at.X, (int)at.Y)) == "box_01", $"nothing at the box ({at})");
            Expect(plan.HitTest(new System.Drawing.Point(2, 2)) == null, "an object in the empty corner");
        });
        Add("room_done_without_mesh_draws", repo =>
        {
            var plan = new RoomPlan { Size = new System.Drawing.Size(600, 560), Scene = RoomScene.Load(repo) };
            plan.SetState("box_01", PlanState.Done, "3,3 s");
            plan.SetState("lamp_01", PlanState.Generating, "in generazione", 0.6);
            using var bitmap = new System.Drawing.Bitmap(600, 560);
            using var g = System.Drawing.Graphics.FromImage(bitmap);
            plan.Draw(g);
        });
        Add("live_parses_events", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "events.jsonl"),
                "{\"t\": 100.0, \"object\": \"box_01\", \"event\": \"requested\", \"where\": \"headset\"}\n" +
                "{\"t\": 101.0, \"object\": \"box_01\", \"event\": \"generating\", \"tokens\": 30, \"steps\": 10, \"seconds\": 1.0}\n" +
                "{\"t\": 103.0, \"object\": \"box_01\", \"event\": \"done\", \"seconds\": 3.3, \"triangles\": 12, \"tokens\": 43, " +
                "\"steps\": 14, \"fscore\": 0.35, \"mesh\": \"meshes/x.obj\"}\n");
            var live = new SessionLive(dir, "com.x", new[] { "box_01", "lamp_01" }) { Clock = () => 103 };
            live.Poll();
            var box = live.Objects["box_01"];
            Expect(box.State == "done" && box.Seconds == 3.3 && box.Tokens == 43 && box.Steps == 14 && box.Triangles == 12,
                   $"box {box.State} {box.Seconds} {box.Tokens}");
            Expect(box.FScore == 0.35 && box.Mesh == "meshes/x.obj", $"box F {box.FScore} mesh {box.Mesh}");
            Expect(live.Objects["lamp_01"].State == "queued" && live.Current == null, "lamp not waiting, or something current");
        }));
        Add("live_partial_line_waits", _ => WithFolder(dir =>
        {
            var events = Path.Combine(dir, "events.jsonl");
            File.WriteAllText(events, "{\"t\": 104.0, \"obj");
            var live = new SessionLive(dir, "com.x", new[] { "lamp_01" }) { Clock = () => 104 };
            live.Poll();
            Expect(live.Objects["lamp_01"].State == "queued", "a half line was read");
            File.AppendAllText(events, "ect\": \"lamp_01\", \"event\": \"requested\", \"where\": \"headset\"}\n");
            live.Poll();
            Expect(live.Objects["lamp_01"].State == "generating" && live.Current?.Id == "lamp_01", "the completed line was not read");
        }));
        Add("live_old_apk_has_no_tokens", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "events.jsonl"),
                              "{\"t\": 100.0, \"object\": \"box_01\", \"event\": \"requested\", \"where\": \"headset\"}\n");
            double now = 100;
            var live = new SessionLive(dir, "com.x", new[] { "box_01" }) { Clock = () => now };
            live.Poll();
            now = 105;
            live.Poll();
            Expect(live.Current?.Id == "box_01" && live.Current.Tokens == null, "no current object, or tokens from nowhere");
            Expect(Math.Abs(live.ElapsedOf(live.Current) - 5) < 0.01, $"elapsed {live.ElapsedOf(live.Current)}");
        }));
        Add("live_headset_stale", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "fps.csv"),
                "headset_time,pid,process,fps,fps_target,stale,app_ms,cpu_gpu_ms,cpu_level,gpu_level,cpu_util,gpu_util,temp_c,free_mb\n" +
                "100.0,1,com.x,19,72,0,6.0,0,0,0,0.79,0.21,23.0,1986\n");
            double now = 100;
            var live = new SessionLive(dir, "com.x", new string[0]) { Clock = () => now };
            live.Poll();
            Expect(!live.HeadsetStale && live.Fps.Count == 1 && live.Fps[0].Fps == 19, "the sample was not read");
            now = 111;
            live.Poll();
            Expect(live.HeadsetStale, "no sample for 11 s and the headset is not stale");
        }));
        Add("live_replay_real_session", repo =>
        {
            var saved = repo.At("benchmarks", "results", "quest", "20261204_152416_device");
            var end = SessionLive.Replay(saved, 1.0);
            Expect(end.Objects.Values.Count(o => o.State == "done") == 6, $"{end.Objects.Values.Count(o => o.State == "done")} done");
            Expect(Math.Abs((end.Objects["box_01"].Seconds ?? 0) - 3.3) < 0.05, $"box {end.Objects["box_01"].Seconds} s");
            var middle = SessionLive.Replay(saved, 0.5);
            Expect(middle.Objects.Values.Count(o => o.State == "generating") == 1 && middle.Current != null, "nothing generating at half");
            Expect(middle.Fps.Count > 0, "no fps samples");
        });
        Add("settings_device_command", _ =>
        {
            var six = new List<string> { "box_01", "chair_01", "table_01", "bookcase_01", "lamp_01", "bench_01" };
            var s = new SessionSettings
            {
                Where = "headset", HeadsetModel = "meshinpainting", Backend = "cpu", Precision = "fp32", Encoder = "start",
                HeadsetBudget = 900, HeadsetTokens = 4000, AllObjects = true, Speculator = true, HeadsetObjects = six,
            };
            var line = Cmd.Join(s.DeviceCommand("session", "device"));
            Expect(line == @"tools\quest\quest.py session device --model meshinpainting --backend cpu --precision fp32 " +
                           "--encoder start --max-new-tokens 4000 --time-budget-s 900 --export --all-objects --objects " +
                           "box_01,chair_01,table_01,bookcase_01,lamp_01,bench_01", line);
        });
        Add("settings_edge_session_command", _ =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshpad", EdgeBudget = 300, Port = 8000 };
            var args = s.EdgeSessionCommand();
            var want = new[] { @"tools\quest\quest.py", "--port", "8000", "session", "wifi",
                               "--server-args=--backend model --model meshpad --time-budget-s 300" };
            Expect(args.SequenceEqual(want), string.Join(" | ", args));
        });
        Add("settings_align_to_headset", _ =>
        {
            const string headset = "{\"model\": \"meshinpainting\", \"package\": \"ondevice/meshinpainting\", \"backend\": \"cpu\", " +
                "\"precision\": \"fp32\", \"encoder\": \"start\", \"speculator\": true, \"sync_readback\": false, " +
                "\"max_new_tokens\": 4000, \"time_budget_s\": 900.0, \"attempts\": 1, \"seed\": 0, \"scene\": \"demo_room\", " +
                "\"objects\": [\"box_01\", \"chair_01\", \"table_01\", \"bookcase_01\", \"lamp_01\", \"bench_01\"], \"all_objects\": false}";
            var s = new SessionSettings();
            Expect(s.AlignTo(headset), "aligning to a new file changed nothing");
            Expect(s.HeadsetModel == "meshinpainting" && s.Backend == "cpu" && s.Precision == "fp32" && !s.AllObjects &&
                   s.HeadsetBudget == 900 && s.HeadsetObjects.Count == 6, $"{s.HeadsetModel} {s.Backend} {s.AllObjects} {s.HeadsetBudget}");
            Expect(!s.AlignTo(headset), "the same file changed something again");
        });
        Add("setup_row_fits", _ =>
        {
            foreach (var width in new[] { 1142, 1048 })
            {
                var row = new SessionPage.SetupRow { Width = width };
                row.Add("Dove gira il modello", new KeySwitch(new Choice("edge", "Server Edge", "Edge"), new Choice("headset", "Visore da solo", "Visore")));
                row.Add("Modello", new KeySwitch(new Choice("a", "MeshPad"), new Choice("b", "MeshInPainting"), new Choice("c", "FastMesh"),
                                                 new Choice("d", "MeshAnything V2", "MeshAnything"), new Choice("e", "Altro…")));
                row.Add("Collegamento", new KeySwitch(new Choice("wifi", "Wi-Fi"), new Choice("usb", "Cavo USB"), new Choice("sim", "Simulatore")));
                row.Actions.Controls.Add(new FlatButton("Avvia solo il server"));
                row.Actions.Controls.Add(new FlatButton("Avvia sessione", Look.Start));
                row.PerformLayout();
                var right = row.Fields.Max(f => f.Right);
                Expect(right + 8 <= row.Actions.Left, $"at {width} px the keys end at {right}, the buttons start at {row.Actions.Left}");
            }
        });
        Add("adb_parse_battery_temp", _ =>
        {
            var dumpsys = string.Join(Environment.NewLine, "Current Battery Service state:", "  AC powered: false", "  USB powered: true",
                                      "  status: 2", "  level: 75", "  scale: 100", "  voltage: 4185", "  temperature: 331",
                                      "  technology: Li-ion", "");
            var t = Adb.ParseBatteryTemp(dumpsys);
            Expect(t.HasValue && Math.Abs(t.Value - 33.1) < 1e-9, $"temperature {t}");
            Expect(Adb.ParseBatteryTemp("level: 75") == null, "a temperature from nothing");
        });
        Add("adb_parse_storage_free", _ =>
        {
            var df = string.Join(Environment.NewLine, "Filesystem       Size  Used Avail Use% Mounted on",
                                 "/dev/fuse         53G   42G   11G  80% /storage/emulated", "");
            var free = Adb.ParseStorageFree(df);
            Expect(free.HasValue && Math.Abs(free.Value - 11) < 1e-9, $"free {free}");
            var mb = Adb.ParseStorageFree(string.Join(Environment.NewLine, "Filesystem Size Used Avail Use% Mounted on",
                                                      "/dev/fuse 53G 52.5G 512M 99% /storage/emulated"));
            Expect(mb.HasValue && Math.Abs(mb.Value - 0.5) < 1e-9, $"free {mb}");
            Expect(Adb.ParseStorageFree("df: /storage/emulated: No such file") == null, "free space from an error");
        });
        Add("results_reads_summary_json", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "summary.json"),
                "{\"session\": \"x_device\", \"link\": \"device\", \"where\": \"headset\", \"model\": \"meshinpainting\", " +
                "\"backend\": \"cpu\", \"precision\": \"fp32\", \"started\": \"2026-12-04T15:24:16\", \"duration_s\": 213.3, " +
                "\"ready_s\": 62.8, \"app_rss_mb\": 1422.0, \"fps\": {\"generating_median\": 19.0, \"idle_median\": 25.0}, " +
                "\"objects\": [{\"id\": \"lamp_01\", \"seconds\": 10.4, \"tokens\": 223, \"steps\": 82, \"step_ms\": 110.0, " +
                "\"triangles\": 44, \"fscore\": 0.39, \"mesh\": null}, {\"id\": \"chair_01\", \"seconds\": 36.7, \"tokens\": 873, " +
                "\"steps\": 320, \"step_ms\": 111.0, \"triangles\": 186, \"fscore\": 0.32, \"mesh\": \"meshes/c.obj\"}]}");
            var report = SessionReport.Load(dir);
            Expect(report.FromSummary && report.Objects.Count == 2, $"{report.Objects.Count} objects");
            Expect(Math.Abs(report.MaxSeconds - 36.7) < 1e-9, $"max {report.MaxSeconds}");
            Expect(report.Objects[0].Id == "lamp_01" && report.Objects[0].FScore == 0.39 && report.Objects[1].Tokens == 873,
                   $"{report.Objects[0].Id} F {report.Objects[0].FScore}");
            Expect(report.Model == "meshinpainting" && report.Backend == "cpu" && report.FpsGenerating == 19, $"{report.Model} {report.Backend}");
            Expect(report.Objects[1].Mesh == null, "a mesh path for a file that is not there");
        }));
        Add("results_reads_old_session_csvs", repo =>
        {
            var report = SessionReport.Load(repo.At("benchmarks", "results", "quest", "20261204_152416_device"));
            Expect(!report.FromSummary && report.Objects.Count == 6, $"{report.Objects.Count} objects");
            Expect(Math.Abs(report.Objects.First(o => o.Id == "box_01").Seconds.Value - 3.2661) < 1e-3, "box seconds");
            Expect(report.Objects.All(o => o.Mesh != null), "a mesh missing");
            Expect(report.Fps.Count > 100 && report.Spans.Count == 6, $"{report.Fps.Count} fps, {report.Spans.Count} spans");
        });
        Add("setup_steps_parse", _ =>
        {
            // the lines of a real «tools\setup_pc.py --dry-run» (10 December, seven steps), then the cases that go wrong
            var dry = new[]
            {
                @"[setup] ondemand-mesh-vr in C:\Users\Pierluca\Desktop\ondemand-mesh-vr (win32)  -- DRY RUN", "",
                "[1/7] Python 3.11 environment (.venv)", @"  already there: C:\x\.venv\Scripts\python.exe", "",
                "[2/7] PyTorch and the other packages",
                "  GPU: NVIDIA GeForce GT 1030 (compute capability 6.1, driver 582.66) -> PyTorch build: cu118",
                "  torch 2.7.1+cu118 already installed", @"  $ C:\x\.venv\Scripts\python.exe -m pip install -r C:\x\requirements.txt", "",
                "[3/7] Models: code at the pinned commits and weights", @"  $ C:\x\.venv\Scripts\python.exe C:\x\models\setup_models.py", "",
                "[4/7] adb (to install the app on the headset and talk to it)", @"  already there: C:\x\adb.exe", "",
                "[5/7] Network and firewall (the headset reaching the Edge server over Wi-Fi)", "  addresses on the network: 192.168.1.16",
                "  network TIM-35569263 2: Private", "",
                "[6/7] Test point clouds and demo scene", "  point clouds already there (data/inputs)",
                "  demo scene already there (data/scenes/demo_room, every object with its reference)", "",
                "[7/7] Tests", @"  $ C:\x\.venv\Scripts\python.exe -m pytest -q C:\x\tests",
            };
            string States(IEnumerable<string> lines, bool? exitedOk = null) =>
                string.Join(",", SetupSteps.Parse(lines, exitedOk).Select(s => s.State));
            var steps = SetupSteps.Parse(dry);
            Expect(steps.Count == 7 && steps[0].Step == "Ambiente Python" && steps[4].Step == "Rete e firewall" && steps[6].Step == "Test",
                   string.Join("|", steps.Select(s => s.Step)));
            Expect(States(dry) == "ok,ok,ok,ok,ok,ok,running", States(dry));
            Expect(States(dry, true) == "ok,ok,ok,ok,ok,ok,ok", States(dry, true));
            // a step that fails no longer stops the setup: its lamp red, the next ones go on
            var pip = dry.Take(7).Concat(new[] { "  [warning] packages not installed: open3d==0.18.0", "            -> look at pip's message above",
                                                 "", "[3/7] Models: code at the pinned commits and weights" });
            Expect(States(pip) == "ok,failed,running,todo,todo,todo,todo", States(pip));
            var venv = dry.Take(3).Concat(new[] { "[setup] failed: Python 3.11 not found." });
            Expect(States(venv) == "failed,todo,todo,todo,todo,todo,todo", States(venv));
            var tests = dry.Concat(new[] { "..F.....", "1 failed, 209 passed in 61.20s", "", "[setup] done. This PC:" });
            Expect(States(tests) == "ok,ok,ok,ok,ok,ok,failed", States(tests));
            var firewall = dry.Take(17).Concat(new[] { "  [warning] firewall rule not added (it needs an administrator)", "",
                                                       "[6/7] Test point clouds and demo scene" });
            Expect(States(firewall) == "ok,ok,ok,ok,failed,running,todo", States(firewall));
            var skipped = dry.Take(dry.Length - 1).Concat(new[] { "  skipped", "", "[setup] done with 1 problem(s) (the rest is ready):" });
            Expect(States(skipped) == "ok,ok,ok,ok,ok,ok,todo", States(skipped));
            Expect(States(new string[0]) == "todo,todo,todo,todo,todo,todo,todo", States(new string[0]));
        });
        Add("forecast_meshinpainting_cpu", repo =>
        {
            // the newest saved session with MeshInPainting on the headset's CPU (4 Dec, 9 Dec, ...): every one of them
            // generated the lamp in about 10 s (greedy: the same tokens each time; 9,6 s on 11 Dec)
            var (dir, f) = Forecast.Last(repo, "meshinpainting", "headset", "cpu");
            double Of(string id) => f.TryGetValue(id, out var s) ? s : -1;
            Expect(Math.Abs(Of("lamp_01") - 10.35) < 1.5, $"lamp {Of("lamp_01")} from {dir}");
            Expect(string.CompareOrdinal(Path.GetFileName(dir), "20261204_152416_device") >= 0, $"from an older session: {dir}");
            Expect(Forecast.For(repo, "meshinpainting", "headset", "no_such_backend").Count == 0, "a forecast from nothing");
        });
    }

    static void WithFolder(Action<string> check)
    {
        var dir = Path.Combine(Path.GetTempPath(), "edgecontrol-selftest-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try { check(dir); }
        finally { Directory.Delete(dir, true); }
    }

    /// <summary>Runs all the checks (or only the one named), writes the report; 0 only when every check passed.</summary>
    public static int Run(Repo repo, string reportPath, string only)
    {
        Theme.Init(96);
        Register();
        var report = new StringBuilder();
        int failed = 0, ran = 0;
        foreach (var (name, check) in Checks)
        {
            if (only != null && name != only) continue;
            ran++;
            try
            {
                check(repo);
                report.AppendLine("ok " + name);
            }
            catch (Exception e)
            {
                failed++;
                report.AppendLine($"FAIL {name}: {(e is Failed ? e.Message : e.ToString().Replace("\r", "").Replace("\n", " | "))}");
            }
        }
        if (ran == 0) report.AppendLine($"FAIL selftest: no check named {only}");
        File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));
        return failed == 0 && ran > 0 ? 0 : 1;
    }
}
