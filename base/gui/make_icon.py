"""Make an app icon: a rounded square in a colour, with short text (the app's initials).

    .venv\\Scripts\\python -m base.gui.make_icon --text PC --colour "#1f4e79"

Writes app/icon.ico (all the sizes Windows uses, 16 to 256 px) and app/icon.png.
The window, the taskbar, the desktop shortcut and the release exe all use app/icon.ico.
All apps share this look (same shape and font, own colour + letters) so the suite
looks like a family.
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath

from base import theme

SIZES = (16, 24, 32, 48, 64, 128, 256)
APP_DIR = Path(__file__).resolve().parents[2] / "app"
CORNER = 0.22  # corner radius as a share of the size
TEXT_SHARE = 0.46  # font size as a share of the size (two letters)


def render(text: str, colour: str, size: int) -> QImage:
    """Draw the icon at one size."""
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), size * CORNER, size * CORNER)
    painter.fillPath(path, QColor(colour))
    font = QFont("Segoe UI")
    font.setBold(True)
    share = TEXT_SHARE if len(text) <= 2 else TEXT_SHARE * 2 / len(text)
    font.setPixelSize(max(6, int(size * share)))
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, text)
    painter.end()
    return image


def _png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def write_ico(path: Path, images: list[QImage]) -> None:
    """ICO file with PNG images inside (supported by Windows Vista and later)."""
    pngs = [_png_bytes(img) for img in images]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for img, png in zip(images, pngs, strict=True):
        side = img.width()
        entries += struct.pack("<BBBBHHII", 0 if side >= 256 else side, 0 if side >= 256 else side,
                               0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png
    path.write_bytes(header + entries + blobs)


def make_icon(text: str, colour: str = theme.ACCENT, out_dir: Path = APP_DIR) -> Path:
    """Write app/icon.ico and app/icon.png for the given letters and colour."""
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # Qt needs an app to draw text
    images = [render(text, colour, s) for s in SIZES]
    out_dir.mkdir(parents=True, exist_ok=True)
    ico = out_dir / "icon.ico"
    write_ico(ico, images)
    images[-1].save(str(out_dir / "icon.png"), "PNG")
    return ico


def main(argv: list[str] | None = None) -> int:
    """Command line for make_icon."""
    parser = argparse.ArgumentParser(description="Make the app icon (app/icon.ico).")
    parser.add_argument("--text", required=True, help="1 to 3 letters, e.g. the app's initials")
    parser.add_argument("--colour", default=theme.ACCENT, help="background colour, e.g. #1f4e79")
    args = parser.parse_args(argv)
    print(make_icon(args.text[:3], args.colour))
    return 0


if __name__ == "__main__":
    sys.exit(main())
