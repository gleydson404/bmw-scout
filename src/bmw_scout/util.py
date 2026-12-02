"""Small pure helper functions shared across the package."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def get_path(data: Mapping[str, Any], path: str, default: Any = None) -> Any:
    """Return the value at a dotted path inside nested mappings."""
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return default
        current = current[part]
    return current


def first_non_none(*values: Any) -> Any:
    """Return the first argument that is not ``None``."""
    for value in values:
        if value is not None:
            return value
    return None


def as_float(value: Any, default: float = 0.0) -> float:
    """Best-effort conversion to ``float`` that never raises."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def as_int(value: Any, default: int = 0) -> int:
    """Best-effort conversion to ``int`` that never raises."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
