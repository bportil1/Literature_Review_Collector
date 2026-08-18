from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from paper_searcher.config import SearcherConfig
from paper_searcher.models import ProviderDescriptor, SearchPage, SearchRequest
from paper_searcher.providers.base import SearchProvider

OPENALEX_BASE_URL = "https://api.openalex.org/works"
OPENALEX_PER_PAGE = 100


def _abstract_from_inverted_index(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    positions: list[tuple[int, str]] = []
    for token, indexes in value.items():
        if not isinstance(indexes, list):
            continue
        for index in indexes:
            if isinstance(index, int):
                positions.append((index, str(token)))
    positions.sort(key=lambda item: item[0])
    return " ".join(token for _, token in positions)


def _join_display_names(items: Any, nested_key: str = "display_name") -> str:
    if not isinstance(items, list):
        return ""
    values: list[str] = []
    for item in items:
        if isinstance(item, dict):
            value = item.get(nested_key)
            if value:
                values.append(str(value))
        elif item:
            values.append(str(item))
    return "; ".join(values)


def flatten_openalex_work(work: dict[str, Any]) -> dict[str, Any]:
    authorships = work.get("authorships") or []
    authors: list[str] = []
    author_ids: list[str] = []
    institutions: list[str] = []
    institution_ids: list[str] = []
    if isinstance(authorships, list):
        for authorship in authorships:
            if not isinstance(authorship, dict):
                continue
            author = authorship.get("author") or {}
            if isinstance(author, dict):
                if author.get("display_name"):
                    authors.append(str(author["display_name"]))
                if author.get("id"):
                    author_ids.append(str(author["id"]))
            for institution in authorship.get("institutions") or []:
                if not isinstance(institution, dict):
                    continue
                if institution.get("display_name"):
                    institutions.append(str(institution["display_name"]))
                if institution.get("id"):
                    institution_ids.append(str(institution["id"]))

    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source") or {} if isinstance(primary_location, dict) else {}
    best_oa = work.get("best_oa_location") or {}
    open_access = work.get("open_access") or {}

    topics = work.get("topics") or []
    keywords = work.get("keywords") or []

    return {
        "OpenAlexID": work.get("id", ""),
        "DOI": work.get("doi", ""),
        "Title": work.get("display_name") or work.get("title") or "",
        "PublicationYear": work.get("publication_year", ""),
        "PublicationDate": work.get("publication_date", ""),
        "Type": work.get("type", ""),
        "Authors": "; ".join(authors),
        "AuthorOpenAlexIDs": "; ".join(author_ids),
        "Institutions": "; ".join(dict.fromkeys(institutions)),
        "InstitutionOpenAlexIDs": "; ".join(dict.fromkeys(institution_ids)),
        "Source": source.get("display_name", "") if isinstance(source, dict) else "",
        "SourceOpenAlexID": source.get("id", "") if isinstance(source, dict) else "",
        "ISSN": "; ".join(source.get("issn") or []) if isinstance(source, dict) else "",
        "Publisher": source.get("host_organization_name", "") if isinstance(source, dict) else "",
        "LandingPageURL": primary_location.get("landing_page_url", "") if isinstance(primary_location, dict) else "",
        "PDFURL": (
            best_oa.get("pdf_url", "") if isinstance(best_oa, dict) else ""
        ) or (
            primary_location.get("pdf_url", "") if isinstance(primary_location, dict) else ""
        ),
        "IsOpenAccess": open_access.get("is_oa", "") if isinstance(open_access, dict) else "",
        "OAStatus": open_access.get("oa_status", "") if isinstance(open_access, dict) else "",
        "CitedByCount": work.get("cited_by_count", ""),
        "RelevanceScore": work.get("relevance_score", ""),
        "Abstract": _abstract_from_inverted_index(work.get("abstract_inverted_index")),
        "Keywords": _join_display_names(keywords),
        "Topics": _join_display_names(topics),
        "Language": work.get("language", ""),
        "RawJSON": json.dumps(work, ensure_ascii=False, separators=(",", ":")),
    }


class OpenAlexProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="openalex",
        name="OpenAlex",
        mode="automated",
        enabled=True,
        requires_api_key=False,
        notes="Live retrieval enabled. API key is optional but recommended for larger searches.",
    )

    def _query_params(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str,
    ) -> dict[str, str]:
        params = {
            "search": request.query,
        }
        params.update(request.provider_parameters)
        params["per_page"] = str(OPENALEX_PER_PAGE)
        params["cursor"] = cursor or "*"
        filters: list[str] = []
        if request.year_from is not None:
            filters.append(f"from_publication_date:{request.year_from}-01-01")
        if request.year_to is not None:
            filters.append(f"to_publication_date:{request.year_to}-12-31")
        if filters:
            params["filter"] = ",".join(filters)
        api_key = config.api_key("openalex")
        if api_key:
            params["api_key"] = api_key
        return params

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        params = self._query_params(request, config, cursor)
        url = OPENALEX_BASE_URL + "?" + urllib.parse.urlencode(params)
        request_headers = {
            "Accept": "application/json",
            "User-Agent": "LiteratureReviewCollector/0.3 (+local research workflow)",
        }
        http_request = urllib.request.Request(url, headers=request_headers, method="GET")

        attempts = 0
        while True:
            attempts += 1
            try:
                with urllib.request.urlopen(http_request, timeout=45) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempts < 5:
                    retry_after = exc.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else min(2 ** attempts, 30)
                    time.sleep(delay)
                    continue
                detail = exc.read().decode("utf-8", errors="replace")[:1000]
                raise RuntimeError(f"OpenAlex HTTP {exc.code}: {detail or exc.reason}") from exc
            except urllib.error.URLError as exc:
                if attempts < 3:
                    time.sleep(min(2 ** attempts, 10))
                    continue
                raise RuntimeError(f"Unable to reach OpenAlex: {exc.reason}") from exc

        meta = payload.get("meta") or {}
        works = payload.get("results") or []
        records = [flatten_openalex_work(work) for work in works if isinstance(work, dict)]
        return SearchPage(
            records=records,
            next_cursor=str(meta.get("next_cursor") or ""),
            total_available=int(meta["count"]) if meta.get("count") is not None else None,
        )
