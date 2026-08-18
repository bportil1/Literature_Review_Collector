from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from paper_searcher.config import load_config
from paper_searcher.models import SearchRequest
from paper_searcher.providers import get_provider
from paper_searcher.providers.semantic_scholar import (
    SemanticScholarProvider,
    flatten_semantic_scholar_paper,
)


def test_flatten_semantic_scholar_paper():
    row = flatten_semantic_scholar_paper({
        "paperId": "abc123",
        "corpusId": 42,
        "externalIds": {"DOI": "10.1/example", "ArXiv": "2401.00001"},
        "title": "Interactive Example",
        "year": 2025,
        "publicationDate": "2025-05-01",
        "authors": [{"authorId": "1", "name": "Ada Author"}],
        "venue": "ExampleConf",
        "publicationVenue": {"name": "Example Conference"},
        "journal": {"name": "Example Journal", "volume": "3", "pages": "1-9"},
        "abstract": "Example abstract.",
        "citationCount": 9,
        "referenceCount": 20,
        "influentialCitationCount": 2,
        "isOpenAccess": True,
        "openAccessPdf": {"url": "https://example.test/paper.pdf", "status": "GREEN"},
        "fieldsOfStudy": ["Computer Science"],
        "s2FieldsOfStudy": [{"category": "Computer Science", "source": "s2-fos-model"}],
        "publicationTypes": ["JournalArticle"],
        "url": "https://www.semanticscholar.org/paper/abc123",
    })
    assert row["SemanticScholarPaperID"] == "abc123"
    assert row["DOI"] == "10.1/example"
    assert row["Authors"] == "Ada Author"
    assert row["OpenAccessPDFURL"].endswith(".pdf")
    assert row["CitationCount"] == 9
    assert json.loads(row["RawJSON"])["corpusId"] == 42


def test_semantic_scholar_bulk_query_pagination_year_and_key(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps({
                "total": 5000,
                "token": "NEXT_TOKEN",
                "data": [{"paperId": "p1", "title": "Paper One"}],
            }).encode()

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "output_dir": str(tmp_path),
        "provider_api_keys": {"semantic_scholar": "secret"},
    }))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="semantic_scholar",
        query='("machine learning" | visualization) +security',
        year_from=2020,
        year_to=2026,
        max_results=1000,
    )

    page = SemanticScholarProvider().search_page(request, config, cursor="OLD_TOKEN")
    qs = parse_qs(urlparse(captured["url"]).query)
    assert qs["query"] == ['("machine learning" | visualization) +security']
    assert qs["token"] == ["OLD_TOKEN"]
    assert qs["year"] == ["2020-2026"]
    assert captured["headers"]["X-api-key"] == "secret"
    assert page.next_cursor == "NEXT_TOKEN"
    assert page.total_available == 5000
    assert page.records[0]["Title"] == "Paper One"


def test_semantic_scholar_api_key_is_optional(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps({"total": 0, "data": []}).encode()

    def fake_urlopen(req, timeout=0):
        captured["headers"] = dict(req.header_items())
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    request = SearchRequest(provider_id="semantic_scholar", query="test", max_results=10)
    SemanticScholarProvider().search_page(request, config)
    assert "X-api-key" not in captured["headers"]


def test_semantic_scholar_is_live_provider(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    provider = get_provider("semantic_scholar")
    assert provider.descriptor.enabled is True
    assert provider.descriptor.requires_api_key is False
