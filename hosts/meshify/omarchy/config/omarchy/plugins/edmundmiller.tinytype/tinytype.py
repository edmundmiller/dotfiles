"""Bridge focused AT-SPI entries to TinyType's private JSON-lines worker."""

import json
import re
import signal
import subprocess
from pathlib import Path

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib

from feedback import Feedback


def snapshot(field):
    field.clear_cache()
    state = field.get_state_set()
    if field.get_role() not in (Atspi.Role.ENTRY, Atspi.Role.TEXT) or not all(
        state.contains(flag)
        for flag in (
            Atspi.StateType.FOCUSED,
            Atspi.StateType.SHOWING,
            Atspi.StateType.EDITABLE,
            Atspi.StateType.SINGLE_LINE,
            Atspi.StateType.SENSITIVE,
        )
    ):
        return None
    if not field.is_editable_text() or not field.is_text():
        return None
    if Atspi.Text.get_n_selections(field) or field.get_character_count() > 1024:
        return None
    caret = field.get_caret_offset()
    text = Atspi.Text.get_text(field, 0, -1)
    return text if caret == len(text) and "\n" not in text else None


def replace(field, before, after):
    # Never split a correction into delete and insert: insert can fail.
    if snapshot(field) != before or not field.set_text_contents(after):
        return False
    if Atspi.Text.get_text(field, 0, -1) != after:
        return False
    return field.set_caret_offset(len(after))


def units(text):
    return len(text.encode("utf-16-le")) // 2


class Typing:
    def __init__(self, worker):
        self.worker = worker
        self.feedback = Feedback()
        self.field = self.previous = self.undo = None
        self.pending = 0

    def request(self, **data):
        self.worker.stdin.write(json.dumps(data) + "\n")
        self.worker.stdin.flush()
        return json.loads(self.worker.stdout.readline())

    def focus(self, event):
        if not event.detail1 and event.source != self.field:
            return
        self.feedback.hide()
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        self.undo = self.previous = None
        self.field = event.source if event.detail1 else None
        if self.field:
            self.poll()

    def poll(self):
        if self.field is None:
            return True
        try:
            text = snapshot(self.field)
        except GLib.Error:
            self.field = text = None
        old, self.previous = self.previous, text
        if old == text:
            self.feedback.check_position()
            return True
        self.feedback.hide()
        self.undo = None
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        if old is not None and text and text.startswith(old) and units(text[len(old):]) <= 32:
            if not text[-1].isalpha():
                self.pending = GLib.timeout_add(900, self.correct, self.field, text)
        return True

    def correct(self, field, text):
        self.pending = 0
        if field != self.field or self.previous != text:
            return
        words = list(re.finditer(r"[A-Za-z']+", text))[-4:]
        if not words:
            return
        start = words[0].start()
        result = self.request(op="check", text=text, range=[units(text[:start]), units(text)])
        for fix in reversed(result.get("fixes", [])):
            # AT-SPI has no reliable maximum length. A longer value can truncate the tail.
            if len(fix["replacement"]) > len(fix["original"]):
                continue
            for word in words:
                if units(text[:word.start()]) != fix["from"] or word.group() != fix["original"]:
                    continue
                after = text[:word.start()] + fix["replacement"] + text[word.end():]
                try:
                    if replace(field, text, after):
                        self.previous = after
                        self.undo = (after, text, word.start(), word.group(), fix["replacement"])
                        self.feedback.show(field, word.start(), word.group(), fix["replacement"])
                except GLib.Error:
                    self.undo = None
                return

    def revert(self):
        if self.undo:
            after, before, start, word, replacement = self.undo
            self.undo = None
            try:
                if replace(self.field, after, before):
                    self.previous = before
                    self.request(op="ignore", word=word)
                    self.feedback.show(self.field, start, replacement, word, undone=True)
            except GLib.Error:
                pass  # The app closed or withdrew the editable interface.
        return True


def main():
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    engine = Path.home() / ".local/share/tinytype"
    with subprocess.Popen(
        ["node", "tinyfix-worker.mjs", ".models"], cwd=engine,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as worker:
        if not json.loads(worker.stdout.readline()).get("ready"):
            raise SystemExit("TinyType engine unavailable")
        Atspi.init()
        typing = Typing(worker)
        listener = Atspi.EventListener.new(typing.focus)
        listener.register("object:state-changed:focused")
        GLib.timeout_add(250, typing.poll)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, typing.revert)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, worker.pid, lambda *_: Atspi.event_quit())
        Atspi.event_main()
        raise SystemExit("TinyType engine stopped")


if __name__ == "__main__":
    main()
