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

IEEE_BASE_URL = "https://ieeexploreapi.ieee.org/api/v1/search/articles"
IEEE_MAX_RECORDS = 200


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _flatten_authors(article: dict[str, Any]) -> tuple[str, str, str]:
    raw = article.get("authors") or []
    if isinstance(raw, dict):
        raw = raw.get("authors") or raw.get("author") or []
    if not isinstance(raw, list):
        return "", "", ""

    names: list[str] = []
    affiliations: list[str] = []
    author_urls: list[str] = []
    for author in raw:
        if isinstance(author, dict):
            name = author.get("full_name") or author.get("name")
            if name:
                names.append(str(name))
            affiliation = author.get("affiliation")
            if affiliation:
                if isinstance(affiliation, list):
                    affiliations.extend(str(item) for item in affiliation if item)
                else:
                    affiliations.append(str(affiliation))
            url = author.get("author_url") or author.get("url")
            if url:
                author_urls.append(str(url))
        elif author:
            names.append(str(author))
    return (
        "; ".join(names),
        "; ".join(dict.fromkeys(affiliations)),
        "; ".join(author_urls),
    )


def _term_values(article: dict[str, Any], key: str) -> str:
    value = article.get(key)
    if not value:
        index_terms = article.get("index_terms") or {}
        if isinstance(index_terms, dict):
            value = index_terms.get(key)
    if isinstance(value, dict):
        value = value.get("terms") or value.get("term") or []
    if isinstance(value, list):
        return "; ".join(str(item) for item in value if item)
    return _stringify(value)


def flatten_ieee_article(article: dict[str, Any]) -> dict[str, Any]:
    authors, affiliations, author_urls = _flatten_authors(article)
    return {
        "IEEEArticleNumber": article.get("article_number", ""),
        "DOI": article.get("doi", ""),
        "Title": article.get("title", ""),
        "PublicationYear": article.get("publication_year", ""),
        "PublicationDate": article.get("publication_date", ""),
        "ContentType": article.get("content_type", ""),
        "Authors": authors,
        "Affiliations": affiliations,
        "AuthorURLs": author_urls,
        "PublicationTitle": article.get("publication_title", ""),
        "Publisher": article.get("publisher", ""),
        "ISSN": article.get("issn", ""),
        "ISBN": article.get("isbn", ""),
        "Volume": article.get("volume", ""),
        "Issue": article.get("issue", ""),
        "StartPage": article.get("start_page", ""),
        "EndPage": article.get("end_page", ""),
        "ConferenceDates": article.get("conference_dates", ""),
        "ConferenceLocation": article.get("conference_location", ""),
        "Abstract": article.get("abstract", ""),
        "AuthorTerms": _term_values(article, "author_terms"),
        "IEEETerms": _term_values(article, "ieee_terms"),
        "MeshTerms": _term_values(article, "mesh_terms"),
        "CitingPaperCount": article.get("citing_paper_count", ""),
        "CitingPatentCount": article.get("citing_patent_count", ""),
        "Rank": article.get("rank", ""),
        "AccessType": article.get("access_type", article.get("accessType", "")),
        "AbstractURL": article.get("abstract_url", ""),
        "PDFURL": article.get("pdf_url", ""),
        "HTMLURL": article.get("html_url", ""),
        "InsertDate": article.get("insert_date", ""),
        "RawJSON": json.dumps(article, ensure_ascii=False, separators=(",", ":")),
    }


class IEEEProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="ieee",
        name="IEEE Xplore",
        mode="automated",
        enabled=True,
        requires_api_key=True,
        api_key_env="IEEE_XPLORE_API_KEY",
        notes="Live metadata retrieval enabled. IEEE Xplore API key is required.",
    )

    def _query_params(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str,
    ) -> dict[str, str]:
        api_key = config.api_key("ieee")
        if not api_key:
            raise ValueError(
                "IEEE Xplore API key is required. Set IEEE_XPLORE_API_KEY or configure provider_api_keys.ieee."
            )

        start_record = 1
        if cursor:
            try:
                start_record = max(1, int(cursor))
            except ValueError as exc:
                raise ValueError(f"Invalid IEEE start_record cursor: {cursor!r}") from exc

        params = {
            "querytext": request.query,
        }
        params.update(request.provider_parameters)
        params["apikey"] = api_key
        params["format"] = "json"
        params["max_records"] = str(IEEE_MAX_RECORDS)
        params["start_record"] = str(start_record)
        if request.year_from is not None:
            params["start_year"] = str(request.year_from)
        if request.year_to is not None:
            params["end_year"] = str(request.year_to)
        return params

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        params = self._query_params(request, config, cursor)
        url = IEEE_BASE_URL + "?" + urllib.parse.urlencode(params)
        http_request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "LiteratureReviewCollector/0.4 (+local research workflow)",
            },
            method="GET",
        )

        attempts = 0
        while True:
            attempts += 1
            try:
                with urllib.request.urlopen(http_request, timeout=45) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if retryable and attempts < 5:
                    retry_after = exc.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else min(2 ** attempts, 30)
                    time.sleep(delay)
                    continue
                detail = exc.read().decode("utf-8", errors="replace")[:1000]
                raise RuntimeError(f"IEEE Xplore HTTP {exc.code}: {detail or exc.reason}") from exc
            except urllib.error.URLError as exc:
                if attempts < 3:
                    time.sleep(min(2 ** attempts, 10))
                    continue
                raise RuntimeError(f"Unable to reach IEEE Xplore: {exc.reason}") from exc

        articles = payload.get("articles") or []
        if not isinstance(articles, list):
            raise RuntimeError("IEEE Xplore response did not contain an articles list.")

        records = [flatten_ieee_article(article) for article in articles if isinstance(article, dict)]

        total_raw = payload.get("total_records", payload.get("totalfound"))
        try:
            total_available = int(total_raw) if total_raw is not None else None
        except (TypeError, ValueError):
            total_available = None

        start_record = int(params["start_record"])
        next_start = start_record + len(records)
        next_cursor = ""
        if records and (total_available is None or next_start <= total_available):
            next_cursor = str(next_start)

        return SearchPage(
            records=records,
            next_cursor=next_cursor,
            total_available=total_available,
        )
