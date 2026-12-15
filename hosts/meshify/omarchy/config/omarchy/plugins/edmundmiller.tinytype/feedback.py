"""A temporary, input-transparent Wayland surface for the verified edit."""

import json
import re
import subprocess
import tomllib
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Atspi, Gdk, GLib, Gtk, GtkLayerShell as Layer, Pango


def palette():
    # Omarchy swaps the theme directory on change. Read it for each new chip.
    path = Path.home() / ".local/state/omarchy/current/theme/colors.toml"
    try:
        colors = tomllib.loads(path.read_text())
    except (OSError, ValueError):
        colors = {}

    def color(key, fallback):
        value = str(colors.get(key, ""))
        return value if re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback

    bg = color("background", "#1e1e1e")
    fg = color("foreground", "#eeeeee")
    accent = color("accent", "#7aa2f7")

    # Light themes use their ink as the dark surface.
    def brightness(hex_color):
        r, g, b = bytes.fromhex(hex_color[1:])
        return .299 * r + .587 * g + .114 * b

    if brightness(bg) > brightness(fg):
        bg, fg = fg, bg
    if brightness(fg) - brightness(bg) < 100:
        bg, fg = "#1e1e1e", "#eeeeee"
    return bg, fg, accent


def position(field, start, end):
    # GTK on Wayland reports window-local coordinates even for SCREEN requests.
    # Only translate them when the compositor and accessibility tree agree.
    try:
        active = json.loads(subprocess.check_output(
            ["hyprctl", "-j", "activewindow"], timeout=0.15, stderr=subprocess.DEVNULL
        ))
        if active.get("pid") != field.get_process_id() or active.get("xwayland"):
            return None
        x, y = active["at"]
        width, height = active["size"]
        mode = Atspi.CoordType.WINDOW
        first = field.get_character_extents(start, mode)
        last = field.get_character_extents(end - 1, mode)
        box = field.get_extents(mode)
        right = last.x + last.width
        bottom = first.y + first.height
        if (first.y != last.y or first.height != last.height or first.height <= 0
                or not 0 <= box.x <= first.x < right <= box.x + box.width <= width
                or not 0 <= box.y <= first.y < bottom <= box.y + box.height <= height):
            return None
        return x + first.x, y + first.y, right - first.x, first.height
    except (GLib.Error, OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None


class Feedback:
    def __init__(self):
        self.window = None
        self.check = None

    def hide(self):
        if self.window:
            self.window.destroy()
            self.window = self.check = None

    def check_position(self):
        if self.check and not self.check():
            self.hide()

    def show(self, field, start, original, replacement, undone=False):
        self.hide()
        if not Layer.is_supported():
            return
        end = start + len(replacement)
        bounds = position(field, start, end)
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_point(*bounds[:2]) if bounds else display.get_monitor(0)
        screen = monitor.get_geometry()
        if bounds:
            x, y, w, h = bounds
            x -= screen.x
            y -= screen.y
            if x < 0 or y < 0 or x + w > screen.width or y + h > screen.height:
                bounds = None
        if bounds:
            self.check = lambda: position(field, start, end) == bounds

        win = self.window = Gtk.Window()
        win.set_visual(win.get_screen().get_rgba_visual())
        win.set_accept_focus(False)
        win.set_name("tinytype")
        Layer.init_for_window(win)
        Layer.set_namespace(win, "tinytype")
        Layer.set_monitor(win, monitor)
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.NONE)
        Layer.set_exclusive_zone(win, -1)

        # GTK resets the input region while sizing the layer surface.
        def pass_clicks(widget, *_):
            if widget.get_realized():
                widget.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

        win.connect_after("size-allocate", pass_clicks)
        win.connect_after("map", pass_clicks)
        canvas = Gtk.Fixed()
        win.add(canvas)
        label = Gtk.Label()
        label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        arrow = "↶" if undone else "→"
        label.set_markup(
            f'<span alpha="78%">{GLib.markup_escape_text(original)}  {arrow}  </span>'
            f'<span weight="semibold">{GLib.markup_escape_text(replacement)}</span>'
        )
        label.set_name("chip")
        settings = Gtk.Settings.get_default()
        contrast = "highcontrast" in settings.get_property("gtk-theme-name").lower()
        bg, fg, accent = palette()
        style = f"@define-color chip_bg {bg}; @define-color ink {fg}; @define-color mark {accent};\n".encode()
        style += b"""
            #tinytype { background: transparent; }
            #chip { background: @chip_bg; color: @ink;
                    border: 1px solid alpha(@ink, .2); border-radius: 10px;
                    padding: 0 13px; font: 13px Sans; box-shadow: 0 2px 6px rgba(0,0,0,.24); }
            #word { background: alpha(@mark, .12); border-radius: 2px;
                    border-bottom: 2px solid @mark; }
        """
        if contrast:
            # The underlying app can be dark even when GTK uses a light theme.
            style += b"#word { border-color: black; box-shadow: inset 0 -1px white; }"
        css = Gtk.CssProvider()
        css.load_from_data(style)
        for widget in (win, label):
            widget.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        label.show()
        width = min(label.get_preferred_width().natural_width, screen.width - 24)
        label.set_size_request(width, 34)
        left, top = (screen.width - width) // 2, screen.height - 70
        if bounds:
            left = max(12, min(x, screen.width - width - 12))
            top = y + h + 7 if y + h + 53 <= screen.height else y - 41
        ox = min(left - 6, x) if bounds else left - 6
        oy = min(top - 6, y) if bounds else top - 6
        for edge, margin in ((Layer.Edge.LEFT, ox), (Layer.Edge.TOP, oy)):
            Layer.set_anchor(win, edge, True)
            Layer.set_margin(win, edge, margin)
        canvas.set_size_request(left - ox + width + 6, top - oy + 42)
        canvas.put(label, left - ox, top - oy)
        if bounds:
            mark = Gtk.EventBox()
            mark.set_name("word")
            mark.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            mark.set_size_request(w, h)
            canvas.put(mark, x - ox, y - oy)

        animate = settings.get_property("gtk-enable-animations")
        then = GLib.get_monotonic_time()

        def tick(widget, clock):
            ms = (clock.get_frame_time() - then) / 1000
            if ms >= (4180 if animate else 4000):
                self.hide()
                return False
            if animate:
                widget.set_opacity(max(0, min(1, ms / 120, (4180 - ms) / 180)))
            return True

        canvas.add_tick_callback(tick)
        win.show_all()
