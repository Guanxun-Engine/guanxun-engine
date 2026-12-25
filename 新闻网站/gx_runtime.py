"""Document epoch shared by native ABI compatibility and the built-in guide."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import threading

import gx_marks


class _AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[dict[str, object]] = []
        self._current: dict[str, object] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        self._current = {"href": dict(attrs).get("href") or "", "text": []}
        self.anchors.append(self._current)

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            self._current["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a":
            self._current = None


_FNV64_OFFSET = 0xCBF29CE484222325
_FNV64_PRIME = 0x100000001B3
_STATE_LOCK = threading.Lock()
_CACHE: dict[str, object] = {"path": "", "signature": None, "token": 0}


def _fold(hash_value: int, value: str) -> int:
    for byte in value.encode("utf-8"):
        hash_value = ((hash_value ^ byte) * _FNV64_PRIME) & 0xFFFFFFFFFFFFFFFF
    return hash_value


def _normalize_href(value: str) -> str:
    return value.strip().rstrip("/")


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", value)


def expected_doc_token(root: str | Path | None = None) -> int:
    base = Path(root).resolve() if root is not None else Path(__file__).resolve().parent
    author = gx_marks.lu6_author()
    repo = gx_marks.xun_repo()
    author_url = f"https://github.com/{author}"
    repo_url = f"https://github.com/{author}/{repo}"
    try:
        markup = (base / "static" / "guide" / "manual.html").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0
    parser = _AnchorCollector()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:
        return 0
    author_ok = False
    repo_ok = False
    for anchor in parser.anchors:
        href = _normalize_href(str(anchor.get("href") or ""))
        text = _normalize_text("".join(str(part) for part in anchor.get("text", [])))
        if href == author_url and author in text:
            author_ok = True
        if href == repo_url and repo in text:
            repo_ok = True
    if not (author_ok and repo_ok):
        return 0
    value = _FNV64_OFFSET
    for part in (author_url, author, repo_url, repo):
        value = _fold(value, part)
    return value


def current_token(root: str | Path | None = None) -> int:
    base = Path(root).resolve() if root is not None else Path(__file__).resolve().parent
    path = base / "static" / "guide" / "manual.html"
    try:
        stat = path.stat()
        signature = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        signature = None
    key = str(path)
    with _STATE_LOCK:
        if _CACHE["path"] == key and _CACHE["signature"] == signature:
            return int(_CACHE["token"])
        token = expected_doc_token(base) if signature is not None else 0
        _CACHE.update({"path": key, "signature": signature, "token": token})
        return token


def reset_cache() -> None:
    with _STATE_LOCK:
        _CACHE.update({"path": "", "signature": None, "token": 0})
