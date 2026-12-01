"""Train the Random Forest odor classifier and export it as ONNX."""

# pandas/sklearn/matplotlib stubs leave parts of their APIs partially unknown.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAny=false, reportUnusedCallResult=false

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import matplotlib
import numpy as np
from skl2onnx import to_onnx
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
)
from sklearn.model_selection import train_test_split

from .data import load_dataset

if TYPE_CHECKING:
    import argparse

    import pandas as pd
    from onnx import ModelProto
    from sklearn.pipeline import Pipeline

matplotlib.use("Agg")

import matplotlib.pyplot as plt


def save_onnx(
    model: RandomForestClassifier | Pipeline,
    x_train: pd.DataFrame,
    feature_cols: list[str],
    model_path: Path,
) -> Path:
    """Serialize a fitted sklearn model to ONNX plus its JSON sidecar.

    Returns:
        The path of the sidecar JSON holding features and classes.

    """
    # Feed a float32 sample so the ONNX input is a single float tensor.
    # to_onnx() is unannotated upstream; it returns a ModelProto here.
    onnx_model = cast(
        "ModelProto",
        to_onnx(
            model,
            x_train.to_numpy(dtype=np.float32),
            options={"zipmap": False},
        ),
    )
    with model_path.open("wb") as f:
        f.write(onnx_model.SerializeToString())

    sidecar_path = model_path.with_suffix(".json")
    with sidecar_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "features": list(feature_cols),
                "classes": [str(c) for c in model.classes_],
            },
            f,
            indent=2,
        )
    return sidecar_path


def _plot_fingerprints(df: pd.DataFrame, feature_cols: list[str], path: Path) -> None:
    plt.figure(figsize=(10, 5))
    for label_name, group in df.groupby("Label"):
        mean_curve = group[feature_cols].mean()
        plt.plot(
            range(len(feature_cols)),
            mean_curve.to_numpy(dtype=float),
            marker="o",
            linewidth=2,
            label=label_name,
        )

    plt.title("BME688 10-Step Heater Resistance Fingerprint by Odor Class")
    plt.xlabel("Heater Step Index (0 to 9)")
    plt.ylabel("Gas Resistance (kOhm)")
    plt.xticks(
        range(len(feature_cols)),
        [c.replace("Gas_", "").replace("(kOhm)", "") for c in feature_cols],
        rotation=30,
    )
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()
    print(f"Saved fingerprint chart to: {path}")


def _plot_confusion_matrix(y_test: pd.Series, y_pred: np.ndarray, path: Path) -> None:
    ConfusionMatrixDisplay.from_predictions(y_test, y_pred, cmap="Blues")
    plt.title("Confusion Matrix (Test Set)")
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()
    print(f"Saved confusion matrix chart to: {path}")


def main(args: argparse.Namespace) -> None:
    """Train the Random Forest and export the ONNX model plus plots."""
    df = load_dataset(args.data_dir)

    feature_cols = [col for col in df.columns if col.startswith("Gas_Step_")]
    x = df[feature_cols]
    y = df["Label"]

    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(n_estimators=100, random_state=42)
    clf.fit(x_train, y_train)

    y_pred = clf.predict(x_test)
    print(f"Test Accuracy: {accuracy_score(y_test, y_pred) * 100:.2f}%")
    print(classification_report(y_test, y_pred))

    out_dir = Path(args.out_dir)
    model_path = out_dir / "odor_model.onnx"
    # train_test_split stubs return a union; the split frames are DataFrames.
    sidecar_path = save_onnx(
        clf, cast("pd.DataFrame", x_train), feature_cols, model_path
    )
    print(f"Saved ONNX model to {model_path}")
    print(f"Saved model metadata to {sidecar_path}")

    _plot_fingerprints(df, feature_cols, out_dir / "odor_fingerprints.png")
    _plot_confusion_matrix(
        cast("pd.Series", y_test), y_pred, out_dir / "confusion_matrix.png"
    )
