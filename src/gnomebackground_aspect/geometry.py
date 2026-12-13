from dataclasses import dataclass
from fractions import Fraction

CORNERS = {"nw": (-1, -1), "ne": (1, -1), "se": (1, 1), "sw": (-1, 1)}
EDGES = {"n", "e", "s", "w"}


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


def is_off_ratio(width: int, height: int, ratio: Fraction, tolerance: float) -> bool:
    return abs((width / height) / float(ratio) - 1) > tolerance


def largest_centered(width: float, height: float, ratio: Fraction) -> Rect:
    r = float(ratio)
    if width / height > r:
        w, h = height * r, height
    else:
        w, h = width, width / r
    return Rect((width - w) / 2, (height - h) / 2, w, h)


def move(rect: Rect, dx: float, dy: float, width: float, height: float) -> Rect:
    x = min(max(rect.x + dx, 0), width - rect.w)
    y = min(max(rect.y + dy, 0), height - rect.h)
    return Rect(x, y, rect.w, rect.h)


def _clamp_width(wanted: float, min_w: float, max_w: float) -> float:
    return min(max(wanted, min_w), max_w)


def resize(
    rect: Rect,
    handle: str,
    dx: float,
    dy: float,
    width: float,
    height: float,
    ratio: Fraction,
    min_w: float,
) -> Rect:
    """Resize ``rect`` (the rectangle when the drag began) by the total drag offset.

    Corner handles keep the opposite corner fixed; edge handles keep the
    opposite edge fixed and the rectangle centred along it. The ratio is locked.
    """
    r = float(ratio)
    if handle in CORNERS:
        sx, sy = CORNERS[handle]
        ax = rect.x if sx > 0 else rect.x + rect.w
        ay = rect.y if sy > 0 else rect.y + rect.h
        px = (rect.x + rect.w if sx > 0 else rect.x) + dx
        py = (rect.y + rect.h if sy > 0 else rect.y) + dy
        wanted = max((px - ax) * sx, (py - ay) * sy * r)
        room_x = width - ax if sx > 0 else ax
        room_y = height - ay if sy > 0 else ay
        w = _clamp_width(wanted, min_w, min(room_x, room_y * r))
        h = w / r
        return Rect(ax if sx > 0 else ax - w, ay if sy > 0 else ay - h, w, h)
    if handle in ("e", "w"):
        sx = 1 if handle == "e" else -1
        ax = rect.x if sx > 0 else rect.x + rect.w
        px = (rect.x + rect.w if sx > 0 else rect.x) + dx
        room_x = width - ax if sx > 0 else ax
        w = _clamp_width(
            (px - ax) * sx, min_w, min(room_x, 2 * min(rect.cy, height - rect.cy) * r)
        )
        h = w / r
        return Rect(ax if sx > 0 else ax - w, rect.cy - h / 2, w, h)
    if handle in ("n", "s"):
        sy = 1 if handle == "s" else -1
        ay = rect.y if sy > 0 else rect.y + rect.h
        py = (rect.y + rect.h if sy > 0 else rect.y) + dy
        room_y = height - ay if sy > 0 else ay
        w = _clamp_width(
            (py - ay) * sy * r,
            min_w,
            min(room_y * r, 2 * min(rect.cx, width - rect.cx)),
        )
        h = w / r
        return Rect(rect.cx - w / 2, ay if sy > 0 else ay - h, w, h)
    raise ValueError(f"Unknown handle {handle!r}")


def scale_about_centre(
    rect: Rect,
    factor: float,
    width: float,
    height: float,
    ratio: Fraction,
    min_w: float,
) -> Rect:
    w = _clamp_width(rect.w * factor, min_w, min(width, height * float(ratio)))
    h = w / float(ratio)
    return move(Rect(rect.cx - w / 2, rect.cy - h / 2, w, h), 0, 0, width, height)


def handle_points(rect: Rect) -> dict[str, tuple[float, float]]:
    x0, y0, x1, y1 = rect.x, rect.y, rect.x + rect.w, rect.y + rect.h
    return {
        "nw": (x0, y0),
        "ne": (x1, y0),
        "se": (x1, y1),
        "sw": (x0, y1),
        "n": (rect.cx, y0),
        "e": (x1, rect.cy),
        "s": (rect.cx, y1),
        "w": (x0, rect.cy),
    }


def hit_test(rect: Rect, x: float, y: float, radius: float) -> str | None:
    """Return the handle name, ``"inside"`` or ``None`` for a point."""
    for name, (hx, hy) in handle_points(rect).items():
        if abs(x - hx) <= radius and abs(y - hy) <= radius:
            return name
    if rect.x <= x <= rect.x + rect.w and rect.y <= y <= rect.y + rect.h:
        return "inside"
    return None


@dataclass(frozen=True)
class View:
    """Maps image pixels to widget pixels for an image scaled to fit and centred."""

    scale: float
    ox: float
    oy: float

    @classmethod
    def fit(
        cls,
        image_w: float,
        image_h: float,
        widget_w: float,
        widget_h: float,
        margin: float = 0,
    ) -> "View":
        scale = max(
            min((widget_w - 2 * margin) / image_w, (widget_h - 2 * margin) / image_h),
            1e-6,
        )
        return cls(
            scale, (widget_w - image_w * scale) / 2, (widget_h - image_h * scale) / 2
        )

    def to_widget(self, x: float, y: float) -> tuple[float, float]:
        return self.ox + x * self.scale, self.oy + y * self.scale

    def to_image(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.ox) / self.scale, (y - self.oy) / self.scale


def pixel_rect(
    rect: Rect, width: int, height: int, ratio: Fraction
) -> tuple[int, int, int, int]:
    """Round to whole pixels inside the image, with the exact ratio when possible."""
    p, q = ratio.numerator, ratio.denominator
    k_max = min(width // p, height // q)
    if k_max >= 1:
        k = min(max(round(rect.w / p), 1), k_max)
        w, h = k * p, k * q
    else:
        w, h = min(max(round(rect.w), 1), width), min(max(round(rect.h), 1), height)
    x = min(max(round(rect.cx - w / 2), 0), width - w)
    y = min(max(round(rect.cy - h / 2), 0), height - h)
    return x, y, w, h
