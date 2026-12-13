import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import gi

gi.require_version("GioUnix", "2.0")


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "install_desktop", ROOT / "scripts/install_desktop.py"
)
assert spec is not None and spec.loader is not None
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


def test_desktop_entry_launches_with_exact_paths(tmp_path: Path, monkeypatch) -> None:
    from gi.repository import GioUnix

    project = tmp_path / 'project with % and "$`\\ characters'
    project.mkdir()
    shutil.copytree(ROOT / "data", project / "data")
    executable_dir = tmp_path / 'tools with "$`\\ characters'
    executable_dir.mkdir()
    uv = executable_dir / "uv"
    uv.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['ARG_LOG']).write_text(json.dumps(sys.argv[1:]))\n"
    )
    uv.chmod(0o755)
    output = tmp_path / "args.json"
    monkeypatch.setenv("ARG_LOG", str(output))
    desktop = installer.install_desktop(project, uv, tmp_path / "data home")
    if shutil.which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate", str(desktop)], check=True)
    app = GioUnix.DesktopAppInfo.new_from_filename(str(desktop))
    assert app is not None
    assert app.launch([], None)
    deadline = time.monotonic() + 5
    while not output.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert json.loads(output.read_text()) == [
        "run",
        "--locked",
        "--no-sync",
        "--project",
        str(project),
        "gnomebackground-aspect",
    ]


def test_rejects_control_characters_and_relative_data_home(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        installer.quote_exec_argument("unsafe\npath")
    with pytest.raises(ValueError):
        installer.install_desktop(ROOT, Path("/usr/bin/uv"), Path("relative"))
    with pytest.raises(ValueError):
        installer.install_desktop(ROOT, Path("/path%value/uv"), tmp_path)
