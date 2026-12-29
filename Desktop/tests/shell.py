"""Run a trusted unpacked extension in a disposable GNOME 50 Wayland session."""
from contextlib import ExitStack
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[1] / "local/output"
UUID = "yueyue@desktop.local"


def stop(process):
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=5)


def run(root, home, stack):
    # Whitelist instead of inheriting the login session, graphics sockets or D-Bus.
    env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", HOME=home, TMPDIR=home, XDG_RUNTIME_DIR=home,
               XDG_CONFIG_HOME=home / "config", XDG_CACHE_HOME=home / "cache", XDG_DATA_HOME=home / "data",
               XDG_DATA_DIRS=f"{home}/share:/usr/share", XDG_CONFIG_DIRS=home / "conf",
               XDG_CURRENT_DESKTOP="GNOME", XDG_SESSION_TYPE="wayland", GDK_BACKEND="wayland",
               GTK_A11Y="none", NO_AT_BRIDGE="1", GSK_RENDERER="cairo", GSETTINGS_BACKEND="keyfile",
               EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", MESA_SHADER_CACHE_DISABLE="true",
               DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_GENERATE_ASPNET_CERTIFICATE="false",
               SHELL_PERF_OUTPUT=home / "perf.json", TZ="UTC")
    settings = home / "config/glib-2.0/settings/keyfile"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"[org/gnome/shell]\nenabled-extensions=['{UUID}']\nallow-extension-installation=false\n"
                        "[org/gnome/desktop/interface]\nenable-animations=false\n", encoding="utf-8")
    shutil.copytree(root, home / "share/gnome-shell/extensions" / UUID)
    # Neither private bus has service directories or systemd activation.
    for kind in ("system", "session"):
        conf = home / f"{kind}.conf"
        address = f"unix:path={home}/{kind}.bus"
        conf.write_text(f"""<busconfig><type>{kind}</type><listen>{address}</listen><auth>EXTERNAL</auth>
            <policy context="default"><allow user="*"/><allow own="*"/><allow send_destination="*"/>
            <allow receive_sender="*"/></policy></busconfig>""", encoding="utf-8")
        server = subprocess.Popen(["dbus-daemon", "--nofork", f"--config-file={conf}", "--print-address=1"],
                                  stdout=subprocess.PIPE, env=env, cwd=home, text=True)
        stack.callback(stop, server)
        actual = server.stdout.readline().strip()
        if actual.split(",")[0] != address:
            raise RuntimeError("未能建立独立总线")
        env[f"DBUS_{kind.upper()}_BUS_ADDRESS"] = actual

    shell = subprocess.Popen(["gnome-shell", "--headless", "--virtual-monitor=1280x720", "--no-x11",
                              "--wayland-display=yueyue-lab", "--mode=user", f"--automation-script={HERE}/shell.js"],
                             env=env, cwd=home, start_new_session=True, stdout=subprocess.PIPE, text=True)
    try:
        output, _ = shell.communicate(timeout=45)
    except subprocess.TimeoutExpired:
        os.killpg(shell.pid, signal.SIGTERM)
        shell.wait(timeout=5)
        raise
    print(output, end="")
    if shell.returncode or "Yueyue: isolated Shell passed" not in output:
        raise RuntimeError("GNOME Shell 未通过完整行程")


if __name__ == "__main__":
    bundle = Path(sys.argv[1]).resolve(strict=True)
    if (not bundle.is_relative_to(OUTPUT) or not (bundle / "extension.js").is_file()
            or any(p.is_symlink() for p in bundle.rglob("*"))):
        sys.exit("请用 local/output 下由本项目构建、不含符号链接的可信扩展目录")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="yueyue-", dir="/tmp") as directory, ExitStack() as cleanup:
        run(bundle, Path(directory), cleanup)
