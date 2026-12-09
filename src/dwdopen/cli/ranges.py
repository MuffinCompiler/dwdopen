"""
Steps, levels and members are written the same way:

    all         everything available
    6h          one value
    0h,6h,12h   a list
    0h..24h     everything available from 0h to 24h, both included
    ..24h       everything available up to 24h
    6h..        everything available from 6h on
    0h..24h/3h  exactly 0h, 3h, ..., 24h; if one is missing, the run is
                not complete. Uses the Every() call.

Anything else raises click.BadParameter.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypeVar

import click

from dwdopen.nwp.selectors import Between, Every

__all__ = ["number", "parse_between", "parse_every", "parse_selection"]

T = TypeVar("T")


def parse_selection(
    text: str, convert: Callable[[str], T]
) -> Literal["all"] | T | list[T] | Between[T] | Every[T]:
    """Parse one selection, converting each value with ``convert``.
    ``convert`` is str for steps (select() checks the durations itself),
    number for levels and int for members and wavelengths.
    """
    text = text.strip()
    # Check for "all"
    if text.lower() == "all":
        return "all"
    _check_form(text)
    # Check for a series with "/", such as 0h..24h/3h
    if "/" in text:
        return parse_every(text, convert)
    # Check for (half open) range with ".."
    if ".." in text:
        return parse_between(text, convert)

    # Otherwise list of levels.
    values = [_convert(part, convert) for part in text.split(",")]
    if len(values) == 1:
        return values[0]
    return values


def parse_between(text: str, convert: Callable[[str], T]) -> Between[T]:
    """0h..24h, or open at one end: ..24h and 6h.."""
    start_text, stop_text = text.split("..", 1)
    start_text = start_text.strip()
    stop_text = stop_text.strip()

    start = None
    if start_text:
        start = _convert(start_text, convert)
    stop = None
    if stop_text:
        stop = _convert(stop_text, convert)
    return Between(start, stop)


def parse_every(text: str, convert: Callable[[str], T]) -> Every[T]:
    """0h..24h/3h: every 3h from 0h to 24h, both ends included."""
    range_text, every_text = text.split("/", 1)
    between = parse_between(range_text, convert)
    # Open ended with Every() not possible, as we dont know the
    # available list of forecast times.
    if between.start is None or between.stop is None:
        raise click.BadParameter(
            f"{text!r}: a series needs a start and a stop, as in a..b/c"
        )
    every = _convert(every_text, convert)
    return Every(between.start, between.stop, every)


def number(text: str) -> int | float:
    """The number as int, or float if not int value. For level values,
    as model levels stay integer while non-ints become floats.
    """
    try:
        return int(text)
    except ValueError:
        return float(text)


def _check_form(text: str) -> None:
    """Raise click.BadParameter if text is malformed, expected ranges
    as a..b or a..b/c.
    """
    if text.count("..") > 1 or text.count("/") > 1:
        raise click.BadParameter(
            f"{text!r}: write one range only, as in a..b or a..b/c"
        )
    if "," in text and ".." in text:
        raise click.BadParameter(
            f"{text!r}: write a list (a,b,c) or a range (a..b), not both"
        )
    if "/" in text and ".." not in text:
        raise click.BadParameter(
            f"{text!r}: write a range before the /, as in a..b/c"
        )


def _convert(text: str, convert: Callable[[str], T]) -> T:
    """Convert the str to T. An empty value is an error."""
    text = text.strip()
    if not text:
        raise click.BadParameter("a value is missing")
    try:
        return convert(text)
    except ValueError:
        raise click.BadParameter(f"{text!r} is not a valid value") from None
