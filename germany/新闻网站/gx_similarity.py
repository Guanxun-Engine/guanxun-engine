"""One Unicode similarity implementation for retrieval, review and reports."""
from difflib import SequenceMatcher

try:
    import gx_native
except ModuleNotFoundError as exc:
    if exc.name != 'gx_native':
        raise
    gx_native = None


def text_similarity(left: str, right: str, *, autojunk: bool = True) -> float:
    if gx_native is not None and isinstance(left, str) and isinstance(right, str):
        return gx_native.ratio(left, right, autojunk)
    return SequenceMatcher(None, left, right, autojunk=autojunk).ratio()
