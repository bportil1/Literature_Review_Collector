from __future__ import annotations

import os
import tempfile

from paper_searcher.config import SearcherConfig
from paper_searcher.models import SearchRequest
from paper_searcher.providers.base import SearchProvider


def validate_live_search_ready(
    search_request: SearchRequest,
    config: SearcherConfig,
    provider: SearchProvider,
) -> None:
    """Validate runtime prerequisites before a background search job is created."""
    if not provider.descriptor.enabled:
        raise ValueError(
            f"Live retrieval is not enabled for {provider.descriptor.name} yet."
        )

    if provider.descriptor.requires_api_key and not config.has_api_key(
        provider.descriptor.id
    ):
        env_name = provider.descriptor.api_key_env or "the provider API-key setting"
        raise ValueError(
            f"{provider.descriptor.name} requires an API key before retrieval. "
            f"Configure {env_name} and try again."
        )

    try:
        config.output_dir.mkdir(parents=True, exist_ok=True)
        fd, probe_name = tempfile.mkstemp(
            prefix=".lrc_write_probe_",
            dir=str(config.output_dir),
        )
        os.close(fd)
        os.unlink(probe_name)
    except OSError as exc:
        raise ValueError(
            f"Output directory is not writable: {config.output_dir}: {exc}"
        ) from exc
