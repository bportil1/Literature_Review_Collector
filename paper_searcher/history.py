from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from paper_searcher.config import SearcherConfig


def _history_id(manifest_path: Path, output_dir: Path) -> str:
    try:
        relative = manifest_path.resolve().relative_to(output_dir.resolve())
        seed = relative.as_posix()
    except ValueError:
        seed = str(manifest_path.resolve())
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]


def _read_manifest(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to read search manifest {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"Search manifest is not a JSON object: {path}")
    return payload


def list_history(config: SearcherConfig) -> list[dict[str, Any]]:
    if not config.output_dir.exists():
        return []

    entries: list[dict[str, Any]] = []
    for manifest_path in config.output_dir.rglob("*.search.json"):
        if not manifest_path.is_file():
            continue
        try:
            manifest = _read_manifest(manifest_path)
        except RuntimeError:
            continue

        raw_csv = str(manifest.get("raw_csv") or "").strip()
        csv_path = Path(raw_csv).expanduser() if raw_csv else None
        if csv_path and not csv_path.is_absolute():
            csv_path = (manifest_path.parent / csv_path).resolve()

        acquisition_mode = str(
            manifest.get("acquisition_mode")
            or "automated_retrieval"
        )

        entries.append({
            "id": _history_id(manifest_path, config.output_dir),
            "provider_id": str(manifest.get("provider_id") or ""),
            "provider_name": str(manifest.get("provider_name") or manifest.get("provider_id") or ""),
            "acquisition_mode": acquisition_mode,
            "status": str(manifest.get("status") or "complete"),
            "error": str(manifest.get("error") or ""),
            "pages_completed": manifest.get("pages_completed", 0),
            "query": str(manifest.get("query") or ""),
            "generated_query": str(
                manifest.get("generated_query") or manifest.get("query") or ""
            ),
            "query_mode": str(manifest.get("query_mode") or "raw"),
            "provider_parameters": (
                manifest.get("provider_parameters")
                if isinstance(manifest.get("provider_parameters"), dict)
                else {}
            ),
            "query_builder": (
                manifest.get("query_builder")
                if isinstance(manifest.get("query_builder"), dict)
                else {}
            ),
            "year_from": manifest.get("year_from"),
            "year_to": manifest.get("year_to"),
            "max_results": manifest.get("max_results"),
            "output_label": str(manifest.get("output_label") or ""),
            "search_url": str(manifest.get("search_url") or ""),
            "search_date": str(manifest.get("search_date") or ""),
            "notes": str(manifest.get("notes") or ""),
            "retrieved_at": str(
                manifest.get("retrieved_at")
                or manifest.get("imported_at")
                or ""
            ),
            "records_retrieved": manifest.get(
                "records_retrieved",
                manifest.get("records_after_dedup", 0),
            ),
            "total_available": manifest.get("total_available"),
            "duplicates_removed": manifest.get("duplicates_removed", 0),
            "imported_filename": str(manifest.get("imported_filename") or ""),
            "imported_format": str(manifest.get("imported_format") or ""),
            "manifest_path": str(manifest_path.resolve()),
            "csv_path": str(csv_path) if csv_path else "",
            "csv_exists": bool(csv_path and csv_path.exists()),
        })

    entries.sort(
        key=lambda entry: (
            entry.get("retrieved_at") or "",
            entry.get("manifest_path") or "",
        ),
        reverse=True,
    )
    return entries


def get_history_entry(config: SearcherConfig, history_id: str) -> dict[str, Any]:
    for entry in list_history(config):
        if entry["id"] == history_id:
            return entry
    raise KeyError(f"Search history entry not found: {history_id}")


def load_saved_results(
    config: SearcherConfig,
    history_id: str,
    preview_limit: int = 100,
) -> dict[str, Any]:
    entry = get_history_entry(config, history_id)
    csv_path = Path(entry["csv_path"])
    if not entry["csv_exists"] or not csv_path.exists():
        raise FileNotFoundError(f"Saved CSV does not exist: {csv_path}")

    records: list[dict[str, str]] = []
    total_rows = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            total_rows += 1
            if len(records) < preview_limit:
                records.append({str(k): str(v or "") for k, v in row.items()})

    return {
        "history": entry,
        "records_retrieved": total_rows,
        "preview_records": records,
        "output": {
            "csv": str(csv_path),
            "manifest": entry["manifest_path"],
        },
    }


def open_csv_file(config: SearcherConfig, history_id: str) -> str:
    entry = get_history_entry(config, history_id)
    csv_path = Path(entry["csv_path"]).resolve()
    if not entry["csv_exists"] or not csv_path.exists():
        raise FileNotFoundError(f"Saved CSV does not exist: {csv_path}")

    # History is confined to manifests under output_dir; verify the associated
    # CSV also remains inside the configured output tree before launching it.
    try:
        csv_path.relative_to(config.output_dir.resolve())
    except ValueError as exc:
        raise ValueError("Refusing to open a CSV outside the configured output directory.") from exc

    if sys.platform.startswith("linux"):
        command = ["xdg-open", str(csv_path)]
    elif sys.platform == "darwin":
        command = ["open", str(csv_path)]
    elif sys.platform.startswith("win"):
        command = ["explorer", str(csv_path)]
    else:
        raise RuntimeError(f"Opening exported CSV files is unsupported on {sys.platform}.")

    try:
        subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required system opener was not found: {command[0]}") from exc
    return str(csv_path)
