from __future__ import annotations

import json
from pathlib import Path

import pytest

from paper_searcher.config import load_config
from paper_searcher.models import SearchRequest
from paper_searcher.providers import get_provider
from paper_searcher.providers.springer import SpringerProvider, flatten_springer_record


def test_flatten_springer_record_extracts_metadata():
    row = flatten_springer_record({
        "identifier": "doi:10.1007/example",
        "doi": "10.1007/example",
        "title": "Interactive Springer Example",
        "publicationDate": "2025-05-01",
        "contentType": "Article",
        "creators": [{"creator": "Ada Author"}, {"creator": "Grace Researcher"}],
        "journalTitle": "Example Journal",
        "publisherName": "Springer Nature",
        "abstract": "Example abstract.",
        "keyword": ["machine learning", "visualization"],
        "subjects": ["Computer Science"],
        "disciplines": [{"id": "1", "term": "Artificial Intelligence"}],
        "openaccess": "true",
        "url": [
            {"format": "html", "value": "https://example.test/article"},
            {"format": "pdf", "value": "https://example.test/article.pdf"},
        ],
    })
    assert row["Title"] == "Interactive Springer Example"
    assert row["Authors"] == "Ada Author; Grace Researcher"
    assert row["JournalTitle"] == "Example Journal"
    assert row["Keywords"] == "machine learning; visualization"
    assert row["Disciplines"] == "Artificial Intelligence"
    assert row["PDFURL"].endswith(".pdf")
    assert json.loads(row["RawJSON"])["doi"] == "10.1007/example"


def test_springer_provider_requires_api_key(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    request = SearchRequest(provider_id="springer", query="machine learning", max_results=10)
    with pytest.raises(ValueError, match="API key is required"):
        SpringerProvider().search_page(request, config)


def test_springer_provider_builds_query_filters_and_pagination(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({
                "result": [{"total": "250", "start": "101", "pageLength": "100", "recordsDisplayed": "2"}],
                "records": [
                    {"doi": "10.1007/one", "title": "Paper One"},
                    {"doi": "10.1007/two", "title": "Paper Two"},
                ],
            }).encode()

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "output_dir": str(tmp_path),
        "provider_api_keys": {"springer": "secret"},
    }))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="springer",
        query='"machine learning" AND visualization',
        year_from=2020,
        year_to=2026,
        max_results=250,
    )

    page = SpringerProvider().search_page(request, config, cursor="101")
    decoded = __import__("urllib.parse", fromlist=["parse_qs", "urlparse"])
    parsed = decoded.urlparse(captured["url"])
    qs = decoded.parse_qs(parsed.query)

    assert page.total_available == 250
    assert page.next_cursor == "103"
    assert [r["Title"] for r in page.records] == ["Paper One", "Paper Two"]
    assert qs["api_key"] == ["secret"]
    assert qs["s"] == ["101"]
    assert qs["p"] == ["100"]
    assert '"machine learning" AND visualization' in qs["q"][0]
    assert "datefrom:2020-01-01" in qs["q"][0]
    assert "dateto:2026-12-31" in qs["q"][0]


def test_springer_is_live_provider(monkeypatch):
    monkeypatch.setenv("SPRINGER_NATURE_API_KEY", "secret")
    provider = get_provider("springer")
    assert provider.descriptor.enabled is True
    assert provider.descriptor.requires_api_key is True
