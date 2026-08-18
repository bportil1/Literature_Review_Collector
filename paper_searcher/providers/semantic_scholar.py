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

SEMANTIC_SCHOLAR_BULK_URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
SEMANTIC_SCHOLAR_FIELDS = ",".join([
    "paperId", "corpusId", "externalIds", "url", "title", "abstract",
    "venue", "publicationVenue", "year", "referenceCount", "citationCount",
    "influentialCitationCount", "isOpenAccess", "openAccessPdf",
    "fieldsOfStudy", "s2FieldsOfStudy", "publicationTypes",
    "publicationDate", "journal", "authors",
])


def _join_names(items: Any, key: str = "name") -> str:
    if not isinstance(items, list):
        return ""
    return "; ".join(
        str(item.get(key) if isinstance(item, dict) else item)
        for item in items
        if (item.get(key) if isinstance(item, dict) else item)
    )


def flatten_semantic_scholar_paper(paper: dict[str, Any]) -> dict[str, Any]:
    external = paper.get("externalIds") or {}
    publication_venue = paper.get("publicationVenue") or {}
    open_pdf = paper.get("openAccessPdf") or {}
    journal = paper.get("journal") or {}
    s2_fields = paper.get("s2FieldsOfStudy") or []

    return {
        "SemanticScholarPaperID": paper.get("paperId", ""),
        "CorpusID": paper.get("corpusId", ""),
        "DOI": external.get("DOI", "") if isinstance(external, dict) else "",
        "ArXivID": external.get("ArXiv", "") if isinstance(external, dict) else "",
        "DBLPID": external.get("DBLP", "") if isinstance(external, dict) else "",
        "PubMedID": external.get("PubMed", "") if isinstance(external, dict) else "",
        "Title": paper.get("title", ""),
        "PublicationYear": paper.get("year", ""),
        "PublicationDate": paper.get("publicationDate", ""),
        "Authors": _join_names(paper.get("authors")),
        "Venue": paper.get("venue", ""),
        "PublicationVenue": publication_venue.get("name", "") if isinstance(publication_venue, dict) else "",
        "JournalName": journal.get("name", "") if isinstance(journal, dict) else "",
        "JournalVolume": journal.get("volume", "") if isinstance(journal, dict) else "",
        "JournalPages": journal.get("pages", "") if isinstance(journal, dict) else "",
        "PublicationTypes": "; ".join(paper.get("publicationTypes") or []),
        "FieldsOfStudy": "; ".join(paper.get("fieldsOfStudy") or []),
        "S2FieldsOfStudy": "; ".join(
            str(item.get("category", ""))
            for item in s2_fields
            if isinstance(item, dict) and item.get("category")
        ),
        "Abstract": paper.get("abstract", ""),
        "CitationCount": paper.get("citationCount", ""),
        "InfluentialCitationCount": paper.get("influentialCitationCount", ""),
        "ReferenceCount": paper.get("referenceCount", ""),
        "IsOpenAccess": paper.get("isOpenAccess", ""),
        "SemanticScholarURL": paper.get("url", ""),
        "OpenAccessPDFURL": open_pdf.get("url", "") if isinstance(open_pdf, dict) else "",
        "OpenAccessPDFStatus": open_pdf.get("status", "") if isinstance(open_pdf, dict) else "",
        "RawJSON": json.dumps(paper, ensure_ascii=False, separators=(",", ":")),
    }


class SemanticScholarProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="semantic_scholar",
        name="Semantic Scholar",
        mode="automated",
        enabled=True,
        requires_api_key=False,
        api_key_env="SEMANTIC_SCHOLAR_API_KEY",
        notes="Live Academic Graph bulk search. API key is optional but recommended.",
    )

    def _params(self, request: SearchRequest, cursor: str) -> dict[str, str]:
        params = {
            "query": request.query,
        }
        params.update(request.provider_parameters)
        params["fields"] = SEMANTIC_SCHOLAR_FIELDS
        if cursor:
            params["token"] = cursor
        if request.year_from is not None or request.year_to is not None:
            start = str(request.year_from) if request.year_from is not None else ""
            end = str(request.year_to) if request.year_to is not None else ""
            params["year"] = f"{start}-{end}" if start != end else start
        return params

    def search_page(
        self,
        request: SearchRequest,
        config: SearcherConfig,
        cursor: str = "",
    ) -> SearchPage:
        params = self._params(request, cursor)
        url = SEMANTIC_SCHOLAR_BULK_URL + "?" + urllib.parse.urlencode(params)
        headers = {
            "Accept": "application/json",
            "User-Agent": "LiteratureReviewCollector/0.6 (+local research workflow)",
        }
        api_key = config.api_key("semantic_scholar")
        if api_key:
            headers["x-api-key"] = api_key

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
                raise RuntimeError(
                    f"Semantic Scholar HTTP {exc.code}: {detail or exc.reason}"
                ) from exc
            except urllib.error.URLError as exc:
                if attempts < 3:
                    time.sleep(min(2 ** attempts, 10))
                    continue
                raise RuntimeError(f"Unable to reach Semantic Scholar: {exc.reason}") from exc

        data = payload.get("data") or []
        if not isinstance(data, list):
            raise RuntimeError("Semantic Scholar response did not contain a data list.")

        total = payload.get("total")
        try:
            total_available = int(total) if total is not None else None
        except (TypeError, ValueError):
            total_available = None

        token = payload.get("token") or ""
        return SearchPage(
            records=[
                flatten_semantic_scholar_paper(paper)
                for paper in data
                if isinstance(paper, dict)
            ],
            next_cursor=str(token),
            total_available=total_available,
        )
