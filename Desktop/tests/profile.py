"""Compare trusted unpacked GNOME bundles under private headless Mutter 18, without a Shell."""
import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import json
import math
import mmap
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[1] / "local/output"
LIBS = "/usr/lib/x86_64-linux-gnu/mutter-18:/usr/lib/gnome-shell"


def environment(tmp):
    env = os.environ.copy()
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"):
        env.pop(key, None)
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "TMPDIR"):
        env[key] = str(tmp)
    env.update(GI_TYPELIB_PATH=LIBS, LD_LIBRARY_PATH=LIBS, GSETTINGS_BACKEND="memory",
               DBUS_SESSION_BUS_ADDRESS=f"unix:path={tmp}/none", DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={tmp}/none",
               EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", MESA_SHADER_CACHE_DISABLE="true")
    return env


def host(root, tmp):
    # Load the actual sprite functions, not Shell UI resources or an imitation of its upload policy.
    source = (root / "extension.js").read_text()
    code = source[source.index("function sprite()"):source.index("const Pet =")]
    imports = "\n".join(line for line in source.splitlines() if "from 'gi://" in line)
    (tmp / "host.js").write_text(imports + "\nexport function bind(stage) { const global = {stage};\n"
                                + code + "\nreturn {sprite, displaySprite}; }\n")


def memory(pid):
    proc = Path(f"/proc/{pid}")
    summary = dict(re.findall(r"^(\w+):\s+(\d+)", (proc / "smaps_rollup").read_text(), re.M))
    heap = mapped = 0
    for section in re.split(r"(?m)^(?=[0-9a-f]+-)", (proc / "smaps").read_text()):
        title = section.partition("\n")[0]
        if title.endswith("[heap]"):
            heap += int(re.search(r"\nRss:\s+(\d+)", section)[1])
        if "/sprites/" in title:
            mapped += int(re.search(r"\nRss:\s+(\d+)", section)[1])
    hwm = int(re.search(r"VmHWM:\s+(\d+)", (proc / "status").read_text())[1])
    return [int(summary[key]) for key in ("Rss", "Pss", "Anonymous", "Private_Dirty")] + [
        heap, mapped, hwm, int(summary["Private_Clean"])]


def disk_reads(pid):
    return int(re.search(r"^read_bytes:\s+(\d+)", Path(f"/proc/{pid}/io").read_text(), re.M)[1])


def warm(root):
    # Streaming through the 1.6 GB file can evict earlier pages before the test even starts.
    # Touch each page while all mappings are live, then release them before starting GJS.
    with ExitStack() as mappings:
        for path in (root / "sprites").iterdir():
            with path.open("rb") as f:
                buf = mappings.enter_context(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ))
            _ = buf[::mmap.PAGESIZE]


def cached(root, expect=None):
    # fadvise is only a hint. mincore checks without faulting the file pages in.
    libc = ctypes.CDLL(None, use_errno=True)
    count = pages = 0
    for path in (root / "sprites").iterdir():
        with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_COPY) as buf:
            addr = ctypes.addressof(ctypes.c_char.from_buffer(buf))
            flags = ctypes.create_string_buffer(math.ceil(len(buf) / mmap.PAGESIZE))
            if libc.mincore(ctypes.c_void_p(addr), ctypes.c_size_t(len(buf)), flags):
                raise OSError(ctypes.get_errno(), "mincore")
            count += sum(flag & 1 for flag in flags.raw)
            pages += len(flags)
    if (expect == "cold" and count) or (expect == "warm" and count != pages):
        raise RuntimeError(f"{expect}: 素材驻留页数不符 {count}/{pages}")
    return f"resident={count}/{pages} pages"


def report(label, rows, samples):
    total, prepare, upload, full, rewrite, sub, size, body, read = zip(*rows)
    decoded = [t for t in read if t is not None]

    def quantiles(times):
        times = sorted(times)
        return "/".join(str(times[math.ceil(len(times) * q) - 1]) for q in (.5, .95, .99))

    print(f"{label} n={len(rows)} us={quantiles(total)} max={max(total)} >33ms={sum(t > 33000 for t in total)}"
          f" prepare={quantiles(prepare)} submit={quantiles(upload)} create={sum(full)}"
          f" rewrite={sum(rewrite)} sub={sum(sub)}"
          f" B={sum(size)} body={sum(body)} peakKiB={[max(v) for v in zip(*samples)]}"
          f" decode={len(decoded)}:{quantiles(decoded) if decoded else '-'}", flush=True)


def run(root, tmp, args):
    host(root, tmp)
    cmd = ["gjs", "-m", HERE / "profile.js", root, tmp, "startup" if args.startup else str(args.loops),
           "paced" if args.paced else "fast"]
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          env=environment(tmp)) as child:
        rows, samples, lap, peaks = [], [], [], []
        for line in child.stdout:
            mode, data = json.loads(line)
            current = memory(child.pid)
            if mode in ("batch", "end"):
                i, scene, batch = data
                if i == 0 and not rows and len(batch) == 1:
                    print(f"first us/prep/submit/create/rewrite/sub/B/body/decode={batch[0]} KiB={current}")
                rows.extend(batch)
                samples.append(current)
                if mode == "end":
                    report(f"{i+1}:{scene}", rows, samples)
                    lap.extend(rows)
                    peaks.extend(samples)
                    rows.clear()
                    samples.clear()
            else:
                if mode == "start":
                    initial_reads = disk_reads(child.pid)
                if mode in ("gc", "startup"):
                    print(f"read_bytes={disk_reads(child.pid) - initial_reads}", flush=True)
                if mode == "startup":
                    pid, atlas, total, size = data
                    print(f"simulation KiB={memory(int(pid))}")
                    data = f"atlas_us={atlas} through_first_upload_us={total} B={size}"
                if mode == "lap":
                    report(f"{data+1}:all", lap, peaks)
                    lap.clear()
                    peaks.clear()
                print(f"{mode} {data} KiB={current}", flush=True)
            child.stdin.write("ok\n")
            child.stdin.flush()
        if child.wait():
            raise subprocess.CalledProcessError(child.returncode, cmd)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(f"process wall={time.monotonic() - start:.3f}s user={after.ru_utime - before.ru_utime:.3f}s"
          f" sys={after.ru_stime - before.ru_stime:.3f}s major_faults={after.ru_majflt - before.ru_majflt}"
          f" final {cached(root)}",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path, nargs="+")
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--scenes", nargs="+", choices="idle social walk read work interrupt drag switch blink".split(),
                        help="default: all real windows; blink selects an additional fixed-eye stress test")
    parser.add_argument("--cold", action="store_true", help="advise drop only on disposable copies, then retest hot")
    parser.add_argument("--paced", action="store_true", help="leave at least 33 ms between frame starts")
    parser.add_argument("--startup", action="store_true", help="time atlas through first upload including real IPC")
    parser.add_argument("--verify", action="store_true", help="compare uploads instead of timing: original compact")
    args = parser.parse_args()
    roots = [p.resolve() for p in args.bundles]
    if args.loops < 1 or not all(r.is_relative_to(OUTPUT) for r in roots):
        parser.error("请使用 local/output 下已解包的可信扩展和正循环次数")
    if args.verify and (len(roots) != 2 or args.loops != 1 or args.cold or args.scenes or args.paced):
        parser.error("--verify 需要依次传入旧版和新版目录，使用完整路线，不同时计时")
    if args.startup and (args.loops != 1 or args.scenes or args.verify or args.paced):
        parser.error("--startup 只测首帧，可与 --cold 合用")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(dir=OUTPUT) as private:
        tmp = Path(private)
        trace = tmp / "trace"
        if not args.startup:
            with trace.open("xb") as stream:
                subprocess.run(["gjs", "-m", HERE / "trace.js", roots[0], *(args.scenes or [])],
                               stdout=stream, check=True)
            mode = "verify" if args.verify else "paced" if args.paced else "fast"
            print("trace", hashlib.sha256(trace.read_bytes()).hexdigest(), mode, flush=True)
        if args.verify:
            host(roots[1], tmp)
            subprocess.run(["gjs", "-m", HERE / "profile.js", roots[1], tmp, "verify", roots[0]],
                           env=environment(tmp), check=True)
            return
        print("KiB = RSS/PSS/anonymous/private dirty/[heap] RSS/sprite file RSS/VmHWM/private clean;",
              "us = single sample" if args.startup else "us = p50/95/99", flush=True)
        for root in roots:
            sprites = root / "sprites"
            if sprites.is_symlink() or any(p.is_symlink() or not p.is_file() for p in sprites.iterdir()):
                parser.error("像素目录仅允许常规文件")
            with tempfile.TemporaryDirectory(dir=tmp) as folder:
                if args.cold:
                    copy = Path(folder) / "bundle"
                    shutil.copytree(root, copy, symlinks=True)
                    for path in (copy / "sprites").iterdir():
                        with path.open("rb") as f:
                            os.fsync(f.fileno())
                            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                    print("cold", root, cached(copy, "cold"), flush=True)
                    run(copy, tmp, args)
                else:
                    copy = root
                # Prime twice: under pressure the first sweep can lose earlier pages.
                # Neither pass guarantees residency; only accept a full mincore check.
                for _ in range(2):
                    warm(copy)
                print("warm", root, cached(copy, "warm"), flush=True)
                run(copy, tmp, args)


if __name__ == "__main__":
    main()
