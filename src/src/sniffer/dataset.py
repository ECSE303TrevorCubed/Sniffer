"""Shared dataset loading for the BME688 master CSVs."""

# pandas stubs leave parts of the DataFrame API partially unknown.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from __future__ import annotations

from pathlib import Path

import pandas as pd

COLS = [
    "Label", "Timestamp", "Temp_C", "Humidity_Pct", "Pressure_hPa",
    "Gas_Step_0(kOhm)", "Gas_Step_1(kOhm)", "Gas_Step_2(kOhm)",
    "Gas_Step_3(kOhm)", "Gas_Step_4(kOhm)", "Gas_Step_5(kOhm)",
    "Gas_Step_6(kOhm)", "Gas_Step_7(kOhm)", "Gas_Step_8(kOhm)",
    "Gas_Step_9(kOhm)",
]


def load_dataset(data_dir: str) -> pd.DataFrame:
    """Load and concatenate every dataset_*_master.csv under data_dir.

    Returns:
        The concatenated, cleaned dataset.

    Raises:
        FileNotFoundError: If no dataset CSVs exist in data_dir.

    """
    csv_files = sorted(Path(data_dir).glob("dataset_*_master.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No dataset_*_master.csv files found in {data_dir}")

    frames: list[pd.DataFrame] = []
    for csv_file in csv_files:
        temp_df = pd.read_csv(csv_file, header=None)
        if str(temp_df.iloc[0, 0]) == "Label":
            temp_df = temp_df.iloc[1:].reset_index(drop=True)
        temp_df.columns = COLS
        for col in COLS[2:]:
            temp_df[col] = pd.to_numeric(temp_df[col], errors="coerce")
        frames.append(temp_df.dropna())

    return pd.concat(frames, ignore_index=True)
