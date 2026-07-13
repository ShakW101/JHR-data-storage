import re
from collections import Counter
from dataclasses import dataclass
from datetime import date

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
        group_key = group_key_for_field(key)

        if key in {"year", "country"}:
            field_type = "text"
            if key == "year":
                warnings.append("Year contains combined values, so it is stored as Text.")
            if key == "country":
                warnings.append("Country is stored as Text in the simplified field-type model.")
        elif key == "age":
            field_type = "number"
        elif key == "hospital_stay_days_cleaned":
            field_type = "number"
            warnings.append("Hospital stay may contain decimal day conversions.")
        elif key == "antibiotic_other":
            field_type = "text"
            warnings.append("Free-text antibiotic combinations are not normalized in v1.")
        elif _all_date(values):
            field_type = "date"
        elif _all_decimal(values):
            field_type = "number"
        elif len(unique) <= 40:
            field_type = "category"
        else:
            field_type = "text"

        options = unique if field_type == "category" else []
        if key.startswith("tod_"):
            display = display.removeprefix("tod_").replace("_", " ").strip().capitalize()
        elif key.startswith("antibiotic_"):
            display = display.removeprefix("antibiotic_").replace("_", " ").strip().title()
        elif key.startswith("steroid_"):
            display = display.removeprefix("steroid_").replace("_", " ").strip().title()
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


def group_key_for_field(key: str) -> str:
    if key in {"age", "sex", "country"}:
        return "patient_demographics"
    if key in {
        "antibiotic_penicillin",
        "antibiotic_doxycycline",
        "antibiotic_ceftriaxone",
        "antibiotic_ampicillin",
        "antibiotic_meropenum",
        "antibiotic_meropenem",
        "antibiotic_other",
    }:
        return "antibiotics_given"
    if key in {"steroid_hydrocortisone", "steroid_dexamethasone", "steroid_methylprednisolone"}:
        return "steroids_given"
    if key.startswith("tod_"):
        return "type_of_deterioration"
    return "general"


def _all_int(values: list[str]) -> bool:
    return bool(values) and all(re.fullmatch(r"[+-]?\d+", v) for v in values)


def _all_decimal(values: list[str]) -> bool:
    return bool(values) and all(re.fullmatch(r"[+-]?(\d+\.\d*|\d*\.\d+|\d+)", v) for v in values)


def _all_date(values: list[str]) -> bool:
    if not values:
        return False
    for value in values:
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
    return True
