from __future__ import annotations

import csv
import json
from pathlib import Path

from paper_searcher.config import load_config
from paper_searcher.exporter import planned_output_paths, write_raw_csv, write_search_manifest
from paper_searcher.models import SearchRequest
from paper_searcher.providers.openalex import OpenAlexProvider, flatten_openalex_work


def test_flatten_openalex_work_reconstructs_metadata():
    record = flatten_openalex_work({
        "id": "https://openalex.org/W1",
        "doi": "https://doi.org/10.1/example",
        "display_name": "Example Paper",
        "publication_year": 2025,
        "publication_date": "2025-02-03",
        "type": "article",
        "authorships": [{
            "author": {"id": "https://openalex.org/A1", "display_name": "Ada Author"},
            "institutions": [{"id": "https://openalex.org/I1", "display_name": "Example University"}],
        }],
        "primary_location": {
            "landing_page_url": "https://example.test/paper",
            "source": {
                "id": "https://openalex.org/S1",
                "display_name": "Example Journal",
                "issn": ["1234-5678"],
                "host_organization_name": "Example Publisher",
            },
        },
        "open_access": {"is_oa": True, "oa_status": "gold"},
        "abstract_inverted_index": {"Hello": [0], "research": [1], "world": [2]},
        "keywords": [{"display_name": "Machine learning"}],
        "topics": [{"display_name": "Artificial intelligence"}],
        "cited_by_count": 12,
        "relevance_score": 4.5,
    })
    assert record["Title"] == "Example Paper"
    assert record["Authors"] == "Ada Author"
    assert record["Abstract"] == "Hello research world"
    assert record["Source"] == "Example Journal"
    assert "Machine learning" in record["Keywords"]
    assert json.loads(record["RawJSON"])["id"].endswith("W1")


def test_openalex_provider_builds_cursor_and_year_filters(monkeypatch, tmp_path: Path):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "meta": {"count": 250, "next_cursor": "NEXT"},
                "results": [{"id": "https://openalex.org/W1", "display_name": "Paper One"}],
            }).encode()

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path), "provider_api_keys": {"openalex": "abc"}}))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="openalex",
        query='machine learning AND "user study"',
        year_from=2020,
        year_to=2026,
        max_results=200,
    )
    page = OpenAlexProvider().search_page(request, config, cursor="*")
    assert page.total_available == 250
    assert page.next_cursor == "NEXT"
    assert page.records[0]["Title"] == "Paper One"
    assert "search=machine+learning+AND+%22user+study%22" in captured["url"]
    assert "from_publication_date%3A2020-01-01" in captured["url"]
    assert "to_publication_date%3A2026-12-31" in captured["url"]
    assert "api_key=abc" in captured["url"]


def test_raw_export_and_manifest(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path / "exports")}))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="openalex",
        query="representation learning",
        max_results=10,
        output_label="representation",
    )
    csv_path, manifest_path = planned_output_paths(request, config)
    records = [{"Title": "One", "DOI": "10.1/one", "RawJSON": '{"x":1}'}]
    write_raw_csv(csv_path, records)
    write_search_manifest(
        manifest_path,
        request=request,
        provider_name="OpenAlex",
        records_retrieved=1,
        total_available=10,
        csv_path=csv_path,
        api_key_used=False,
    )
    with csv_path.open(encoding="utf-8", newline="") as handle:
        loaded = list(csv.DictReader(handle))
    assert loaded[0]["Title"] == "One"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["provider_id"] == "openalex"
    assert manifest["records_retrieved"] == 1
    assert manifest["raw_csv"] == str(csv_path)
