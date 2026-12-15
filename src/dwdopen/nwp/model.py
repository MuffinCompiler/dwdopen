"""Model handle: discovery plus query construction."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from dwdopen.exceptions import (
    AmbiguousSelectionError,
    InvalidSelectorError,
    UnknownParameterError,
    resolve_name,
    unknown_name_message,
)
from dwdopen.nwp.catalogue import Catalogue
from dwdopen.nwp.durations import check_step_selector
from dwdopen.nwp.query import Query
from dwdopen.nwp.request import Downloader
from dwdopen.nwp.run import Run
from dwdopen.nwp.selectors import (
    LevelSelector,
    LevelType,
    LevelTypeLike,
    MemberSelector,
    StepSelector,
    WavelengthSelector,
    check_text_selector,
)

__all__ = ["Model", "ParameterInfo"]


@dataclass(frozen=True)
class ParameterInfo:
    """Catalogue metadata for one parameter of one model."""

    model: str
    name: str

    level_types: tuple[LevelType, ...] = ()
    """Level types this parameter appears under in the path, sorted by code.

    For example (pressure (100), model (150)) for T. Empty when DWD omits
    lvt1/lv1, which it does whenever a parameter has a single level.
    """

    wavelengths: tuple[int, ...] = ()
    """Wavelengths in nm, for example (532, 1064) for ICON-ART's
    SAT_BSC_DUST. Empty for nearly every parameter."""

    def is_multi_level(self) -> bool:
        return bool(self.level_types)

    def __repr__(self) -> str:
        # ParameterInfo('icon-eu', 'T', level_types=[pressure (100), model (150)])
        parts = [repr(self.model), repr(self.name)]
        if self.level_types:
            listed = ", ".join(str(level_type) for level_type in self.level_types)
            parts.append(f"level_types=[{listed}]")
        if self.wavelengths:
            listed = ", ".join(str(wavelength) for wavelength in self.wavelengths)
            parts.append(f"wavelengths=[{listed}] nm")
        return f"{type(self).__name__}({', '.join(parts)})"


class Model:
    """A handle on one NWP model.

    Obtain one from DWD().nwp.model(name), which validates the name against the
    catalogue first; this constructor trusts its input.
    """

    __slots__ = ("_catalogue", "_downloader", "_name")

    def __init__(
        self,
        name: str,
        catalogue: Catalogue,
        downloader: Downloader | None = None,
    ) -> None:
        self._name = name
        self._catalogue = catalogue
        self._downloader = downloader

    @property
    def name(self) -> str:
        return self._name

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._name!r})"

    def parameters(self) -> list[str]:
        """Parameter names available for this model, sorted.
        """
        return self._catalogue.parameters(self._name)

    def parameter(self, name: str) -> ParameterInfo:
        """Catalogue metadata for one parameter of this model.

        The name is validated, symmetrically with NWP.model.
        Available steps and members are NOT part of this object, as we treat
        them as not being part of a parameter. This comes from the DWD structure:
        In the path, steps and members are located BELOW the run. As the
        "static" parameter here is not checking available runs, the steps and
        members might have no definite answer.
        """
        parameter = self._resolve_parameter(name)
        # Wavelengths (ICON-ART) are directly under parameter.
        wavelengths = self._catalogue.wavelengths(self._name, parameter)
        return ParameterInfo(
            model=self._name,
            name=parameter,
            level_types=tuple(self._level_types(parameter)),
            wavelengths=tuple(wavelengths),
        )

    def _level_types(self, parameter: str) -> list[LevelType]:
        """The level types of a parameter. With wavelengths, they are below
        each wavelength. Just pick the first wavelength then.
        """
        wavelengths = self._catalogue.wavelengths(self._name, parameter)
        return self._catalogue.level_types(
            self._name,
            parameter,
            wavelength=wavelengths[0] if wavelengths else None,
        )

    def _resolve_parameter(self, parameter: str) -> str:
        """The catalogue's own spelling of a parameter name.
        The legacy layout wrote t_2m, where v1 writes now T_2M and DWD's
        manual uses both. Basically returns the canonical name.
        """
        available = self._catalogue.parameters(self._name)
        canonical = resolve_name(parameter, available)
        if canonical is None:
            raise UnknownParameterError(
                unknown_name_message(
                    "parameter",
                    parameter,
                    available,
                    context=f"model {self._name!r}",
                )
            )
        return canonical

    def levels(self, parameter: str, level_type: LevelTypeLike) -> list[Decimal]:
        """Level values this parameter is published on, in the unit select()
        takes: hPa for pressure, the index for model levels, metres for soil.
        """
        parameter = self._resolve_parameter(parameter)
        kind = LevelType.coerce(level_type)
        wavelengths = self._catalogue.wavelengths(self._name, parameter)
        server_levels = self._catalogue.levels(
            self._name,
            parameter,
            kind,
            wavelength=wavelengths[0] if wavelengths else None,
        )
        return [kind.to_user(value) for value in server_levels]

    def runs(self, *, parameter: str | None = None) -> list[Run]:
        """Runs currently visible, oldest first.

        Approximate by construction: DWD exposes runs per parameter, not per
        model, so this reflects whichever parameter is named. A run can appear here
        while it is still being published. Retention is short too: ICON-EU
        keeps 8 runs (~24 h), ICON-D2-RUC 32.
        runs()[-1] is the newest run listed, not necessarily a complete one.
        Use Query.latest_run() when you need a run that actually satisfies a
        specific selection.
        """
        with self._catalogue.snapshot():
            if parameter is None:
                return self._catalogue.runs(self._name)
            parameter = self._resolve_parameter(parameter)

            # As runs sit below level type, level, etc., just pick the first
            # one of these to reach and "probe" a run directory.
            wavelengths = self._catalogue.wavelengths(self._name, parameter)
            wavelength = wavelengths[0] if wavelengths else None
            level_types = self._catalogue.level_types(
                self._name, parameter, wavelength=wavelength
            )
            level_type = level_types[0] if level_types else None
            level = None
            if level_type is not None:
                levels = self._catalogue.levels(
                    self._name, parameter, level_type, wavelength=wavelength
                )
                level = levels[0]
            return self._catalogue.runs(
                self._name,
                parameter=parameter,
                level_type=level_type,
                level=level,
                wavelength=wavelength,
            )

    def select(
        self,
        parameters: str | Sequence[str],
        *,
        steps: StepSelector | None = None,
        level_type: LevelTypeLike | None = None,
        levels: LevelSelector | None = None,
        members: MemberSelector | None = None,
        wavelengths: WavelengthSelector | None = None,
    ) -> Query:
        """Describe what to retrieve.
        Parameter names are validated, so this does read the p/ listing.
        What it does not do is look at availability of runs or steps: that is
        resolve(), which is why one query can be resolved against several runs.

        ``level_type`` takes a GRIB code (100), an alias ("pressure") or a
        LevelType. It may be left out while the selection is unambiguous, i.e.
        while every named parameter is only available on one, and all on the same
        level type.
        ``levels`` is in the readable unit: hPa for pressure, the bare index for
        model levels, metres for soil.
        ``wavelengths`` (in nm) is only for the ICON-ART parameters that
        have them, such as SAT_BSC_DUST. Leaving it out means all of them. Specifying
        wavelengths on models/parameters without wavelengths raises an error.
        """
        # Validate steps and the other selectors before accessing the network.
        check_step_selector(steps)
        check_text_selector("levels", levels, "levels=[850, 500]")
        check_text_selector("members", members, "members=[1, 2]")
        check_text_selector("wavelengths", wavelengths, "wavelengths=532")

        wanted = (parameters,) if isinstance(parameters, str) else tuple(parameters)
        if not wanted:
            raise InvalidSelectorError("select() needs at least one parameter")

        wanted = tuple(self._resolve_parameter(parameter) for parameter in wanted)

        # Error out if wavelengths are given but not part of the model/parameter
        # selection.
        if wavelengths is not None:
            self._require_wavelengths(wanted)

        chosen_type = self._resolve_level_type(wanted, level_type, levels)
        return Query(
            self._catalogue,
            self._name,
            parameters=wanted,
            steps=steps,
            level_type=chosen_type,
            levels=levels,
            members=members,
            wavelengths=wavelengths,
            downloader=self._downloader,
        )

    def _require_wavelengths(self, parameters: tuple[str, ...]) -> None:
        """Raise InvalidSelectorError if wavelengths were given but a
        parameter has none.
        """
        # Collect parameter names without wavelengths.
        without = [
            parameter
            for parameter in parameters
            if not self._catalogue.wavelengths(self._name, parameter)
        ]
        if without:
            raise InvalidSelectorError(
                f"wavelengths were given but {', '.join(without)} in "
                f"{self._name!r} {'has' if len(without) == 1 else 'have'} none. "
                f"Only a few ICON-ART parameters, such as SAT_BSC_DUST, do."
            )

    def _resolve_level_type(
        self,
        parameters: tuple[str, ...],
        level_type: LevelTypeLike | None,
        levels: LevelSelector | None,
    ) -> LevelType | None:
        """Work out which vertical coordinate the selection means.
        Naming it explicitly always takes precedence. Leaving it out is allowed only if
        the level type is unambiguous. Every selected parameter must be available
        on the same level type, or on none at all.
        """
        per_parameter = {
            parameter: self._level_types(parameter) for parameter in parameters
        }

        if level_type is not None:
            chosen = LevelType.coerce(level_type)
            self._require_published_on(chosen, per_parameter)
            return chosen

        candidates = {lt for types in per_parameter.values() for lt in types}

        if not candidates:
            if levels is not None:
                flat = ", ".join(sorted(per_parameter))
                raise InvalidSelectorError(
                    f"levels were given but {flat} in {self._name!r} "
                    f"{'is' if len(per_parameter) == 1 else 'are'} published on "
                    f"a single level only, with no lvt1/lv1 in the path"
                )
            return None

        # A 2-D field has no lvt1 segment, so it cannot share a query with a
        # field that has one. Raise if mixed level types.
        single = sorted(p for p, types in per_parameter.items() if not types)
        if single:
            others = "; ".join(
                f"{parameter} on {', '.join(str(lt) for lt in types)}"
                for parameter, types in sorted(per_parameter.items())
                if types
            )
            raise InvalidSelectorError(
                f"{', '.join(single)} in {self._name!r} "
                f"{'is' if len(single) == 1 else 'are'} published on a single "
                f"level, but {others}. Select them separately"
            )

        if len(candidates) > 1:
            ordered = sorted(candidates, key=lambda c: c.code)
            listed = ", ".join(str(lt) for lt in ordered)
            spread = "; ".join(
                f"{parameter}: {', '.join(str(lt) for lt in types) or 'none'}"
                for parameter, types in sorted(per_parameter.items())
            )
            raise AmbiguousSelectionError(
                f"level type is ambiguous for this selection ({spread}). "
                f"Choose one of {listed}: level_type= in Python, -t on the "
                f"command line"
            )

        return candidates.pop()

    def _require_published_on(
        self,
        chosen: LevelType,
        per_parameter: dict[str, list[LevelType]],
    ) -> None:
        """Raise InvalidSelectorError if the chosen level type is not
        available for all the parameters.
        The usual case is a parameter that only exists on one of the two
        vertical coordinates. W is on model levels alone, and OMEGA is the
        pressure-level vertical velocity.
        """
        # Get all parameters that are not available on the chosen level type.
        wrong = {
            parameter: level_types
            for parameter, level_types in per_parameter.items()
            if chosen not in level_types
        }
        if not wrong:
            return

        details = "; ".join(
            f"{parameter} is on {', '.join(str(t) for t in types) or 'a single level'}"
            for parameter, types in sorted(wrong.items())
        )
        raise InvalidSelectorError(
            f"{', '.join(sorted(wrong))} in {self._name!r} "
            f"{'is' if len(wrong) == 1 else 'are'} not published on {chosen}. "
            f"{details}"
        )
