import logging
import math
import threading
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk

from gnomebackground_aspect import geometry
from gnomebackground_aspect.geometry import Rect, View
from gnomebackground_aspect.images import (
    load_full,
    numbered,
    save_crop,
    target_name,
    writable_types,
)

LOG = logging.getLogger(__name__)

HANDLE = 7  # half-size of a handle square, in widget pixels
MARGIN = 12
MIN_CROP_WIDTH = 64
DISPLAY_LIMIT = 4096  # longest side of the on-screen copy of very large pictures
CURSORS = {
    "nw": "nwse-resize",
    "se": "nwse-resize",
    "ne": "nesw-resize",
    "sw": "nesw-resize",
    "n": "ns-resize",
    "s": "ns-resize",
    "e": "ew-resize",
    "w": "ew-resize",
    "inside": "move",
}


def texture_for(pixbuf: GdkPixbuf.Pixbuf) -> Gdk.Texture:
    fmt = (
        Gdk.MemoryFormat.R8G8B8A8 if pixbuf.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
    )
    return Gdk.MemoryTexture.new(
        pixbuf.get_width(),
        pixbuf.get_height(),
        fmt,
        pixbuf.read_pixel_bytes(),
        pixbuf.get_rowstride(),
    )


class CropArea(Gtk.Widget):
    """Shows a picture with a movable, resizable, ratio-locked crop rectangle."""

    def __init__(self, ratio: Fraction, changed: Callable[[], None]):
        super().__init__(hexpand=True, vexpand=True, focusable=True)
        self.ratio = ratio
        self.changed = changed
        self.texture: Gdk.Texture | None = None
        self.size = (0, 0)
        self.rect: Rect | None = None
        self.mode: str | None = None
        self.start: Rect | None = None

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", lambda *_: setattr(self, "mode", None))
        self.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._motion)
        self.add_controller(motion)
        scroll = Gtk.EventControllerScroll(
            flags=Gtk.EventControllerScrollFlags.VERTICAL
        )
        scroll.connect("scroll", self._scroll)
        self.add_controller(scroll)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)

    def set_picture(self, texture: Gdk.Texture, width: int, height: int) -> None:
        self.texture = texture
        self.size = (width, height)
        self.reset()

    def reset(self) -> None:
        if self.texture is not None:
            self._set_rect(geometry.largest_centered(*self.size, self.ratio))

    def _set_rect(self, rect: Rect) -> None:
        self.rect = rect
        self.queue_draw()
        self.changed()

    def _min_width(self) -> float:
        return min(MIN_CROP_WIDTH, self.size[0], self.size[1] * float(self.ratio))

    def _view(self) -> View:
        return View.fit(*self.size, self.get_width(), self.get_height(), MARGIN)

    def do_measure(
        self, orientation: Gtk.Orientation, for_size: int
    ) -> tuple[int, int, int, int]:
        minimum, natural = (
            (200, 800) if orientation == Gtk.Orientation.HORIZONTAL else (150, 600)
        )
        return minimum, natural, -1, -1

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if self.texture is None or self.rect is None:
            return
        view = self._view()
        ix, iy = view.to_widget(0, 0)
        iw, ih = self.size[0] * view.scale, self.size[1] * view.scale
        snapshot.append_scaled_texture(
            self.texture,
            Gsk.ScalingFilter.TRILINEAR,
            Graphene.Rect().init(ix, iy, iw, ih),
        )
        cr = snapshot.append_cairo(
            Graphene.Rect().init(0, 0, self.get_width(), self.get_height())
        )
        x, y = view.to_widget(self.rect.x, self.rect.y)
        w, h = self.rect.w * view.scale, self.rect.h * view.scale

        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)  # darken everything outside the crop
        cr.rectangle(ix, iy, iw, ih)
        cr.rectangle(x, y, w, h)
        cr.set_source_rgba(0, 0, 0, 0.55)
        cr.fill()

        cr.set_line_width(1)
        cr.set_source_rgba(1, 1, 1, 0.35)
        for third in (1, 2):
            cr.move_to(x + w * third / 3, y)
            cr.line_to(x + w * third / 3, y + h)
            cr.move_to(x, y + h * third / 3)
            cr.line_to(x + w, y + h * third / 3)
        cr.stroke()

        cr.rectangle(x - 0.5, y - 0.5, w + 1, h + 1)
        cr.set_source_rgba(0, 0, 0, 0.8)
        cr.set_line_width(3)
        cr.stroke_preserve()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(1.5)
        cr.stroke()

        for hx, hy in geometry.handle_points(self.rect).values():
            px, py = view.to_widget(hx, hy)
            cr.rectangle(px - HANDLE, py - HANDLE, 2 * HANDLE, 2 * HANDLE)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgb(0.1, 0.1, 0.1)
            cr.set_line_width(1)
            cr.stroke()

    def _hit(self, x: float, y: float) -> str | None:
        if self.rect is None:
            return None
        view = self._view()
        return geometry.hit_test(
            self.rect, *view.to_image(x, y), (HANDLE + 2) / view.scale
        )

    def _motion(self, _controller, x: float, y: float) -> None:
        if self.mode is None:
            self.set_cursor_from_name(CURSORS.get(self._hit(x, y)))

    def _drag_begin(self, gesture: Gtk.GestureDrag, x: float, y: float) -> None:
        self.grab_focus()
        self.mode = self._hit(x, y)
        self.start = self.rect
        if self.mode is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)

    def _drag_update(self, _gesture, dx: float, dy: float) -> None:
        if self.mode is None or self.start is None:
            return
        scale = self._view().scale
        dx, dy = dx / scale, dy / scale
        if self.mode == "inside":
            self._set_rect(geometry.move(self.start, dx, dy, *self.size))
        else:
            self._set_rect(
                geometry.resize(
                    self.start,
                    self.mode,
                    dx,
                    dy,
                    *self.size,
                    self.ratio,
                    self._min_width(),
                )
            )

    def _scale(self, factor: float) -> None:
        if self.rect is not None:
            self._set_rect(
                geometry.scale_about_centre(
                    self.rect, factor, *self.size, self.ratio, self._min_width()
                )
            )

    def _scroll(self, _controller, _dx: float, dy: float) -> bool:
        self._scale(math.pow(1.05, -dy))
        return True

    def _key(
        self, _controller, keyval: int, _code: int, state: Gdk.ModifierType
    ) -> bool:
        if self.rect is None:
            return False
        step = 10 if state & Gdk.ModifierType.SHIFT_MASK else 1
        moves = {
            Gdk.KEY_Left: (-step, 0),
            Gdk.KEY_Right: (step, 0),
            Gdk.KEY_Up: (0, -step),
            Gdk.KEY_Down: (0, step),
        }
        if keyval in moves:
            self._set_rect(geometry.move(self.rect, *moves[keyval], *self.size))
        elif keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            self._scale(1.05)
        elif keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self._scale(1 / 1.05)
        else:
            return False
        return True


class EditorWindow(Gtk.Window):
    def __init__(
        self,
        parent: Gtk.Window,
        path: Path,
        ratio: Fraction,
        destination: Callable[[], Path],
        saved: Callable[[Path, Path, bool], None],
    ):
        super().__init__(
            transient_for=parent,
            title=path.name,
            default_width=1000,
            default_height=750,
        )
        self.path = path
        self.ratio = ratio
        self.destination = destination
        self.saved = saved
        self.pixbuf: GdkPixbuf.Pixbuf | None = None
        self.busy = False
        self.original_gone = False
        self.connect("close-request", self._close)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_child(box)
        self.area = CropArea(ratio, self._update_info)
        box.append(self.area)

        bar = Gtk.Box(
            spacing=8, margin_top=8, margin_bottom=8, margin_start=12, margin_end=12
        )
        self.info = Gtk.Label(xalign=0, label="Loading…")
        self.warning = Gtk.Label(xalign=0, hexpand=True, css_classes=["warning"])
        self.trash = Gtk.CheckButton(label="Move original to trash after saving")
        self.reset = Gtk.Button(label="Reset")
        self.reset.connect("clicked", lambda _: self.area.reset())
        self.save = Gtk.Button(label="Save crop", css_classes=["suggested-action"])
        self.save.connect("clicked", lambda _: self._save())
        for widget in (self.info, self.warning, self.trash, self.reset, self.save):
            bar.append(widget)
        box.append(bar)
        self.status = Gtk.Label(
            xalign=0, wrap=True, margin_start=12, margin_end=12, margin_bottom=8
        )
        box.append(self.status)

        shortcuts = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        shortcuts.add_shortcut(
            Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string("<Control>s"),
                Gtk.CallbackAction.new(lambda *_: self._save() or True),
            )
        )
        shortcuts.add_shortcut(
            Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string("Escape"),
                Gtk.CallbackAction.new(lambda *_: self.close() or True),
            )
        )
        self.add_controller(shortcuts)

        self._set_busy(True)
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        try:
            pixbuf = load_full(self.path)
            width, height = pixbuf.get_width(), pixbuf.get_height()
            shown = pixbuf
            if max(width, height) > DISPLAY_LIMIT:
                factor = DISPLAY_LIMIT / max(width, height)
                shown = pixbuf.scale_simple(
                    max(1, round(width * factor)),
                    max(1, round(height * factor)),
                    GdkPixbuf.InterpType.BILINEAR,
                )
            GLib.idle_add(self._loaded, pixbuf, shown)
        except (GLib.Error, OSError) as error:
            GLib.idle_add(self._failed, str(error))

    def _loaded(self, pixbuf: GdkPixbuf.Pixbuf, shown: GdkPixbuf.Pixbuf) -> None:
        self.pixbuf = pixbuf
        self.area.set_picture(
            texture_for(shown), pixbuf.get_width(), pixbuf.get_height()
        )
        self._set_busy(False)
        self.area.grab_focus()
        self.status.set_text(
            "Drag the rectangle or its handles. Arrows nudge (Shift ×10), "
            "scroll or +/− resize, Ctrl+S saves."
        )

    def _failed(self, message: str) -> None:
        self.info.set_text("Could not load the picture.")
        self.status.set_text(message)
        self.reset.set_sensitive(False)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        ready = not busy and self.pixbuf is not None
        self.save.set_sensitive(ready)
        self.reset.set_sensitive(ready)
        self.trash.set_sensitive(ready and not self.original_gone)

    def _monitor_size(self) -> tuple[int, int] | None:
        display = self.get_display()
        surface = self.get_surface()
        monitor = display.get_monitor_at_surface(surface) if surface else None
        if monitor is None:
            monitors = display.get_monitors()
            monitor = monitors.get_item(0) if monitors.get_n_items() else None
        if monitor is None:
            return None
        geo, scale = monitor.get_geometry(), monitor.get_scale()
        return round(geo.width * scale), round(geo.height * scale)

    def _crop(self) -> tuple[int, int, int, int]:
        return geometry.pixel_rect(self.area.rect, *self.area.size, self.ratio)

    def _update_info(self) -> None:
        _x, _y, w, h = self._crop()
        self.info.set_text(f"Crop {w}×{h} of {self.area.size[0]}×{self.area.size[1]}")
        monitor = self._monitor_size()
        if monitor and (w < monitor[0] or h < monitor[1]):
            self.warning.set_text(
                f"Smaller than the {monitor[0]}×{monitor[1]} screen: it will be enlarged."
            )
        else:
            self.warning.set_text("")

    def _alert(self, message: str, detail: str) -> None:
        Gtk.AlertDialog(message=message, detail=detail).show(self)

    def _save(self) -> None:
        if self.busy or self.pixbuf is None:
            return
        directory = self.destination()
        if not directory.is_dir():
            self._alert(
                "Destination unavailable", f"Choose an existing directory: {directory}"
            )
            return
        target = directory / target_name(self.path, writable_types())
        if not target.exists():
            self._write(target)
            return
        dialog = Gtk.AlertDialog(
            message="A picture with this name already exists",
            detail=str(target),
            buttons=["Skip", "Save as new name", "Replace"],
            cancel_button=0,
            default_button=1,
        )

        def answered(source: Gtk.AlertDialog, result: Gio.AsyncResult) -> None:
            try:
                choice = source.choose_finish(result)
            except GLib.Error:
                choice = 0
            if choice == 1:
                self._write(numbered(target))
            elif choice == 2:
                self._write(target)
            else:
                self.status.set_text("Skipped.")

        dialog.choose(self, None, answered)

    def _write(self, target: Path) -> None:
        in_place = target.resolve() == self.path.resolve()
        trash = self.trash.get_active() and not in_place
        crop = self._crop()
        self._set_busy(True)
        self.status.set_text(f"Saving {target}…")

        def work() -> None:
            try:
                save_crop(self.pixbuf, crop, target)
            except (GLib.Error, OSError, ValueError) as error:
                GLib.idle_add(
                    self._written, target, False, f"Could not save {target}: {error}"
                )
                return
            if trash:
                try:
                    Gio.File.new_for_path(str(self.path)).trash(None)
                except GLib.Error as error:
                    GLib.idle_add(
                        self._written,
                        target,
                        False,
                        f"Saved {target}, but could not trash the original: {error}",
                    )
                    return
            GLib.idle_add(self._written, target, trash or in_place, None)

        threading.Thread(target=work, daemon=True).start()

    def _written(self, target: Path, original_gone: bool, error: str | None) -> None:
        self._set_busy(False)
        if error:
            LOG.warning("%s", error)
            self.status.set_text(error)
            self._alert("Save failed", error)
            if not error.startswith("Saved"):
                return
        else:
            self.status.set_text(
                f"Saved {target.name} in {target.parent}"
                + (
                    " and moved the original to the trash."
                    if original_gone and target.resolve() != self.path.resolve()
                    else "."
                )
            )
        if original_gone:
            self.original_gone = True
            self.trash.set_active(False)
            self.trash.set_sensitive(False)
        self.saved(self.path, target, original_gone)

    def _close(self, _window: Gtk.Window) -> bool:
        if self.busy and self.pixbuf is not None:
            self.status.set_text("Wait for the save to finish before closing.")
            return True
        return False
