"""Plugin settings (QSettings group "Savana/") and API-key lookup.

API keys are looked up in this order and passed to the worker process only
through its environment (never on a command line, never written to the
study folder):

1. the environment QGIS was started with (``ANTHROPIC_API_KEY`` …);
2. keys saved by the OpenGeoAgent plugin (``OpenGeoAgent/<provider>_api_key``);
3. a key saved in this plugin's settings, if the user ticked "remember".
"""

from __future__ import annotations

import contextlib
import os

PREFIX = "Savana/"

PROVIDERS = {
    # provider id: (label, environment variable, OpenGeoAgent settings key)
    "anthropic": ("Anthropic (Claude)", "ANTHROPIC_API_KEY", "anthropic_api_key"),
    "openai": ("OpenAI", "OPENAI_API_KEY", "openai_api_key"),
    "gemini": ("Google Gemini", "GEMINI_API_KEY", "gemini_api_key"),
}

# Where to create a key, per provider.
KEY_URLS = {
    "anthropic": "https://platform.claude.com/settings/keys",
    "openai": "https://platform.openai.com/api-keys",
    "gemini": "https://aistudio.google.com/app/apikey",
}

# Model choices offered per provider. The first entry ("") uses the provider's
# default model in GeoAgent; users can also type any other model ID.
MODELS = {
    "anthropic": ["", "claude-sonnet-5", "claude-opus-5-5", "claude-haiku-4-5-20251001", "claude-sonnet-4-6"],
    "openai": ["", "gpt-5.5", "gpt-5", "gpt-4o-mini"],
    "gemini": ["", "gemini-3.1-pro-preview", "gemini-2.5-pro", "gemini-2.5-flash"],
}


def _qs():
    from qgis.PyQt.QtCore import QSettings

    return QSettings()


def get(key: str, default: str = "") -> str:
    try:
        v = _qs().value(PREFIX + key, default)
        return "" if v is None else str(v)
    except Exception:  # outside QGIS
        return default


def put(key: str, value) -> None:
    _qs().setValue(PREFIX + key, value)


def workdir() -> str:
    return get("workdir", os.path.join(os.path.expanduser("~"), "savana_studies", "my_study"))


def ee_project() -> str:
    return get("ee_project", "")


def api_key(provider: str) -> tuple[str, str]:
    """Return ``(key, where it came from)`` for a provider, or ``("", "")``."""
    label, env, ogakey = PROVIDERS.get(provider, ("", "", ""))
    if env and os.environ.get(env):
        return os.environ[env], "environment"
    if provider == "gemini" and os.environ.get("GOOGLE_API_KEY"):
        return os.environ["GOOGLE_API_KEY"], "environment"
    v = ""
    with contextlib.suppress(Exception):  # outside QGIS there are no settings
        v = _qs().value(f"OpenGeoAgent/{ogakey}", "")
    if v:
        return str(v), "OpenGeoAgent settings"
    v = get(f"{provider}_api_key", "")
    if v:
        return v, "Savana settings"
    return "", ""


def worker_env(provider: str = "", key: str = "") -> dict:
    """Environment for the worker process (adds the project and, if given, one API key)."""
    env = dict(os.environ)
    if ee_project():
        env["EARTHENGINE_PROJECT"] = ee_project()
    if provider and key:
        env[PROVIDERS[provider][1]] = key
    env["PYTHONIOENCODING"] = "utf-8"
    # Figures are written to files: use matplotlib's file backend, never a window.
    # (Inside QGIS, matplotlib would otherwise try Qt and fail to find its platform plugin.)
    env["MPLBACKEND"] = "Agg"
    return env
