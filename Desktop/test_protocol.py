"""用真实 Release 子进程和管道检查桌面协议；不需要图形会话。"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest


COMMAND = ["dotnet", Path(__file__).parent / "bin/Release/net10.0/Desktop.dll"]
AREA = dict(x=0, y=0, width=1280, height=720)


def request(us=0, *events, area=AREA):
    return json.dumps(dict(elapsedUs=us, area=area, inputs=events))


def event(kind, at=0, x=640, y=610):
    return dict(kind=kind, offsetUs=at, x=x, y=y)


class Protocol(unittest.TestCase):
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
        self.assertEqual(set(saved), {"version", "savedUtc", "memory"})
        self.assertEqual(saved["version"], 1)
        self.assertTrue(saved["savedUtc"].endswith("Z"))
        memory = saved["memory"]
        self.assertEqual(set(memory), {"read", "work", "walk", "trust"})
        self.assertGreater(memory["trust"], 0)
        self.assertEqual(set(memory["read"]), {"preference", "cosine", "sine", "affinity"})
        memory["read"].update(preference=.8, cosine=.3, affinity=-.5)

        # 模拟离线及系统时钟回拨，不等待真实时间，也不补模拟步数。
        for hours in (18, -18):
            when = datetime.now(timezone.utc) - timedelta(hours=hours)
            saved["savedUtc"] = when.isoformat().replace("+00:00", "Z")
            self.file.write_text(json.dumps(saved))
            run = self.live(request())
            self.assertEqual(run.stderr, "")
            frame = json.loads(run.stdout)
            self.assertNotIn("memory", frame)
            self.assertEqual((frame["step"], frame["interactions"]["taps"]), (0, 0))
            restored = json.loads(self.file.read_text())["memory"]
            social = .5 ** (max(0, hours) / 18)
            habit = .5 ** (max(0, hours) / 168)
            self.assertAlmostEqual(restored["trust"], memory["trust"] * social, delta=.0001)
            self.assertAlmostEqual(restored["read"]["affinity"], -.5 * social, delta=.0001)
            self.assertAlmostEqual(restored["read"]["preference"], .8 * habit, delta=.0001)
            self.assertAlmostEqual(restored["read"]["cosine"], .3 * habit, delta=.0001)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])

    def test_checkpoint_before_abnormal_exit(self):
        # 第 241 行出错，跳过正常退出时的最后一次保存。
        tap = request(250_000, event("Down"), event("Up"))
        run = self.live(tap, *([request(250_000)] * 239), "{}", code=2)
        self.assertIn("第 241 行", run.stderr)
        self.assertGreater(json.loads(self.file.read_text())["memory"]["trust"], 0)

    def test_invalid_save_is_preserved(self):
        self.live(request())
        valid = self.file.read_text()
        for bad in ("{", valid.ljust(4097), valid.replace('"version":1', '"version":2'),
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
