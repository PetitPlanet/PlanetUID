from collections.abc import Mapping


def text_field(raw: Mapping[str, object], key: str) -> str:
    value = raw.get(key)
    return value.strip() if isinstance(value, str) else ""


def list_field(raw: Mapping[str, object], key: str) -> list[object]:
    value = raw[key] if key in raw else None
    return value if isinstance(value, list) else []


def dict_field(raw: Mapping[str, object], key: str) -> Mapping[str, object] | None:
    value = raw[key] if key in raw else None
    return value if isinstance(value, Mapping) else None


def number_field(raw: Mapping[str, object], key: str, default: int = 0) -> int:
    value = raw.get(key)
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return default


def bool_field(raw: Mapping[str, object], key: str) -> bool:
    return raw.get(key) is True
