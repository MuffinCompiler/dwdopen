"""The `dwdopen nwp` commands against the fake server in conftest.py."""

import logging
from datetime import timedelta
from decimal import Decimal

import pytest
from click.testing import CliRunner

from dwdopen.cli import main
from dwdopen.cli.nwp import format_levels, format_steps


def run(*args):
    """Run `dwdopen ARGS...` and return click's Result."""
    return CliRunner().invoke(main, list(args), prog_name="dwdopen")


def test_models_prints_one_name_per_line(fake_dwd):
    result = run("nwp", "models")
    assert result.exit_code == 0
    assert result.stdout == "icon-art\nicon-eu\nicon-eu-eps\n"


def test_params_prints_one_name_per_line(fake_dwd):
    result = run("nwp", "params", "icon-eu")
    assert result.exit_code == 0
    assert result.stdout == "T\nTOT_PREC\nT_2M\n"


def test_params_takes_the_model_in_any_case(fake_dwd):
    assert run("nwp", "params", "ICON-EU").stdout == "T\nTOT_PREC\nT_2M\n"


def test_params_of_an_unknown_model_suggests_the_right_one(fake_dwd):
    result = run("nwp", "params", "icon-uu")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: unknown model 'icon-uu'")
    assert "icon-eu" in result.stderr


def test_params_needs_a_model(fake_dwd):
    result = run("nwp", "params")
    assert result.exit_code == 2
    assert "Missing argument 'MODEL'" in result.stderr


def test_params_filter_matches_part_of_the_name_in_any_case(fake_dwd):
    result = run("nwp", "params", "icon-eu", "prec")
    assert result.exit_code == 0
    assert result.stdout == "TOT_PREC\n"


def test_params_filter_matching_nothing_prints_nothing(fake_dwd):
    result = run("nwp", "params", "icon-eu", "CLCT")
    assert result.exit_code == 0
    assert result.stdout == ""


def test_runs_prints_one_run_per_line_oldest_first(fake_dwd):
    result = run("nwp", "runs", "icon-eu")
    assert result.exit_code == 0
    assert result.stdout == "2026-10-27T00:00Z\n2026-10-27T06:00Z\n"


def test_runs_of_an_unknown_model_exits_1(fake_dwd):
    result = run("nwp", "runs", "icon-uu")
    assert result.exit_code == 1
    assert result.stderr.startswith("Error: unknown model 'icon-uu'")


def test_runs_of_one_parameter(fake_dwd):
    result = run("nwp", "runs", "icon-eu", "--param", "t_2m")
    assert result.exit_code == 0
    assert result.stdout == "2026-10-27T00:00Z\n2026-10-27T06:00Z\n"


def test_runs_of_a_parameter_on_levels(fake_dwd):
    assert run("nwp", "runs", "icon-eu", "-p", "T").exit_code == 0


def test_runs_of_an_unknown_parameter_exits_1(fake_dwd):
    result = run("nwp", "runs", "icon-eu", "-p", "T_3M")
    assert result.exit_code == 1
    assert result.stderr.startswith("Error: unknown parameter 'T_3M'")


def test_info_of_a_parameter_on_two_level_types(fake_dwd):
    result = run("nwp", "info", "icon-eu", "t")
    assert result.exit_code == 0
    assert result.stdout == (
        "model:       icon-eu\n"
        "parameter:   T\n"
        "levels:      pressure (100): 500, 850 hPa\n"
        "             model (150): 60, 61\n"
    )


def test_info_of_a_2d_field(fake_dwd):
    result = run("nwp", "info", "icon-eu", "T_2M")
    assert "levels:      none, a single-level (2-D) field\n" in result.stdout


def test_info_shows_wavelengths(fake_dwd):
    result = run("nwp", "info", "icon-art", "SAT_BSC_DUST")
    assert result.stdout.endswith("wavelengths: 532, 1064 nm\n")


def test_info_of_an_unknown_parameter_exits_1(fake_dwd):
    result = run("nwp", "info", "icon-eu", "T_3M")
    assert result.exit_code == 1
    assert result.stderr.startswith("Error: unknown parameter 'T_3M'")


@pytest.mark.parametrize(
    ("levels", "text"),
    [
        ([], ""),
        (["500", "850"], "500, 850"),
        (["1", "2", "3", "4"], "1..4"),
        (["1", "2", "5", "6", "7"], "1, 2, 5..7"),
        (["0.0", "0.005", "0.02"], "0, 0.005, 0.02"),
        (["147.48", "238.42"], "147.48, 238.42"),
    ],
)
def test_format_levels(levels, text):
    assert format_levels([Decimal(level) for level in levels]) == text


def test_get_writes_one_file_and_prints_only_its_path(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "-s", "0h..3h", "-o", str(tmp_path)
    )
    assert result.exit_code == 0
    written = list(tmp_path.iterdir())
    assert len(written) == 1
    assert written[0].name.startswith("icon-eu_2026-10-27T0600_T_2M_single_0h-3h_")
    assert result.stdout == f"{written[0]}\n"

    assets, destination, combine = fake_dwd.calls[0]
    hours = [asset.step.total_seconds() / 3600 for asset in assets]
    assert hours == [0, 3]


def test_get_writes_to_the_current_directory_by_default(
    fake_dwd, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    result = run("nwp", "get", "icon-eu", "T_2M", "-s", "0h")
    assert result.exit_code == 0
    assert (tmp_path / result.stdout.strip()).is_file()


def test_get_again_skips_the_download(fake_dwd, tmp_path):
    args = ["nwp", "get", "icon-eu", "T_2M", "-s", "0h", "-o", str(tmp_path)]
    first = run(*args)
    second = run(*args)
    assert second.exit_code == 0
    assert second.stdout == first.stdout
    assert len(fake_dwd.calls) == 1


def test_get_two_parameters_into_a_named_file(fake_dwd, tmp_path):
    target = tmp_path / "both.grib2"
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "TOT_PREC", "-s", "0h", "-o", str(target)
    )
    assert result.exit_code == 0
    assert result.stdout == f"{target}\n"
    assets, destination, combine = fake_dwd.calls[0]
    assert len(assets) == 2


def test_get_needs_steps(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T_2M")
    assert result.exit_code == 2
    assert "Missing option '-s' / '--steps'" in result.stderr


def test_get_with_badly_written_steps_is_a_usage_error(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T_2M", "-s", "6h/3h")
    assert result.exit_code == 2
    assert "Invalid value for '-s' / '--steps'" in result.stderr
    assert fake_dwd.calls == []


def test_get_with_an_unknown_duration_exits_1(fake_dwd):
    # select() checks the durations, so this is a DWDOpenError.
    result = run("nwp", "get", "icon-eu", "T_2M", "-s", "6x")
    assert result.exit_code == 1
    assert result.stderr.startswith("Error: ")
    assert fake_dwd.calls == []


def test_get_with_steps_that_match_nothing_exits_1(fake_dwd, tmp_path):
    # The fake publishes 0h, 3h and 6h, so 4h..5h matches nothing in any run.
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "-s", "4h..5h", "-o", str(tmp_path)
    )
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: no run of 'icon-eu' satisfies")
    assert "It has 3 step(s), 0h to 6h" in result.stderr
    assert fake_dwd.calls == []


def test_get_dry_run_shows_the_plan_and_downloads_nothing(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-eu", "t_2m", "-s", "all", "-o", str(tmp_path),
        "--dry-run",
    )
    assert result.exit_code == 0
    assert result.stdout == (
        "run:         2026-10-27T06:00Z\n"
        "parameters:  T_2M\n"
        "files:       3, 2.9 KB\n"
        "steps:       0h..6h/3h\n"
    )
    assert fake_dwd.calls == []
    assert list(tmp_path.iterdir()) == []


def test_get_dry_run_shows_members(fake_dwd):
    result = run("nwp", "get", "icon-eu-eps", "T_2M", "-s", "0h", "--dry-run")
    assert "members:     1..3\n" in result.stdout


def test_get_dry_run_shows_wavelengths(fake_dwd):
    result = run("nwp", "get", "icon-art", "SAT_BSC_DUST", "-s", "0h", "--dry-run")
    assert "wavelengths: 532, 1064 nm\n" in result.stdout


HOURS = [timedelta(hours=hours) for hours in range(0, 79)]
THREE_HOURLY = [timedelta(hours=hours) for hours in range(81, 121, 3)]


@pytest.mark.parametrize(
    ("steps", "text"),
    [
        ([timedelta(0)], "0h"),
        ([timedelta(0), timedelta(hours=6)], "0h, 6h"),
        ([timedelta(hours=hours) for hours in (0, 3, 6)], "0h..6h/3h"),
        (HOURS + THREE_HOURLY, "0h..78h/1h, 81h..120h/3h"),
        ([timedelta(minutes=minutes) for minutes in range(0, 61, 15)], "0h..1h/15m"),
        ([timedelta(hours=hours) for hours in (0, 1, 2, 3, 9)], "0h..3h/1h, 9h"),
    ],
)
def test_format_steps(steps, text):
    assert format_steps(steps) == text


def test_get_on_one_pressure_level(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-eu", "T", "-t", "pressure", "-l", "850", "-s", "0h",
        "-o", str(tmp_path),
    )
    assert result.exit_code == 0
    assets, destination, combine = fake_dwd.calls[0]
    assert [asset.level for asset in assets] == [850]


def test_get_dry_run_shows_the_levels_with_their_unit(fake_dwd):
    result = run(
        "nwp", "get", "icon-eu", "T", "-t", "pressure", "-s", "0h", "--dry-run"
    )
    assert result.exit_code == 0
    assert result.stdout == (
        "run:         2026-10-27T06:00Z\n"
        "parameters:  T\n"
        "files:       2, 2.0 KB\n"
        "steps:       0h\n"
        "levels:      pressure (100): 500, 850 hPa\n"
    )


@pytest.mark.parametrize(
    ("level_type", "levels_line"),
    [
        ("150", "levels:      model (150): 60, 61\n"),
        ("PRESSURE", "levels:      pressure (100): 500, 850 hPa\n"),
    ],
)
def test_get_takes_a_grib_code_or_an_alias_in_any_case(
    fake_dwd, level_type, levels_line
):
    result = run(
        "nwp", "get", "icon-eu", "T", "-t", level_type, "-s", "0h", "--dry-run"
    )
    assert result.exit_code == 0
    assert levels_line in result.stdout


def test_get_takes_a_range_of_levels(fake_dwd):
    result = run(
        "nwp", "get", "icon-eu", "T", "-t", "model", "-l", "61..", "-s", "0h",
        "--dry-run",
    )
    assert "levels:      model (150): 61\n" in result.stdout


def test_get_needs_a_level_type_when_a_parameter_has_two(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T", "-s", "0h", "--dry-run")
    assert result.exit_code == 1
    assert "level type is ambiguous" in result.stderr
    assert "-t on the command line" in result.stderr


def test_get_with_badly_written_levels_is_a_usage_error(fake_dwd):
    result = run(
        "nwp", "get", "icon-eu", "T", "-t", "pressure", "-l", "85o", "-s", "0h"
    )
    assert result.exit_code == 2
    assert "Invalid value for '-l' / '--levels': '85o'" in result.stderr


def test_get_one_member(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-eu-eps", "T_2M", "-m", "2", "-s", "0h",
        "-o", str(tmp_path),
    )
    assert result.exit_code == 0
    assets, destination, combine = fake_dwd.calls[0]
    assert [asset.member for asset in assets] == [2]


@pytest.mark.parametrize(
    ("members", "members_line"),
    [
        ("1,2", "members:     1, 2\n"),
        ("1..3/2", "members:     1, 3\n"),
        ("2..", "members:     2, 3\n"),
    ],
)
def test_get_takes_members_written_like_the_steps(fake_dwd, members, members_line):
    result = run(
        "nwp", "get", "icon-eu-eps", "T_2M", "-m", members, "-s", "0h",
        "--dry-run",
    )
    assert result.exit_code == 0
    assert members_line in result.stdout


def test_get_members_of_a_model_without_members_exits_1(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T_2M", "-m", "1", "-s", "0h")
    assert result.exit_code == 1
    assert "has no ensemble members" in result.stderr


def test_get_a_member_the_model_does_not_have_exits_1(fake_dwd):
    result = run("nwp", "get", "icon-eu-eps", "T_2M", "-m", "7", "-s", "0h")
    assert result.exit_code == 1
    assert "no ensemble member 7. This model has members 1..3" in result.stderr


def test_get_with_badly_written_members_is_a_usage_error(fake_dwd):
    result = run("nwp", "get", "icon-eu-eps", "T_2M", "-m", "1.5", "-s", "0h")
    assert result.exit_code == 2
    assert "Invalid value for '-m' / '--members': '1.5'" in result.stderr


def test_get_one_wavelength(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-art", "SAT_BSC_DUST", "-w", "532", "-s", "0h",
        "-o", str(tmp_path),
    )
    assert result.exit_code == 0
    assets, destination, combine = fake_dwd.calls[0]
    assert [asset.wavelength for asset in assets] == [532]


def test_get_a_list_of_wavelengths(fake_dwd):
    result = run(
        "nwp", "get", "icon-art", "SAT_BSC_DUST", "-w", "532,1064", "-s", "0h",
        "--dry-run",
    )
    assert result.exit_code == 0
    assert "wavelengths: 532, 1064 nm\n" in result.stdout


def test_get_a_range_of_wavelengths_is_a_usage_error(fake_dwd):
    result = run(
        "nwp", "get", "icon-art", "SAT_BSC_DUST", "-w", "532..1064", "-s", "0h"
    )
    assert result.exit_code == 2
    assert "write one wavelength or a list" in result.stderr


def test_get_wavelengths_of_a_parameter_without_them_exits_1(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T_2M", "-w", "532", "-s", "0h")
    assert result.exit_code == 1
    assert "wavelengths were given but T_2M" in result.stderr


def test_get_a_wavelength_the_parameter_does_not_have_exits_1(fake_dwd):
    result = run(
        "nwp", "get", "icon-art", "SAT_BSC_DUST", "-w", "600", "-s", "0h"
    )
    assert result.exit_code == 1
    assert "has no wavelength 600 nm. Available: 532, 1064 nm" in result.stderr


@pytest.mark.parametrize("run_text", ["2026-10-27T00:00", "2026-10-27T00:00Z"])
def test_get_from_an_older_run(fake_dwd, run_text):
    # The newest run of the fake is 06:00, and "nwp runs" prints the Z form.
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "-r", run_text, "-s", "0h", "--dry-run"
    )
    assert result.exit_code == 0
    assert result.stdout.startswith("run:         2026-10-27T00:00Z\n")


def test_get_from_an_older_run_names_the_file_after_it(fake_dwd, tmp_path):
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "-r", "2026-10-27T00:00", "-s", "0h",
        "-o", str(tmp_path),
    )
    assert result.exit_code == 0
    assert "icon-eu_2026-10-27T0000_T_2M" in result.stdout


def test_get_from_a_run_that_is_no_time_exits_1(fake_dwd):
    result = run("nwp", "get", "icon-eu", "T_2M", "-r", "yesterday", "-s", "0h")
    assert result.exit_code == 1
    assert "could not parse run 'yesterday'" in result.stderr


def test_get_with_a_missing_step_skips_every_run(fake_dwd):
    # The fake publishes 0h, 3h and 6h, so 9h is missing in every run.
    result = run("nwp", "get", "icon-eu", "T_2M", "-s", "0h..9h/3h")
    assert result.exit_code == 1
    assert "missing 1 requested step(s): T_2M 9h" in result.stderr
    assert fake_dwd.calls == []


def test_get_partial_downloads_the_rest_and_warns_once(
    fake_dwd, tmp_path, caplog
):
    with caplog.at_level(logging.WARNING, logger="dwdopen"):
        result = run(
            "nwp", "get", "icon-eu", "T_2M", "-s", "0h..9h/3h", "--partial",
            "-o", str(tmp_path),
        )
    assert result.exit_code == 0
    assets, destination, combine = fake_dwd.calls[0]
    hours = [asset.step.total_seconds() / 3600 for asset in assets]
    assert hours == [0, 3, 6]

    warnings = [record.getMessage() for record in caplog.records]
    assert warnings == [
        "run 2026-10-27T06:00Z is missing 1 requested step(s): T_2M 9h. "
        "Continuing without them (partial)"
    ]


def test_get_partial_dry_run_shows_what_is_missing(fake_dwd):
    result = run(
        "nwp", "get", "icon-eu", "T_2M", "-s", "0h..9h/3h", "--partial",
        "--dry-run",
    )
    assert result.exit_code == 0
    assert "steps:       0h..6h/3h\nmissing:     9h\n" in result.stdout
