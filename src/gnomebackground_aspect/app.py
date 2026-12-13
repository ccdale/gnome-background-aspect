import configparser
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango

from gnomebackground_aspect.config import Settings, load_settings
from gnomebackground_aspect.editor import EditorWindow, texture_for
from gnomebackground_aspect.geometry import is_off_ratio
from gnomebackground_aspect.images import Picture, inspect, pictures_in

LOG = logging.getLogger(__name__)


class AspectWindow(Gtk.ApplicationWindow):
    def __init__(self, application: Gtk.Application):
        super().__init__(application=application, title="Background Picture Cropper")
        self.set_default_size(900, 650)
        self.settings = Settings(Path.home() / "Pictures/gnomebackground")
        settings_error = None
        try:
            self.settings = load_settings(Path.home())
        except (OSError, ValueError, KeyError, configparser.Error) as error:
            settings_error = str(error)
        self.source = self.settings.slideshow_dir
        self.destination = self.settings.slideshow_dir
        self.generation = 0
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="inspect")
        self.children: dict[Path, Gtk.FlowBoxChild] = {}
        self.editors: dict[Path, EditorWindow] = {}
        self.counts = {"total": 0, "checked": 0, "off": 0, "failed": 0}
        self.connect("close-request", self._close)

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        self.set_child(box)

        self.source_label = Gtk.Label(
            xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE
        )
        self.destination_label = Gtk.Label(
            xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE
        )
        source_button = Gtk.Button(label="Choose source…")
        source_button.connect("clicked", lambda _: self._choose_directory(True))
        destination_button = Gtk.Button(label="Choose destination…")
        destination_button.connect("clicked", lambda _: self._choose_directory(False))
        rescan = Gtk.Button(
            icon_name="view-refresh-symbolic", tooltip_text="Rescan source"
        )
        rescan.connect("clicked", lambda _: self._scan())
        for button, label, extra in (
            (source_button, self.source_label, rescan),
            (destination_button, self.destination_label, None),
        ):
            row = Gtk.Box(spacing=8)
            row.append(button)
            row.append(label)
            if extra:
                row.append(extra)
            box.append(row)

        self.flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            activate_on_single_click=True,
            homogeneous=True,
            min_children_per_line=1,
            max_children_per_line=12,
            row_spacing=8,
            column_spacing=8,
            valign=Gtk.Align.START,
        )
        self.flow.set_sort_func(
            lambda a, b: (a.sort_key > b.sort_key) - (a.sort_key < b.sort_key)
        )
        self.flow.connect(
            "child-activated", lambda _flow, child: self._open(child.picture_path)
        )
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.flow)
        box.append(scroll)
        self.status = Gtk.Label(xalign=0, wrap=True)
        box.append(self.status)

        self._update_labels()
        if settings_error:
            self._alert("Could not read the slideshow configuration", settings_error)
        self._scan()

    def _alert(self, message: str, detail: str) -> None:
        Gtk.AlertDialog(message=message, detail=detail).show(self)

    def _update_labels(self) -> None:
        self.source_label.set_text(str(self.source))
        self.destination_label.set_text(str(self.destination))

    def _choose_directory(self, source: bool) -> None:
        dialog = Gtk.FileDialog(
            title="Choose source directory"
            if source
            else "Choose destination directory"
        )
        current = self.source if source else self.destination
        if current.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(current)))

        def selected(chooser: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                folder = chooser.select_folder_finish(result)
            except GLib.Error:
                return
            path = folder.get_path() if folder else None
            if path is None:
                self._alert("Cannot use directory", "Choose a local directory.")
            elif source:
                self.source = Path(path)
                self._update_labels()
                self._scan()
            else:
                self.destination = Path(path)
                self._update_labels()

        dialog.select_folder(self, None, selected)

    def _ratio_text(self) -> str:
        ratio = self.settings.ratio
        return f"{ratio.numerator}:{ratio.denominator} (±{self.settings.tolerance:.1%})"

    def _update_status(self) -> None:
        c = self.counts
        text = f"Checked {c['checked']} of {c['total']} picture(s); {c['off']} not {self._ratio_text()}."
        if c["failed"]:
            text += f" {c['failed']} could not be read."
        if c["off"]:
            text += " Click a picture to crop it."
        self.status.set_text(text)

    def _scan(self) -> None:
        self.generation += 1
        generation = self.generation
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="inspect")
        self.flow.remove_all()
        self.children.clear()
        try:
            paths = pictures_in(self.source)
        except OSError as error:
            self.counts = {"total": 0, "checked": 0, "off": 0, "failed": 0}
            self.status.set_text("Could not read the source directory.")
            self._alert("Could not read the source directory", str(error))
            return
        self.counts = {"total": len(paths), "checked": 0, "off": 0, "failed": 0}
        self._update_status()
        for path in paths:
            future = self.executor.submit(inspect, path)
            future.add_done_callback(
                lambda result, name=path, version=generation: GLib.idle_add(
                    self._inspected, result, name, version
                )
            )

    def _inspected(self, future, path: Path, generation: int) -> None:
        if generation != self.generation or future.cancelled():
            return
        self.counts["checked"] += 1
        try:
            picture: Picture = future.result()
        except (GLib.Error, OSError, ValueError) as error:
            LOG.warning("Could not read %s: %s", path, error)
            self.counts["failed"] += 1
        else:
            if is_off_ratio(
                picture.width,
                picture.height,
                self.settings.ratio,
                self.settings.tolerance,
            ):
                self.counts["off"] += 1
                self._add(picture)
        self._update_status()

    def _add(self, picture: Picture) -> None:
        image = Gtk.Image.new_from_paintable(texture_for(picture.thumbnail))
        image.set_pixel_size(128)
        name = Gtk.Label(
            label=picture.path.name,
            ellipsize=Pango.EllipsizeMode.MIDDLE,
            max_width_chars=20,
        )
        size = Gtk.Label(
            label=f"{picture.width}×{picture.height}  ({picture.width / picture.height:.2f})",
            css_classes=["dim-label", "caption"],
        )
        badge = Gtk.Label(
            label="✓ cropped", css_classes=["success", "caption"], visible=False
        )
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        content.set_size_request(160, 175)
        for widget in (image, name, size, badge):
            content.append(widget)
        child = Gtk.FlowBoxChild(child=content, tooltip_text=str(picture.path))
        child.picture_path = picture.path
        child.sort_key = picture.path.name.casefold()
        child.badge = badge
        self.children[picture.path] = child
        self.flow.append(child)

    def _open(self, path: Path) -> None:
        editor = self.editors.get(path)
        if editor is None:
            editor = EditorWindow(
                self, path, self.settings.ratio, lambda: self.destination, self._saved
            )
            editor.connect("destroy", lambda _: self.editors.pop(path, None))
            self.editors[path] = editor
        editor.present()

    def _saved(self, source: Path, target: Path, original_gone: bool) -> None:
        child = self.children.get(source)
        if child is None:
            return
        if original_gone:
            self.flow.remove(child)
            del self.children[source]
            self.counts["off"] -= 1
            self.counts["total"] -= 1
            self.counts["checked"] -= 1
            self._update_status()
        else:
            child.badge.set_visible(True)

    def _close(self, _window: Gtk.Window) -> bool:
        if any(
            editor.busy and editor.pixbuf is not None
            for editor in self.editors.values()
        ):
            self._alert(
                "Save in progress", "Wait for the save to finish before closing."
            )
            return True
        self.generation += 1
        self.executor.shutdown(wait=False, cancel_futures=True)
        for editor in list(self.editors.values()):
            editor.destroy()
        return False


class AspectApplication(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.ccdale.GnomebackgroundAspect")

    def do_activate(self) -> None:
        window = self.props.active_window or AspectWindow(self)
        window.present()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    AspectApplication().run(sys.argv)
