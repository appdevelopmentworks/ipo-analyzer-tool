"""Simple i18n helpers for UI text."""

from __future__ import annotations

from typing import Callable, Mapping

from .ja import STRINGS as JA_STRINGS
from .en import STRINGS as EN_STRINGS

_TRANSLATIONS: dict[str, Mapping[str, str]] = {
    "ja": JA_STRINGS,
    "en": EN_STRINGS,
}


def get_translator(locale: str = "ja") -> Callable[..., str]:
    """Return a callable that fetches localized strings for the given locale."""

    data = _TRANSLATIONS.get(locale)
    if data is None:
        raise ValueError(f"Unsupported locale: {locale}")

    def translate(key: str, default: str | None = None, **kwargs) -> str:
        template = data.get(key, default if default is not None else key)
        if not kwargs:
            return template
        try:
            return template.format(**kwargs)
        except (KeyError, ValueError):  # pragma: no cover - defensive
            return template

    return translate
