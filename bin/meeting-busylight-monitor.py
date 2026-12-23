#!/usr/bin/env python3
"""Light the USB busylight while a meeting is on.

A meeting is a physical microphone or any camera in use by any app. Polling
CoreAudio and CoreMediaIO works for Zoom, Meet, Teams and FaceTime alike and
needs no app integration or camera/mic permission. LookAway's log was the old
signal, but it missed meeting ends.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
BUSYLIGHT_SCRIPT = Path(
    os.environ.get("BUSYLIGHT_STATUS_SCRIPT", str(HOME / ".config/dotfiles/bin/busylight-status.py"))
).expanduser()
PYTHON = os.environ.get("BUSYLIGHT_PYTHON", sys.executable)
START_STATUS = os.environ.get("BUSYLIGHT_MEETING_START_STATUS", "meeting")
END_STATUS = os.environ.get("BUSYLIGHT_MEETING_END_STATUS", "available")
POLL_INTERVAL = float(os.environ.get("BUSYLIGHT_POLL_INTERVAL", "2"))
# Dictation apps use the mic for a few seconds; require it to stay on before lighting.
START_AFTER = float(os.environ.get("BUSYLIGHT_MEETING_START_AFTER", "20"))
END_AFTER = float(os.environ.get("BUSYLIGHT_MEETING_END_AFTER", "15"))

def fourcc(code: str) -> int:
    return int.from_bytes(code.encode(), "big")


SYSTEM_OBJECT = 1
GLOBAL = fourcc("glob")
INPUT = fourcc("inpt")
DEVICES = fourcc("dev#")
RUNNING_SOMEWHERE = fourcc("gone")
STREAMS = fourcc("stm#")
TRANSPORT = fourcc("tran")
VIRTUAL = fourcc("virt")
AGGREGATE = fourcc("grup")


ctypes = None  # imported on first use: Nix Python 3.14 aborts on `import ctypes` on macOS 27, and tests import this file
_libs: dict = {}


def _lib(name: str):
    global ctypes
    if ctypes is None:
        import ctypes as _ctypes

        ctypes = _ctypes
    if name not in _libs:
        _libs[name] = ctypes.CDLL(f"/System/Library/Frameworks/{name}.framework/{name}")
    return _libs[name]


def _address(selector, scope):
    # AudioObjectPropertyAddress and CMIOObjectPropertyAddress share this layout.
    return (ctypes.c_uint32 * 3)(selector, scope, 0)


def _size(lib_size, obj, selector, scope):
    addr = _address(selector, scope)
    size = ctypes.c_uint32(0)
    args = (ctypes.c_uint32(obj), ctypes.byref(addr), ctypes.c_uint32(0), None, ctypes.byref(size))
    return size.value if lib_size(*args) == 0 else 0


def _u32s(obj, selector, scope, cmio_api=False):
    """Read a property holding UInt32 values (device IDs, flags) from CoreAudio or CoreMediaIO."""
    lib = _lib("CoreMediaIO") if cmio_api else _lib("CoreAudio")
    get_size = lib.CMIOObjectGetPropertyDataSize if cmio_api else lib.AudioObjectGetPropertyDataSize
    get = lib.CMIOObjectGetPropertyData if cmio_api else lib.AudioObjectGetPropertyData
    get_size.restype = get.restype = ctypes.c_int32
    n = _size(get_size, obj, selector, scope)
    if n == 0:
        return []
    buf = (ctypes.c_uint32 * (n // 4))()
    addr = _address(selector, scope)
    size = ctypes.c_uint32(n)
    if cmio_api:
        used = ctypes.c_uint32(0)
        status = get(ctypes.c_uint32(obj), ctypes.byref(addr), ctypes.c_uint32(0), None, size, ctypes.byref(used), buf)
    else:
        status = get(ctypes.c_uint32(obj), ctypes.byref(addr), ctypes.c_uint32(0), None, ctypes.byref(size), buf)
    return list(buf) if status == 0 else []


def only_rex_voice() -> bool:
    """Ignore the wake listener alone, never another simultaneous mic user."""
    inputs = [p for p in _u32s(SYSTEM_OBJECT, fourcc("prs#"), GLOBAL) if any(_u32s(p, fourcc("piri"), GLOBAL))]
    if len(inputs) != 1:
        return False
    pid = _u32s(inputs[0], fourcc("ppid"), GLOBAL)
    if len(pid) != 1:
        return False
    result = subprocess.run(["/bin/ps", "-p", str(pid[0]), "-o", "comm="], capture_output=True, text=True)
    return result.stdout.strip().endswith("/Rex Voice.app/Contents/MacOS/RexVoice")


def mic_in_use() -> bool:
    """True when a physical input device is running beyond wake listening."""
    for dev in _u32s(SYSTEM_OBJECT, DEVICES, GLOBAL):
        if not _u32s(dev, STREAMS, INPUT):
            continue
        transport = _u32s(dev, TRANSPORT, GLOBAL)
        if transport and transport[0] in (VIRTUAL, AGGREGATE):
            continue
        if any(_u32s(dev, RUNNING_SOMEWHERE, GLOBAL)):
            return not only_rex_voice()
    return False


def camera_in_use() -> bool:
    return any(any(_u32s(dev, RUNNING_SOMEWHERE, GLOBAL, cmio_api=True)) for dev in _u32s(SYSTEM_OBJECT, DEVICES, GLOBAL, cmio_api=True))


class Debounce:
    """Report a state change only after the raw signal holds for the delay."""

    def __init__(self, start_after: float, end_after: float) -> None:
        self.start_after = start_after
        self.end_after = end_after
        self.active = False
        self._since: float | None = None

    def update(self, raw: bool, now: float) -> bool | None:
        if raw == self.active:
            self._since = None
            return None
        if self._since is None:
            self._since = now
        if now - self._since >= (self.start_after if raw else self.end_after):
            self.active = raw
            self._since = None
            return raw
        return None


running = True
status_process: subprocess.Popen[str] | None = None


def log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}", flush=True)


def set_status(status: str) -> None:
    """Replace the running busylight-status.py; lit states keep a process alive to refresh the light."""
    global status_process
    if status_process is not None and status_process.poll() is None:
        status_process.terminate()
        try:
            status_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            status_process.kill()
            status_process.wait(timeout=5)
    status_process = None
    if not status or status.lower() == "none":
        return
    cmd = [PYTHON, str(BUSYLIGHT_SCRIPT), status]
    log(f"Running: {' '.join(cmd)}")
    if status.lower() in {"off", "offline"}:
        subprocess.run(cmd, check=False, timeout=15)
    else:
        status_process = subprocess.Popen(cmd)


def shutdown(_signum: int | None = None, _frame: object | None = None) -> None:
    global running
    running = False


def main() -> int:
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    log("Meeting busylight monitor starting")
    debounce = Debounce(START_AFTER, END_AFTER)
    try:
        while running:
            mic, camera = mic_in_use(), camera_in_use()
            change = debounce.update(mic or camera, time.monotonic())
            if change is True:
                log(f"Meeting started (mic={mic} camera={camera})")
                set_status(START_STATUS)
            elif change is False:
                log("Meeting ended")
                set_status(END_STATUS)
            time.sleep(POLL_INTERVAL)
    finally:
        if debounce.active:
            set_status(END_STATUS)
        elif status_process is not None:
            set_status("none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
