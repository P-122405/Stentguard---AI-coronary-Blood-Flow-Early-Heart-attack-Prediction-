"""Application settings (Phase 6 Step 1; Section 25: "core/ (settings)";
Section 38: "CORS restricted to the known frontend origin").

Scoped to exactly what this step needs: the CORS-allowed origin list
read from ``STENTGUARD_CORS_ORIGINS`` -- already declared, but unused
until now, in ``.env.example``. No model path, dataset path, training
configuration, or simulation parameter lives here; this is application
wiring only (Section 31: ``backend/`` "Must not contain: Physics
equations, model-fitting logic"). ``.env.example`` also documents
``STENTGUARD_ENV``/``STENTGUARD_LOG_LEVEL``/``STENTGUARD_HOST``/
``STENTGUARD_PORT``, none of which any current route or startup path
needs -- they are deliberately not modeled here; adding fields nothing
reads yet would be exactly the "giant global settings system for
future phases" this step is scoped away from. ``extra="ignore"`` lets
those already-documented, currently-unused variables coexist in a
developer's ``.env`` without this model rejecting them.

Caching mirrors every other service in this codebase
(``backend.app.services.scenario_registry``/``inference``'s own
``get_x()``/``reset_x_cache()`` singleton pattern) -- no second,
competing cache mechanism.
"""
from __future__ import annotations

from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEFAULT_CORS_ORIGINS = ("http://localhost:5173",)


class Settings(BaseSettings):
    """Reads ``STENTGUARD_``-prefixed environment variables (and a
    local ``.env`` file, if present -- see ``.env.example``; no such
    file is committed to the repository).

    ``cors_origins`` defaults to exactly the one origin
    ``.env.example`` already documents (Vite's own default dev-server
    port) -- never a wildcard, so an unconfigured deployment fails
    closed rather than open (Section 38).
    """

    model_config = SettingsConfigDict(env_prefix="STENTGUARD_", env_file=".env", extra="ignore")

    # `NoDecode`: pydantic-settings' default behavior for a complex
    # (list) field is to JSON-decode the raw env-var string before
    # this validator ever sees it -- which would reject
    # `.env.example`'s own plain, non-JSON
    # `STENTGUARD_CORS_ORIGINS=http://localhost:5173`. `NoDecode` skips
    # that JSON step so `_split_comma_separated_origins` always
    # receives the raw string.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(_DEFAULT_CORS_ORIGINS)
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_comma_separated_origins(cls, value: object) -> object:
        """``STENTGUARD_CORS_ORIGINS`` is a plain comma-separated
        string (matching ``.env.example``'s own
        ``STENTGUARD_CORS_ORIGINS=http://localhost:5173``), never
        JSON. A value that is blank or all-whitespace (e.g. an
        accidentally-empty environment variable) falls back to the
        same safe default as leaving it unset entirely, rather than
        silently producing an empty allow-list or a CORS
        misconfiguration."""
        if isinstance(value, str):
            origins = [origin.strip() for origin in value.split(",") if origin.strip()]
            return origins or list(_DEFAULT_CORS_ORIGINS)
        return value


_settings_singleton: Settings | None = None


def get_settings() -> Settings:
    """Process-wide singleton, loaded once and reused -- see module
    docstring for why this mirrors every other service's cache
    pattern."""
    global _settings_singleton
    if _settings_singleton is None:
        _settings_singleton = Settings()
    return _settings_singleton


def reset_settings_cache() -> None:
    """Test-only hook to force the next ``get_settings()`` call to
    re-read the environment. Never called from production code."""
    global _settings_singleton
    _settings_singleton = None
