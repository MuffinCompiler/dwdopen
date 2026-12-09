"""
Steps, levels and members are written the same way:

    all         everything available
    6h          one value
    0h,6h,12h   a list
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypeVar

__all__ = ["number", "parse_selection"]

T = TypeVar("T")


def parse_selection(
    text: str, convert: Callable[[str], T]
) -> Literal["all"] | T | list[T]:
    """Parse one selection, converting each value with ``convert``.
    ``convert`` is str for steps (select() checks the durations itself),
    number for levels and int for members and wavelengths.
    """
    text = text.strip()
    if text.lower() == "all":
        return "all"

    values = [convert(part.strip()) for part in text.split(",")]
    if len(values) == 1:
        return values[0]
    return values


def number(text: str) -> int | float:
    """The number as int, or float if not int value. For level values,
    as model levels stay integer while non-ints become floats.
    """
    try:
        return int(text)
    except ValueError:
        return float(text)
