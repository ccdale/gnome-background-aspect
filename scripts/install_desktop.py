import os
import shutil
import tempfile
from pathlib import Path

DESKTOP_NAME = "io.github.ccdale.GnomebackgroundAspect.desktop"
ROOT = Path(__file__).resolve().parents[1]


def quote_exec_argument(value: str) -> str:
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Launcher paths cannot contain control characters")
    value = value.replace("%", "%%")
    for character in ("\\", '"', "`", "$"):
        value = value.replace(character, "\\" + character)
    value = value.replace("\\", "\\\\")
    return f'"{value}"'


def install_desktop(root: Path, uv: Path, data_home: Path) -> Path:
    if not root.is_absolute() or not uv.is_absolute() or not data_home.is_absolute():
        raise ValueError("Project, uv and data paths must be absolute")
    if "=" in str(uv) or "%" in str(uv):
        raise ValueError("The uv executable path cannot contain '=' or '%'")
    template = (root / "data" / f"{DESKTOP_NAME}.in").read_text(encoding="utf-8")
    args = [
        str(uv),
        "run",
        "--locked",
        "--no-sync",
        "--project",
        str(root),
        "gnomebackground-aspect",
    ]
    content = template.replace(
        "@EXEC@", " ".join(quote_exec_argument(arg) for arg in args)
    )
    applications = data_home / "applications"
    applications.mkdir(parents=True, exist_ok=True)
    destination = applications / DESKTOP_NAME
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=applications, delete=False
        ) as file:
            temp_path = file.name
            file.write(content)
        os.chmod(temp_path, 0o644)
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None and os.path.exists(temp_path):
            os.unlink(temp_path)
    return destination


def main() -> None:
    executable = shutil.which("uv")
    if executable is None:
        raise RuntimeError("uv was not found on PATH")
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    desktop = install_desktop(ROOT, Path(executable).resolve(), data_home)
    print(f"Installed {desktop}")


if __name__ == "__main__":
    main()
