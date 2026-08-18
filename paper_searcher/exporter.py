from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from paper_searcher.config import SearcherConfig
from paper_searcher.models import SearchRequest


def safe_output_label(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()).strip("._-")
    return value or "literature_search"


def planned_output_paths(
    request: SearchRequest,
    config: SearcherConfig,
    *,
    unique: bool = False,
) -> tuple[Path, Path]:
    label = safe_output_label(request.output_label or request.provider_id)
    folder = config.output_dir / label
    stem = f"{request.provider_id}_raw"
    if unique:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        stem = f"{stem}_{stamp}"
    return folder / f"{stem}.csv", folder / f"{stem}.search.json"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(text, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def write_raw_csv(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    seen: set[str] = set()
    for record in records:
        for key in record:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    if not fieldnames:
        fieldnames = ["Title"]

    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with tmp_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames,
                quoting=csv.QUOTE_ALL,
                escapechar="\\",
                doublequote=True,
                extrasaction="ignore",
            )
            writer.writeheader()
            writer.writerows(records)
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def write_search_manifest(
    path: Path,
    *,
    request: SearchRequest,
    provider_name: str,
    records_retrieved: int,
    total_available: int | None,
    csv_path: Path,
    api_key_used: bool,
    status: str = "complete",
    error: str = "",
    pages_completed: int = 0,
) -> None:
    payload = {
        "schema_version": 1,
        "provider_id": request.provider_id,
        "provider_name": provider_name,
        "query": request.query,
        "generated_query": request.query,
        "query_mode": request.query_mode,
        "provider_parameters": dict(request.provider_parameters),
        "query_builder": request.query_builder,
        "year_from": request.year_from,
        "year_to": request.year_to,
        "max_results": request.max_results,
        "output_label": request.output_label,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "records_retrieved": records_retrieved,
        "total_available": total_available,
        "api_key_used": api_key_used,
        "status": status,
        "error": error,
        "pages_completed": pages_completed,
        "raw_csv": str(csv_path),
    }
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def write_manual_import_manifest(
    path: Path,
    *,
    source_entry: dict[str, Any],
    provider_name: str,
    records_imported: int,
    records_after_dedup: int,
    duplicates_removed: int,
    csv_path: Path,
    imported_filename: str,
    imported_format: str,
) -> None:
    payload = {
        "schema_version": 1,
        "acquisition_mode": "manual_export_import",
        "provider_id": source_entry.get("provider_id", ""),
        "provider_name": provider_name,
        "query": source_entry.get("query", ""),
        "search_url": source_entry.get("search_url", ""),
        "search_date": source_entry.get("search_date", ""),
        "year_from": source_entry.get("year_from"),
        "year_to": source_entry.get("year_to"),
        "output_label": source_entry.get("output_label", ""),
        "notes": source_entry.get("notes", ""),
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "imported_filename": imported_filename,
        "imported_format": imported_format,
        "records_imported": records_imported,
        "records_after_dedup": records_after_dedup,
        "duplicates_removed": duplicates_removed,
        "raw_csv": str(csv_path),
    }
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
