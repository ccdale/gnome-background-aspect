import os
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")),
    reason="GTK integration test requires a graphical display",
)


def test_window_finds_and_crops_picture(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    from gi.repository import Gio, GLib
    from gnomebackground_aspect.app import AspectApplication, AspectWindow
    from gnomebackground_aspect.images import GdkPixbuf

    source = tmp_path / "Pictures/gnomebackground"
    source.mkdir(parents=True)
    picture = source / "sample.png"
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 400, 300)
    pixbuf.fill(0x55AAFFFF)
    pixbuf.savev(str(picture), "png", [], [])
    destination = tmp_path / "cropped"
    destination.mkdir()

    app = AspectApplication()
    app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
    assert app.register(None)
    window = AspectWindow(app)
    window.destination = destination
    window.present()
    context = GLib.MainContext.default()

    def wait_for(predicate) -> None:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            while context.pending():
                context.iteration(False)
            if predicate():
                return
            time.sleep(0.01)
        pytest.fail("Timed out waiting for GTK")

    try:
        wait_for(lambda: picture in window.children)
        window._open(picture)
        editor = window.editors[picture]
        wait_for(lambda: not editor.busy and editor.pixbuf is not None)
        editor.save.emit("clicked")
        wait_for(lambda: not editor.busy and (destination / picture.name).exists())
        cropped = GdkPixbuf.Pixbuf.new_from_file(str(destination / picture.name))
        assert (cropped.get_width(), cropped.get_height()) == (400, 225)
        assert window.children[picture].badge.get_visible()
    finally:
        window.close()
