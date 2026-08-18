from __future__ import annotations

import json
from pathlib import Path

import pytest

from paper_searcher.config import load_config
from paper_searcher.models import SearchRequest
from paper_searcher.providers import get_provider
from paper_searcher.providers.ieee import IEEEProvider, flatten_ieee_article


def test_flatten_ieee_article_extracts_metadata():
    record = flatten_ieee_article({
        "article_number": "12345",
        "doi": "10.1109/EXAMPLE.2025.1",
        "title": "Interactive Example",
        "publication_year": "2025",
        "publication_title": "IEEE Example Conference",
        "publisher": "IEEE",
        "authors": {
            "authors": [
                {"full_name": "Ada Author", "affiliation": "Example University"},
                {"full_name": "Grace Researcher", "affiliation": "Research Lab"},
            ]
        },
        "abstract": "An example abstract.",
        "index_terms": {
            "author_terms": {"terms": ["interactive machine learning", "visualization"]},
            "ieee_terms": {"terms": ["Machine learning"]},
        },
        "citing_paper_count": 12,
        "access_type": "Open Access",
        "pdf_url": "https://example.test/paper.pdf",
    })
    assert record["IEEEArticleNumber"] == "12345"
    assert record["Title"] == "Interactive Example"
    assert record["Authors"] == "Ada Author; Grace Researcher"
    assert "Example University" in record["Affiliations"]
    assert "interactive machine learning" in record["AuthorTerms"]
    assert record["IEEETerms"] == "Machine learning"
    assert json.loads(record["RawJSON"])["article_number"] == "12345"


def test_ieee_provider_requires_api_key(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    request = SearchRequest(provider_id="ieee", query="machine learning", max_results=10)
    with pytest.raises(ValueError, match="API key is required"):
        IEEEProvider().search_page(request, config)


def test_ieee_provider_builds_query_year_filters_and_pagination(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "total_records": 450,
                "articles": [
                    {"article_number": "1", "title": "Paper One"},
                    {"article_number": "2", "title": "Paper Two"},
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
        "provider_api_keys": {"ieee": "secret"},
    }))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="ieee",
        query='machine learning AND "user study"',
        year_from=2020,
        year_to=2026,
        max_results=400,
    )

    page = IEEEProvider().search_page(request, config, cursor="201")
    assert page.total_available == 450
    assert page.next_cursor == "203"
    assert [record["Title"] for record in page.records] == ["Paper One", "Paper Two"]
    assert "querytext=machine+learning+AND+%22user+study%22" in captured["url"]
    assert "start_year=2020" in captured["url"]
    assert "end_year=2026" in captured["url"]
    assert "start_record=201" in captured["url"]
    assert "max_records=200" in captured["url"]
    assert "apikey=secret" in captured["url"]


def test_ieee_is_live_provider(monkeypatch):
    monkeypatch.setenv("IEEE_XPLORE_API_KEY", "secret")
    provider = get_provider("ieee")
    assert provider.descriptor.enabled is True
    assert provider.descriptor.requires_api_key is True
