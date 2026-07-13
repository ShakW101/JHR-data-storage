import pandas as pd

from app.import_export.inference import infer_columns


def test_year_is_text_when_combined_values_exist():
    df = pd.DataFrame({"Year*": ["2014/16", "2024"], "Age*": ["10", "20"]})
    inferred = {item.field_key: item for item in infer_columns(df)}
    assert inferred["year"].field_type == "text"
    assert inferred["age"].field_type == "number"


def test_tod_fields_are_grouped_and_display_name_is_clean():
    df = pd.DataFrame({"tod_fever*": ["Yes", "NM"]})
    item = infer_columns(df)[0]
    assert item.group_key == "type_of_deterioration"
    assert item.display_name == "Fever"
    assert item.options == ["NM", "Yes"]
    assert item.field_type == "category"


def test_antibiotic_other_is_text_not_category():
    df = pd.DataFrame({"antibiotic_other*": ["Levo,MiNocycline", "Sal/AZ/Met", "Pip-Taz"]})
    item = infer_columns(df)[0]
    assert item.field_type == "text"
