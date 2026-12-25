from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)

    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


_EXPORT_SOFT_BREAK_RE = re.compile('[\x0b\x0c]')
_EXPORT_ILLEGAL_RE = re.compile('[\x00-\x08\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def clean_export_text(value: str) -> str:
    return _EXPORT_ILLEGAL_RE.sub('', _EXPORT_SOFT_BREAK_RE.sub(' ', value))


def write_export_cell(cell: Any, value: Any) -> None:
    """Write source text literally, including strings Excel recognizes as formulas or errors."""
    if isinstance(value, str):
        cell.value = clean_export_text(value)
        cell.data_type = 's'
    else:
        cell.value = value
