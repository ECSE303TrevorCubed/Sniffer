"""Collect labeled BME688 sweeps into a dataset CSV (runs on the sensor host)."""

# The heater profile JSON and argparse Namespace are untyped; bme68x_rs is typed.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnusedCallResult=false, reportImplicitStringConcatenation=false

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import bme68x_rs

from .sensor import iter_sweeps, load_heater_profile

if TYPE_CHECKING:
    import argparse
    from io import TextIOBase

    from .sensor import EnvReading


class _CollectCtx(NamedTuple):
    """Static context for formatting one collected sweep row."""

    temps: list[int]
    label: str
    max_sweeps: int


def _write_sweep_row(
    ctx: _CollectCtx,
    f: TextIOBase,
    sweep_count: int,
    gas_values: list[float],
    env: EnvReading,
) -> None:
    """Write one sweep row to the CSV and print a progress line."""
    ts = int(time.time() * 1000)
    gas_str = ",".join(f"{v:.3f}" for v in gas_values)
    f.write(
        f"{ctx.label},{ts},{env.temp:.2f},{env.humidity:.2f},"
        f"{env.pressure:.2f},{gas_str}\n"
    )
    f.flush()
    step1 = min(1, len(ctx.temps) - 1)
    last = len(ctx.temps) - 1
    print(
        f"Sweep #{sweep_count}/{ctx.max_sweeps} [{ctx.label}]"
        f" | Step0({ctx.temps[0]}C): {gas_values[0]:.2f}k"
        f" -> Step{step1}({ctx.temps[step1]}C): {gas_values[step1]:.2f}k"
        f" -> Step{last}({ctx.temps[last]}C): {gas_values[last]:.2f}k"
    )


def main(args: argparse.Namespace) -> None:
    """Append labeled sweeps from the sensor to the master dataset CSV."""
    profile = load_heater_profile(args.config)

    sensor = bme68x_rs.BME68X()
    sensor.set_heatr_conf(
        bme68x_rs.BME68X_ENABLE,
        profile.temps,
        profile.multipliers,
        bme68x_rs.BME68X_PARALLEL_MODE,
        profile.shared_duration_ms,
    )

    num_steps = len(profile.temps)
    log_path = Path(args.data_dir) / f"dataset_{args.label}_master.csv"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    step_cols = ",".join(
        f"Gas_Step_{i}_{profile.temps[i]}C(kOhm)" for i in range(num_steps)
    )
    header = f"Label,Timestamp(ms),Raw_Temp,Raw_Hum,Raw_Press,{step_cols}\n"

    print(f"\nAppending {args.sweeps} sweeps of '{args.label}' to {log_path}...\n")

    ctx = _CollectCtx(profile.temps, args.label, args.sweeps)
    sweep_count = 0
    with log_path.open("a", encoding="utf-8") as f:
        # open("a") creates the file if missing; an empty file needs the header.
        if log_path.stat().st_size == 0:
            f.write(header)
        try:
            for sweep_count, gas_values, env in iter_sweeps(
                sensor, num_steps, args.sweeps
            ):
                _write_sweep_row(ctx, f, sweep_count, gas_values, env)
        except KeyboardInterrupt:
            print(f"\nStopped early: {sweep_count} sweeps saved to {log_path}.")
        else:
            print(f"\nBatch complete: {sweep_count} sweeps appended to {log_path}.")
