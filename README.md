# gnomebackground-aspect

A GTK 4 companion to [gnomebackground](https://github.com/ccdale/gnomebackground)
and [gnomebackground-picker](https://github.com/ccdale/gnomebackground-picker).
It finds pictures whose aspect ratio does not match the screen, and lets you
crop a correctly shaped part of each one into the slideshow directory (or one
of its subdirectories).

## Requirements

- Linux with GTK 4 (4.10 or later), GObject Introspection, Cairo and their
  development files
- `pkg-config`, a C compiler and Python development headers, to build PyGObject
- Python 3.13 or newer and [uv](https://docs.astral.sh/uv/)
- A graphical desktop session

`pkg-config --modversion gtk4 girepository-2.0 cairo` should succeed before
installing the Python dependencies.

## Run

```sh
uv sync --locked
uv run gnomebackground-aspect
```

To add the app to GNOME's application picker, install the desktop entry:

```sh
uv run --locked python scripts/install_desktop.py
```

The entry uses this checkout and its uv environment. Run the command again if
you move the checkout or change the location of `uv`. To remove the launcher,
delete
`~/.local/share/applications/io.github.ccdale.GnomebackgroundAspect.desktop`
(or the equivalent under `$XDG_DATA_HOME`, if set).

## Use

The source and destination both start as the slideshow directory. You can
change either. Subdirectories of the source are not scanned. Pictures whose
ratio differs from the target are shown as thumbnails with their size and
ratio. EXIF orientation is taken into account.

Click a thumbnail to open it in a crop window. A rectangle with the target
ratio shows the part that will be saved:

- drag inside it to move it, or drag a handle to resize it (the ratio is locked)
- arrow keys nudge it by one pixel (ten with Shift); scroll, `+` or `-` resize it
- **Reset** returns to the largest centred rectangle
- **Save crop** (Ctrl+S) saves it into the destination directory

Crops are saved at the picture's own resolution, without scaling. GNOME's
*zoom* setting scales the wallpaper to the screen. The window warns when a crop
is smaller than the screen, because it will then be enlarged.

The crop keeps the original filename. If that name already exists, you can
skip, save under a numbered name (`name-1.jpg`), or replace it. Replacing the
original itself crops it in place. GIF pictures are saved as PNG. Metadata such
as EXIF is not copied; the orientation is already applied to the pixels.
Several crops can be saved from the same picture. Check **Move original to
trash after saving** to remove the original once its crop is saved.

## Configuration

The slideshow directory comes from `~/.config/gnomebackground`; without it,
`~/Pictures/gnomebackground` is used. An optional `[aspect]` section sets the
target ratio and how far a picture may differ from it before it is listed
(defaults shown):

```ini
[aspect]
ratio = 16:9
tolerance = 0.01
```

The gnomebackground watcher ignores this section, and this app never writes
the file. Restart the app after changing it.

## Development

```sh
uv run ruff format --check .
uv run pytest
```

Pushes run these checks with Python 3.13 and 3.14 in an Arch Linux container
with a virtual display. The checkout defaults to Python 3.14; use
`uv run --python 3.13 pytest` to test with Python 3.13.

For branch coverage and an HTML report at `htmlcov/index.html`:

```sh
uv run pytest --cov --cov-report=term-missing --cov-report=html
```

Coverage measures the application package, excluding installer scripts and
tests.

## License

GPL-3.0-or-later; see [LICENSE](LICENSE).
