import configparser
import math
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

DEFAULT_RATIO = Fraction(16, 9)
DEFAULT_TOLERANCE = 0.01


@dataclass(frozen=True)
class Settings:
    slideshow_dir: Path
    ratio: Fraction = DEFAULT_RATIO
    tolerance: float = DEFAULT_TOLERANCE


def parse_ratio(text: str) -> Fraction:
    parts = text.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Ratio must look like W:H, not {text!r}")
    try:
        width, height = (int(part.strip()) for part in parts)
    except ValueError:
        raise ValueError(f"Ratio must use whole numbers, not {text!r}") from None
    if width <= 0 or height <= 0:
        raise ValueError(f"Ratio must be positive, not {text!r}")
    return Fraction(width, height)


def load_settings(home: Path) -> Settings:
    config = home / ".config/gnomebackground"
    default_dir = home / "Pictures/gnomebackground"
    if not config.exists():
        return Settings(default_dir)
    parser = configparser.ConfigParser(interpolation=None)
    with config.open(encoding="utf-8") as file:
        parser.read_file(file)

    directory = default_dir
    if parser.has_option("slideshow", "directory"):
        directory = Path(parser["slideshow"]["directory"]).expanduser()
        if not directory.is_absolute():
            raise ValueError(f"Directory in {config} must be absolute or start with ~/")

    ratio, tolerance = DEFAULT_RATIO, DEFAULT_TOLERANCE
    if parser.has_section("aspect"):
        section = parser["aspect"]
        if "ratio" in section:
            ratio = parse_ratio(section["ratio"])
        if "tolerance" in section:
            tolerance = section.getfloat("tolerance")
            if not math.isfinite(tolerance) or not 0 <= tolerance < 0.5:
                raise ValueError("tolerance must be at least 0 and less than 0.5")
    return Settings(directory, ratio, tolerance)
