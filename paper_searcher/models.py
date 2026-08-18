from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True, frozen=True)
class SearchRequest:
    provider_id: str
    query: str
    year_from: int | None = None
    year_to: int | None = None
    max_results: int = 1000
    output_label: str = ""
    provider_parameters: dict[str, str] = field(default_factory=dict)
    query_builder: dict[str, Any] = field(default_factory=dict)
    query_mode: str = "raw"

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "SearchRequest":
        provider_id = str(data.get("provider_id", "") or "").strip()
        query = str(data.get("query", "") or "").strip()
        output_label = str(data.get("output_label", "") or "").strip()

        def optional_year(name: str) -> int | None:
            raw = data.get(name)
            if raw in (None, ""):
                return None
            return int(raw)

        max_results = int(data.get("max_results", 1000) or 1000)
        raw_provider_parameters = data.get("provider_parameters") or {}
        provider_parameters = (
            {str(key): str(value) for key, value in raw_provider_parameters.items()}
            if isinstance(raw_provider_parameters, dict)
            else {}
        )
        query_builder = data.get("query_builder") or {}
        if not isinstance(query_builder, dict):
            query_builder = {}
        query_mode = str(data.get("query_mode", "raw") or "raw").strip().lower()

        request = cls(
            provider_id=provider_id,
            query=query,
            year_from=optional_year("year_from"),
            year_to=optional_year("year_to"),
            max_results=max_results,
            output_label=output_label,
            provider_parameters=provider_parameters,
            query_builder=query_builder,
            query_mode=query_mode,
        )
        request.validate()
        return request

    def validate(self) -> None:
        if not self.provider_id:
            raise ValueError("Select a literature source.")
        if not self.query:
            raise ValueError("Enter a search query.")
        if self.max_results < 1:
            raise ValueError("Maximum results must be at least 1.")
        if self.max_results > 100_000:
            raise ValueError("Maximum results may not exceed 100,000.")
        if self.query_mode not in {"raw", "builder"}:
            raise ValueError("query_mode must be raw or builder.")
        for name, value in (("year_from", self.year_from), ("year_to", self.year_to)):
            if value is not None and not 1800 <= value <= 2100:
                raise ValueError(f"{name} must be between 1800 and 2100.")
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise ValueError("Year from may not be later than year to.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class ProviderDescriptor:
    id: str
    name: str
    mode: str
    enabled: bool
    requires_api_key: bool = False
    api_key_env: str = ""
    supports_year_filter: bool = True
    supports_max_results: bool = True
    notes: str = ""

    def to_dict(self, key_configured: bool = False) -> dict[str, Any]:
        payload = asdict(self)
        payload["api_key_configured"] = key_configured
        return payload


@dataclass(slots=True)
class SearchPage:
    records: list[dict[str, Any]] = field(default_factory=list)
    next_cursor: str = ""
    total_available: int | None = None
