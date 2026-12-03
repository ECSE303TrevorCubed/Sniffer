"""Run live odor predictions from the BME688 using an ONNX model."""

# The heater profile JSON and argparse Namespace are untyped; onnxruntime is
# partially typed, while bme68x_rs ships complete type stubs.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnusedCallResult=false, reportImplicitStringConcatenation=false

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import bme68x_rs
import numpy as np
import onnxruntime as rt

from .sensor import iter_sweeps, load_heater_profile

if TYPE_CHECKING:
    import argparse
    from io import TextIOBase


class _PredictCtx(NamedTuple):
    """Static context for scoring and logging one sweep."""

    sess: rt.InferenceSession
    classes: list[str]
    label: str
    max_sweeps: int
    model_name: str


def predict_sweep(
    sess: rt.InferenceSession, gas_values: list[float], classes: list[str]
) -> tuple[str, float, str]:
    """Run one sweep through the model.

    Returns:
        The predicted label, its confidence in %, and a per-class breakdown.

    """
    input_name = sess.get_inputs()[0].name
    x_live = np.array([gas_values], dtype=np.float32)
    outputs = sess.run(None, {input_name: x_live})
    labels = cast("np.ndarray", outputs[0])
    probs = cast("np.ndarray", outputs[1])
    pred = str(labels[0])
    probs_row = probs[0]
    conf = float(max(probs_row)) * 100.0
    prob_str = " | ".join(
        f"{c}: {p * 100:.1f}%" for c, p in zip(classes, probs_row, strict=True)
    )
    return pred, conf, prob_str


def _log_prediction_row(
    ctx: _PredictCtx, f: TextIOBase, sweep_count: int, gas_values: list[float]
) -> None:
    """Score one sweep, print the result, and append a log row."""
    pred, conf, prob_str = predict_sweep(ctx.sess, gas_values, ctx.classes)
    print(
        f"Sweep #{sweep_count}/{ctx.max_sweeps}"
        f" | Pred: {pred.upper()} ({conf:.1f}%) [{prob_str}]"
    )
    f.write(
        f"{time.strftime('%Y-%m-%d %H:%M:%S')},{ctx.model_name},"
        f"{ctx.label},{sweep_count},{pred},{conf:.1f}\n"
    )
    f.flush()


def main(args: argparse.Namespace) -> None:
    """Log live predictions for incoming sweeps until the sweep limit/Ctrl+C.

    Raises:
        ValueError: If the heater profile and model feature counts differ.

    """
    model_path = Path(args.model)
    with model_path.with_suffix(".json").open(encoding="utf-8") as f:
        meta = json.load(f)

    sess = rt.InferenceSession(model_path)
    print(f"Loaded ONNX model from: {model_path} | Classes: {meta['classes']}")

    profile = load_heater_profile(args.config)
    num_steps = len(profile.temps)
    if num_steps != len(meta["features"]):
        raise ValueError(
            f"Heater profile has {num_steps} steps"
            f" but model expects {len(meta['features'])} features"
        )

    sensor = bme68x_rs.BME68X()
    sensor.set_heatr_conf(
        bme68x_rs.BME68X_ENABLE,
        profile.temps,
        profile.multipliers,
        bme68x_rs.BME68X_PARALLEL_MODE,
        profile.shared_duration_ms,
    )

    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(
        f"\nLogging up to {args.sweeps} live sweeps for '{args.label}'"
        f" to {log_path} (Ctrl+C to stop early)...\n"
    )

    ctx = _PredictCtx(sess, meta["classes"], args.label, args.sweeps, model_path.name)
    sweep_count = 0
    with log_path.open("a", encoding="utf-8") as f:
        # open("a") creates the file if missing; an empty file needs the header.
        if log_path.stat().st_size == 0:
            f.write("Timestamp,Model,Actual_Label,Sweep,Prediction,Confidence(%)\n")
        try:
            for sweep_count, gas_values, _ in iter_sweeps(
                sensor, num_steps, args.sweeps
            ):
                _log_prediction_row(ctx, f, sweep_count, gas_values)
        except KeyboardInterrupt:
            print(
                f"\nStopped early by user:"
                f" {sweep_count} predictions logged to {log_path}."
            )
        else:
            print(
                f"\nReached {args.sweeps}-sweep limit"
                " (bme68x-rs has no C-driver leak). Finished cleanly!"
            )
