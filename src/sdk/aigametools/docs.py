"""Inline documentation for installed Python libraries and SDK topics."""

from __future__ import annotations

import importlib
import importlib.metadata
import io
import pydoc
from typing import Any


def packages() -> list[dict[str, str]]:
    """Return installed Python distributions (name/version), sorted by name."""
    found: dict[str, str] = {}
    try:
        for dist in importlib.metadata.distributions():
            name = str(dist.metadata.get("Name") or "").strip()
            if not name:
                continue
            found[name] = str(dist.version or "")
    except Exception:
        pass
    return [{"name": name, "version": found[name]} for name in sorted(found, key=str.lower)]


def available() -> list[dict[str, str]]:
    """Alias for packages()."""
    return packages()


def show(name: str) -> str:
    """Print and return pydoc documentation for an installed module/object.

    Examples: show("numpy"), show("PIL.Image"), show("json")
    """
    target: Any = None
    try:
        target = pydoc.locate(name)
    except Exception:
        target = None
    if target is None:
        try:
            target = importlib.import_module(name)
        except Exception:
            target = None
    if target is None:
        text = (
            f"No documentation found for {name!r}.\n"
            "It may not be installed in the script environment. Add it to requirements.txt "
            "or use --with PKG; list installed packages with aigametools.docs.packages()."
        )
        print(text)
        return text
    try:
        text = pydoc.render_doc(target, renderer=pydoc.plaintext)
    except Exception as exc:
        text = f"Could not render documentation for {name!r}: {exc}"
    # pydoc.plaintext writes HTML-ish escapes? It returns plain text already.
    print(text)
    return text


__all__ = ["packages", "available", "show"]
