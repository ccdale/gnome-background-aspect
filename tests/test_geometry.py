from fractions import Fraction

import pytest

from gnomebackground_aspect.geometry import (
    Rect,
    View,
    hit_test,
    is_off_ratio,
    largest_centered,
    move,
    pixel_rect,
    resize,
    scale_about_centre,
)

R = Fraction(4, 3)


def close(a: Rect, b: Rect) -> bool:
    return all(
        abs(p - q) < 1e-9 for p, q in zip((a.x, a.y, a.w, a.h), (b.x, b.y, b.w, b.h))
    )


@pytest.mark.parametrize(
    ("w", "h", "off"),
    [
        (1600, 1200, False),
        (1610, 1200, False),
        (1630, 1200, True),
        (1920, 1080, True),
        (1200, 1600, True),
    ],
)
def test_is_off_ratio(w: int, h: int, off: bool) -> None:
    assert is_off_ratio(w, h, R, 0.01) is off


def test_largest_centered_for_wide_and_tall_images() -> None:
    assert largest_centered(1920, 1080, R) == Rect(240, 0, 1440, 1080)
    assert largest_centered(1200, 1600, R) == Rect(0, 350, 1200, 900)


def test_move_is_clamped_to_image() -> None:
    rect = Rect(100, 100, 400, 300)
    assert move(rect, -500, 50, 1000, 500) == Rect(0, 150, 400, 300)
    assert move(rect, 900, 900, 1000, 500) == Rect(600, 200, 400, 300)


@pytest.mark.parametrize(
    ("handle", "dx", "dy", "expected"),
    [
        ("se", 40, 0, Rect(100, 100, 440, 330)),
        ("se", 0, 60, Rect(100, 100, 480, 360)),
        ("nw", -40, 0, Rect(60, 70, 440, 330)),
        ("ne", 40, -10, Rect(100, 70, 440, 330)),
        ("sw", -4, 30, Rect(60, 100, 440, 330)),
        ("e", 40, 999, Rect(100, 85, 440, 330)),
        ("w", -40, 999, Rect(60, 85, 440, 330)),
        ("s", 999, 30, Rect(80, 100, 440, 330)),
        ("n", 999, -30, Rect(80, 70, 440, 330)),
    ],
)
def test_resize_keeps_anchor_and_ratio(
    handle: str, dx: float, dy: float, expected: Rect
) -> None:
    result = resize(Rect(100, 100, 400, 300), handle, dx, dy, 2000, 2000, R, 40)
    assert close(result, expected)


def test_resize_is_limited_by_image_and_minimum() -> None:
    rect = Rect(100, 100, 400, 300)
    assert close(
        resize(rect, "se", 5000, 5000, 1000, 600, R, 40), Rect(100, 100, 2000 / 3, 500)
    )
    assert close(
        resize(rect, "nw", 5000, 5000, 1000, 600, R, 40), Rect(460, 370, 40, 30)
    )
    # Edge handles must also keep the centred rectangle inside the image.
    assert close(
        resize(Rect(0, 0, 400, 300), "e", 5000, 0, 1000, 600, R, 40),
        Rect(0, 0, 400, 300),
    )


def test_scale_about_centre_stays_inside() -> None:
    result = scale_about_centre(Rect(0, 0, 400, 300), 1.5, 1000, 600, R, 40)
    assert close(result, Rect(0, 0, 600, 450))
    assert scale_about_centre(Rect(0, 0, 400, 300), 10, 1000, 600, R, 40).w == 800


def test_hit_test() -> None:
    rect = Rect(100, 100, 400, 300)
    assert hit_test(rect, 103, 98, 5) == "nw"
    assert hit_test(rect, 300, 401, 5) == "s"
    assert hit_test(rect, 300, 250, 5) == "inside"
    assert hit_test(rect, 50, 50, 5) is None


def test_view_round_trip_and_letterbox() -> None:
    view = View.fit(2000, 1000, 800, 600)
    assert (view.scale, view.ox, view.oy) == (0.4, 0, 100)
    assert view.to_image(*view.to_widget(123, 456)) == pytest.approx((123, 456))


def test_pixel_rect_is_exact_ratio_and_inside() -> None:
    assert pixel_rect(Rect(10.4, 20.6, 401.3, 300.97), 1000, 1000, R) == (
        11,
        21,
        400,
        300,
    )
    assert pixel_rect(Rect(900, 0, 401, 300.75), 1000, 1000, R) == (600, 0, 400, 300)
    assert pixel_rect(Rect(0, 0, 3, 2), 3, 2, R) == (0, 0, 3, 2)
