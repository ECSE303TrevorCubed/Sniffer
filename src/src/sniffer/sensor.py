"""Shared sensor helpers for the BME688 host: profile loading and sweep capture."""

# The profile JSON is only partially typed at the boundary; bme68x_rs itself
# ships complete type stubs.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnknownParameterType=false, reportExplicitAny=false, reportImplicitStringConcatenation=false

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, cast

from bme68x_rs import BME68X, IncompleteSweepError

if TYPE_CHECKING:
    from collections.abc import Iterator

# bme68x-rs 0.1.0 feeds parallel durations through `encode_gas_wait()`, which
# is the identity for 0..=63. Bosch's GAS_WAIT repetition bytes are normally
# in that range.
MAX_PARALLEL_MULTIPLIER = 63
MAX_HEATER_STEPS = 10
MAX_HEATER_TEMP_C = 400
MAX_SHARED_DURATION_MS = 65_535


class HeaterProfile(NamedTuple):
    """A heater profile in a form the runtime accepts.

    ``multipliers`` are Bosch parallel-mode ``GAS_WAIT`` repetition
    multipliers, not milliseconds. A step lasts roughly
    ``multiplier * time_base_ms``.
    """

    profile_id: str
    temps: list[int]
    multipliers: list[int]
    time_base_ms: int = 140
    shared_duration_ms: int | None = None

    @property
    def durations_ms(self) -> list[int]:
        """Approximate step durations in milliseconds."""
        return [multiplier * self.time_base_ms for multiplier in self.multipliers]


class EnvReading(NamedTuple):
    """Ambient readings reported alongside a gas sample."""

    temp: float
    humidity: float
    pressure: float


def load_heater_profile(config_path: str) -> HeaterProfile:
    """Read a heater profile from our JSON format.

    Our format looks like:

    ```json
    {
      "id": "heater_354",
      "time_base_ms": 140,
      "shared_duration_ms": 99,
      "temperatures_c": [320, 100, 100, 100, 200, 200, 200, 320, 320, 320],
      "gas_wait_multipliers": [5, 2, 10, 30, 5, 5, 5, 5, 5, 5]
    }
    ```

    ``durations_ms`` may be used instead of ``gas_wait_multipliers``; it is
    converted to multipliers using ``time_base_ms``.

    Returns:
        The first heater profile in the file.

    """
    with Path(config_path).open(encoding="utf-8") as f:
        raw = json.load(f)
    cfg = cast("dict[str, Any]", raw)

    heater = _parse_heater_json(cfg)
    _validate_profile(heater)

    print(f"Loaded profile '{heater.profile_id}' with {len(heater.temps)} steps:")
    print(f"Temps (C): {heater.temps}")
    print(f"GAS_WAIT multipliers: {heater.multipliers}")
    print(f"Approx. durations (ms): {heater.durations_ms}")
    if heater.shared_duration_ms is not None:
        print(f"Shared duration (ms): {heater.shared_duration_ms}")
    return heater


def _parse_heater_json(cfg: dict[str, Any]) -> HeaterProfile:
    temperatures = cast("list[int]", cfg["temperatures_c"])
    time_base_ms = int(cfg.get("time_base_ms", 140))
    if time_base_ms <= 0:
        msg = f"time_base_ms must be positive, got {time_base_ms}"
        raise ValueError(msg)
    shared_raw = cfg.get("shared_duration_ms")
    shared_duration_ms = int(shared_raw) if shared_raw is not None else None

    if "gas_wait_multipliers" in cfg:
        multipliers = cast("list[int]", cfg["gas_wait_multipliers"])
    elif "durations_ms" in cfg:
        durations = cast("list[int]", cfg["durations_ms"])
        multipliers = [
            max(1, round(int(duration) / time_base_ms)) for duration in durations
        ]
    else:
        msg = "heater profile needs 'gas_wait_multipliers' or 'durations_ms'"
        raise ValueError(msg)

    return HeaterProfile(
        str(cfg.get("id", "default")),
        [int(value) for value in temperatures],
        [int(value) for value in multipliers],
        time_base_ms,
        shared_duration_ms,
    )


def _validate_profile(profile: HeaterProfile) -> None:
    if not 1 <= len(profile.temps) <= MAX_HEATER_STEPS:
        msg = (
            "heater profile must contain 1-"
            f"{MAX_HEATER_STEPS} temperatures, got {len(profile.temps)}"
        )
        raise ValueError(msg)
    if len(profile.multipliers) != len(profile.temps):
        msg = (
            "temperature and multiplier counts differ "
            f"({len(profile.temps)} != {len(profile.multipliers)})"
        )
        raise ValueError(msg)
    if profile.time_base_ms <= 0:
        msg = f"time_base_ms must be positive, got {profile.time_base_ms}"
        raise ValueError(msg)
    if any(not 0 <= temp <= MAX_HEATER_TEMP_C for temp in profile.temps):
        msg = (
            f"heater temperatures must be in 0..={MAX_HEATER_TEMP_C} C: "
            f"{profile.temps}"
        )
        raise ValueError(msg)
    if any(
        not 0 <= multiplier <= MAX_PARALLEL_MULTIPLIER
        for multiplier in profile.multipliers
    ):
        msg = (
            "GAS_WAIT multipliers must be in "
            f"0..={MAX_PARALLEL_MULTIPLIER}: {profile.multipliers}"
        )
        raise ValueError(msg)
    if profile.shared_duration_ms is not None and not (
        1 <= profile.shared_duration_ms <= MAX_SHARED_DURATION_MS
    ):
        msg = (
            "shared_duration_ms must be in "
            f"1..={MAX_SHARED_DURATION_MS}: {profile.shared_duration_ms}"
        )
        raise ValueError(msg)


def iter_sweeps(  # ruff: ignore[too-many-arguments]
    sensor: BME68X,
    num_steps: int,
    max_sweeps: int,
    *,
    timeout_ms: int = 15_000,
    max_consecutive_incomplete: int = 20,
    retry_delay_s: float = 0.5,
    max_retry_delay_s: float = 20.0,
) -> Iterator[tuple[int, list[float], EnvReading]]:
    """Yield each complete heater sweep until max_sweeps is reached.

    Yields:
        The 1-based sweep number, one gas resistance per heater step,
        and the ambient readings reported with the final step.

    Raises:
        IncompleteSweepError: After ``max_consecutive_incomplete`` failed
            sweeps in a row.
        RuntimeError: If the sensor returns a non-matching step count.

    """
    sweep_count = 0
    incomplete_count = 0

    while sweep_count < max_sweeps:
        try:
            fields = sensor.read_sweep(timeout_ms=timeout_ms)
        except IncompleteSweepError as exc:
            incomplete_count += 1
            delay_s = min(
                retry_delay_s * 2 ** (incomplete_count - 1), max_retry_delay_s
            )
            print(
                f"Skipping incomplete sweep "
                f"({incomplete_count}/{max_consecutive_incomplete}): {exc}; "
                f"retrying in {delay_s:.1f}s"
            )
            if incomplete_count >= max_consecutive_incomplete:
                raise
            time.sleep(delay_s)
            continue

        incomplete_count = 0

        if len(fields) != num_steps:
            msg = f"Expected {num_steps} heater steps, got {len(fields)}"
            raise RuntimeError(msg)

        gas_values = [field["gas_resistance"] for field in fields]
        if any(value <= 0 for value in gas_values):
            print(f"Skipping sweep with non-positive gas resistance: {gas_values}")
            continue

        final = fields[-1]
        env = EnvReading(
            final["temperature"],
            final["humidity"],
            final["pressure"],
        )
        sweep_count += 1
        yield sweep_count, gas_values, env
