import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
SAVE_TYPES = {
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".tif": "tiff",
    ".tiff": "tiff",
    ".bmp": "bmp",
    ".webp": "webp",
}
SAVE_OPTIONS = {"jpeg": {"quality": "95"}}
THUMBNAIL_SIZE = (160, 120)


@dataclass(frozen=True)
class Picture:
    path: Path
    width: int
    height: int
    thumbnail: GdkPixbuf.Pixbuf


def pictures_in(directory: Path) -> list[Path]:
    with os.scandir(directory) as entries:
        return sorted(
            (
                Path(entry.path)
                for entry in entries
                if Path(entry.name).suffix.lower() in EXTENSIONS and entry.is_file()
            ),
            key=lambda path: path.name.casefold(),
        )


def _rotated(pixbuf: GdkPixbuf.Pixbuf) -> bool:
    try:
        return int(pixbuf.get_option("orientation") or 1) in (5, 6, 7, 8)
    except ValueError:
        return False


def inspect(path: Path) -> Picture:
    """Return the displayed (EXIF-oriented) size and an oriented thumbnail."""
    info, width, height = GdkPixbuf.Pixbuf.get_file_info(str(path))
    if info is None:
        raise ValueError(f"Unrecognised image format: {path}")
    small = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), *THUMBNAIL_SIZE, True)
    if _rotated(small):
        width, height = height, width
    return Picture(path, width, height, small.apply_embedded_orientation())


def load_full(path: Path) -> GdkPixbuf.Pixbuf:
    return GdkPixbuf.Pixbuf.new_from_file(str(path)).apply_embedded_orientation()


def writable_types() -> set[str]:
    return {
        fmt.get_name() for fmt in GdkPixbuf.Pixbuf.get_formats() if fmt.is_writable()
    }


def target_name(source: Path, writable: set[str]) -> str:
    """Keep the source name, unless its format cannot be written: then use PNG."""
    kind = SAVE_TYPES.get(source.suffix.lower())
    return source.name if kind in writable else f"{source.stem}.png"


def numbered(target: Path) -> Path:
    for number in range(1, 10000):
        candidate = target.with_name(f"{target.stem}-{number}{target.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"No free name for {target}")


def save_crop(
    pixbuf: GdkPixbuf.Pixbuf, rect: tuple[int, int, int, int], target: Path
) -> None:
    """Save a region of ``pixbuf`` to ``target``, replacing it atomically."""
    kind = SAVE_TYPES.get(target.suffix.lower())
    if kind is None:
        raise ValueError(f"Cannot save pictures as {target.suffix}")
    x, y, w, h = rect
    crop = pixbuf.new_subpixbuf(x, y, w, h)
    options = SAVE_OPTIONS.get(kind, {})
    # A non-picture suffix keeps the slideshow watcher from seeing a partial file.
    descriptor, temp = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".part")
    os.close(descriptor)
    try:
        crop.savev(temp, kind, list(options), list(options.values()))
        os.chmod(temp, 0o644)
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
