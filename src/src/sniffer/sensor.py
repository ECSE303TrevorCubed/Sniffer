"""Shared sensor helpers for the BME688 host: profile loading and sweep capture."""

# bme68x and the .bmeconfig JSON are untyped.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnknownParameterType=false

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator

    from bme68x import BME68X


class HeaterProfile(NamedTuple):
    """First heater profile from a .bmeconfig file."""

    profile_id: str
    temps: list[int]
    durs: list[int]


class EnvReading(NamedTuple):
    """Ambient readings reported alongside a gas sample."""

    temp: float
    humidity: float
    pressure: float


def load_heater_profile(config_path: str) -> HeaterProfile:
    """Read heater temperatures and durations from a .bmeconfig file.

    Returns:
        The first heater profile in the file.

    """
    with Path(config_path).open(encoding="utf-8") as f:
        cfg = json.load(f)
    profile = cfg["configBody"]["heaterProfiles"][0]
    vectors = profile["temperatureTimeVectors"]
    heater = HeaterProfile(
        str(profile.get("id", "default")),
        [int(step[0]) for step in vectors],
        [int(step[1]) for step in vectors],
    )
    print(f"Loaded profile '{heater.profile_id}' with {len(heater.temps)} steps:")
    print(f"Temps (C): {heater.temps}")
    print(f"Durations (x140ms): {heater.durs}")
    return heater


def iter_sweeps(
    sensor: BME68X, num_steps: int, max_sweeps: int
) -> Iterator[tuple[int, list[float], EnvReading]]:
    """Yield each complete heater sweep until max_sweeps is reached.

    Yields:
        The 1-based sweep number, one gas resistance per heater step,
        and the ambient readings reported with the final step.

    """
    current_sweep: dict[int, float] = {}
    env = EnvReading(0.0, 0.0, 0.0)
    sweep_count = 0
    while sweep_count < max_sweeps:
        print("getting data")
        data_list = sensor.get_data()
        if isinstance(data_list, dict):
            data_list = [data_list]
        for sample in data_list or []:
            gas_res = sample.get("raw_gas", 0.0)
            step_idx = sample.get("gas_index", -1)
            if gas_res > 0 and 0 <= step_idx < num_steps:
                current_sweep[step_idx] = gas_res
                env = EnvReading(
                    sample.get("raw_temperature", 0.0),
                    sample.get("raw_humidity", 0.0),
                    sample.get("raw_pressure", 0.0),
                )
                if len(current_sweep) == num_steps:
                    gas_values = [current_sweep[i] for i in range(num_steps)]
                    current_sweep.clear()
                    sweep_count += 1
                    yield sweep_count, gas_values, env
        time.sleep(0.1)
