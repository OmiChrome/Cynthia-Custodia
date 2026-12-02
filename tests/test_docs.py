"""Checks for the doc headers written by tools/make_doc_headers.py and the docs index links.

Run `python tools/make_doc_headers.py` first: the header tests read the PNGs it writes.
Run: python -m pytest -q tests/test_docs.py
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TOOL = ROOT / "tools" / "make_doc_headers.py"
INDEX = DOCS / "README.md"
MAX_BYTES = 200 * 1024
HEADER_RE = re.compile(r"^!\[header\]\((?P<src>[^)\s]+)\)$")
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")


def _load_tool():
    spec = importlib.util.spec_from_file_location("make_doc_headers", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = _load_tool()
PAIRS = tool.expected_pairs()
IDS = [md.relative_to(ROOT).as_posix() for md, _ in PAIRS]


def _require(path: Path) -> None:
    if not path.is_file():
        pytest.fail(f"missing {path.relative_to(ROOT)}; run python tools/make_doc_headers.py")


@pytest.mark.parametrize("md,png", PAIRS, ids=IDS)
def test_header_png_exists(md: Path, png: Path):
    _require(png)


@pytest.mark.parametrize("md,png", PAIRS, ids=IDS)
def test_header_png_is_small(md: Path, png: Path):
    _require(png)
    assert png.stat().st_size < MAX_BYTES, f"{png.name} is {png.stat().st_size} bytes"


@pytest.mark.parametrize("md,png", PAIRS, ids=IDS)
def test_header_png_is_banner(md: Path, png: Path):
    _require(png)
    with Image.open(png) as im:
        assert im.format == "PNG"
        assert im.size == (900, 150)


@pytest.mark.parametrize("md,png", PAIRS, ids=IDS)
def test_header_link_resolves(md: Path, png: Path):
    _require(md)
    first = md.read_text(encoding="utf-8").split("\n", 1)[0]
    m = HEADER_RE.match(first)
    assert m, f"line 1 of {md.relative_to(ROOT)} is not a header link: {first!r}"
    target = (md.parent / m.group("src")).resolve()
    assert target.is_file(), f"header link {m.group('src')} in {md.relative_to(ROOT)} does not resolve"
    assert target == png.resolve(), f"header in {md.relative_to(ROOT)} points at {target.name}"


def _local_links(md: Path) -> list[str]:
    out = []
    for link in LINK_RE.findall(md.read_text(encoding="utf-8")):
        if link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        out.append(link.split("#", 1)[0])
    return out


def test_index_links_resolve():
    _require(INDEX)
    broken = [link for link in _local_links(INDEX) if not (DOCS / link).exists()]
    assert not broken, f"docs/README.md links that do not resolve: {broken}"


def test_index_links_every_report():
    _require(INDEX)
    linked = {(DOCS / link).resolve() for link in _local_links(INDEX)}
    missing = [p.name for p in sorted((DOCS / "reports").glob("*.md")) if p.resolve() not in linked]
    assert not missing, f"reports not listed in docs/README.md: {missing}"
