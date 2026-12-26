from __future__ import annotations

MASK_MARKER = "••••"


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "••••••"
    return f"{value[:2]}{MASK_MARKER}{value[-4:]}"


def is_masked_secret(value: str | None) -> bool:
    return bool(value) and MASK_MARKER in value


def mask_secret_map(mapping: dict[str, str]) -> dict[str, str]:
    return {k: mask_secret(v) for k, v in mapping.items()}


def merge_secret_map(
    incoming: dict[str, str],
    existing: dict[str, str],
) -> dict[str, str]:
    merged: dict[str, str] = {}
    for k, v in incoming.items():
        if is_masked_secret(v) and k in existing:
            merged[k] = existing[k]
        else:
            merged[k] = v
    return merged
