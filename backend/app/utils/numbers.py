from decimal import Decimal, InvalidOperation


class NumberParseError(ValueError):
    pass


def parse_decimal(value: str | int | Decimal) -> Decimal:
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise NumberParseError("Invalid number") from exc
    if not parsed.is_finite():
        raise NumberParseError("Invalid number")
    return parsed


def format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"
