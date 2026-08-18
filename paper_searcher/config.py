from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_PATH = Path(
    os.environ.get("LRC_CONFIG", Path.home() / ".config" / "literature-review-collector" / "config.json")
).expanduser()


@dataclass(slots=True, frozen=True)
class SearcherConfig:
    output_dir: Path
    provider_api_keys: dict[str, str]
    crossref_mailto: str = ""

    def api_key(self, provider_id: str) -> str:
        return self.provider_api_keys.get(provider_id, "")

    def has_api_key(self, provider_id: str) -> bool:
        return bool(self.api_key(provider_id))


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to read searcher config {path}: {exc}") from exc


def load_config(path: Path | None = None) -> SearcherConfig:
    config_path = (path or DEFAULT_CONFIG_PATH).expanduser()
    raw = _load_json(config_path)

    output_raw = os.environ.get("LRC_OUTPUT_DIR") or raw.get("output_dir") or "raw_exports"
    output_dir = Path(str(output_raw)).expanduser()
    if not output_dir.is_absolute():
        output_dir = Path.cwd() / output_dir

    file_keys = raw.get("provider_api_keys") or {}
    provider_api_keys = {
        "ieee": os.environ.get("IEEE_XPLORE_API_KEY", str(file_keys.get("ieee", "") or "")),
        "springer": os.environ.get("SPRINGER_NATURE_API_KEY", str(file_keys.get("springer", "") or "")),
        "semantic_scholar": os.environ.get("SEMANTIC_SCHOLAR_API_KEY", str(file_keys.get("semantic_scholar", "") or "")),
        "openalex": os.environ.get("OPENALEX_API_KEY", str(file_keys.get("openalex", "") or "")),
        "crossref": (
            os.environ.get("CROSSREF_API_TOKEN")
            or os.environ.get("CROSSREF_API_KEY")
            or str(file_keys.get("crossref", "") or "")
        ),
    }
    crossref_mailto = str(
        os.environ.get("CROSSREF_MAILTO")
        or raw.get("crossref_mailto")
        or ""
    ).strip()
    return SearcherConfig(
        output_dir=output_dir.resolve(),
        provider_api_keys=provider_api_keys,
        crossref_mailto=crossref_mailto,
    )


def public_config(config: SearcherConfig) -> dict[str, Any]:
    return {
        "output_dir": str(config.output_dir),
        "provider_api_keys": {
            provider_id: bool(value)
            for provider_id, value in config.provider_api_keys.items()
        },
        "crossref_mailto_configured": bool(config.crossref_mailto),
    }
