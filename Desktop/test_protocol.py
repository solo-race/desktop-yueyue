"""用真实 Release 子进程和管道检查桌面协议；不需要图形会话。"""

import json
from pathlib import Path
import select
import subprocess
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
                self.assertEqual(f["pose"]["deskExit"],
                                 dict(source=activity, motion=motion, tick=tick, elapsed=elapsed, origin=None))
            self.assertIsNone(end["pose"]["deskExit"])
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
            request(0, event("private-value")), request(0, event("down")),
            request(0, event(0)), request(0, event("Move", x=1e39)),
            request(0, dict(kind="Up", offsetUs=0, x=1)), request(0, None),
            request(0, *([event("Move")] * 65)), request().replace("[]", "null"),
            '{"elapsedUs":0,' + request()[1:], '{"unknown":0,' + request()[1:],
            request(workHint=None), request(workHint=1), request(workHint="private-value"),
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


if __name__ == "__main__":
    unittest.main()
