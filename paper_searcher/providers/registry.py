from __future__ import annotations

from paper_searcher.config import SearcherConfig
from paper_searcher.models import ProviderDescriptor
from paper_searcher.providers.base import PlannedProvider, SearchProvider
from paper_searcher.providers.openalex import OpenAlexProvider
from paper_searcher.providers.ieee import IEEEProvider
from paper_searcher.providers.springer import SpringerProvider
from paper_searcher.providers.semantic_scholar import SemanticScholarProvider
from paper_searcher.providers.crossref import CrossrefProvider


_DESCRIPTORS = [
    OpenAlexProvider.descriptor,
    IEEEProvider.descriptor,
    SpringerProvider.descriptor,
    SemanticScholarProvider.descriptor,
    CrossrefProvider.descriptor,
    ProviderDescriptor(
        id="google_scholar",
        name="Google Scholar",
        mode="manual",
        enabled=True,
        supports_year_filter=True,
        notes="Manual export/import workflow is enabled; no scraper is used.",
    ),
    ProviderDescriptor(
        id="acm",
        name="ACM Digital Library",
        mode="manual",
        enabled=True,
        supports_year_filter=True,
        notes="Manual export/import workflow is enabled; no scraper is used.",
    ),
]

_PROVIDERS: dict[str, SearchProvider] = {
    descriptor.id: PlannedProvider(descriptor)
    for descriptor in _DESCRIPTORS
}
_PROVIDERS["openalex"] = OpenAlexProvider()
_PROVIDERS["ieee"] = IEEEProvider()
_PROVIDERS["springer"] = SpringerProvider()
_PROVIDERS["semantic_scholar"] = SemanticScholarProvider()
_PROVIDERS["crossref"] = CrossrefProvider()


def get_provider(provider_id: str) -> SearchProvider:
    try:
        return _PROVIDERS[provider_id]
    except KeyError as exc:
        raise KeyError(f"Unknown provider: {provider_id}") from exc


def list_providers(config: SearcherConfig) -> dict[str, list[dict[str, object]]]:
    payload: dict[str, list[dict[str, object]]] = {"automated": [], "manual": []}
    for provider in _PROVIDERS.values():
        descriptor = provider.descriptor
        payload[descriptor.mode].append(
            descriptor.to_dict(key_configured=config.has_api_key(descriptor.id))
        )
    return payload
