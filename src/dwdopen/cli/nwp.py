"""The `dwdopen nwp` commands: numerical weather prediction models."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import click

from dwdopen import DWD
from dwdopen.cli.ranges import number, parse_selection
from dwdopen.nwp.durations import format_duration
from dwdopen.nwp.query import Require
from dwdopen.nwp.request import ResolvedRequest, human_size
from dwdopen.nwp.selectors import (
    Between,
    Every,
    LevelSelector,
    LevelType,
    MemberSelector,
    StepSelector,
    WavelengthSelector,
)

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
        click.echo(f"{label:<12} {describe_levels(level_type, values)}")
        label = ""
    if found.wavelengths:
        listed = ", ".join(str(wavelength) for wavelength in found.wavelengths)
        click.echo(f"wavelengths: {listed} nm")


def describe_levels(level_type: LevelType, levels: list[Decimal]) -> str:
    """pressure (100): 500, 850 hPa. Model levels have no unit."""
    listed = format_levels(levels)
    unit = level_type.user_unit or level_type.unit
    if unit is not None and unit != "index":
        listed += f" {unit}"
    return f"{level_type}: {listed}"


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


def read_level_type(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> str | int | None:
    """Read -t/--level-type: an alias such as pressure, or a GRIB code."""
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return value.lower()


def read_levels(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> LevelSelector | None:
    """Read -l/--levels, written like the steps."""
    if value is None:
        return None
    return parse_selection(value, number)


def read_members(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> MemberSelector | None:
    """Read the -m/--members."""
    if value is None:
        return None
    return parse_selection(value, int)


def read_wavelengths(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> WavelengthSelector | None:
    """Read -w/--wavelengths."""
    if value is None:
        return None
    selection = parse_selection(value, int)
    if isinstance(selection, (Between, Every)):
        raise click.BadParameter(
            f"{value!r}: write one wavelength or a list, as in 532 or 532,1064"
        )
    return selection


@nwp.command()
@click.argument("model")
@click.argument("params", nargs=-1, required=True)
@click.option(
    "-s",
    "--steps",
    required=True,
    metavar="STEPS",
    callback=read_steps,
    help="One step 6h, a list 0h,6h, a range 0h..24h, a series 0h..24h/3h "
    "or all.",
)
@click.option(
    "-t",
    "--level-type",
    metavar="TYPE",
    callback=read_level_type,
    help="pressure, model, soil, height, echotop or a GRIB code such as "
    "100. Only needed when the level type of the requested parameter is "
    "ambiguous.",
)
@click.option(
    "-l",
    "--levels",
    metavar="LEVELS",
    callback=read_levels,
    help="As steps, for example: 850; 850,500; 500..850 or 1..10/1. "
    "Interpreted as hPa for pressure, metres for soil. "
    "Download all levels if not provided.",
)
@click.option(
    "-m",
    "--members",
    metavar="MEMBERS",
    callback=read_members,
    help="Ensemble members of the -eps models, for example: "
    "1; 1,5; 1..10 or 1..40/2. Download all members if not provided.",
)
@click.option(
    "-w",
    "--wavelengths",
    metavar="WAVELENGTHS",
    callback=read_wavelengths,
    help="Wavelengths in nm of the few ICON-ART parameters that have "
    "them, for example: 532 or 532,1064. Download all if not provided.",
)
@click.option(
    "-r",
    "--run",
    metavar="RUN",
    help="The run to download, as listed by 'dwdopen nwp runs'. For "
    "example, 2026-12-15T06:00. The newest complete run is chosen if "
    "the run is not provided.",
)
@click.option(
    "-o",
    "--output",
    default=".",
    show_default=True,
    type=click.Path(),
    help="A directory, where the file gets a generated name, or a file.",
)
@click.option(
    "--partial",
    is_flag=True,
    help="Download even if steps are missing. A warning is printed if "
    "dwdopen notices that the run is incomplete. with a warning about them. "
    "Without it, a run that misses a step is skipped.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Performs a dry-run, downloads nothing.",
)
def get(
    model: str,
    params: tuple[str, ...],
    steps: StepSelector,
    level_type: str | int | None,
    levels: LevelSelector | None,
    members: MemberSelector | None,
    wavelengths: WavelengthSelector | None,
    run: str | None,
    output: str,
    partial: bool,
    dry_run: bool,
) -> None:
    """Download PARAMS of MODEL from the newest complete run, or the
    run given with -r.
    Several PARAMS are separated by spaces.
    Prints the path of each written file. Generated file names are
    descriptive of the download request, so re-running the same
    download skips it.
    """
    with open_dwd() as dwd:
        query = dwd.nwp.model(model).select(
            params,
            steps=steps,
            level_type=level_type,
            levels=levels,
            members=members,
            wavelengths=wavelengths,
        )
        require_str: Require = "partial" if partial else "complete"
        plan = query.resolve(run=run, require=require_str)
        if dry_run:
            show_plan(plan)
            return
        result = plan.download(output)
    for path in result.files:
        click.echo(path)


def show_plan(plan: ResolvedRequest) -> None:
    """Prints the plan for a dry-run."""
    parameters = sorted({asset.parameter for asset in plan.assets})
    files = str(len(plan.assets))
    if plan.total_size is not None:
        files += f", {human_size(plan.total_size)}"
    steps = sorted({asset.step for asset in plan.assets})
    # A query has one level type at most, so every asset has the same.
    level_type = plan.assets[0].level_type
    levels = sorted(
        {asset.level for asset in plan.assets if asset.level is not None}
    )
    members = sorted(
        {asset.member for asset in plan.assets if asset.member is not None}
    )
    wavelengths = sorted(
        {asset.wavelength for asset in plan.assets if asset.wavelength is not None}
    )

    click.echo(f"run:         {plan.run}")
    click.echo(f"parameters:  {', '.join(parameters)}")
    click.echo(f"files:       {files}")
    click.echo(f"steps:       {format_steps(steps)}")
    if plan.missing:
        missing = sorted({item.step for item in plan.missing})
        click.echo(f"missing:     {format_steps(missing)}")
    if level_type is not None:
        click.echo(f"levels:      {describe_levels(level_type, levels)}")
    if members:
        listed = format_levels([Decimal(member) for member in members])
        click.echo(f"members:     {listed}")
    if wavelengths:
        listed = ", ".join(str(wavelength) for wavelength in wavelengths)
        click.echo(f"wavelengths: {listed} nm")


def format_steps(steps: list[timedelta]) -> str:
    """Steps separated by commas. Three or more steps with the same spacing
    are written as a series.
    """
    # Put steps with the same spacing into one group.
    groups: list[list[timedelta]] = []
    for step in steps:
        if not groups:
            groups.append([step])
        elif len(groups[-1]) == 1:
            groups[-1].append(step)
        elif step - groups[-1][-1] == groups[-1][1] - groups[-1][0]:
            groups[-1].append(step)
        else:
            groups.append([step])

    parts = []
    for group in groups:
        if len(group) >= 3:
            first = format_duration(group[0])
            last = format_duration(group[-1])
            every = format_duration(group[1] - group[0])
            parts.append(f"{first}..{last}/{every}")
        else:
            for step in group:
                parts.append(format_duration(step))
    return ", ".join(parts)
