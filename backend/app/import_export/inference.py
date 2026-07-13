import re
from collections import Counter
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class InferredColumn:
    source_column: str
    field_key: str
    display_name: str
    field_type: str
    group_key: str
    options: list[str]
    warnings: list[str]


def normalize_header(header: str) -> tuple[str, str]:
    display = header.strip().removesuffix("*").strip()
    key = re.sub(r"[^a-zA-Z0-9]+", "_", display).strip("_").lower()
    if re.match(r"^\d", key):
        key = re.sub(r"^1st_", "first_", key)
        if re.match(r"^\d", key):
            key = f"field_{key}"
    return key, display


def infer_columns(df: pd.DataFrame) -> list[InferredColumn]:
    inferred: list[InferredColumn] = []
    for idx, column in enumerate(df.columns):
        key, display = normalize_header(column)
        values = [str(v).strip() for v in df[column].dropna().tolist() if str(v).strip() != ""]
        unique = sorted(Counter(values).keys())
        warnings: list[str] = []
        group_key = "type_of_deterioration" if key.startswith("tod_") else "general"

        if key == "year":
            field_type = "year_text"
            warnings.append("Year contains combined values, so it is stored as year_text.")
        elif key == "age":
            field_type = "integer"
        elif key == "hospital_stay_days_cleaned":
            field_type = "decimal"
            warnings.append("Hospital stay may contain decimal day conversions.")
        elif key == "antibiotic_other":
            field_type = "short_text"
            warnings.append("Free-text antibiotic combinations are not normalized in v1.")
        elif _all_int(values):
            field_type = "integer"
        elif _all_decimal(values):
            field_type = "decimal"
        elif len(unique) <= 40:
            field_type = "single_category"
        else:
            field_type = "short_text"

        options = unique if field_type == "single_category" else []
        if key.startswith("tod_"):
            display = display.removeprefix("tod_").replace("_", " ").strip().capitalize()
        inferred.append(
            InferredColumn(
                source_column=column,
                field_key=key,
                display_name=display.replace("_", " "),
                field_type=field_type,
                group_key=group_key,
                options=options,
                warnings=warnings,
            )
        )
    return inferred


def _all_int(values: list[str]) -> bool:
    return bool(values) and all(re.fullmatch(r"[+-]?\d+", v) for v in values)


def _all_decimal(values: list[str]) -> bool:
    return bool(values) and all(re.fullmatch(r"[+-]?(\d+\.\d*|\d*\.\d+|\d+)", v) for v in values)
