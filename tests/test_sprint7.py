from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from paper_searcher.config import load_config
from paper_searcher.models import SearchRequest
from paper_searcher.providers import get_provider
from paper_searcher.providers.crossref import CrossrefProvider, flatten_crossref_work


def test_flatten_crossref_work():
    row = flatten_crossref_work({
        "DOI": "10.1000/example",
        "title": ["Example Paper"],
        "author": [{"given": "Ada", "family": "Author"}],
        "published-print": {"date-parts": [[2025, 4, 2]]},
        "container-title": ["Example Journal"],
        "publisher": "Example Publisher",
        "reference": [{"DOI": "10.1/a"}],
    })
    assert row["Title"] == "Example Paper"
    assert row["Authors"] == "Ada Author"
    assert row["PublishedYear"] == "2025"
    assert row["ReferencesInRecord"] == 1


def test_crossref_query_filter_cursor_mailto_and_token(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps({
                "message": {
                    "total-results": 1234,
                    "next-cursor": "NEXT_CURSOR",
                    "items": [{"DOI": "10.1/x", "title": ["Paper X"]}],
                },
            }).encode()

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "output_dir": str(tmp_path),
        "crossref_mailto": "researcher@example.test",
        "provider_api_keys": {"crossref": "token123"},
    }))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="crossref",
        query='"machine learning" AND security',
        year_from=2020,
        year_to=2026,
        max_results=2000,
    )

    page = CrossrefProvider().search_page(request, config, cursor="OLD_CURSOR")
    qs = parse_qs(urlparse(captured["url"]).query)
    assert qs["query.bibliographic"] == ['"machine learning" AND security']
    assert qs["rows"] == ["1000"]
    assert qs["cursor"] == ["OLD_CURSOR"]
    assert "from-pub-date:2020-01-01" in qs["filter"][0]
    assert "until-pub-date:2026-12-31" in qs["filter"][0]
    assert qs["mailto"] == ["researcher@example.test"]
    assert "mailto:researcher@example.test" in captured["headers"]["User-agent"]
    assert captured["headers"]["Crossref-plus-api-token"] == "Bearer token123"
    assert page.next_cursor == "NEXT_CURSOR"
    assert page.total_available == 1234


def test_crossref_public_access_without_token(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps({"message": {"total-results": 0, "items": [], "next-cursor": ""}}).encode()

    def fake_urlopen(req, timeout=0):
        captured["headers"] = dict(req.header_items())
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    request = SearchRequest(provider_id="crossref", query="test", max_results=10)
    CrossrefProvider().search_page(request, config)
    assert "Crossref-plus-api-token" not in captured["headers"]


def test_crossref_is_live_provider(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path)}))
    config = load_config(config_path)
    provider = get_provider("crossref")
    assert provider.descriptor.enabled is True
    assert provider.descriptor.requires_api_key is False
