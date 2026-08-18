from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from paper_searcher.config import load_config
from paper_searcher.exporter import write_search_manifest
from paper_searcher.jobs.manager import JobManager
from paper_searcher.models import ProviderDescriptor, SearchPage, SearchRequest
from paper_searcher.providers.base import SearchProvider
from paper_searcher.reliability import validate_live_search_ready


class FakeProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="fake",
        name="Fake Provider",
        mode="automated",
        enabled=True,
    )

    def __init__(self, pages):
        self.pages = list(pages)

    def search_page(self, request, config, cursor=""):
        value = self.pages.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


class RequiredKeyProvider(SearchProvider):
    descriptor = ProviderDescriptor(
        id="required",
        name="Required Key",
        mode="automated",
        enabled=True,
        requires_api_key=True,
        api_key_env="REQUIRED_TEST_API_KEY",
    )

    def search_page(self, request, config, cursor=""):
        return SearchPage()


def _config(tmp_path: Path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"output_dir": str(tmp_path / "exports")}))
    return load_config(config_path)


def _wait(manager, job_id, timeout=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = manager.get(job_id)
        if job and job["status"] in {"done", "error", "cancelled"}:
            return job
        time.sleep(0.01)
    raise AssertionError("Job did not finish")


def test_required_key_fails_before_job(tmp_path: Path):
    config = _config(tmp_path)
    request = SearchRequest(provider_id="required", query="test", max_results=10)
    with pytest.raises(ValueError, match="requires an API key"):
        validate_live_search_ready(request, config, RequiredKeyProvider())


def test_large_search_validation_warnings(tmp_path: Path):
    config = _config(tmp_path)
    request = SearchRequest(provider_id="fake", query="broad topic", max_results=10_000)
    warnings = FakeProvider([]).validate_request(request, config)
    assert any("10,000+" in warning for warning in warnings)
    assert any("no year range" in warning.lower() for warning in warnings)


def test_job_manager_does_not_cancel_terminal_job():
    manager = JobManager(max_workers=1)
    job_id = manager.create("test")
    manager.submit(job_id, lambda: {"ok": True})
    job = _wait(manager, job_id)
    assert job["status"] == "done"
    assert manager.request_cancel(job_id) is False


def test_manifest_records_recovery_state(tmp_path: Path):
    config = _config(tmp_path)
    request = SearchRequest(provider_id="fake", query="test", max_results=10)
    csv_path = config.output_dir / "fake.csv"
    manifest_path = config.output_dir / "fake.search.json"
    write_search_manifest(
        manifest_path,
        request=request,
        provider_name="Fake",
        records_retrieved=25,
        total_available=100,
        csv_path=csv_path,
        api_key_used=False,
        status="partial_failed",
        error="RuntimeError: provider stopped",
        pages_completed=2,
    )
    payload = json.loads(manifest_path.read_text())
    assert payload["status"] == "partial_failed"
    assert payload["error"] == "RuntimeError: provider stopped"
    assert payload["pages_completed"] == 2


def test_output_directory_is_validated(tmp_path: Path):
    config_file = tmp_path / "config.json"
    not_dir = tmp_path / "not_a_directory"
    not_dir.write_text("file")
    config_file.write_text(json.dumps({"output_dir": str(not_dir)}))
    config = load_config(config_file)
    request = SearchRequest(provider_id="fake", query="test", max_results=10)
    with pytest.raises(ValueError, match="Output directory is not writable"):
        validate_live_search_ready(request, config, FakeProvider([]))
