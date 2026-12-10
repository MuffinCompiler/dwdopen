"""The `dwdopen nwp` commands: numerical weather prediction models."""

from __future__ import annotations

from decimal import Decimal

import click

from dwdopen import DWD
from dwdopen.cli.ranges import parse_selection
from dwdopen.nwp.selectors import StepSelector

__all__ = ["nwp"]


@click.group()
def nwp() -> None:
    """Forecasts of the ICON models (weather/nwp)."""


def open_dwd() -> DWD:
    """The client for one command."""
    options = click.get_current_context().obj
    return DWD(progress=options["progress"])


@nwp.command()
def models() -> None:
    """List the currently available models."""
    with open_dwd() as dwd:
        for name in dwd.nwp.models():
            click.echo(name)


@nwp.command()
@click.argument("model")
@click.argument("filter", required=False)
def params(model: str, filter: str | None) -> None:
    """List the parameters of a given model.

    When FILTER is provided, only the param names that contain
    the provided filter are listed.
    """
    with open_dwd() as dwd:
        for name in dwd.nwp.model(model).parameters():
            if filter is None or filter.lower() in name.lower():
                click.echo(name)


@nwp.command()
@click.argument("model")
@click.option("-p", "--param", help="List the runs of this parameter only.")
def runs(model: str, param: str | None) -> None:
    """List the runs of a given model, oldest first.
    A run can be listed while DWD is still publishing it.
    """
    with open_dwd() as dwd:
        for run in dwd.nwp.model(model).runs(parameter=param):
            click.echo(str(run))


@nwp.command()
@click.argument("model")
@click.argument("param")
def info(model: str, param: str) -> None:
    """Show the levels (and wavelengths for ICON ART) of one parameter.
    """
    with open_dwd() as dwd:
        handle = dwd.nwp.model(model)
        found = handle.parameter(param)
        levels = {
            level_type: handle.levels(found.name, level_type)
            for level_type in found.level_types
        }

    click.echo(f"model:       {found.model}")
    click.echo(f"parameter:   {found.name}")
    if not levels:
        click.echo("levels:      none, a single-level (2-D) field")
    label = "levels:"
    for level_type, values in levels.items():
        unit = level_type.user_unit or level_type.unit
        listed = format_levels(values)
        if unit is not None and unit != "index":
            listed += f" {unit}"
        click.echo(f"{label:<12} {level_type}: {listed}")
        label = ""
    if found.wavelengths:
        listed = ", ".join(str(wavelength) for wavelength in found.wavelengths)
        click.echo(f"wavelengths: {listed} nm")


def format_levels(levels: list[Decimal]) -> str:
    """Levels separated by commas. Three or more consecutive
    numbers are written as a range.
    """
    # Put consecutive whole numbers into one group: [[1, 2, 3], [5], [7, 8]].
    groups: list[list[Decimal]] = []
    for level in levels:
        is_next = groups and level == groups[-1][-1] + 1 and level % 1 == 0
        if is_next:
            groups[-1].append(level)
        else:
            groups.append([level])

    parts = []
    for group in groups:
        # 3 consecutive numbers written as range, otherwise comme separated.
        if len(group) >= 3:
            parts.append(f"{_plain(group[0])}..{_plain(group[-1])}")
        else:
            for level in group:
                parts.append(_plain(level))
    return ", ".join(parts)


def _plain(value: Decimal) -> str:
    """850.00 -> 850, 0.180 -> 0.18."""
    return format(value.normalize(), "f")


def read_steps(
    ctx: click.Context, param: click.Parameter, value: str
) -> StepSelector:
    return parse_selection(value, str)


@nwp.command()
@click.argument("model")
@click.argument("params", nargs=-1, required=True)
@click.option(
    "-s",
    "--steps",
    required=True,
    callback=read_steps,
    help="One step 6h, a list 0h,6h, a range 0h..24h, a series 0h..24h/3h "
    "or all.",
)
@click.option(
    "-o",
    "--output",
    default=".",
    show_default=True,
    help="A directory, where the file gets a generated name, or a file.",
)
def get(
    model: str, params: tuple[str, ...], steps: StepSelector, output: str
) -> None:
    """Download PARAMS of MODEL from the newest complete run.
    Prints the path of each written file. Generated file names are
    descriptive of the download request, so re-running the same
    download skips it.
    """
    with open_dwd() as dwd:
        query = dwd.nwp.model(model).select(params, steps=steps)
        result = query.download(output)
    for path in result.files:
        click.echo(path)
