from __future__ import annotations

import json
from pathlib import Path

from paper_searcher.config import load_config
from paper_searcher.exporter import write_search_manifest
from paper_searcher.history import list_history
from paper_searcher.models import SearchRequest


def test_manifest_history_preserves_generated_query_and_builder(tmp_path: Path):
    output = tmp_path / "exports"
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(output)}))
    config = load_config(config_path)

    builder = {
        "schema_version": 1,
        "clauses": [{
            "text": "security",
            "field": "title",
            "join": "AND",
            "priority": "high",
            "exact": False,
            "exclude": False,
        }],
    }
    request = SearchRequest(
        provider_id="crossref",
        query="security",
        max_results=100,
        provider_parameters={"query.title": "security"},
        query_builder=builder,
        query_mode="builder",
    )
    folder = output / "test"
    folder.mkdir(parents=True)
    csv_path = folder / "crossref_raw.csv"
    csv_path.write_text('"Title"\n"Example"\n')
    manifest_path = folder / "crossref_raw.search.json"

    write_search_manifest(
        manifest_path,
        request=request,
        provider_name="Crossref",
        records_retrieved=1,
        total_available=1,
        csv_path=csv_path,
        api_key_used=False,
    )

    raw = json.loads(manifest_path.read_text())
    assert raw["generated_query"] == "security"
    assert raw["provider_parameters"] == {"query.title": "security"}
    assert raw["query_builder"] == builder
    assert raw["query_mode"] == "builder"

    entry = list_history(config)[0]
    assert entry["generated_query"] == "security"
    assert entry["provider_parameters"]["query.title"] == "security"
    assert entry["query_builder"]["clauses"][0]["priority"] == "high"
