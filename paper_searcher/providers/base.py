from __future__ import annotations

from abc import ABC, abstractmethod

from paper_searcher.config import SearcherConfig
from paper_searcher.models import ProviderDescriptor, SearchPage, SearchRequest


class ProviderNotImplementedError(NotImplementedError):
    pass


class SearchProvider(ABC):
    descriptor: ProviderDescriptor

    def validate_request(self, request: SearchRequest, config: SearcherConfig) -> list[str]:
        request.validate()
        warnings: list[str] = []
        if request.provider_id != self.descriptor.id:
            raise ValueError(
                f"Request provider {request.provider_id!r} does not match adapter {self.descriptor.id!r}."
            )
        if self.descriptor.mode != "automated":
            warnings.append("This source uses a manual acquisition workflow; no automated retrieval will run.")
        if self.descriptor.requires_api_key and not config.has_api_key(self.descriptor.id):
            warnings.append(
                f"API key is not configured. Set {self.descriptor.api_key_env} before live retrieval."
            )
        if not self.descriptor.enabled:
            warnings.append("Live retrieval is not enabled for this provider yet.")
        if request.max_results >= 10_000:
            warnings.append(
                "Large search requested (10,000+ records). Retrieval may take a long time "
                "and may encounter provider rate limits."
            )
        if request.max_results >= 5_000 and request.year_from is None and request.year_to is None:
            warnings.append(
                "Large search has no year range. Consider narrowing the date range if the "
                "provider returns an extremely broad result set."
            )
        return warnings

    @abstractmethod
    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        raise NotImplementedError


class PlannedProvider(SearchProvider):
    def __init__(self, descriptor: ProviderDescriptor) -> None:
        self.descriptor = descriptor

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        raise ProviderNotImplementedError(
            f"{self.descriptor.name} retrieval is planned but not implemented in Sprint 2."
        )
