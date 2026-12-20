"""PDF -> файлы знаний: правила ФСМ по разделам и книга по главам."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import config
from .errors import SpotgenError

CORE_SECTIONS = (1, 4, 5, 7)
EXPECTED_RULE_SECTIONS = 9
EXPECTED_ENTRIES = 68
EXPECTED_PARTS = 6
HEADER_LINES = ("ДМИТРИЙ НОВИК", "МАФИЯ В СТИЛЕ ДЗЕН")
PAGE_NUMBER = re.compile(r"^\s*(Стр\.\s*\d+|\d{1,3})\s*$")
SECTION_START = re.compile(r"^(\d)\. [А-ЯЁ]", re.MULTILINE)
TOC_ENTRY = re.compile(r"^(?P<title>.*\S)\s{2,}(?P<page>\d+)\s*$")
PART_TITLE = re.compile(r"^(?:I|II|III|IV|V|VI)\. ")
HYPHEN_BREAK = re.compile(r"(\w)-\n\s*(\w)")
TRANSLIT = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p",
     "r", "s", "t", "u", "f", "h", "c", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"],
))


@dataclass(frozen=True)
class Chapter:
    index: int
    part: str
    title: str
    page: int


def extract_pages(pdf: Path) -> tuple[str, ...]:
    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"],
            capture_output=True, text=True, check=True, shell=False,
        )
    except FileNotFoundError:
        raise SpotgenError.of("PDF_EXTRACT", "Не найден pdftotext (пакет poppler-utils)")
    except subprocess.CalledProcessError as err:
        raise SpotgenError.of("PDF_EXTRACT", f"pdftotext: {err.stderr.strip()[:300]}", str(pdf))
    return tuple(proc.stdout.split("\f"))


def clean_page(text: str) -> str:
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in HEADER_LINES or PAGE_NUMBER.match(line):
            continue
        kept.append(line.rstrip())
    joined = HYPHEN_BREAK.sub(r"\1\2", "\n".join(kept))
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def split_rules(text: str) -> dict[int, str]:
    marks = list(SECTION_START.finditer(text))
    sections: dict[int, str] = {}
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        sections[int(mark.group(1))] = text[mark.start():end].strip()
    if sorted(sections) != list(range(1, EXPECTED_RULE_SECTIONS + 1)):
        raise SpotgenError.of(
            "RULES_LAYOUT", f"Ожидалось {EXPECTED_RULE_SECTIONS} разделов, найдено: {sorted(sections)}"
        )
    return sections


def parse_toc(pages: tuple[str, ...]) -> tuple[Chapter, ...]:
    start = next((i for i, p in enumerate(pages) if "ОГЛАВЛЕНИЕ" in p), None)
    if start is None:
        raise SpotgenError.of("TOC_LAYOUT", "Не найдено оглавление")
    entries: list[Chapter] = []
    part, pending = "", ""
    for line in "\n".join(pages[start:]).splitlines():
        stripped = line.strip()
        if not stripped or stripped == "ОГЛАВЛЕНИЕ":
            continue
        match = TOC_ENTRY.match(line.strip())
        if not match:
            pending = f"{pending} {stripped}".strip()
            continue
        title = f"{pending} {match['title']}".strip()
        pending = ""
        if PART_TITLE.match(title):
            part = title
        entries.append(Chapter(len(entries), part, title, int(match["page"])))
    pages_ok = all(a.page < b.page for a, b in zip(entries, entries[1:]))
    parts = sum(1 for e in entries if PART_TITLE.match(e.title))
    if len(entries) != EXPECTED_ENTRIES or parts != EXPECTED_PARTS or not pages_ok:
        raise SpotgenError.of(
            "TOC_LAYOUT",
            f"Оглавление: {len(entries)} записей, {parts} частей, порядок страниц верен: {pages_ok}",
        )
    return tuple(entries)


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _slug(title: str) -> str:
    latin = "".join(TRANSLIT.get(c, c) for c in title.casefold())
    return re.sub(r"[^a-z0-9]+", "-", latin).strip("-")[:48] or "chapter"


def write_book(pages: tuple[str, ...], toc: tuple[Chapter, ...], out_dir: Path) -> int:
    """Пишет book/*.md и INDEX.md; возвращает число глав (без заголовков частей)."""
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cleaned = {n: clean_page(p) for n, p in enumerate(pages)}
    index_rows, chapters = [], 0
    for i, entry in enumerate(toc):
        last = (toc[i + 1].page - 1) if i + 1 < len(toc) else len(pages) - 1
        last = max(last, entry.page)
        head = _norm(cleaned.get(entry.page, ""))[: len(_norm(entry.title)) + 40]
        if _norm(entry.title) not in head:
            raise SpotgenError.of(
                "TOC_LAYOUT", f"Глава «{entry.title}» не начинается на стр. {entry.page}"
            )
        is_part = bool(PART_TITLE.match(entry.title))
        name = f"{entry.index:02d}-{_slug(entry.title)}.md"
        body = "\n\n".join(cleaned.get(n, "") for n in range(entry.page, last + 1))
        header = f"# {entry.title}\n\nЧасть: {entry.part}\nСтраницы книги: {entry.page}–{last}\n\n"
        (out_dir / name).write_text(header + body + "\n", encoding="utf-8")
        index_rows.append(f"| {entry.part} | {entry.title} | {entry.page}–{last} | {name} |")
        chapters += 0 if is_part else 1
    table = "\n".join(index_rows)
    (out_dir / "INDEX.md").write_text(
        "# Оглавление книги\n\n| Часть | Глава | Страницы | Файл |\n|---|---|---|---|\n" + table + "\n",
        encoding="utf-8",
    )
    return chapters


def prepare() -> tuple[int, int]:
    """Строит knowledge/. Возвращает (число разделов правил, число глав)."""
    rules_text = "\n\n".join(clean_page(p) for p in extract_pages(config.RULES_PDF))
    sections = split_rules(rules_text)
    config.KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    core = "\n\n".join(sections[n] for n in CORE_SECTIONS)
    (config.KNOWLEDGE_DIR / "rules-core.md").write_text(core + "\n", encoding="utf-8")
    full = "\n\n".join(sections[n] for n in sorted(sections))
    (config.KNOWLEDGE_DIR / "rules-full.md").write_text(full + "\n", encoding="utf-8")
    pages = extract_pages(config.BOOK_PDF)
    chapters = write_book(pages, parse_toc(pages), config.KNOWLEDGE_DIR / "book")
    return len(sections), chapters
