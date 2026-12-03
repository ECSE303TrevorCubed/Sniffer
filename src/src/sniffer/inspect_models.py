"""Inspect the exported ONNX models and replay the dataset offline (no sensor)."""

# onnx/onnxruntime and the sidecar JSON are partially or fully untyped.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnusedCallResult=false

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast

import numpy as np
import onnx
import onnxruntime as rt
from onnx import numpy_helper

from .dataset import load_dataset

if TYPE_CHECKING:
    import argparse

    import pandas as pd


class ModelMeta(TypedDict):
    """Sidecar JSON written next to each ONNX model at train time."""

    features: list[str]
    classes: list[str]


def inspect_model(
    model_path: Path, json_export_path: Path | None = None
) -> tuple[rt.InferenceSession, ModelMeta]:
    """Print model metadata and tensors; optionally dump weights to JSON.

    Returns:
        The ONNX runtime session and the sidecar metadata.

    """
    with model_path.with_suffix(".json").open(encoding="utf-8") as f:
        meta: ModelMeta = json.load(f)

    sess = rt.InferenceSession(model_path)
    model = onnx.load(model_path)

    print(f"=== {model_path.name} ===")
    print("Features:", meta["features"])
    print("Classes:", meta["classes"])
    for inp in sess.get_inputs():
        print(f"Input: {inp.name} {inp.shape} ({inp.type})")
    for out in sess.get_outputs():
        print(f"Output: {out.name} {out.shape} ({out.type})")

    tensors = []
    for init in model.graph.initializer:
        arr = numpy_helper.to_array(init)
        print(f"Tensor {init.name}: shape {list(arr.shape)}")
        if arr.dtype.kind in "iuf":
            values = np.round(arr.astype(float), 6).tolist()
        else:
            values = [str(v) for v in arr.tolist()]
        tensors.append({
            "name": init.name,
            "shape": list(arr.shape),
            "values": values,
        })

    if json_export_path:
        with json_export_path.open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "model": model_path.name,
                    "features": meta["features"],
                    "classes": meta["classes"],
                    "tensors": tensors,
                },
                f,
                indent=2,
            )
        print(f"Exported readable weights to {json_export_path}")

    return sess, meta


def replay_accuracy(sess: rt.InferenceSession, x: pd.DataFrame) -> np.ndarray:
    """Replay every dataset row through the model.

    Returns:
        The predicted label for every row.

    """
    input_name = sess.get_inputs()[0].name
    outputs = sess.run(None, {input_name: x.to_numpy(dtype=np.float32)})
    return cast("np.ndarray", outputs[0]).ravel()


def main(args: argparse.Namespace) -> None:
    """Inspect both ONNX models and replay the dataset against them."""
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nn_sess, nn_meta = inspect_model(
        out_dir / "odor_model_nn.onnx", out_dir / "nn_weights_export.json"
    )
    print()
    rf_sess, _ = inspect_model(out_dir / "odor_model.onnx")

    # Offline replay test on saved master CSVs (no sensor required)
    df = load_dataset(args.data_dir)
    x_all = cast("pd.DataFrame", df[nn_meta["features"]])
    y_true = df["Label"].to_numpy()

    nn_preds = replay_accuracy(nn_sess, x_all)
    rf_preds = replay_accuracy(rf_sess, x_all)

    print(f"\n=== OFFLINE REPLAY TEST ({len(df)} total rows) ===")
    print(f"Neural Network Accuracy: {(nn_preds == y_true).mean() * 100:.2f}%")
    print(f"Random Forest Accuracy:  {(rf_preds == y_true).mean() * 100:.2f}%")
