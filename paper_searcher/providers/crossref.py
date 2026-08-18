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

CROSSREF_BASE_URL = "https://api.crossref.org/works"
CROSSREF_ROWS = 1000


def _first(value: Any) -> str:
    if isinstance(value, list) and value:
        return str(value[0] or "")
    return str(value or "")


def _name(person: dict[str, Any]) -> str:
    literal = person.get("name")
    if literal:
        return str(literal)
    given = str(person.get("given") or "").strip()
    family = str(person.get("family") or "").strip()
    return " ".join(x for x in (given, family) if x)


def _authors(value: Any) -> str:
    if not isinstance(value, list):
        return ""
    return "; ".join(
        name for name in (_name(item) for item in value if isinstance(item, dict))
        if name
    )


def _date_parts(value: Any) -> tuple[str, str]:
    if not isinstance(value, dict):
        return "", ""
    parts = value.get("date-parts")
    if not isinstance(parts, list) or not parts or not isinstance(parts[0], list):
        return "", ""
    nums = parts[0]
    if not nums:
        return "", ""
    year = str(nums[0])
    date = "-".join(
        [str(nums[0]).zfill(4)]
        + ([str(nums[1]).zfill(2)] if len(nums) > 1 else [])
        + ([str(nums[2]).zfill(2)] if len(nums) > 2 else [])
    )
    return year, date


def flatten_crossref_work(work: dict[str, Any]) -> dict[str, Any]:
    published_year, published_date = _date_parts(
        work.get("published-print")
        or work.get("published-online")
        or work.get("published")
        or work.get("issued")
    )
    created = work.get("created") or {}
    indexed = work.get("indexed") or {}
    resource = work.get("resource") or {}
    primary = resource.get("primary") or {} if isinstance(resource, dict) else {}

    licenses = work.get("license") or []
    license_urls = []
    if isinstance(licenses, list):
        for item in licenses:
            if isinstance(item, dict) and item.get("URL"):
                license_urls.append(str(item["URL"]))

    references = work.get("reference") or []
    funders = work.get("funder") or []
    subjects = work.get("subject") or []

    return {
        "DOI": work.get("DOI", ""),
        "Title": _first(work.get("title")),
        "Subtitle": _first(work.get("subtitle")),
        "ShortTitle": _first(work.get("short-title")),
        "Authors": _authors(work.get("author")),
        "Editors": _authors(work.get("editor")),
        "PublishedYear": published_year,
        "PublishedDate": published_date,
        "CreatedDate": created.get("date-time", "") if isinstance(created, dict) else "",
        "IndexedDate": indexed.get("date-time", "") if isinstance(indexed, dict) else "",
        "Type": work.get("type", ""),
        "ContainerTitle": _first(work.get("container-title")),
        "ShortContainerTitle": _first(work.get("short-container-title")),
        "Publisher": work.get("publisher", ""),
        "Institution": "; ".join(
            str(item.get("name"))
            for item in (work.get("institution") or [])
            if isinstance(item, dict) and item.get("name")
        ),
        "ISSN": "; ".join(work.get("ISSN") or []),
        "ISBN": "; ".join(work.get("ISBN") or []),
        "Volume": work.get("volume", ""),
        "Issue": work.get("issue", ""),
        "Page": work.get("page", ""),
        "ArticleNumber": work.get("article-number", ""),
        "Language": work.get("language", ""),
        "Abstract": work.get("abstract", ""),
        "Subjects": "; ".join(str(x) for x in subjects),
        "ReferenceCount": work.get("reference-count", ""),
        "IsReferencedByCount": work.get("is-referenced-by-count", ""),
        "FunderNames": "; ".join(
            str(item.get("name"))
            for item in funders
            if isinstance(item, dict) and item.get("name")
        ),
        "LicenseURLs": "; ".join(dict.fromkeys(license_urls)),
        "URL": work.get("URL", ""),
        "ResourceURL": primary.get("URL", "") if isinstance(primary, dict) else "",
        "ReferencesInRecord": len(references) if isinstance(references, list) else "",
        "RawJSON": json.dumps(work, ensure_ascii=False, separators=(",", ":")),
    }


class CrossrefProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="crossref",
        name="Crossref",
        mode="automated",
        enabled=True,
        requires_api_key=False,
        api_key_env="CROSSREF_API_TOKEN",
        notes=(
            "Live Crossref REST API. Public access needs no key; configure "
            "CROSSREF_MAILTO for polite identification. CROSSREF_API_TOKEN is optional."
        ),
    )

    def _params(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str,
    ) -> dict[str, str]:
        params = {
            "query.bibliographic": request.query,
        }
        params.update(request.provider_parameters)
        params["rows"] = str(CROSSREF_ROWS)
        params["cursor"] = cursor or "*"

        filters: list[str] = []
        if request.year_from is not None:
            filters.append(f"from-pub-date:{request.year_from}-01-01")
        if request.year_to is not None:
            filters.append(f"until-pub-date:{request.year_to}-12-31")
        if filters:
            params["filter"] = ",".join(filters)

        if config.crossref_mailto:
            params["mailto"] = config.crossref_mailto

        return params

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        params = self._params(request, config, cursor)
        url = CROSSREF_BASE_URL + "?" + urllib.parse.urlencode(params)

        user_agent = "LiteratureReviewCollector/0.7"
        if config.crossref_mailto:
            user_agent += f" (mailto:{config.crossref_mailto})"

        headers = {"Accept": "application/json", "User-Agent": user_agent}

        token = config.api_key("crossref")
        if token:
            headers["Crossref-Plus-API-Token"] = f"Bearer {token}"

        http_request = urllib.request.Request(url, headers=headers, method="GET")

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
                raise RuntimeError(f"Crossref HTTP {exc.code}: {detail or exc.reason}") from exc
            except urllib.error.URLError as exc:
                if attempts < 3:
                    time.sleep(min(2 ** attempts, 10))
                    continue
                raise RuntimeError(f"Unable to reach Crossref: {exc.reason}") from exc

        message = payload.get("message") or {}
        if not isinstance(message, dict):
            raise RuntimeError("Crossref response did not contain a message object.")

        items = message.get("items") or []
        if not isinstance(items, list):
            raise RuntimeError("Crossref response message did not contain an items list.")

        total_raw = message.get("total-results")
        try:
            total_available = int(total_raw) if total_raw is not None else None
        except (TypeError, ValueError):
            total_available = None

        next_cursor = str(message.get("next-cursor") or "")
        if not items:
            next_cursor = ""

        return SearchPage(
            records=[flatten_crossref_work(item) for item in items if isinstance(item, dict)],
            next_cursor=next_cursor,
            total_available=total_available,
        )
