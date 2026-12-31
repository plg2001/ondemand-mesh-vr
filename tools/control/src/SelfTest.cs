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
        Add("numberfield_keys_writing_and_words", _ =>
        {
            Theme.Init(96);
            var n = new NumberField(0, 64, 0, 150, 5, "dopo {0} s", "mai");
            int changes = 0;
            n.ValueChanged += (s, e) => changes++;
            void Mouse(string what, int x) => typeof(NumberField).GetMethod(what, System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)
                .Invoke(n, new object[] { new System.Windows.Forms.MouseEventArgs(System.Windows.Forms.MouseButtons.Left, 1, x, 10, 0) });
            void Click(int x) { Mouse("OnMouseDown", x); Mouse("OnMouseUp", x); }
            Expect(n.Shown == "mai" && n.Box.Text == "mai", n.Box.Text);
            Click(3);
            Expect(n.Value == 0 && changes == 0, "below the least");
            Click(147);
            Expect(n.Value == 5 && n.Box.Text == "dopo 5 s" && changes == 1, $"{n.Value} «{n.Box.Text}» {changes}");
            n.Value = 7;
            Click(147);
            Expect(n.Value == 10, $"the next multiple of the step, not {n.Value}");
            n.Value = 7;
            Click(3);
            Expect(n.Value == 5, $"the multiple before, not {n.Value}");
            n.Value = 1000;
            Expect(n.Value == 64, $"{n.Value}: over the most");
            Expect(n.Write("12") && n.Value == 12 && !n.Write("") && !n.Write("65") && !n.Write("-1") && !n.Write("a") && n.Value == 12, $"{n.Value}");
            var half = new NumberField(0, 600, 2, 116, 0.5m, "s", decimals: 1);
            Expect(half.Write("2,5") && half.Value == 2.5m && half.Write("3.5") && half.Value == 3.5m, $"{half.Value}: comma and point");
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
        Add("room_object_just_started_draws", repo =>
        {
            // 18 Dec 2026: an object asked for a millisecond ago (seconds / the last time ~ 1e-5) made an arc of a few
            // thousandths of a degree, and GDI+ threw OutOfMemoryException for it
            var plan = new RoomPlan { Size = new System.Drawing.Size(600, 560), Scene = RoomScene.Load(repo) };
            plan.SetState("lamp_01", PlanState.Generating, "0,0 s", 1e-5);
            plan.SetState("chair_01", PlanState.Generating, "0,0 s", 2.5e-5);
            using var bitmap = new System.Drawing.Bitmap(600, 560);
            using var g = System.Drawing.Graphics.FromImage(bitmap);
            plan.Draw(g);
        });
        Add("room_labels_do_not_cover_one_another", repo =>
        {
            foreach (var (w, h) in new[] { (560, 560), (690, 560), (400, 400), (640, 340) })
            {
                var plan = new RoomPlan { Size = new System.Drawing.Size(w, h), Scene = RoomScene.Load(repo) };
                using var bitmap = new System.Drawing.Bitmap(w, h);
                using var g = System.Drawing.Graphics.FromImage(bitmap);
                foreach (var o in plan.Scene.Objects) plan.SetState(o.Id, PlanState.Done, "16,3 s   F 0,31");
                plan.Draw(g);
                Expect(plan.LabelsOverlap() < 1, $"{w}x{h}: labels over labels for {plan.LabelsOverlap():0} pixels");
            }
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
        Add("live_first_piece_of_several_together", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "events.jsonl"), string.Join("\n",
                "{\"t\": 100.0, \"object\": \"box_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 100.1, \"object\": \"lamp_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 100.5, \"object\": \"box_01\", \"event\": \"first\", \"first_s\": 0.5}",
                "{\"t\": 100.9, \"object\": \"lamp_01\", \"event\": \"first\", \"first_s\": 0.8}",
                "{\"t\": 101.6, \"object\": \"box_01\", \"event\": \"done\", \"seconds\": 1.6, \"triangles\": 12}", ""));
            var live = new SessionLive(dir, "com.x", new[] { "box_01", "lamp_01", "chair_01" }) { Clock = () => 102 };
            live.Poll();
            Expect(live.Objects["box_01"].First == 0.5 && live.Objects["lamp_01"].First == 0.8 && live.Objects["chair_01"].First == null,
                   $"first {live.Objects["box_01"].First} {live.Objects["lamp_01"].First}");
            Expect(live.Generating.Count == 1 && live.Generating[0].Id == "lamp_01", $"{live.Generating.Count} generating");
            Expect(Math.Abs(live.FirstMedian.Value - 0.65) < 1e-9, $"median {live.FirstMedian}");
        }));
        Add("live_the_headset_takes_over", _ => WithFolder(dir =>
        {
            // the edge is lost: its meshes wait (not failures) and the headset finishes them one at a time
            var events = Path.Combine(dir, "events.jsonl");
            File.WriteAllText(events, string.Join("\n",
                "{\"t\": 100.0, \"object\": \"chair_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 100.0, \"object\": \"bench_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 100.2, \"object\": \"chair_01\", \"event\": \"first\", \"first_s\": 0.2}",
                "{\"t\": 105.0, \"object\": \"chair_01\", \"event\": \"failed\", \"seconds\": 5.0, \"error\": \"Failed to receive data (the headset goes on)\"}",
                "{\"t\": 105.0, \"object\": \"bench_01\", \"event\": \"failed\", \"seconds\": 5.0, \"error\": \"Failed to receive data (the headset goes on)\"}",
                "{\"t\": 105.1, \"object\": \"chair_01\", \"event\": \"requested\", \"where\": \"headset\", \"edge_tokens\": 300}", ""));
            double now = 105.1;
            var live = new SessionLive(dir, "com.x", new[] { "chair_01", "bench_01" }) { Clock = () => now };
            live.Poll();
            now = 109;
            var chair = live.Objects["chair_01"];
            Expect(chair.State == "generating" && chair.OnHeadset && chair.First == 0.2, $"chair {chair.State} {chair.OnHeadset} {chair.First}");
            Expect(live.Objects["bench_01"].State == "queued", $"bench {live.Objects["bench_01"].State}");
            Expect(live.Generating.Count == 1 && Math.Abs(live.ElapsedOf(chair) - 9) < 0.01, $"since the first request: {live.ElapsedOf(chair)}");
            File.AppendAllText(events, "{\"t\": 120.0, \"object\": \"chair_01\", \"event\": \"done\", \"seconds\": 14.9, \"triangles\": 184, \"tokens\": 873}\n" +
                                       "{\"t\": 120.5, \"object\": \"bench_01\", \"event\": \"requested\", \"where\": \"edge\"}\n");
            now = 121;
            live.Poll();
            Expect(chair.State == "done" && Math.Abs(chair.Seconds.Value - 20) < 0.01, $"chair {chair.State} {chair.Seconds}");
            Expect(!live.Objects["bench_01"].OnHeadset, "the edge is back: not the headset's");
        }));
        Add("live_replay_from_events", _ => WithFolder(dir =>
        {
            // a saved Edge session: replayed from the events it recorded
            File.WriteAllText(Path.Combine(dir, "session.json"), "{\"link\": \"wifi\", \"package\": \"com.x\"}");
            File.WriteAllText(Path.Combine(dir, "events.jsonl"), string.Join("\n",
                "{\"t\": 100.0, \"object\": \"box_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 102.0, \"object\": \"lamp_01\", \"event\": \"requested\", \"where\": \"edge\"}",
                "{\"t\": 104.0, \"object\": \"box_01\", \"event\": \"done\", \"seconds\": 4.0}",
                "{\"t\": 110.0, \"object\": \"lamp_01\", \"event\": \"done\", \"seconds\": 8.0}", ""));
            var half = SessionLive.Replay(dir, 0.5);
            Expect(half.Objects["box_01"].State == "done" && half.Objects["lamp_01"].State == "generating", "half of it");
            Expect(Math.Abs(half.ElapsedOf(half.Current) - 3) < 1e-9, $"elapsed {half.ElapsedOf(half.Current)}");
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
                Where = "headset", HeadsetModel = "meshinpainting", Backend = "cpu", EncoderOn = "cpu", Precision = "fp32", Encoder = "start",
                HeadsetBudget = 900, HeadsetTokens = 4000, AllObjects = true, Speculator = true, HeadsetObjects = six,
            };
            var line = Cmd.Join(s.DeviceCommand("session", "device"));
            Expect(line == @"tools\quest\quest.py session device --model meshinpainting --backend cpu --precision fp32 " +
                           "--encoder start --max-new-tokens 4000 --time-budget-s 900 --export --all-objects --objects " +
                           "box_01,chair_01,table_01,bookcase_01,lamp_01,bench_01", line);
        });
        Add("settings_the_model_says_where_it_runs", _ =>
        {
            foreach (var (model, best) in new[] { ("meshpad", "gpu"), ("fastmesh", "cpu"), ("meshinpainting", "gpu"), ("meshanything", "cpu") })
            {
                var s = new SessionSettings { Where = "headset", HeadsetModel = model };
                s.RunWhereBest();
                Expect(s.Backend == best && s.EncoderOn == best, $"{model}: {s.Backend}, encoder {s.EncoderOn}");
                Expect(!Cmd.Join(s.DeviceCommand("session", "device")).Contains("auto"), "auto is still written");
                Expect(s.AlignTo("{\"model\": \"" + model + "\", \"backend\": \"auto\", \"precision\": \"auto\"}") || s.Backend == best, "aligned elsewhere");
                Expect(s.Backend == best && s.EncoderOn == best, $"{model} after the headset's auto: {s.Backend}");
            }
            var pad = new SessionSettings { Where = "headset", HeadsetModel = "meshpad" };
            pad.RunOn("cpu");  // the user's own choice, the encoder left where it was
            pad.ChooseHeadsetModel("meshpad");
            Expect(pad.Backend == "cpu" && pad.Precision == "fp32" && pad.EncoderOn == "gpu", $"{pad.Backend} {pad.Precision} {pad.EncoderOn}");
            pad.ChooseHeadsetModel("fastmesh");
            Expect(pad.Backend == "cpu" && pad.EncoderOn == "cpu" && pad.Precision == "fp32", $"FastMesh: {pad.Backend} {pad.EncoderOn} {pad.Precision}");
            pad.ChooseHeadsetModel("meshinpainting");
            Expect(pad.Backend == "gpu" && pad.EncoderOn == "gpu" && pad.Precision == "fp16", $"MeshInPainting: {pad.Backend} {pad.EncoderOn} {pad.Precision}");
        });
        Add("settings_edge_session_command", _ =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshpad", EdgeBudget = 300, Port = 8000 };
            var args = s.EdgeSessionCommand();
            var want = new[] { @"tools\quest\quest.py", "--port", "8000", "session", "wifi",
                               "--server-args=--backend model --model meshpad --time-budget-s 300" };
            Expect(args.SequenceEqual(want), string.Join(" | ", args));
        });
        Add("settings_edge_on_another_pc", _ => WithFolder(dir =>
        {
            var s = new SessionSettings { Where = "edge", Link = "usb", EdgeBackend = "model", EdgeModel = "meshinpainting",
                                          RemoteOn = true, RemoteHost = " me@10.0.0.5:/data/ondemand-mesh-vr ", Batch = 12 };
            var line = Cmd.Join(s.SessionCommand());
            Expect(line == "tools\\quest\\quest.py --port 8000 --edge-ssh me@10.0.0.5:/data/ondemand-mesh-vr session usb " +
                           "\"--server-args=--backend model --model meshinpainting --time-budget-s 300 --batch 12\" --reserve --help-from-headset", line);
            Expect(s.ServerCommand("m").Args.Take(6).SequenceEqual(new[] { @"tools\quest\quest.py", "--port", "8000", "--edge-ssh", "me@10.0.0.5:/data/ondemand-mesh-vr", "usb" }),
                   Cmd.Join(s.ServerCommand("m").Args));
            s.Link = "sim";
            Expect(s.ServerCommand("m").Args.Take(6).SequenceEqual(new[] { "-m", "edge.remote", "--ssh", "me@10.0.0.5:/data/ondemand-mesh-vr", "--port", "8000" }),
                   Cmd.Join(s.ServerCommand("m").Args));
            Expect(s.MadeBy == "remote" && s.RemoteHostValid, s.MadeBy);
            foreach (var wrong in new[] { "", "10.0.0.5", "me@10.0.0.5", "-oProxyCommand=x@y:/z", "me@10.0.0.5:" })
                Expect(!new SessionSettings { RemoteHost = wrong }.RemoteHostValid, "accepted: " + wrong);
            s.Save(new Settings(dir));
            Expect(!File.ReadAllText(Path.Combine(dir, "EdgeControl.ini")).ToLowerInvariant().Contains("password"), "a password in the settings");
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Remote && again.RemoteHostValid, "the choice was not kept");
            again.Where = "headset";
            Expect(!again.Remote && !Cmd.Join(again.SessionCommand()).Contains("--edge-ssh"), "the headset alone has no Edge");
            Expect(SessionRunner.RefusesPassword("me@10.0.0.5: Permission denied (publickey,password)."), "a wrong password is asked again");
        }));
        Add("settings_reserve_on_the_headset", _ => WithFolder(dir =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshinpainting" };
            Expect(s.EdgeSessionCommand().Contains("--reserve") && !s.EdgeSessionCommand().Any(a => a.StartsWith("--edge-off-after")), Cmd.Join(s.EdgeSessionCommand()));
            s.EdgeOffOn = true;
            s.EdgeOffAfter = 5;
            Expect(s.EdgeSessionCommand().Contains("--edge-off-after=5"), Cmd.Join(s.EdgeSessionCommand()));
            s.ReserveOn = false;  // the server may be switched off without a reserve too: what happens then
            Expect(!s.EdgeSessionCommand().Contains("--reserve") && s.EdgeSessionCommand().Contains("--edge-off-after=5"), Cmd.Join(s.EdgeSessionCommand()));
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(!again.ReserveOn, "the choice was not kept");
            Expect(!again.EdgeOffOn, "a planned outage must not outlive its session");
            s.ReserveOn = true;
            s.BatchOn = false;
            Expect(!s.EdgeSessionCommand().Contains("--reserve"), "no reserve without the engine that streams");
            s.EdgeModel = "meshanything";
            Expect(s.Batching && !s.CanReserve, "MeshAnything V2's server gives no encodings");
            // MeshPad's own: with its server that generates together, and by its own choice
            s.EdgeModel = "meshpad";
            Expect(!s.CanReserve, "no reserve without the engine that streams");
            s.BatchOn = true;
            Expect(s.ReserveOn && s.EdgeSessionCommand().Contains("--reserve") && s.EdgeSessionCommand().Contains("--edge-off-after=5") &&
                   Cmd.Join(s.EdgeSessionCommand()).Contains("--model meshpad --time-budget-s 300 --batch 3"), Cmd.Join(s.EdgeSessionCommand()));
            s.ReserveOn = false;
            Expect(!s.EdgeSessionCommand().Contains("--reserve"), Cmd.Join(s.EdgeSessionCommand()));
            s.Save(new Settings(dir));
            var padOff = new SessionSettings();
            padOff.Load(new Settings(dir));
            Expect(padOff.EdgeModel == "meshpad" && !padOff.ReserveOn, "MeshPad's choice was not kept");
            padOff.EdgeModel = "meshinpainting";
            Expect(padOff.ReserveOn, "MeshInPainting's choice changed with it");
            // the reserve's ondevice.json is not a choice of «Visore da solo»
            var before = new SessionSettings { HeadsetModel = "fastmesh" };
            Expect(!before.AlignTo("{\"model\": \"meshinpainting\", \"reserve\": true, \"backend\": \"cpu\"}") && before.HeadsetModel == "fastmesh", before.HeadsetModel);
        }));
        Add("settings_the_headset_helps_a_full_edge", _ => WithFolder(dir =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshinpainting" };
            bool Asked() => s.EdgeSessionCommand().Contains("--help-from-headset");
            Expect(s.CanHelp && Asked(), Cmd.Join(s.EdgeSessionCommand()));
            s.HelpOn = false;
            Expect(!Asked() && s.EdgeSessionCommand().Contains("--reserve"), "only the help is refused");
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(!again.HelpOn && !again.Clone().HelpOn, "the choice was not kept");
            s.HelpOn = true;
            s.ReserveOn = false;
            Expect(!s.CanHelp && !Asked(), "the headset has no model");
            s.ReserveOn = true;
            s.Turns = false;
            Expect(!s.CanHelp && !Asked(), "nothing is left half-way");
            s.Turns = true;
            s.EdgeModel = "meshpad";
            Expect(!s.CanHelp && !Asked(), "MeshPad's server takes no turns");
        }));
        Add("settings_objects_take_turns", _ => WithFolder(dir =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshinpainting" };
            Expect(!Cmd.Join(s.EdgeSessionCommand()).Contains("--no-turns"), "they do, unless asked not to");
            s.Turns = false;
            Expect(Cmd.Join(s.EdgeSessionCommand()).Contains("--batch 8 --no-turns"), Cmd.Join(s.EdgeSessionCommand()));
            Expect(s.ServerArgs(false).Contains("--no-turns") && s.Clone().ServerArgs(true).Contains("--no-turns"), Cmd.Join(s.ServerArgs(false)));
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Turns, "the old rule is for one measure: the next ones would have it without saying it");
            s.BatchOn = false;
            Expect(!s.CanTakeTurns && !s.ServerArgs(true).Contains("--no-turns"), "one at a time");
            s.BatchOn = true;
            s.EdgeModel = "meshanything";
            Expect(s.Batching && !s.CanTakeTurns && !s.ServerArgs(true).Contains("--no-turns"), "only MeshInPainting's engine takes turns");
        }));
        Add("settings_other_headsets", _ => WithFolder(dir =>
        {
            var s = new SessionSettings { Where = "edge", Link = "wifi", EdgeBackend = "model", EdgeModel = "meshinpainting" };
            Expect(!Cmd.Join(s.EdgeSessionCommand()).Contains("--simulated"), "alone unless asked");
            s.Others = 4;
            Expect(s.EdgeSessionCommand().Contains("--simulated=4"), Cmd.Join(s.EdgeSessionCommand()));
            Expect(s.Clone().Others == 4, "lost by the session that starts");
            Expect(!Cmd.Join(s.ServerCommand(null).Args).Contains("--simulated"), "they come with a session, not with the server");
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Others == 0, "a crowd must be asked for: the next measures would be of a busy Edge without saying it");
            s.Where = "headset";
            s.SplitOn = true;
            s.HeadsetModel = "meshinpainting";
            Expect(s.Splitting && !Cmd.Join(s.EdgeSessionCommand()).Contains("--simulated"), "nothing to share when the headset makes its meshes");
        }));
        Add("a_session_ends_when_the_real_headset_has_its_meshes", _ =>
        {
            Expect(SessionPage.OthersState(0, false) == "" && SessionPage.OthersState(0, true) == "", "nobody else, nothing to say");
            Expect(SessionPage.OthersState(2, false) == "al lavoro: 2 visori simulati", SessionPage.OthersState(2, false));
            Expect(SessionPage.OthersState(2, true) == "puoi terminare, gli altri visori continuano", SessionPage.OthersState(2, true));
            Expect(SessionPage.OthersState(1, true) == "puoi terminare, l'altro visore continua", SessionPage.OthersState(1, true));
        });
        Add("requests_of_simulated_headsets", _ =>
        {
            double last = 0;
            var rows = Monitors.ParseRows("request_id,object_id,status,client,user_agent,t_epoch\n" +
                "a,box_01,ok,127.0.0.1,sim-headset/03,10.0\nb,box_01,ok,192.168.1.9,UnityPlayer/6000.3,11.0\n", new HashSet<string>(), ref last);
            Expect(rows.Count == 2 && last == 11, $"{rows.Count} rows, last {last}");
            Expect(rows[0].Simulated && !rows[1].Simulated, "whose request is it?");
            Expect(MainForm.From(rows[0]) == "visore simulato 03" && MainForm.From(rows[1]) == "192.168.1.9 (rete)", MainForm.From(rows[0]));
        });
        Add("requests_for_a_mesh_already_made", _ =>
        {
            double last = 0;
            var rows = Monitors.ParseRows("request_id,object_id,status,detail,t_epoch,made_for\n" +
                "a,box_01,ok,,10.0,\nb,box_01,ok,,11.0,a\nc,box_01,error 499,the client left,12.0,a\n", new HashSet<string>(), ref last);
            Expect(string.Join("|", rows.Select(MainForm.What)) == "|generata per un'altra richiesta|the client left", string.Join("|", rows.Select(MainForm.What)));
            var older = Monitors.ParseRows("request_id,object_id,status,detail,t_epoch\nd,box_01,ok,,13.0\n", new HashSet<string>(), ref last);
            Expect(older.Count == 1 && MainForm.What(older[0]) == "", "a server of before 30 December");
            var helped = Monitors.ParseRows("request_id,object_id,status,detail,t_epoch,made_for\ne,box_01,by headset,\"finished on the headset, after 9 tokens here\",14.0,\n",
                                            new HashSet<string>(), ref last);
            Expect(helped.Count == 1 && MainForm.What(helped[0]) == "l'Edge era pieno", "the headset finished it");
        });
        Add("settings_encoding_on_the_edge", _ => WithFolder(dir =>
        {
            var s = new SessionSettings
            {
                Where = "headset", HeadsetModel = "meshinpainting", Backend = "cpu", Precision = "fp32", HeadsetBudget = 300, HeadsetTokens = 4000,
                Link = "sim", SplitOn = true, HeadsetObjects = new List<string> { "box_01", "lamp_01" }, AllObjects = false,
                EdgeBackend = "mock",  // the choices of «Server Edge» do not count
            };
            var line = Cmd.Join(s.SessionCommand());
            Expect(line == "tools\\quest\\quest.py --port 8000 session wifi \"--server-args=--backend model --model meshinpainting --time-budget-s 300 " +
                           "--batch 8 --objects box_01,lamp_01\" --split --backend cpu --precision fp32 --max-new-tokens 4000 --time-budget-s 300", line);
            s.AllObjects = true;  // «anche senza guardarli»: the headset makes every mesh, wherever it looks
            Expect(Cmd.Join(s.SessionCommand()) == line + " --all-objects", Cmd.Join(s.SessionCommand()));
            Expect(s.UsesServer && s.MadeBy == "split", "a server that encodes");
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Splitting, "the choice was not kept");
            s.Link = "usb";
            Expect(s.SessionCommand().Contains("usb"), Cmd.Join(s.SessionCommand()));
            foreach (var points in new[] { "fastmesh", "meshanything" })
            {
                s.HeadsetModel = points;
                Expect(!s.UsesServer && s.SessionCommand().Contains("device"), points + "'s server gives no encodings");
            }
            s.HeadsetModel = "meshpad";  // its own server, and its speculator can be switched off, as on the headset alone
            line = Cmd.Join(s.SessionCommand());
            Expect(line == "tools\\quest\\quest.py --port 8000 session usb \"--server-args=--backend model --model meshpad --time-budget-s 300 " +
                           "--batch 3 --objects box_01,lamp_01\" --split --backend cpu --precision fp32 --max-new-tokens 4000 --time-budget-s 300 --all-objects", line);
            s.Speculator = false;
            Expect(s.SessionCommand().Contains("--no-speculator"), Cmd.Join(s.SessionCommand()));
            s.HeadsetModel = "meshinpainting";
            s.SplitOn = false;
            Expect(!s.UsesServer && s.SessionCommand().Contains("device"), Cmd.Join(s.SessionCommand()));
        }));
        Add("settings_encoding_on_another_pc", _ => WithFolder(dir =>
        {
            // the weights may be only on the other PC: the encoder runs there, the meshes are still the headset's
            var s = new SessionSettings
            {
                Where = "headset", HeadsetModel = "meshpad", Backend = "cpu", Precision = "fp32", HeadsetBudget = 300, HeadsetTokens = 4000,
                Link = "wifi", SplitOn = true, RemoteOn = true, RemoteHost = " me@10.0.0.5:/data/ondemand-mesh-vr ",
            };
            var line = Cmd.Join(s.SessionCommand());
            Expect(line == "tools\\quest\\quest.py --port 8000 --edge-ssh me@10.0.0.5:/data/ondemand-mesh-vr session wifi " +
                           "\"--server-args=--backend model --model meshpad --time-budget-s 300 --batch 3\" --split --backend cpu --precision fp32 " +
                           "--max-new-tokens 4000 --time-budget-s 300 --all-objects", line);
            Expect(s.Remote && s.MadeBy == "split", s.MadeBy);  // Remote: its password is asked; the times are the headset's
            Expect(SessionPage.HowText(s) == "encoding sull'Edge remoto", SessionPage.HowText(s));
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Splitting && again.Remote, "the choice was not kept");
            s.RemoteOn = false;
            Expect(!Cmd.Join(s.SessionCommand()).Contains("--edge-ssh") && SessionPage.HowText(s) == "encoding sull'Edge", Cmd.Join(s.SessionCommand()));
            s.RemoteOn = true;
            s.HeadsetModel = "fastmesh";  // the headset alone: no Edge, whatever was chosen for it
            Expect(!s.Remote && !Cmd.Join(s.SessionCommand()).Contains("--edge-ssh"), Cmd.Join(s.SessionCommand()));
            var report = new SessionReport { Model = "meshpad", Label = "", Split = true, Remote = true };
            Expect(ReportView.Describe(report) == "MeshPad sul visore, encoding sull'Edge remoto", ReportView.Describe(report));
        }));
        Add("settings_edge_batch_for_the_models_that_can", _ =>
        {
            string Args(string model, string variant) =>
                Cmd.Join(new SessionSettings { EdgeBackend = "model", EdgeModel = model, Variant = variant, BatchOn = true, Batch = 8 }
                    .ServerArgs(true));
            Expect(Args("meshinpainting", "").Contains("--batch 8"), Args("meshinpainting", ""));
            Expect(Args("meshpad", "").Contains("--batch 8"), Args("meshpad", ""));
            Expect(!Args("meshinpainting", "ss_ctrl").Contains("--batch"), Args("meshinpainting", "ss_ctrl"));  // the pass engine runs spec_long
            Expect(Args("meshanything", "").Contains("--batch 8"), Args("meshanything", ""));
            foreach (var one in new[] { "fastmesh", "treemeshgpt", "meshinpainting_pc" })  // one object at a time
                Expect(!Args(one, "").Contains("--batch"), Args(one, ""));
        });
        Add("settings_each_model_generates_together_by_its_own_choice", _ => WithFolder(dir =>
        {
            // the choices made before MeshInPainting had its own «Insieme»: MeshPad's are kept
            File.WriteAllText(Path.Combine(dir, "EdgeControl.ini"), "backend=model\nmodel=meshpad\nbatch=1\nbatch_on=1\n");
            var s = new SessionSettings();
            s.Load(new Settings(dir));
            Expect(s.BatchOn && s.Batch == 1, $"MeshPad {s.BatchOn} {s.Batch}");
            s.EdgeModel = "meshinpainting";
            Expect(s.BatchOn && s.Batch == 8 && s.ServerArgs(true).Contains("--batch"), $"MeshInPainting {s.BatchOn} {s.Batch}");
            s.BatchOn = false;
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.EdgeModel == "meshinpainting" && !again.BatchOn && !again.ServerArgs(true).Contains("--batch"), "the choice was not kept");
            again.EdgeModel = "meshpad";
            Expect(again.BatchOn && again.Batch == 1, "MeshPad's choice changed with it");
            again.EdgeModel = "meshanything";
            Expect(again.BatchOn && again.Batch == 8, $"MeshAnything V2 {again.BatchOn} {again.Batch}");
            again.Batch = 5;
            again.Save(new Settings(dir));
            var third = new SessionSettings();
            third.Load(new Settings(dir));
            Expect(third.EdgeModel == "meshanything" && third.BatchOn && third.Batch == 5, $"MeshAnything V2 {third.BatchOn} {third.Batch}");
            third.EdgeModel = "meshinpainting";
            Expect(!third.BatchOn && third.Batch == 8, "MeshInPainting's choice changed with it");
        }));
        Add("settings_the_other_pc_carries_more_objects_in_a_pass", _ => WithFolder(dir =>
        {
            // its GPU makes a pass with 32 objects almost as fast as one with 8; this PC's has memory for 8
            var s = new SessionSettings { Where = "edge", EdgeBackend = "model", EdgeModel = "meshinpainting" };
            Expect(s.Batch == 8 && Cmd.Join(s.ServerArgs(true)).Contains("--batch 8"), Cmd.Join(s.ServerArgs(true)));
            s.RemoteOn = true;
            Expect(s.Batch == 32 && Cmd.Join(s.ServerArgs(true)).Contains("--batch 32"), Cmd.Join(s.ServerArgs(true)));
            s.Batch = 48;
            s.RemoteOn = false;
            Expect(s.Batch == 8, $"here {s.Batch}");
            s.Batch = 6;
            s.Save(new Settings(dir));
            var again = new SessionSettings();
            again.Load(new Settings(dir));
            Expect(again.Batch == 6, $"here, kept {again.Batch}");
            again.RemoteOn = true;
            Expect(again.Batch == 48, $"there, kept {again.Batch}");
            again.EdgeModel = "meshanything";
            Expect(again.Batch == 8, $"MeshAnything V2 {again.Batch}");
        }));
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
        Add("headset_lists_models_not_the_kept_encodings", _ =>
        {
            // ondevice/conditions holds the encoder outputs the Edge gave, not a model: it pushed the fifth row off the page
            const string at = "\t/sdcard/Android/data/x/files/ondevice/";
            var sizes = Adb.ParsePackageSizes($"16{at}conditions\n1762{at}fastmesh\n943{at}meshanything\n1538{at}meshinpainting\n1888{at}meshpad\n");
            var names = string.Join(",", sizes.Keys.OrderBy(k => k));
            Expect(names == "fastmesh,meshanything,meshinpainting,meshpad" && sizes["meshpad"] == 1888, names);
        });
        Add("results_reads_summary_json", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "summary.json"),
                "{\"session\": \"x_device\", \"link\": \"device\", \"where\": \"headset\", \"model\": \"meshinpainting\", " +
                "\"backend\": \"cpu\", \"precision\": \"fp32\", \"started\": \"2026-12-04T15:24:16\", \"duration_s\": 213.3, " +
                "\"ready_s\": 62.8, \"app_rss_mb\": 1422.0, \"job_threads\": 1, \"fps\": {\"generating_median\": 19.0, \"idle_median\": 25.0}, " +
                "\"objects\": [{\"id\": \"lamp_01\", \"seconds\": 10.4, \"tokens\": 223, \"steps\": 82, \"step_ms\": 110.0, " +
                "\"triangles\": 44, \"fscore\": 0.39, \"mesh\": null}, {\"id\": \"chair_01\", \"seconds\": 36.7, \"tokens\": 873, " +
                "\"steps\": 320, \"step_ms\": 111.0, \"triangles\": 186, \"fscore\": 0.32, \"mesh\": \"meshes/c.obj\"}]}");
            var report = SessionReport.Load(dir);
            Expect(report.FromSummary && report.Objects.Count == 2, $"{report.Objects.Count} objects");
            Expect(Math.Abs(report.MaxSeconds - 36.7) < 1e-9, $"max {report.MaxSeconds}");
            Expect(report.Objects[0].Id == "lamp_01" && report.Objects[0].FScore == 0.39 && report.Objects[1].Tokens == 873,
                   $"{report.Objects[0].Id} F {report.Objects[0].FScore}");
            Expect(report.Model == "meshinpainting" && report.Backend == "cpu" && report.FpsGenerating == 19, $"{report.Model} {report.Backend}");
            Expect(report.JobThreads == 1, $"{report.JobThreads} job threads");
            Expect(report.Objects[1].Mesh == null, "a mesh path for a file that is not there");
        }));
        Add("results_say_the_edge_was_shared", _ => WithFolder(dir =>
        {
            File.WriteAllText(Path.Combine(dir, "session.json"), "{\"link\": \"wifi\", \"server_args\": \"--backend model --model meshinpainting\", " +
                              "\"simulated\": {\"headsets\": 4, \"room_s\": 120.0}}");
            var report = SessionReport.Load(dir);
            Expect(report.Others == 4, $"{report.Others} other headsets");
            Expect(ReportView.Describe(report) == "MeshInPainting sull'Edge con altri 4 visori simulati, Wi-Fi", ReportView.Describe(report));
        }));
        Add("results_say_the_objects_did_not_take_turns", _ => WithFolder(dir =>
        {
            foreach (var (args, said) in new[] { ("--batch 8 --no-turns", ", senza turni"), ("--batch 8", "") })
            {
                File.WriteAllText(Path.Combine(dir, "session.json"),
                                  "{\"link\": \"wifi\", \"server_args\": \"--backend model --model meshinpainting " + args + "\"}");
                var words = ReportView.Describe(SessionReport.Load(dir));
                Expect(words == "MeshInPainting sull'Edge" + said + ", Wi-Fi", words);
            }
        }));
        Add("results_first_piece_and_total_of_several_together", _ => WithFolder(dir =>
        {
            // two meshes generated together by the Edge, streamed: 10 s and 4 s, 12 s in all; then one alone, whole
            File.WriteAllText(Path.Combine(dir, "session.json"),
                "{\"link\": \"wifi\", \"started_pc\": 1000, \"ended_pc\": 1100, \"headset_utc_offset_s\": 0}");
            File.WriteAllText(Path.Combine(dir, "summary.json"),
                "{\"link\": \"wifi\", \"where\": \"edge\", \"model\": \"meshinpainting\", \"first_s\": 0.7, \"objects\": [" +
                "{\"id\": \"box_01\", \"seconds\": 4.0, \"first_s\": 0.6}, {\"id\": \"chair_01\", \"seconds\": 10.0, \"first_s\": 0.8}, " +
                "{\"id\": \"lamp_01\", \"seconds\": 5.0, \"first_s\": null}]}");
            File.WriteAllText(Path.Combine(dir, "edge_timings.csv"), "timestamp,label,source,total_ms,first_ms\n" +
                "1970-01-01T00:17:06.000,box_01,on-demand,4000,600\n1970-01-01T00:17:14.000,chair_01,on-demand,10000,800\n" +
                "1970-01-01T00:17:40.000,lamp_01,on-demand,5000,5000\n");
            var report = SessionReport.Load(dir);
            Expect(report.JobThreads == null, "job threads of a session that does not say them");
            Expect(report.FirstS == 0.7 && report.Objects[1].FirstS == 0.8 && report.Objects[2].FirstS == null,
                   $"first {report.FirstS} {report.Objects[1].FirstS} {report.Objects[2].FirstS}");
            Expect(Math.Abs(report.TotalS.Value - 17) < 1e-6, $"total {report.TotalS}");  // 1022-1034, then 1055-1060
            Expect(Math.Abs(report.TotalOf(new[] { "box_01", "lamp_01" }).Value - 9) < 1e-6, $"total of two {report.TotalOf(new[] { "box_01", "lamp_01" })}");
        }));
        Add("results_reads_old_session_csvs", repo =>
        {
            var report = SessionReport.Load(repo.At("benchmarks", "results", "quest", "20261204_152416_device"));
            Expect(!report.FromSummary && report.Objects.Count == 6, $"{report.Objects.Count} objects");
            Expect(Math.Abs(report.Objects.First(o => o.Id == "box_01").Seconds.Value - 3.2661) < 1e-3, "box seconds");
            Expect(report.Objects.All(o => o.Mesh != null), "a mesh missing");
            Expect(report.Fps.Count > 100 && report.Spans.Count == 6, $"{report.Fps.Count} fps, {report.Spans.Count} spans");
            Expect(report.FirstS == null && Math.Abs(report.TotalS.Value - report.Objects.Sum(o => o.Seconds.Value)) < 0.1,
                   $"first {report.FirstS}, total {report.TotalS}");  // one at a time: the total is the sum
        });
        Add("session_end_can_be_asked_again_when_saving_is_slow", _ =>
        {
            bool Can(SessionRunner.Phase state, double seconds, bool discarding = false) =>
                SessionRunner.CanEndAfter(state, discarding, TimeSpan.FromSeconds(seconds));
            Expect(Can(SessionRunner.Phase.Running, 0), "a running session cannot be ended");
            Expect(!Can(SessionRunner.Phase.Ending, 5), "the button is on while the session is being saved");
            Expect(Can(SessionRunner.Phase.Ending, 25), "a stuck saving leaves the button off for ever");
            Expect(!Can(SessionRunner.Phase.Ending, 25, true), "a session being discarded can be ended");
            Expect(!Can(SessionRunner.Phase.Idle, 1e6), "the button is on without a session");
            Expect(!SessionRunner.CanSaveAfter(SessionRunner.Phase.Running, false, TimeSpan.Zero, false),
                   "«Termina e salva» is on before quest.py waits for the Enter (a double click on «Avvia» ends the session)");
            Expect(SessionRunner.CanSaveAfter(SessionRunner.Phase.Running, false, TimeSpan.Zero, true),
                   "«Termina e salva» stays off once quest.py waits for the Enter");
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
            // the newest saved session with MeshInPainting on the headset's CPU, whichever headset and objects it had
            var (dir, f) = Forecast.Last(repo, "meshinpainting", "headset", "cpu");
            Expect(f.Count > 0 && f.Values.All(s => s > 0), $"{f.Count} times from {dir}");
            Expect(string.CompareOrdinal(Path.GetFileName(dir), "20261204_152416_device") >= 0, $"from an older session: {dir}");
            Expect(Forecast.For(repo, "meshinpainting", "headset", "no_such_backend").Count == 0, "a forecast from nothing");
        });
        Add("forecast_not_from_a_shared_edge", _ => WithFolder(dir =>
        {
            foreach (var (name, simulated, seconds) in new[] { ("20261220_100000_wifi", "", 4), ("20261228_100000_wifi", ", \"simulated\": {\"headsets\": 4}", 40) })
            {
                var folder = Path.Combine(dir, name);
                Directory.CreateDirectory(folder);
                File.WriteAllText(Path.Combine(folder, "session.json"), "{\"link\": \"wifi\"" + simulated + "}");
                File.WriteAllText(Path.Combine(folder, "summary.json"), "{\"model\": \"meshinpainting\", \"objects\": [{\"id\": \"box_01\", " +
                                  "\"seconds\": " + seconds + "}]}");
            }
            var found = Forecast.Last(dir, "meshinpainting", "edge", "");
            Expect(found.Seconds.Count == 1 && found.Seconds["box_01"] == 4, "the times of a busy Edge");
        }));
        Add("forecast_not_from_meshes_already_made", _ => WithFolder(dir =>
        {
            foreach (var (name, summary) in new[] { ("20261230_100000_wifi", true), ("20261230_110000_wifi", false) })
            {
                var folder = Path.Combine(dir, name);
                Directory.CreateDirectory(folder);
                File.WriteAllText(Path.Combine(folder, "session.json"), "{\"link\": \"wifi\", \"server_args\": \"--backend model --model meshinpainting\"}");
                if (summary)
                    File.WriteAllText(Path.Combine(folder, "summary.json"), "{\"model\": \"meshinpainting\", \"objects\": [{\"id\": \"box_01\", " +
                                      "\"seconds\": 4}, {\"id\": \"lamp_01\", \"seconds\": 0.1, \"shared\": true}]}");
                else
                    File.WriteAllText(Path.Combine(folder, "edge_requests.csv"), "object_id,status,server_ms,made_for\nbox_01,ok,5000,\nlamp_01,ok,100,a1\n");
                var found = Forecast.Last(dir, "meshinpainting", "edge", "");
                Expect(found.Dir == folder && found.Seconds.Count == 1 && found.Seconds["box_01"] == (summary ? 4 : 5),
                       $"{name}: " + string.Join(" ", found.Seconds.Select(s => s.Key + "=" + s.Value)));
            }
        }));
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
