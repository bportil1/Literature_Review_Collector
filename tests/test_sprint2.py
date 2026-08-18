from __future__ import annotations

from pathlib import Path

import pytest

from paper_searcher.config import load_config
from paper_searcher.jobs.manager import JobManager
from paper_searcher.models import SearchRequest
from paper_searcher.providers import get_provider
from paper_searcher.web.app import create_app


def test_search_request_validation():
    request = SearchRequest.from_mapping({
        "provider_id": "openalex",
        "query": "interactive machine learning",
        "year_from": 2020,
        "year_to": 2026,
        "max_results": 500,
        "output_label": "iml",
    })
    assert request.max_results == 500
    with pytest.raises(ValueError):
        SearchRequest.from_mapping({"provider_id": "openalex", "query": "", "max_results": 5})


def test_provider_registry_and_config(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text('{"output_dir":"exports","provider_api_keys":{"ieee":"secret"}}')
    config = load_config(config_path)
    assert config.has_api_key("ieee")
    assert get_provider("openalex").descriptor.name == "OpenAlex"


def test_preview_and_job_shell(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("LRC_OUTPUT_DIR", str(tmp_path / "exports"))
    app = create_app()
    client = app.test_client()

    preview = client.post("/api/search/preview", json={
        "provider_id": "openalex",
        "query": "representation learning",
        "year_from": 2018,
        "year_to": 2026,
        "max_results": 100,
        "output_label": "representation",
    })
    assert preview.status_code == 200
    payload = preview.get_json()
    assert payload["request"]["provider_id"] == "openalex"
    assert payload["planned_output"]["csv"].endswith("openalex_raw.csv")

    started = client.post("/api/search/start", json={
        "provider_id": "openalex",
        "query": "representation learning",
        "max_results": 100,
    })
    assert started.status_code == 200
    assert started.get_json()["job_id"]


def test_job_manager_cancel_request():
    manager = JobManager(max_workers=1)
    job_id = manager.create("test")
    assert manager.request_cancel(job_id)
    assert manager.is_cancel_requested(job_id)
