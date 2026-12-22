"""用真实 Release 子进程和管道检查桌面协议；不需要图形会话。"""

import json
from pathlib import Path
import select
import subprocess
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


if __name__ == "__main__":
    unittest.main()
