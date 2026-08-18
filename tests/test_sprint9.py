from __future__ import annotations

import csv
import json
from pathlib import Path

from paper_searcher.config import load_config
from paper_searcher.history import get_history_entry, list_history, load_saved_results


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["Title", "PublicationYear"])
        writer.writeheader()
        writer.writerows(rows)


def test_history_discovers_and_orders_manifests(tmp_path: Path):
    config_path = tmp_path / "config.json"
    output = tmp_path / "exports"
    config_path.write_text(json.dumps({"output_dir": str(output)}))
    config = load_config(config_path)

    old_dir = output / "old"
    new_dir = output / "new"
    old_dir.mkdir(parents=True)
    new_dir.mkdir(parents=True)
    old_csv = old_dir / "openalex_raw.csv"
    new_csv = new_dir / "crossref_raw.csv"
    _write_csv(old_csv, [{"Title": "Old", "PublicationYear": "2020"}])
    _write_csv(new_csv, [{"Title": "New", "PublicationYear": "2025"}])

    (old_dir / "openalex_raw.search.json").write_text(json.dumps({
        "provider_id": "openalex",
        "provider_name": "OpenAlex",
        "query": "old query",
        "year_from": 2019,
        "year_to": 2020,
        "max_results": 100,
        "output_label": "old",
        "retrieved_at": "2025-01-01T00:00:00+00:00",
        "records_retrieved": 1,
        "raw_csv": str(old_csv),
    }))
    (new_dir / "crossref_raw.search.json").write_text(json.dumps({
        "provider_id": "crossref",
        "provider_name": "Crossref",
        "query": "new query",
        "year_from": 2024,
        "year_to": 2025,
        "max_results": 200,
        "output_label": "new",
        "retrieved_at": "2026-01-01T00:00:00+00:00",
        "records_retrieved": 1,
        "raw_csv": str(new_csv),
    }))

    history = list_history(config)
    assert [entry["provider_id"] for entry in history] == ["crossref", "openalex"]
    assert history[0]["query"] == "new query"
    assert history[0]["max_results"] == 200
    assert history[0]["csv_exists"] is True
    assert len(history[0]["id"]) == 20


def test_history_reopens_saved_csv(tmp_path: Path):
    config_path = tmp_path / "config.json"
    output = tmp_path / "exports"
    config_path.write_text(json.dumps({"output_dir": str(output)}))
    folder = output / "test"
    folder.mkdir(parents=True)
    csv_path = folder / "ieee_raw.csv"
    _write_csv(csv_path, [
        {"Title": "Paper One", "PublicationYear": "2024"},
        {"Title": "Paper Two", "PublicationYear": "2025"},
    ])
    manifest = folder / "ieee_raw.search.json"
    manifest.write_text(json.dumps({
        "provider_id": "ieee",
        "provider_name": "IEEE Xplore",
        "query": '"machine learning" AND security',
        "year_from": 2020,
        "year_to": 2026,
        "max_results": 500,
        "output_label": "test",
        "retrieved_at": "2026-08-18T20:00:00+00:00",
        "records_retrieved": 2,
        "raw_csv": str(csv_path),
    }))

    config = load_config(config_path)
    entry = list_history(config)[0]
    reopened = load_saved_results(config, entry["id"])
    assert reopened["records_retrieved"] == 2
    assert reopened["preview_records"][0]["Title"] == "Paper One"
    assert reopened["output"]["manifest"] == str(manifest.resolve())


def test_manual_history_preserves_source_entry(tmp_path: Path):
    config_path = tmp_path / "config.json"
    output = tmp_path / "exports"
    config_path.write_text(json.dumps({"output_dir": str(output)}))
    folder = output / "scholar"
    folder.mkdir(parents=True)
    csv_path = folder / "google_scholar_raw.csv"
    _write_csv(csv_path, [{"Title": "Manual Paper", "PublicationYear": "2025"}])
    (folder / "google_scholar_raw.search.json").write_text(json.dumps({
        "acquisition_mode": "manual_export_import",
        "provider_id": "google_scholar",
        "provider_name": "Google Scholar",
        "query": "interactive learning",
        "search_url": "https://scholar.google.com/example",
        "search_date": "2026-08-18",
        "year_from": 2020,
        "year_to": 2026,
        "output_label": "scholar",
        "notes": "Manual export",
        "imported_at": "2026-08-18T20:00:00+00:00",
        "records_after_dedup": 1,
        "duplicates_removed": 3,
        "raw_csv": str(csv_path),
    }))

    config = load_config(config_path)
    entry = list_history(config)[0]
    same = get_history_entry(config, entry["id"])
    assert same["acquisition_mode"] == "manual_export_import"
    assert same["search_url"].startswith("https://scholar.google.com")
    assert same["search_date"] == "2026-08-18"
    assert same["duplicates_removed"] == 3


def test_unique_output_paths_preserve_multiple_runs(tmp_path: Path):
    from paper_searcher.exporter import planned_output_paths
    from paper_searcher.models import SearchRequest
    import time

    config_path = tmp_path / "config.json"
    output = tmp_path / "exports"
    config_path.write_text(json.dumps({"output_dir": str(output)}))
    config = load_config(config_path)
    request = SearchRequest(
        provider_id="openalex",
        query="representation learning",
        max_results=10,
        output_label="repeatable",
    )

    first_csv, first_manifest = planned_output_paths(request, config, unique=True)
    time.sleep(0.002)
    second_csv, second_manifest = planned_output_paths(request, config, unique=True)

    assert first_csv != second_csv
    assert first_manifest != second_manifest
    assert first_csv.parent == second_csv.parent
