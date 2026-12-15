#!/usr/bin/env python3
"""Stream Deck Neo panel: dark until an agent, Slack or the mic needs you.

Keys (4x2): agents blocked, agents done, Slack, mic | busy light, Rex, -, -.
Touch keys: left dims the deck, right is unused. The info bar shows the time and
agent counts. Run with --preview DIR to render PNGs without a deck.
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REX = os.environ.get("STREAMDECK_REX", "rex")
BUSYLIGHT = os.environ.get("STREAMDECK_BUSYLIGHT", "")  # "python script" command prefix
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "streamdeck-neo"
RANK = {"blocked": 3, "working": 2, "done": 1}
AMBER, GREEN, RED, DIM, BG = (255, 170, 40), (90, 200, 120), (230, 60, 60), (70, 70, 78), (0, 0, 0)


# --- Pure state logic (tested in tests/test_streamdeck_neo.py) -------------


def apply_event(statuses, event, sessions=None):
    """Fold one rex events --all --json object into {block_id: {record_id: (state, updated_at)}}."""
    inner = (event.get("payload") or {}).get("event") or {}
    if sessions is not None and inner.get("type") == "block_event":
        sessions[(inner.get("payload") or {}).get("block_id")] = event["payload"].get("session_id")
    if inner.get("type") != "block_event":
        return
    p = inner.get("payload") or {}
    block, name, body = p.get("block_id"), p.get("name"), p.get("payload") or {}
    if name == "program_status_changed":
        rec = body.get("record") or {}
        statuses.setdefault(block, {})[body.get("id", "")] = (rec.get("state"), rec.get("updated_at", ""))
    elif name == "program_status_removed":
        recs = statuses.get(block, {})
        for rid in body.get("ids") or []:
            recs.pop(rid, None)
        if not recs:
            statuses.pop(block, None)


def summarize(statuses):
    """Count blocks by their most urgent state; list blocked/done blocks oldest first."""
    by_state = {"blocked": [], "done": []}
    for block, recs in statuses.items():
        live = [(RANK.get(s, 0), s, t) for s, t in recs.values() if s in RANK]
        if not live:
            continue
        _, state, _ = max(live)
        if state in by_state:
            oldest = min(t for _, s, t in live if s == state)
            by_state[state].append((oldest, block))
    return {k: [b for _, b in sorted(v)] for k, v in by_state.items()}


def parse_badge(lsappinfo_output):
    """Dock badge text from lsappinfo -only StatusLabel; '' when there is none.

    shortcut: format taken from lsappinfo docs, never seen live (no app had a
    badge when this was written); check it against a real Slack badge.
    """
    marker = '"label"="'
    i = lsappinfo_output.find(marker)
    if i < 0:
        return ""
    return lsappinfo_output[i + len(marker):].split('"', 1)[0]


# --- Sources ---------------------------------------------------------------


def run(*argv, timeout=5):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"streamdeck-neo: {argv[0]}: {e}", file=sys.stderr, flush=True)
        return ""
    if p.returncode:
        print(f"streamdeck-neo: {' '.join(argv)}: exit {p.returncode}: {p.stderr.strip()}", file=sys.stderr, flush=True)
    return p.stdout


def rex_json(*args):
    out = run(REX, "--autostart=false", "api", "call", *args)
    try:
        return json.loads(out) if out else {}
    except json.JSONDecodeError:
        return {}


def rex_snapshot(sessions):
    """Current program statuses of every terminal block in every session."""
    statuses = {}
    for s in rex_json("session.list").get("sessions", []):
        sid = s["session_id"]
        for b in rex_json("-s", sid, "session.list_blocks").get("blocks", []):
            if b.get("creator_name") != "com.superlogical.terminal":
                continue
            sessions[b["block_id"]] = sid
            recs = rex_json("-s", sid, "com.superlogical.terminal.program_status", json.dumps({"block_id": b["block_id"]}))
            for r in recs.get("records", []):
                statuses.setdefault(b["block_id"], {})[r.get("id", "")] = (r.get("state"), r.get("updated_at", ""))
    return statuses


class Agents:
    def __init__(self):
        self.lock = threading.Lock()
        self.statuses = {}
        self.sessions = {}  # block_id -> session_id, for rex focus -s
        threading.Thread(target=self._follow, daemon=True).start()

    def _follow(self):
        while True:
            proc = subprocess.Popen([REX, "--autostart=false", "events", "--all", "--json"], stdout=subprocess.PIPE, text=True)
            sessions = {}
            snap = rex_snapshot(sessions)  # after subscribing, so no change falls between
            with self.lock:
                self.statuses, self.sessions = snap, sessions
            for line in proc.stdout:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                with self.lock:
                    apply_event(self.statuses, event, self.sessions)
            proc.wait()
            time.sleep(5)  # Rex server restarted or quit; resubscribe

    def summary(self):
        with self.lock:
            return summarize(self.statuses)

    def focus(self, block):
        with self.lock:
            sid = self.sessions.get(block)
        run(REX, "--autostart=false", "focus", *(["-s", sid] if sid else []), block)
        run("/usr/bin/open", "-a", "Rex")


def mic_volume():
    out = run("/usr/bin/osascript", "-e", "input volume of (get volume settings)").strip()
    return int(out) if out.isdigit() else None


def toggle_mic():
    saved = STATE_DIR / "mic-volume"
    vol = mic_volume()
    if vol is None:
        return
    if vol > 0:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        saved.write_text(str(vol))
        target = 0
    else:
        target = int(saved.read_text()) if saved.exists() else 50
    run("/usr/bin/osascript", "-e", f"set volume input volume {target}")


def slack_badge():
    return parse_badge(run("/usr/bin/lsappinfo", "info", "-only", "StatusLabel", "Slack"))


# --- Rendering -------------------------------------------------------------


def font(size):
    return ImageFont.load_default(size=size)


def key_image(label, value="", color=DIM):
    img = Image.new("RGB", (96, 96), BG)
    d = ImageDraw.Draw(img)
    if value:
        d.text((48, 42), value, font=font(44), fill=color, anchor="mm")
        d.text((48, 82), label, font=font(14), fill=color, anchor="mm")
    else:
        d.text((48, 48), label, font=font(16), fill=color, anchor="mm")
    return img


def screen_image(state):
    img = Image.new("RGB", (248, 58), BG)
    d = ImageDraw.Draw(img)
    d.text((8, 29), time.strftime("%H:%M"), font=font(30), fill=(160, 160, 170), anchor="lm")
    parts = []
    if state["blocked"]:
        parts.append((f"{len(state['blocked'])} blocked", AMBER))
    if state["done"]:
        parts.append((f"{len(state['done'])} done", GREEN))
    if state["muted"]:
        parts.append(("MUTED", RED))
    y = 29 - 9 * (len(parts) - 1)
    for text, color in parts:
        d.text((240, y), text, font=font(16), fill=color, anchor="rm")
        y += 18
    return img


def render(state):
    """Eight key images and the info bar for one state snapshot."""
    blocked, done = len(state["blocked"]), len(state["done"])
    keys = [
        key_image("BLOCKED", str(blocked), AMBER) if blocked else key_image("agents"),
        key_image("DONE", str(done), GREEN) if done else key_image("done"),
        key_image("SLACK", state["slack"], (120, 170, 255)) if state["slack"] else key_image("slack"),
        key_image("MUTED", "", RED) if state["muted"] else key_image("mic"),
        key_image("BUSY", "", RED) if state["busy"] else key_image("busy"),
        key_image("rex"),
        key_image(""),
        key_image(""),
    ]
    return keys, screen_image(state)


# --- Device loop -----------------------------------------------------------


class Panel:
    def __init__(self, agents):
        self.agents = agents
        self.busy_proc = None
        self.dim = False
        self.done_i = 0

    def state(self):
        s = self.agents.summary()
        vol = mic_volume()
        return {
            **s,
            "slack": slack_badge(),
            "muted": vol == 0,
            "busy": self.busy_proc is not None and self.busy_proc.poll() is None,
        }

    def press(self, deck, key):
        s = self.agents.summary()
        if key == 0 and s["blocked"]:
            self.agents.focus(s["blocked"][0])
        elif key == 1 and s["done"]:
            self.done_i = (self.done_i + 1) % len(s["done"])
            self.agents.focus(s["done"][self.done_i])
        elif key == 2:
            run("/usr/bin/open", "-a", "Slack")
        elif key == 3:
            toggle_mic()
        elif key == 4 and BUSYLIGHT:
            self.toggle_busy()
        elif key == 5:
            run("/usr/bin/open", "-a", "Rex")
        elif key == 8:
            self.dim = not self.dim
            deck.set_brightness(15 if self.dim else 60)

    def toggle_busy(self):
        cmd = BUSYLIGHT.split()
        if self.busy_proc and self.busy_proc.poll() is None:
            self.busy_proc.terminate()
            self.busy_proc.wait(timeout=5)
            self.busy_proc = None
            run(*cmd, "offline")
        else:
            # busylight-status.py keeps lit states alive; it must outlive this call.
            self.busy_proc = subprocess.Popen([*cmd, "busy"], stdout=subprocess.DEVNULL)

    def drive(self, deck):
        from StreamDeck.ImageHelpers import PILHelper

        deck.open()
        deck.reset()
        deck.set_brightness(60)
        deck.set_key_callback(lambda d, k, down: down and self.press(d, k))
        shown = None
        try:
            while deck.connected():
                keys, screen = render(self.state())
                frame = [k.tobytes() for k in keys] + [screen.tobytes()]
                if frame != shown:
                    with deck:
                        for i, img in enumerate(keys):
                            deck.set_key_image(i, PILHelper.to_native_key_format(deck, img))
                        deck.set_screen_image(PILHelper.to_native_screen_format(deck, screen))
                    shown = frame
                time.sleep(2)  # each tick spawns osascript and lsappinfo
        finally:
            try:
                deck.reset()
                deck.close()
            except Exception:
                pass


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--preview":
        out = Path(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        for name, st in {
            "quiet": {"blocked": [], "done": [], "slack": "", "muted": False, "busy": False},
            "busy": {"blocked": ["a", "b"], "done": ["c"], "slack": "3", "muted": True, "busy": True},
        }.items():
            keys, screen = render(st)
            sheet = Image.new("RGB", (4 * 104 + 8, 2 * 104 + 74), (30, 30, 34))
            for i, k in enumerate(keys):
                sheet.paste(k, (8 + (i % 4) * 104, 8 + (i // 4) * 104))
            sheet.paste(screen, ((sheet.width - 248) // 2, 2 * 104 + 10))
            sheet.save(out / f"{name}.png")
        return

    from StreamDeck.DeviceManager import DeviceManager

    panel = Panel(Agents())
    warned = False
    while True:
        try:
            decks = [d for d in DeviceManager().enumerate() if d.deck_type() == "Stream Deck Neo"]
            if decks:
                warned = False
                panel.drive(decks[0])
        except Exception as e:  # unplugged, or another app (Elgato) holds the device
            if not warned:
                print(f"streamdeck-neo: {e}", file=sys.stderr, flush=True)
                warned = True
        time.sleep(5)


if __name__ == "__main__":
    main()
