# Changelog

Versions follow [semantic versioning](https://semver.org/).

## 1.1.0 (unreleased)

- Fixed: a step range that matches nothing (for example `Between("4h", "5h")` on a model
   available every 3h), resolved to an empty plan. Downloading it then failed with
   "cannot name an empty plan". `resolve()` now raises `IncompleteRunError`.

## 1.0.1

- Fixed: selecting a 2-D field together with a field on a level type, for example
   `["T_2M", "OMEGA"]` or `["PS", "ECHOTOP"]` on ICON-D2, used the other field's level
   type for the 2-D field too, and failed with a 404 when resolving. `select()` now raises
   `InvalidSelectorError` and asks to select them separately.
- The level types 103 and 25 have names: `level_type="height"` (metres above ground,
   used by `SRH`, `WSHEAR_U` and `WSHEAR_V` on ICON-D2-RUC) and `level_type="echotop"`
   (dBZ, used by `ECHOTOP` on the ICON-D2 models).

## 1.0.0

Final fixes and usability improvements for 1.0.


- Removed `Model.latest_run()`. It returned the newest run listed, without checking
   that the run is complete, which is unintuitive. `model.runs()[-1]` for the
   newest listed run, or `query.latest_run()` for the newest run that has everything
   the query asks for.
- Removed `DownloadResult.total_size`, was duplicate of `bytes_downloaded`.
- A `Query` prints like the `select()` call that built it, with steps, level type,
   levels, members and wavelengths: `Query('icon-eu', ['T'], level_type='pressure',
   levels=[850, 500])`.
- The README is now a short overview with everyday examples. The details moved to
  [docs/guide.md](docs/guide.md), which also explains how to regrid the native ICON grid
  to lat-lon with CDO.
- Minutes in steps can also be written `min`: `"15min"`, `"1h30min"`.
- Shorter, readable output for runs and parameters.

## 0.5.1

- Pressure levels are now consistently in hPa when user facing. Only to build the path
   to the data on the server, the unit is converted into Pa as this is what the DWD
   server operates on.
- A mistyped option now raises `InvalidSelectorError` instead of silently failing or
   leading to unexpected behavior (e.g., `require="full"`, as full is not a defined
   keyword).
- `members=` on a deterministic model raises instead of being ignored.
- `Model.runs(parameter=...)` now works with only given a parameter. It then takes the 
   first level type and level to look for available runs.
- Every error is now a `DWDOpenError`. An unexpected directory layout raises
   `CatalogueError`.
- `select("T_2M")`: the parameters can be given positionally.
- A `Run` prints as `Run(2026-10-22T00:00Z)` instead of the full `datetime` repr.
- `NoMatchingRunError` from `latest_run()` says why the runs were skipped: for
   example, which fields are missing, or that a run is still being published.

## 0.5.0

- ICON-ART wavelengths: `SAT_BSC_DUST` and `CEIL_BSC_DUST`, which DWD publishes per
   wavelength (the `wvl1` path segment), can now be selected: `select(wavelengths=532)`.
- `ParameterInfo.qualifiers` (never filled) is replaced by `ParameterInfo.wavelengths`.
- `select()` no longer accepts arbitrary extra keywords. An unknown keyword is now a
   `TypeError`.

## 0.4.2

- `require="complete"` now checks every requested level and member. Before, a step
   counted as present as soon as one level had it, so a run DWD was still publishing
   could be accepted with fields missing. A step that some levels or members have and
   others lack is now also reported for `steps="all"` and `Between()`.
- Directory listings are tried up to 3 times when the server times out, drops the
   connection or answers with 429/5xx. A 404 is not retried.

## 0.4.1

- Downloads show their progress as a bar with download progress, bytes to
   transfer, the transfer rate and ETA. `DWD(progress=False)` turns it off.
- The final "saved" log line now includes the duration and the average rate.

## 0.4.0

- Implemented a two-level cache: Everything above the runs `r/` describes the structure
   of a model (parameters, levels...). These only change when DWD changes a model, so
   the cached structural state can be kept for the life of the catalogue. Everything
   else (runs, steps) can change on the server every minute, as runs are constantly
   published and deleted. These are kept no longer than the operation that reads it.
- One `resolve()` now sees one consistent view of the server instead of re-reading
   the listing between parameters, as a run could appear or expire halfway.
- This should reduce the number of http calls to resolve a request drastically.
- `Catalogue` implementations gain a `snapshot()` method, which returns a "handle" to
   the cache.

## 0.3.1

- `require="partial"` now warns which steps were missing instead of dropping them
   silently.
- Fixed every log line appearing twice once an application configured the root logger.

## 0.3.0

- `combine="parameter"` implemented which writes one file per parameter. Refactored
   the combining so it can conceptually group by any "group" now.
- `runs()` and `latest_run()` no longer need parameter and level type. Using some
   2-D fields as basic "probing" parameters, that are available on all models DWD offers.

## 0.2.3

- Added proper logging, and print some download info by default, so users do not think
  that the application hangs.
- Generated file names now contain the level type.
- Asking for a parameter on a level type it is not available on is now refused at
  the `select()` stage.

## 0.2.2

- README updated.
- Releases now publish automatically from a version tag.

## 0.2.1

- Lowered floor to Python 3.11.
- Packaging: added project URLs.
- Simplified some code and sugar.
- Moved from pre-alpha to alpha, added this changelog.

## 0.2.0

- Add support to download ensemble members. `members=` on `select()`, taking a number,
  a list, `Between`, `Every` or `"all"`.
- **`combine="member"`** writes one combined file per member, each named after it.
- Plans report members in their repr and in generated file names.

## 0.1.5

- Already-downloaded files are skipped. A file counts as done when its size matches
  the catalogue and it starts with `GRIB` and ends with `7777`.
- Generated file names end in a hash of the plan, which is what makes the check possible.
- `DownloadResult.assets_skipped` reports on how much has been skipped and how much needs
  to transfer.
- Interrupted downloads clean up the temporary folder(s).

## 0.1.4

- Added support for time-invariant fields.

## 0.1.3

- Generated file names. Give `combine="all"` a directory and it names the file after the
  model, run, selection and step range.
- `ResolvedRequest` and `Asset` print a readable summary instead of listing every asset.

## 0.1.2

- Model and parameter names are matched ignoring case, so `t_2m` and `T_2M` both work.
- `hours()` and `minutes()` convenience functions from plain numbers.
- A bare number as a step is refused with a message, as it might be ambiguous.

## 0.1.1

- Vertical levels: `level_type=` and `levels=`, in hPa for pressure, indices for model
  levels and metres for soil.
- `AmbiguousSelectionError` when a parameter exists on several level types and none was
  named.
- Level listings are fetched concurrently.

## 0.1.0

- First release. Model and parameter discovery, step selection, run resolution, and
  parallel downloads with atomic writes.
- Messages in a combined file are sorted time-major.
