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

SPRINGER_BASE_URL = "https://api.springernature.com/meta/v2/json"
SPRINGER_PAGE_SIZE = 100


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _join_values(value: Any, *, preferred_keys: tuple[str, ...] = ("name", "term", "value")) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        items: list[str] = []
        for item in value:
            if isinstance(item, dict):
                selected = ""
                for key in preferred_keys:
                    if item.get(key):
                        selected = str(item[key])
                        break
                if not selected:
                    selected = _stringify(item)
                if selected:
                    items.append(selected)
            elif item:
                items.append(str(item))
        return "; ".join(dict.fromkeys(items))
    if isinstance(value, dict):
        for key in preferred_keys:
            if value.get(key):
                return str(value[key])
    return _stringify(value)


def _authors(record: dict[str, Any]) -> str:
    creators = (
        record.get("creators")
        or record.get("creator")
        or record.get("authors")
        or record.get("author")
        or []
    )
    return _join_values(creators, preferred_keys=("creator", "name", "displayName", "value"))


def _urls(record: dict[str, Any]) -> tuple[str, str, str]:
    values = record.get("url") or record.get("urls") or []
    if isinstance(values, dict):
        values = [values]
    landing = ""
    pdf = ""
    all_urls: list[str] = []
    if isinstance(values, list):
        for item in values:
            if isinstance(item, dict):
                value = str(item.get("value") or item.get("url") or "").strip()
                fmt = str(item.get("format") or "").lower()
            else:
                value = str(item or "").strip()
                fmt = ""
            if not value:
                continue
            all_urls.append(value)
            if fmt == "pdf" and not pdf:
                pdf = value
            elif not landing:
                landing = value
    return landing, pdf, "; ".join(dict.fromkeys(all_urls))


def flatten_springer_record(record: dict[str, Any]) -> dict[str, Any]:
    landing_url, pdf_url, all_urls = _urls(record)
    return {
        "SpringerIdentifier": record.get("identifier", ""),
        "DOI": record.get("doi", ""),
        "Title": record.get("title", ""),
        "PublicationYear": record.get("publicationYear", ""),
        "PublicationDate": record.get("publicationDate", ""),
        "OnlineDate": record.get("onlineDate", ""),
        "ContentType": record.get("contentType", record.get("type", "")),
        "Authors": _authors(record),
        "JournalTitle": record.get("journalTitle", ""),
        "BookTitle": record.get("bookTitle", ""),
        "PublicationName": record.get("publicationName", ""),
        "Publisher": record.get("publisherName", record.get("publisher", "")),
        "ISSN": record.get("issn", ""),
        "EISSN": record.get("eIssn", record.get("eissn", "")),
        "ISBN": record.get("isbn", ""),
        "Volume": record.get("volume", ""),
        "Number": record.get("number", ""),
        "StartingPage": record.get("startingPage", ""),
        "EndingPage": record.get("endingPage", ""),
        "Language": record.get("language", ""),
        "Abstract": record.get("abstract", ""),
        "Keywords": _join_values(record.get("keyword") or record.get("keywords")),
        "Subjects": _join_values(record.get("subjects")),
        "Disciplines": _join_values(record.get("disciplines")),
        "OpenAccess": record.get("openaccess", record.get("openAccess", "")),
        "License": record.get("license", ""),
        "LandingPageURL": landing_url,
        "PDFURL": pdf_url,
        "URLs": all_urls,
        "RawJSON": json.dumps(record, ensure_ascii=False, separators=(",", ":")),
    }


class SpringerProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="springer",
        name="Springer Nature",
        mode="automated",
        enabled=True,
        requires_api_key=True,
        api_key_env="SPRINGER_NATURE_API_KEY",
        notes="Live retrieval enabled through the Springer Nature Meta API v2. API key is required.",
    )

    def _query_params(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str,
    ) -> dict[str, str]:
        api_key = config.api_key("springer")
        if not api_key:
            raise ValueError(
                "Springer Nature API key is required. Set SPRINGER_NATURE_API_KEY "
                "or configure provider_api_keys.springer."
            )

        start = 1
        if cursor:
            try:
                start = max(1, int(cursor))
            except ValueError as exc:
                raise ValueError(f"Invalid Springer start cursor: {cursor!r}") from exc

        query_parts = [f"({request.query})"]
        # Springer documents datefrom:/dateto: as Basic-plan date-range constraints.
        if request.year_from is not None:
            query_parts.append(f"datefrom:{request.year_from}-01-01")
        if request.year_to is not None:
            query_parts.append(f"dateto:{request.year_to}-12-31")

        return {
            "api_key": api_key,
            "q": " ".join(query_parts),
            "s": str(start),
            "p": str(SPRINGER_PAGE_SIZE),
        }

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        params = self._query_params(request, config, cursor)
        url = SPRINGER_BASE_URL + "?" + urllib.parse.urlencode(params)
        http_request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "LiteratureReviewCollector/0.5 (+local research workflow)",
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
                    try:
                        delay = float(retry_after) if retry_after else min(2 ** attempts, 30)
                    except (TypeError, ValueError):
                        delay = min(2 ** attempts, 30)
                    time.sleep(delay)
                    continue
                detail = exc.read().decode("utf-8", errors="replace")[:1000]
                raise RuntimeError(
                    f"Springer Nature HTTP {exc.code}: {detail or exc.reason}"
                ) from exc
            except urllib.error.URLError as exc:
                if attempts < 3:
                    time.sleep(min(2 ** attempts, 10))
                    continue
                raise RuntimeError(f"Unable to reach Springer Nature: {exc.reason}") from exc

        records_raw = payload.get("records") or []
        if not isinstance(records_raw, list):
            raise RuntimeError("Springer Nature response did not contain a records list.")
        records = [
            flatten_springer_record(record)
            for record in records_raw
            if isinstance(record, dict)
        ]

        total_available = None
        result_meta = payload.get("result") or []
        if isinstance(result_meta, list) and result_meta and isinstance(result_meta[0], dict):
            total_raw = result_meta[0].get("total")
            try:
                total_available = int(total_raw) if total_raw is not None else None
            except (TypeError, ValueError):
                total_available = None

        start = int(params["s"])
        next_start = start + len(records)
        next_cursor = ""
        if records and (total_available is None or next_start <= total_available):
            next_cursor = str(next_start)

        return SearchPage(
            records=records,
            next_cursor=next_cursor,
            total_available=total_available,
        )
