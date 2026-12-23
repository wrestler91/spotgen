"""Статические файлы по белому списку: путь ищется по точному ключу, обход каталогов невозможен."""
from __future__ import annotations

import re
from pathlib import Path

from .. import config

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
}
UI_SUFFIXES = (".html", ".css", ".js")
FONT_NAME = re.compile(r"^[a-z0-9-]+\.woff2$")


def _mime(path: Path) -> str:
    return MIME[path.suffix]


def build_routes() -> dict[str, tuple[Path, str]]:
    routes: dict[str, tuple[Path, str]] = {}
    ui = config.UI_DIR
    if ui.is_dir():
        for path in sorted(ui.rglob("*")):
            rel = path.relative_to(ui)
            if path.is_file() and path.suffix in UI_SUFFIXES and rel.parts[0] != "tests":
                routes["/" + rel.as_posix()] = (path, _mime(path))
        if "/index.html" in routes:
            routes["/"] = routes["/index.html"]
    for name in config.SITE_STYLES:
        path = config.SITE_CSS_DIR / name
        if path.is_file():
            routes[f"/site/css/{name}"] = (path, _mime(path))
    if config.SITE_FONTS_DIR.is_dir():
        for path in sorted(config.SITE_FONTS_DIR.iterdir()):
            if path.is_file() and FONT_NAME.match(path.name):
                routes[f"/site/fonts/{path.name}"] = (path, _mime(path))
    return routes
