"""用真实 Release 子进程和管道检查桌面协议；不需要图形会话。"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest


COMMAND = ["dotnet", Path(__file__).parent / "bin/Release/net10.0/Desktop.dll"]
AREA = dict(x=0, y=0, width=1280, height=720)
NO_REST = dict(clip="None", frame=0, tick=0, cue="None", amount=0)
NO_DESK = dict(item="None", cue="None", amount=0, motion="None", tick=0)


def request(us=0, *events, area=AREA, **options):
    return json.dumps(dict(elapsedUs=us, area=area, inputs=events, **options))


def event(kind, at=0, x=640, y=610):
    return dict(kind=kind, offsetUs=at, x=x, y=y)


class Protocol(unittest.TestCase):
    def replay(self, lines):
        run = subprocess.run(COMMAND, input="\n".join(lines), capture_output=True, text=True,
                             check=True, timeout=10)
        replies = run.stdout.splitlines()
        self.assertEqual(len(replies), len(lines))
        self.assertLess(max(len(line.encode()) for line in replies), 4096)
        return list(map(json.loads, replies))

    def test_interactive(self):
        with subprocess.Popen(COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as child:
            def advance(line):
                child.stdin.write(line + "\n")
                child.stdin.flush()
                self.assertTrue(select.select([child.stdout], [], [], 5)[0], "没有及时回帧")
                return json.loads(child.stdout.readline())

            first = advance(request(16_666))
            self.assertEqual(first["step"], 0)
            self.assertEqual(first["pose"]["travel"], dict(clip="Front", direction=0, phase=0))
            self.assertEqual(first["pose"]["sit"], 0)
            self.assertEqual(first["pose"]["rest"], NO_REST)
            tail = first["pose"]["tail"]
            self.assertEqual(tail["root"], dict(x=640, y=602.4))
            self.assertEqual(set(tail), {"root", "heart", *(f"p{i}" for i in range(1, 16))})
            self.assertLess(tail["heart"]["x"], tail["root"]["x"])
            self.assertGreater(tail["heart"]["y"], tail["root"]["y"])
            held = advance(request(1, event("Down"), event("Move", 1, 700, 410)))
            self.assertEqual((held["step"], held["activity"]), (1, "Held"))
            self.assertEqual(held["feet"], dict(x=700, y=520))
            drop = advance(request(0, event("Leave"), event("Cancel")))
            self.assertEqual(drop["activity"], "Falling")
            self.assertEqual(drop["interactions"]["lastRelease"], "Cancel")
            child.stdin.close()
            self.assertEqual(child.wait(timeout=5), 0)
            self.assertEqual(child.stdout.read(), "")
            self.assertEqual(child.stderr.read(), "")

    def test_catch_displayed_frame(self):
        toss = request(0, event("Down"), event("Move", x=900, y=310), event("Up", x=930, y=310))
        shown, = self.replay([toss])
        self.assertEqual(shown["activity"], "Falling")
        x, y = shown["feet"].values()
        down = event("Down", 83_000, x - 22, y - 142)
        # 普通回放仍按事件时刻判定。指定显示拍也只能抓身体，不能把空白处当成抓点。
        for press in (down, down | dict(pickStep=shown["step"], x=x - 70)):
            _, miss = self.replay([toss, request(83_000, press)])
            self.assertEqual((miss["activity"], miss["interactions"]["grabs"]), ("Falling", 1))
        for flight in ([], [request(33_333)]):
            *_, caught, moved = self.replay([
                toss, *flight, request(83_000, down | dict(pickStep=shown["step"])),
                request(0, event("Move", x=x - 72, y=y - 82)),
            ])
            self.assertEqual((caught["activity"], caught["feet"]), ("Held", shown["feet"]))
            self.assertEqual(moved["feet"], dict(x=x - 50, y=y + 60))

        # 不接受已过期、未发出或换工作区前的锚点，也不接受任意输入坐标充当脚位。
        press = down | dict(pickStep=shown["step"])
        for lines in ([toss, request(33_333), request(33_333), request(83_000, press)],
                      [toss, request(83_000, press, area=AREA | dict(x=100))],
                      [toss, request(83_000, press | dict(pickStep=1))],
                      [toss, request(83_000, press | dict(catchFeet=shown["feet"]))]):
            result = subprocess.run(COMMAND, input="\n".join(lines), text=True, timeout=5, capture_output=True)
            self.assertEqual((result.returncode, len(result.stdout.splitlines())), (2, len(lines) - 1))

    def test_travel(self):
        # 以不整除 60 Hz 的间隔取样，不依赖绘制端自己的步态时钟。
        frames = subprocess.run(COMMAND, input=(request(70_000) + "\n") * 900,
                                capture_output=True, text=True, check=True, timeout=10)
        clips = set()
        for frame in map(json.loads, frames.stdout.splitlines()):
            travel = frame["pose"]["travel"]
            self.assertEqual(set(travel), {"clip", "direction", "phase"})
            clip = travel["clip"]
            clips.add(clip)
            if clip == "Front":
                self.assertEqual((travel["direction"], travel["phase"]), (0, 0))
            else:
                self.assertIn(travel["direction"], (-1, 1))
                self.assertEqual(travel["phase"], frame["progress"])
                self.assertEqual(frame["activity"], "Turning" if clip in ("TurnOut", "TurnIn") else "Walking")
        self.assertEqual(clips, {"Front", "TurnOut", "Lift", "Stride", "PlantLeft", "PlantRight", "TurnIn"})

    def test_rest_and_interruptions(self):
        # 跳过不同数量的模拟拍；发送频率不能影响底层动作帧号。
        lines = [request(us) for _ in range(220) for us in (250_000, 38_741, 103_059)]
        journey = self.replay(lines)
        states = {}
        for i, f in enumerate(journey):
            self.assertEqual(f["pose"]["desk"], NO_DESK)
            rest = f["pose"]["rest"]
            if f["plan"]["intent"] != "Rest":
                self.assertEqual(rest, NO_REST)
                continue
            states.setdefault(f["activity"], i)
            self.assertTrue(f["grounded"])
            self.assertEqual(f["pose"]["travel"]["clip"], "Front")
            offset = rest["tick"] * 24 // 60
            expected = {
                "Aligning": ("Align", offset), "Summoning": ("Summon", min(32, rest["tick"] // 2)),
                "SittingDown": ("Sit", 1 + offset),
                "Seated": ("Sit", 90), "StandingUp": ("Sit", 90 - offset),
                "Departing": ("Align", 12 - offset),
            }
            self.assertEqual((rest["clip"], rest["frame"]), expected[f["activity"]])
            self.assertTrue(0 <= rest["amount"] <= 1)
            if f["activity"] in ("SittingDown", "Seated"):
                self.assertEqual((rest["cue"], rest["amount"]), ("Ready", 1))
        self.assertEqual(list(states), ["Aligning", "Summoning", "SittingDown", "Seated", "StandingUp", "Departing"])

        # 直接跨到触发拍；下游无须在某个瞬间恰好接到通知才能看到激活。
        summon = journey[states["Summoning"]]
        step = summon["step"] - summon["pose"]["rest"]["tick"] + 38
        x = summon["feet"]["x"]
        trigger = [request(250_000)] * (step // 15) + [request((step % 15 * 1_000_000 + 59) // 60)]
        tap, held, paused, resumed, fly, detached = self.replay(trigger + [
            request(250_000, event("Down", x=x)), request(), request(0, event("Cancel")),
            request(250_000), request(0, event("Down", x=x), event("Move", x=x+30)),
        ])[-6:]
        self.assertEqual((tap["step"], held["activity"], paused, resumed["activity"]),
                         (step, "Held", held, "Summoning"))
        for f in (tap, held, paused, resumed):
            self.assertEqual(f["pose"]["rest"], dict(clip="Summon", frame=19, tick=38, cue="Tap", amount=0))
        self.assertEqual(fly["pose"]["rest"], dict(clip="Summon", frame=26, tick=53, cue="Fly", amount=.45))
        self.assertEqual(detached["pose"]["rest"], NO_REST)
        self.assertEqual(detached["pose"]["unfold"], dict(clip="Summon", frame=26))

        n = states["SittingDown"] + 3
        f = journey[n]
        x = f["feet"]["x"]
        resized = dict(x=-900, y=-50, width=700, height=620)
        pause, hold, resume, shifted = self.replay(lines[:n + 1] + [
            request(), request(250_000, event("Down", x=x)), request(0, event("Cancel")),
            request(0, event("Leave"), area=resized),
        ])[-4:]
        self.assertEqual(pause, f)
        self.assertEqual(hold["activity"], "Held")
        self.assertEqual(resume["activity"], f["activity"])
        self.assertEqual(resume["interactions"]["lastRelease"], "Cancel")
        for sample in (hold, resume, shifted):
            self.assertEqual(sample["pose"]["rest"], f["pose"]["rest"])
        self.assertEqual(shifted["feet"]["x"], -308)
        self.assertEqual(shifted["feet"]["y"], 570)

        drag = self.replay(lines[:n + 1] + [
            request(0, event("Down", x=x), event("Move", x=x, y=480)),
            request(0, event("Cancel")), request(250_000), request(250_000), request(250_000),
        ])[-5:]
        self.assertEqual(drag[0]["activity"], "Held")
        self.assertEqual(drag[0]["pose"]["unfold"], dict(clip="Sit", frame=f["pose"]["rest"]["frame"]))
        self.assertEqual(drag[-1]["pose"]["unfold"], dict(clip="None", frame=0))
        self.assertEqual(drag[1]["activity"], "Falling")
        self.assertEqual(drag[-1]["activity"], "Idle")
        for sample in drag:
            self.assertEqual(sample["pose"]["rest"], NO_REST)

    def test_desk_and_work_hint(self):
        # 同种子、同时间：程序提示只在决策时加权，缺省即无提示，不沿用上一行。
        plain = request(250_000)
        hint = request(250_000, workHint=True)
        before = 5438 // 15  # 第 5438 拍作选择，每行推进 15 拍。
        reading = self.replay([plain] * 560)
        self.assertEqual(reading, self.replay([request(250_000, workHint=False)] * 560))
        self.assertEqual(reading, self.replay([hint] * before + [plain] * (560 - before)))
        working = self.replay([hint] * 560)
        self.assertEqual(working, self.replay([plain] * before + [hint] + [plain] * (559 - before)))
        self.assertEqual(reading[:before], working[:before])
        self.assertEqual(working[before]["plan"]["reason"], "WorkHint")
        for frames, intent, reason, item, activity, motion in (
                (reading, "Read", "Bored", "Book", "Reading", "TurnPage"),
                (working, "Work", "WorkHint", "Computer", "Working", "Type")):
            first = next(f for f in frames if f["plan"]["intent"] == intent)
            self.assertEqual(first["plan"]["reason"], reason)
            self.assertEqual(first["pose"]["desk"], NO_DESK)
            weave = next(f for f in frames if f["activity"] == "Furnishing")
            self.assertEqual(weave["pose"]["rest"]["cue"], "Ready")
            self.assertEqual(weave["pose"]["desk"]["item"], item)
            i = next(i for i, f in enumerate(frames) if f["pose"]["desk"]["motion"] == motion)
            frame = frames[i]
            self.assertEqual(frame["activity"], activity)
            tick = frame["pose"]["rest"]["tick"] - (1800 if item == "Book" else 60)
            self.assertEqual(frame["pose"]["desk"],
                             dict(item=item, cue="Ready", amount=1, motion=motion, tick=tick))
            x = frame["feet"]["x"]
            held, paused, resumed, dragged, mid, end = self.replay([hint if item == "Computer" else plain] * (i+1) + [
                request(250_000, event("Down", x=x)), request(), request(0, event("Cancel")),
                request(0, event("Down", x=x), event("Move", x=x-32)), plain, plain,
            ])[-6:]
            self.assertEqual((held["activity"], paused, resumed["activity"]), ("Held", held, activity))
            for f in (held, resumed):
                self.assertEqual(f["pose"]["desk"], frame["pose"]["desk"])
                self.assertEqual(f["pose"]["rest"], frame["pose"]["rest"])
                self.assertIsNone(f["pose"]["deskExit"])
            for f in (dragged, mid, end):
                self.assertEqual(f["pose"]["rest"], NO_REST)
                self.assertEqual(f["pose"]["desk"], NO_DESK)
            for elapsed, f in ((0, dragged), (15, mid)):
                self.assertEqual(f["pose"]["propExit"],
                                 dict(feet=frame["feet"], rest=frame["pose"]["rest"],
                                      desk=frame["pose"]["desk"], elapsed=elapsed))
                self.assertEqual(f["pose"]["deskExit"],
                                 dict(source=activity, motion=motion, tick=tick, elapsed=elapsed, origin=None,
                                      lift=dict(x=0, y=0)))
            self.assertIsNone(end["pose"]["deskExit"])
            self.assertIsNone(end["pose"]["propExit"])
            self.assertEqual(dragged["pose"]["unfold"], dict(clip="Sit", frame=90))

    def test_reaction_clock(self):
        # 同一行内有多次按放，绘制端只收到末帧；抓走当拍跟手，松臂后才起势挣扎。
        tap = [event(kind, x=630) for kind in ("Down", "Up")]
        wait = request(250_000)
        frames = self.replay([
            request(0, *tap), request(0, *(tap * 2)), request(250_000, *(tap * 2)),
            *([wait] * 6), request(0, event("Down"), event("Move", x=940, y=370)),
            wait, request(16_667), wait, request(150_000), wait, request(150_000),
            request(0, event("Cancel")), wait, request(33_334),
        ])
        cue = [f["pose"]["reaction"] for f in frames]
        self.assertEqual(cue[0]["kind"], "None")
        self.assertEqual((cue[1]["kind"], cue[1]["side"], cue[1]["tick"]), ("Fold", -1, 0))
        self.assertEqual((cue[8]["kind"], cue[8]["tick"], cue[8]["shake"]), ("Fold", 100, 5))
        for i, elapsed in ((9, 0), (10, 15)):
            self.assertEqual((frames[i]["activity"], frames[i]["feet"]), ("Held", dict(x=940, y=480)))
            self.assertEqual(frames[i]["pose"]["gripExit"],
                             dict(origin=cue[8], elapsed=elapsed, walk=None, arrived=False))
            self.assertEqual((cue[i]["kind"], cue[i]["tick"], cue[i]["effort"]), ("Struggle", 0, 0))
        self.assertIsNone(frames[11]["pose"]["gripExit"])
        self.assertEqual((cue[11]["tick"], cue[11]["effort"]), (0, 0))
        self.assertLess(cue[11]["sway"]["x"], 0)
        self.assertLess(cue[11]["trail"], 0)
        self.assertEqual((cue[13]["tick"], cue[13]["effort"]), (24, 1))
        self.assertGreater(cue[12]["effort"], cue[14]["effort"])
        self.assertEqual((cue[15]["kind"], cue[15]["effort"]), ("Limp", 0))
        self.assertIsNone(frames[15]["pose"]["gripExit"])
        # 追点也能满不悦，但不是拖拽。之后的空瞳独立于脱力、取消与收势。
        self.assertEqual([f["pose"]["dragLook"] for f in frames],
                         ["None"] * 9 + ["Sullen"] * 3 + ["Hollow"] * 7)
        self.assertEqual(frames[15]["displeasure"], frames[16]["displeasure"])
        for i, elapsed in ((16, 0), (17, 15)):
            self.assertEqual((frames[i]["activity"], cue[i]), ("Falling", cue[0]))
            self.assertEqual(frames[i]["pose"]["gripExit"],
                             dict(origin=cue[15], elapsed=elapsed, walk=None, arrived=False))
        self.assertIsNone(frames[18]["pose"]["gripExit"])

    def test_replay_and_workspace(self):
        area = dict(x=-1280, y=40, width=1280, height=680)
        tap = [event(k, x=-60) for k in ("Down", "Up")]
        lines = [request(), request(0, *tap, area=area),
                 request(250_000, *([event("Move")] * 64), area=area)]
        runs = [subprocess.run(COMMAND, input="\n".join(lines), capture_output=True,
                               text=True, check=True, timeout=5) for _ in range(2)]
        self.assertEqual(runs[0].stdout, runs[1].stdout)
        first, second, last = map(json.loads, runs[0].stdout.splitlines())
        self.assertEqual(first["activity"], "Idle")
        self.assertEqual(second["interactions"]["lastRelease"], "Tap")
        self.assertEqual(last["step"], 15)

    def test_scene_and_release(self):
        # 同刻弹窗优先于拾取；关掉后宁等一秒，不在两次闪烁之间抢回画面。
        blocked = dict(protectedAreas=[AREA])
        frames = self.replay([request(0, event("Down"), scene=blocked),
                              request(250_000, event("Up"), scene=blocked)] + [request(250_000)] * 4)
        self.assertTrue(all(f["hidden"] and not f["interactions"]["grabs"] for f in frames[:-1]))
        self.assertFalse(frames[-1]["hidden"])
        self.assertEqual(frames[0]["feet"], frames[-1]["feet"])
        self.assertEqual(frames[0]["footprint"], dict(left=568, top=456, right=712, bottom=720))
        held, covered, released = self.replay([
            request(0, event("Down")), request(80_000, event("Move", 50_000, 600, 300), scene=blocked),
            request(10_000, event("Up", 10_000, 590, 280), scene=blocked)])
        self.assertFalse(held["hidden"])
        self.assertTrue(covered["hidden"] and released["hidden"])
        self.assertEqual(covered["activity"], "Held")
        self.assertEqual((released["activity"], released["interactions"]["releases"]), ("Falling", 1))
        edges = dict(protectedAreas=[AREA | dict(height=20)] * 12,
                     focus=dict(x=470, y=280, width=320, height=420))
        frames = self.replay([request(250_000, scene=edges)] * 40)
        self.assertTrue(any(f["plan"]["reason"] == "MakeRoom" and
                            f["pose"]["travel"]["clip"] == "Stride" for f in frames))
        self.assertFalse(any(f["hidden"] for f in frames))

    def test_cursor_sample_does_not_create_events_or_backdate(self):
        point = dict(protectedAreas=[], cursor=dict(x=825, y=540))
        slow = request(250_000, scene=point)
        sample = request(50_000, scene=point)
        frames = self.replay([slow, slow] + [sample] * 7 + [request(), sample, slow])
        self.assertFalse(any(f["pose"]["attentive"] for f in frames[:8]))
        self.assertEqual(frames[8]["pose"]["social"]["kind"], "Watch")
        self.assertFalse(any(f["pose"]["attentive"] for f in frames[9:]))
        self.assertTrue(all(f["interactions"]["grabs"] == 0 for f in frames))
        tap, = self.replay([request(0, event("Down"), event("Up"))])
        self.assertIn(tap["pose"]["social"]["kind"], ("Nod", "SoftSmile", "Acknowledge"))
        self.assertEqual((tap["pose"]["reaction"]["kind"], tap["displeasure"]), ("None", 0))

    def test_approach_continues_when_entering_body(self):
        # 最后一步进入拾取带由真实 Move 接管，不再带环境采样。停稳后仍应接上观察。
        path = [request(50_000, scene=dict(protectedAreas=[], cursor=dict(x=961 - 16 * i, y=526)))
                for i in range(19)]
        frames = self.replay(path + [request(50_000, event("Move", 30_000, 657, 526))] +
                             [request(50_000)] * 10)
        self.assertEqual(frames[18]["pose"]["social"]["kind"], "Approach")
        self.assertTrue(all(f["pose"]["attentive"] for f in frames[18:]))
        self.assertEqual(frames[-1]["pose"]["social"]["kind"], "Watch")
        self.assertEqual(frames[-1]["interactions"]["grabs"], 0)

    def test_unrepresentable_step(self):
        # 有限坐标，但单精度分辨率已大于站高，不能选择一个等于原地的目标。
        line = request(250_000, area=AREA | dict(x=1e10))
        result = subprocess.run(COMMAND, input=(line + "\n") * 80, capture_output=True,
                                text=True, check=True, timeout=5)
        frames = list(map(json.loads, result.stdout.splitlines()))
        self.assertEqual(len(frames), 80)
        self.assertTrue(all(f["pose"]["travel"]["clip"] == "Front" for f in frames))

    def test_invalid_line_stops_process(self):
        bad = [
            "", "{", "{}", request(-1), request(250_001), request(area=AREA | dict(width=0)),
            request(0, event("Move", -1)), request(0, event("Move", 1)),
            request(2, event("Down", 2), event("Move", 1)),
            request(0, event("Down") | dict(pickStep=-1)), request(0, event("Up") | dict(pickStep=0)),
            request(0, event("private-value")), request(0, event("down")),
            request(0, event(0)), request(0, event("Move", x=1e39)),
            request(0, dict(kind="Up", offsetUs=0, x=1)), request(0, None),
            request(0, *([event("Move")] * 65)), request().replace("[]", "null"),
            '{"elapsedUs":0,' + request()[1:], '{"unknown":0,' + request()[1:],
            request(workHint=None), request(workHint=1), request(workHint="private-value"),
            request(scene={}), request(scene=dict(protectedAreas=None)),
            request(scene=dict(protectedAreas=[AREA] * 13)),
            request(scene=dict(protectedAreas=[None])),
            request(scene=dict(protectedAreas=[AREA | dict(width=0)])),
            request(scene=dict(protectedAreas=[], focus=AREA | dict(x=1e39))),
            request(scene=dict(protectedAreas=[], focus=AREA | dict(title="private-value"))),
            request(scene=dict(protectedAreas=[], cursor=dict(x=10))),
            request(scene=dict(protectedAreas=[], cursor=dict(x=10, y=1e39))),
            '{"workHint":true,' + request(workHint=False)[1:],
            request().ljust(16 * 1024 + 1),
        ]
        for index, line in enumerate(bad):
            with self.subTest(index=index):
                result = subprocess.run(COMMAND, input=f"{request()}\n{line}\n{request()}\n",
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(len(result.stdout.splitlines()), 1)
                self.assertIn("第 2 行", result.stderr)
                self.assertNotIn("private-value", result.stderr)


class LiveMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "profile" / "memory.json"

    def live(self, *lines, code=0):
        result = subprocess.run([*COMMAND, "--live", self.file], input="\n".join(lines),
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), len(lines) - (code == 2))
        return result

    def store(self, archive, hours_ago):
        when = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
        archive["savedUtc"] = when.isoformat().replace("+00:00", "Z")
        self.file.write_text(json.dumps(archive))

    @unittest.skipUnless(sys.platform == "linux", "GNOME 使用 XDG 数据目录")
    def test_default_profile_and_replay_isolation(self):
        # 跟扩展使用同样的参数，隔离用户存档。跨进程保留真实活动而不是测试写入的数值。
        data = self.file.parent
        file = data / "yueyue" / "memory.json"

        def run(lines, *flags):
            result = subprocess.run([*COMMAND, *flags], input=lines, capture_output=True,
                                    text=True, check=True, timeout=10,
                                    env=dict(os.environ, XDG_DATA_HOME=str(data)))
            self.assertEqual(result.stderr, "")
            return list(map(json.loads, result.stdout.splitlines()))

        frames = run((request(250_000) + "\n") * 720, "--live")
        self.assertEqual(frames[-1]["step"], 180 * 60)
        original = file.read_bytes()
        learned = json.loads(original)["memory"]
        self.assertGreater(sum(learned[k]["preference"] for k in ("read", "work", "walk")), 0)
        run(request(0, event("Down"), event("Up")))
        self.assertEqual(file.read_bytes(), original)
        first, = run(request(), "--live")
        self.assertEqual(first["step"], 0)
        restored = json.loads(file.read_text())["memory"]
        for key in ("read", "work", "walk"):
            self.assertAlmostEqual(restored[key]["preference"], learned[key]["preference"], delta=1e-5)

    def test_restart_and_forgetting(self):
        tap = request(0, event("Down"), event("Up"))
        self.assertEqual(self.live(tap).stderr, "")
        saved = json.loads(self.file.read_text())
        self.assertEqual(set(saved), {"version", "savedUtc", "memory", "snapshot"})
        self.assertEqual(saved["version"], 2)
        self.assertTrue(saved["savedUtc"].endswith("Z"))
        memory = saved["memory"]
        self.assertEqual(set(memory), {"read", "work", "walk", "trust"})
        self.assertGreater(memory["trust"], 0)
        self.assertEqual(set(memory["read"]), {"preference", "cosine", "sine", "affinity"})
        memory["read"].update(preference=.8, cosine=.3, affinity=-.5)

        # 模拟离线及系统时钟回拨，不等待真实时间，也不补模拟步数。
        for hours in (18, -18):
            self.store(saved, hours)
            run = self.live(request())
            self.assertEqual(run.stderr, "")
            frame = json.loads(run.stdout)
            self.assertNotIn("memory", frame)
            self.assertNotIn("snapshot", frame)
            self.assertEqual((frame["step"], frame["interactions"]["taps"]), (0, 0))
            restored = json.loads(self.file.read_text())["memory"]
            social = .5 ** (max(0, hours) / 18)
            habit = .5 ** (max(0, hours) / 168)
            self.assertAlmostEqual(restored["trust"], memory["trust"] * social, delta=.0001)
            self.assertAlmostEqual(restored["read"]["affinity"], -.5 * social, delta=.0001)
            self.assertAlmostEqual(restored["read"]["preference"], .8 * habit, delta=.0001)
            self.assertAlmostEqual(restored["read"]["cosine"], .3 * habit, delta=.0001)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    def test_upgrade_memory_only_archive(self):
        self.live(request())
        old = json.loads(self.file.read_text())
        del old["snapshot"]
        old["version"] = 1
        old["memory"]["trust"] = .5
        old["memory"]["walk"]["preference"] = .4
        self.store(old, 18)
        run = self.live(request())
        self.assertEqual(run.stderr, "")
        self.assertEqual(json.loads(run.stdout)["step"], 0)
        upgraded = json.loads(self.file.read_text())
        self.assertEqual(upgraded["version"], 2)
        self.assertIn("snapshot", upgraded)
        self.assertAlmostEqual(upgraded["memory"]["trust"], .25, delta=.0001)
        self.assertAlmostEqual(upgraded["memory"]["walk"]["preference"],
                               .4 * .5 ** (18 / 168), delta=.0001)

    def test_restart_mid_sleep(self):
        self.live(request())
        archive = json.loads(self.file.read_text())
        hour = 3600 * 60
        archive["snapshot"].update(pressure=.5, exertion=.2, fatigue=.4, awakeTicks=0,
                                   sleepTicks=6 * hour, remainingSleepTicks=5 * hour, freeTicks=0)
        for gap in (-1, 2, 6):
            with self.subTest(hours=gap):
                self.store(archive, gap)
                run = self.live(request(), request(250_000))
                self.assertEqual(run.stderr, "")
                first, second = map(json.loads, run.stdout.splitlines())
                self.assertEqual((first["step"], second["step"]), (0, 15))
                self.assertEqual(first["activity"] == "Sleeping", gap < 5)
                if gap < 5:
                    self.assertEqual((first["pose"]["rest"]["clip"], first["pose"]["rest"]["frame"]),
                                     ("Sit", 90))
                    self.assertEqual((first["pose"]["sit"], first["pose"]["blink"]), (1, 1))
                snapshot = json.loads(self.file.read_text())["snapshot"]
                remaining = max(0, (5 - max(0, gap)) * hour - 15)
                self.assertAlmostEqual(snapshot["remainingSleepTicks"], remaining, delta=5 * 60)

    def test_waking_is_checkpointed_before_exit(self):
        self.live(request())
        archive = json.loads(self.file.read_text())
        archive["snapshot"].update(sleepTicks=216000, remainingSleepTicks=216000, freeTicks=0)
        self.store(archive, 0)
        # 故意让下一条请求出错，确认唤醒已保存，不依赖正常 EOF。
        result = self.live(request(0, event("Down"), event("Up")), "{}", code=2)
        self.assertEqual(json.loads(result.stdout)["plan"]["reason"], "Woken")
        self.assertEqual(json.loads(self.file.read_text())["snapshot"]["sleepTicks"], 0)
        self.assertEqual(json.loads(self.live(request()).stdout)["activity"], "Idle")

    def test_restart_mid_reading(self):
        self.live(request())
        archive = json.loads(self.file.read_text())
        archive["snapshot"].update(pressure=.1, exertion=.3, fatigue=.2, awakeTicks=18_000,
                                   focus="Read", segmentTicks=600, routineTicks=2460,
                                   deskTicks=2460, freeTicks=0)
        self.store(archive, 1 / 60)
        run = self.live(request())
        self.assertEqual(run.stderr, "")
        resumed = json.loads(run.stdout)
        self.assertEqual((resumed["step"], resumed["activity"]), (0, "Reading"))
        self.assertAlmostEqual(resumed["progress"], 10 / 33)
        self.assertEqual(resumed["pose"]["desk"]["item"], "Book")
        self.assertEqual(resumed["pose"]["desk"]["motion"], "Scan")
        saved = json.loads(self.file.read_text())
        self.assertEqual(saved["snapshot"]["deskTicks"], 2460)
        self.assertEqual(saved["memory"]["read"]["preference"], 0)

        # 窄弹窗只碰桌子，恢复的第一拍也不能盖住操作区；不写窗口和鼠标到存档。
        self.store(archive, 0)
        scene = dict(protectedAreas=[dict(x=784, y=500, width=137, height=193)],
                     focus=AREA, cursor=dict(x=917.125, y=419.625))
        run = self.live(request(scene=scene), request(250_000, scene=scene))
        first, paused = map(json.loads, run.stdout.splitlines())
        self.assertTrue(first["hidden"] and paused["hidden"])
        self.assertEqual(first["pose"]["desk"], paused["pose"]["desk"])
        self.assertEqual(run.stderr, "")
        encoded = self.file.read_text()
        for value in ('"scene"', '"protectedAreas"', '"cursor"', '917.125', '419.625', '"x"', '"y"'):
            self.assertNotIn(value, encoded)
        self.assertEqual(json.loads(encoded)["snapshot"]["deskTicks"], 2460)

        self.store(archive, 1)
        run = self.live(request())
        self.assertEqual(run.stderr, "")
        after = json.loads(run.stdout)
        self.assertEqual((after["step"], after["activity"]), (0, "Idle"))
        self.assertEqual(json.loads(self.file.read_text())["snapshot"]["deskTicks"], 0)

    def test_pause_checkpoint(self):
        # 锁屏时管道停发请求，解锁第一帧 elapsedUs=0。先检查存档，再发 EOF。
        with subprocess.Popen([*COMMAND, "--live", self.file], text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            def exchange(line):
                child.stdin.write(line + "\n")
                child.stdin.flush()
                self.assertTrue(select.select([child.stdout], [], [], 5)[0], "没有及时回帧")
                return json.loads(child.stdout.readline())

            first = exchange(request(0, event("Down"), event("Up")))
            time.sleep(1.1)
            resumed = exchange(request(0, event("Cancel"), event("Leave")))
            self.assertEqual(first["step"], resumed["step"])
            self.assertGreater(json.loads(self.file.read_text())["memory"]["trust"], 0)
            child.stdin.close()
            self.assertEqual(child.wait(timeout=5), 0)
            self.assertEqual(child.stderr.read(), "")

    def test_checkpoint_before_abnormal_exit(self):
        # 第 241 行出错，跳过正常退出时的最后一次保存。
        tap = request(250_000, event("Down"), event("Up"))
        run = self.live(tap, *([request(250_000)] * 239), "{}", code=2)
        self.assertIn("第 241 行", run.stderr)
        self.assertGreater(json.loads(self.file.read_text())["memory"]["trust"], 0)

    def test_invalid_save_is_preserved(self):
        self.live(request())
        valid = self.file.read_text()
        archive = json.loads(valid)
        snapshot = archive.pop("snapshot")
        incomplete = snapshot.copy()
        del incomplete["pressure"]
        for bad in ("{", "[]", "null", valid.ljust(4097), valid.replace('"version":2', '"version":3'),
                    valid.replace('"version":2', '"version":1'), json.dumps(archive),
                    json.dumps(archive | {"snapshot": None}),
                    json.dumps(archive | {"snapshot": incomplete}),
                    json.dumps(archive | {"snapshot": snapshot | {"pressure": 1.5}}),
                    json.dumps(archive | {"snapshot": snapshot | {"remainingSleepTicks": 100}}),
                    json.dumps(archive | {"snapshot": snapshot | {"focus": "Hold"}}),
                    '{"version":1,' + valid[1:], '{"extra":0,' + valid[1:],
                    valid.replace('"trust":0', '"trust":2'),
                    valid.replace('"cosine":0,', ''), valid.replace("Z", "")):
            with self.subTest(bad=bad[:80]):
                self.assertNotEqual(bad, valid)
                self.file.write_text(bad)
                run = self.live(request())
                self.assertIn("保留原文件", run.stderr)
                self.assertEqual(json.loads(run.stdout)["step"], 0)
                self.assertEqual(self.file.read_text(), bad)

    def test_unwritable_save_keeps_protocol_running(self):
        self.file.parent.write_text("not a directory")
        run = self.live(request(), request(250_000))
        self.assertIn("记忆存档", run.stderr)
        self.assertEqual([json.loads(line)["step"] for line in run.stdout.splitlines()], [0, 15])
        self.assertEqual(self.file.parent.read_text(), "not a directory")


if __name__ == "__main__":
    unittest.main()
