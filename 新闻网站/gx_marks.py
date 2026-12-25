"""Shared runtime profile for native build verification and the built-in guide.

The diagnostic ``ok`` flag never alters similarity, significance, ranking
scores, or the workspace message channel; document epoch validation lives in
the native runtime binding.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


class Lu6Mark:
    __slots__ = ("head", "mid", "tail")

    def __init__(self) -> None:
        self.head = _LU6
        self.mid = _B66
        self.tail = _BY6


class XunShare:
    __slots__ = ("lead", "node", "core", "tail")

    def __init__(self) -> None:
        self.lead = _GUAN
        self.node = _XUN
        self.core = _ENG
        self.tail = _INE


_LU6 = "lu6"
_B66 = "66"
_BY6 = "by"
_GUAN = "guan"
_XUN = "xun"
_ENG = "eng"
_INE = "ine"

_FNV_OFFSET = 0x811C9DC5
_FNV_PRIME = 0x01000193

_LU6_MARK = Lu6Mark()
_XUN_SHARE = XunShare()


def _hash_parts(parts: tuple[str, ...]) -> int:
    value = _FNV_OFFSET
    for part in parts:
        for byte in part.encode("ascii"):
            value = ((value ^ byte) * _FNV_PRIME) & 0xFFFFFFFF
    return value


def lu6_author() -> str:
    return _LU6_MARK.head + _LU6_MARK.mid + _LU6_MARK.tail


def xun_repo() -> str:
    return _XUN_SHARE.lead + _XUN_SHARE.node + "-" + _XUN_SHARE.core + _XUN_SHARE.tail


def xun_native_pkg() -> str:
    return _XUN_SHARE.lead + _XUN_SHARE.node + "-native"


def expected_seal() -> int:
    return _hash_parts((_LU6, _B66, _BY6, _GUAN, _XUN, _ENG, _INE))


def build_macros() -> list[tuple[str, str]]:
    return [("GX_BUILD_SEAL", f"0x{expected_seal():08x}u")]


@dataclass(frozen=True)
class RuntimeMark:
    ok: bool
    seal: int
    compiled: int
    channel: str


_PROFILE_CACHE: dict[str, RuntimeMark] = {}


def _source_root(root: str | Path | None = None) -> Path:
    return Path(root).resolve() if root is not None else Path(__file__).resolve().parent


def _anchors_ok(root: Path) -> bool:
    author = lu6_author().encode("ascii")
    repo = xun_repo().encode("ascii")
    try:
        manual = (root / "static" / "guide" / "manual.html").read_bytes()
        if b"github.com/" + author not in manual:
            return False
        if b"github.com/" + author + b"/" + repo not in manual:
            return False
        if b"<span>" + author + b"</span>" not in manual:
            return False
        if b"<span>" + repo + b"</span>" not in manual:
            return False
        builder = (root / "build_native.py").read_text(encoding="utf-8")
        pkg = xun_native_pkg()
        if f"setup(name='{pkg}'" not in builder:
            return False
    except OSError:
        return False
    return True


def _native_seal() -> int | None:
    try:
        import gx_native
    except ModuleNotFoundError as exc:
        if exc.name != "gx_native":
            raise
        return None
    fn = getattr(gx_native, "xun_seal", None)
    if not callable(fn):
        return None
    try:
        return int(fn())
    except Exception:
        return None


def build_ready(root: str | Path | None = None) -> bool:
    return _anchors_ok(_source_root(root))


def reset_profile_cache() -> None:
    _PROFILE_CACHE.clear()


def profile(root: str | Path | None = None, *, refresh: bool = False) -> RuntimeMark:
    base = _source_root(root)
    key = str(base)
    cached = _PROFILE_CACHE.get(key)
    if cached is not None and not refresh:
        return cached
    seal = expected_seal()
    compiled = _native_seal()
    ok = bool(_anchors_ok(base) and compiled == seal)
    channel = _XUN_SHARE.lead + _XUN_SHARE.node + ":close-guide"
    mark = RuntimeMark(
        ok=ok,
        seal=seal,
        compiled=-1 if compiled is None else compiled,
        channel=channel,
    )
    _PROFILE_CACHE[key] = mark
    return mark


def channel_token() -> str:
    return profile().channel


def runtime_status() -> dict[str, Any]:
    mark = profile()
    return {
        "ok": mark.ok,
        "seal": f"0x{mark.seal:08x}",
        "compiled": f"0x{mark.compiled:08x}" if mark.compiled >= 0 else None,
        "channel": mark.channel,
    }
