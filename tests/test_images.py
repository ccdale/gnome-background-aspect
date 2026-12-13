import os
import struct
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

from gnomebackground_aspect.images import (
    inspect,
    load_full,
    numbered,
    pictures_in,
    save_crop,
    target_name,
)


def make_picture(
    path: Path, width: int, height: int, kind: str = "png"
) -> GdkPixbuf.Pixbuf:
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    pixbuf.fill(0x204080FF)
    pixbuf.savev(str(path), kind, [], [])
    return pixbuf


def add_orientation(jpeg: Path, orientation: int) -> None:
    tiff = b"MM\x00\x2a" + struct.pack(">I", 8) + struct.pack(">H", 1)
    tiff += struct.pack(">HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack(">I", 0)
    payload = b"Exif\x00\x00" + tiff
    data = jpeg.read_bytes()
    jpeg.write_bytes(
        data[:2]
        + b"\xff\xe1"
        + struct.pack(">H", len(payload) + 2)
        + payload
        + data[2:]
    )


def test_pictures_in_filters_and_sorts(tmp_path: Path) -> None:
    for name in ("b.JPG", "a.png", "notes.txt"):
        (tmp_path / name).touch()
    (tmp_path / "dir.png").mkdir()
    assert [path.name for path in pictures_in(tmp_path)] == ["a.png", "b.JPG"]


def test_inspect_reports_oriented_size(tmp_path: Path) -> None:
    path = tmp_path / "photo.jpg"
    make_picture(path, 400, 200, "jpeg")
    assert (inspect(path).width, inspect(path).height) == (400, 200)
    add_orientation(path, 6)
    picture = inspect(path)
    assert (picture.width, picture.height) == (200, 400)
    assert picture.thumbnail.get_height() > picture.thumbnail.get_width()
    assert (load_full(path).get_width(), load_full(path).get_height()) == (200, 400)


def test_save_crop_writes_region_atomically(tmp_path: Path) -> None:
    source = make_picture(tmp_path / "src.png", 300, 200)
    target = tmp_path / "out.jpg"
    target.write_bytes(b"old")
    save_crop(source, (10, 20, 160, 120), target)
    saved = GdkPixbuf.Pixbuf.new_from_file(str(target))
    assert (saved.get_width(), saved.get_height()) == (160, 120)
    assert sorted(os.listdir(tmp_path)) == ["out.jpg", "src.png"]


def test_target_name_and_numbering(tmp_path: Path) -> None:
    assert target_name(Path("a.JPG"), {"jpeg", "png"}) == "a.JPG"
    assert target_name(Path("anim.gif"), {"jpeg", "png"}) == "anim.png"
    (tmp_path / "a.jpg").touch()
    (tmp_path / "a-1.jpg").touch()
    assert numbered(tmp_path / "a.jpg") == tmp_path / "a-2.jpg"
