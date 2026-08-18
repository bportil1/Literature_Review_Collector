from __future__ import annotations

from flask import Flask, jsonify, request, send_from_directory

from paper_searcher import __version__
from paper_searcher.config import load_config, public_config
from paper_searcher.exporter import (
    planned_output_paths,
    write_raw_csv,
    write_search_manifest,
    write_manual_import_manifest,
)
from paper_searcher.jobs import JOB_MANAGER
from paper_searcher.history import (
    get_history_entry,
    list_history,
    load_saved_results,
    open_csv_file,
)
from paper_searcher.models import SearchRequest
from paper_searcher.manual_import import (
    ManualSourceEntry,
    attach_provenance,
    deduplicate_records,
    parse_uploaded_metadata,
)
from paper_searcher.providers import get_provider, list_providers
from paper_searcher.reliability import validate_live_search_ready
from paper_searcher.query_builder import compile_query




def _search_request_from_payload(data) -> tuple[SearchRequest, list[str]]:
    payload = dict(data or {})
    raw_builder = payload.get("query_builder")
    if isinstance(raw_builder, dict) and raw_builder.get("clauses"):
        provider_id = str(payload.get("provider_id", "") or "").strip()
        compiled = compile_query(provider_id, raw_builder)
        payload["query"] = compiled.query
        payload["provider_parameters"] = compiled.provider_parameters
        payload["query_builder"] = compiled.builder
        payload["query_mode"] = "builder"
        return SearchRequest.from_mapping(payload), list(compiled.warnings)

    payload["provider_parameters"] = {}
    payload["query_builder"] = {}
    payload["query_mode"] = "raw"
    return SearchRequest.from_mapping(payload), []


def _write_recovery_output(
    *,
    search_request,
    config,
    provider,
    csv_path,
    manifest_path,
    records,
    total_available,
    page_number,
    status,
    error="",
) -> None:
    write_raw_csv(csv_path, records)
    write_search_manifest(
        manifest_path,
        request=search_request,
        provider_name=provider.descriptor.name,
        records_retrieved=len(records),
        total_available=total_available,
        csv_path=csv_path,
        api_key_used=config.has_api_key(provider.descriptor.id),
        status=status,
        error=error,
        pages_completed=page_number,
    )


def _start_automated_search_job(
    search_request: SearchRequest,
    *,
    config,
    provider,
    warnings: list[str],
) -> str:
    job_id = JOB_MANAGER.create(
        "literature_search",
        f"Starting {provider.descriptor.name} search",
    )

    def task():
        csv_path, manifest_path = planned_output_paths(
            search_request,
            config,
            unique=True,
        )
        all_records = []
        preview_records = []
        cursor = ""
        total_available = None
        page_number = 0

        try:
            while len(all_records) < search_request.max_results:
                if JOB_MANAGER.is_cancel_requested(job_id):
                    break

                page_number += 1
                JOB_MANAGER.update(
                    job_id,
                    current=len(all_records),
                    total=min(
                        total_available or search_request.max_results,
                        search_request.max_results,
                    ),
                    message=f"Retrieving {provider.descriptor.name} page {page_number}",
                )

                page = provider.search_page(search_request, config, cursor=cursor)
                if total_available is None:
                    total_available = page.total_available

                remaining = search_request.max_results - len(all_records)
                batch = page.records[:remaining]
                all_records.extend(batch)
                if len(preview_records) < 100:
                    preview_records.extend(batch[:100 - len(preview_records)])

                JOB_MANAGER.update(
                    job_id,
                    current=len(all_records),
                    total=min(
                        total_available or search_request.max_results,
                        search_request.max_results,
                    ),
                    message=f"Retrieved {len(all_records)} records",
                )

                cursor = page.next_cursor
                if not batch or not cursor or len(batch) < len(page.records):
                    break

        except Exception as exc:
            # Preserve anything already retrieved so provider/network failures do
            # not destroy a long-running acquisition.
            if all_records:
                JOB_MANAGER.update(
                    job_id,
                    message=f"Saving {len(all_records)} partial records after failure",
                )
                _write_recovery_output(
                    search_request=search_request,
                    config=config,
                    provider=provider,
                    csv_path=csv_path,
                    manifest_path=manifest_path,
                    records=all_records,
                    total_available=total_available,
                    page_number=max(0, page_number - 1),
                    status="partial_failed",
                    error=f"{type(exc).__name__}: {exc}",
                )
                raise RuntimeError(
                    f"{provider.descriptor.name} search failed after "
                    f"{len(all_records)} records. Partial results were saved to "
                    f"{csv_path}. Original error: {type(exc).__name__}: {exc}"
                ) from exc
            raise

        if JOB_MANAGER.is_cancel_requested(job_id):
            JOB_MANAGER.update(
                job_id,
                message=f"Saving {len(all_records)} records from cancelled search",
            )
            _write_recovery_output(
                search_request=search_request,
                config=config,
                provider=provider,
                csv_path=csv_path,
                manifest_path=manifest_path,
                records=all_records,
                total_available=total_available,
                page_number=page_number,
                status="cancelled",
            )
            return {
                "cancelled": True,
                "provider": provider.descriptor.id,
                "provider_name": provider.descriptor.name,
                "request": search_request.to_dict(),
                "records_retrieved": len(all_records),
                "total_available": total_available,
                "preview_records": preview_records,
                "output": {
                    "csv": str(csv_path),
                    "manifest": str(manifest_path),
                },
                "message": (
                    f"Search cancelled. Saved {len(all_records)} records collected "
                    "before cancellation."
                ),
            }

        JOB_MANAGER.update(job_id, message="Writing raw CSV")
        _write_recovery_output(
            search_request=search_request,
            config=config,
            provider=provider,
            csv_path=csv_path,
            manifest_path=manifest_path,
            records=all_records,
            total_available=total_available,
            page_number=page_number,
            status="complete",
        )
        return {
            "live_retrieval_started": True,
            "provider": provider.descriptor.id,
            "provider_name": provider.descriptor.name,
            "request": search_request.to_dict(),
            "warnings": warnings,
            "records_retrieved": len(all_records),
            "total_available": total_available,
            "preview_records": preview_records,
            "output": {
                "csv": str(csv_path),
                "manifest": str(manifest_path),
            },
            "message": (
                f"Retrieved {len(all_records)} records "
                f"from {provider.descriptor.name}."
            ),
        }

    JOB_MANAGER.submit(job_id, task)
    return job_id


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static")

    @app.get("/")
    @app.get("/research-search")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "service": "paper_searcher", "version": __version__})

    @app.get("/api/providers")
    def providers():
        config = load_config()
        return jsonify(list_providers(config))

    @app.get("/api/config/status")
    def config_status():
        return jsonify(public_config(load_config()))

    @app.post("/api/query-builder/compile")
    def compile_query_builder():
        try:
            payload = request.get_json(force=True)
            provider_id = str(payload.get("provider_id", "") or "").strip()
            compiled = compile_query(provider_id, payload.get("query_builder") or {})
            return jsonify({"ok": True, **compiled.to_dict()})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/search/preview")
    def preview_search():
        try:
            search_request, builder_warnings = _search_request_from_payload(
                request.get_json(force=True)
            )
            config = load_config()
            provider = get_provider(search_request.provider_id)
            warnings = builder_warnings + provider.validate_request(search_request, config)
            csv_path, manifest_path = planned_output_paths(search_request, config)
            return jsonify({
                "ok": True,
                "request": search_request.to_dict(),
                "provider": provider.descriptor.to_dict(
                    key_configured=config.has_api_key(provider.descriptor.id)
                ),
                "warnings": warnings,
                "planned_output": {
                    "csv": str(csv_path),
                    "manifest": str(manifest_path),
                },
            })
        except (ValueError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/search/start")
    def start_search():
        try:
            search_request, builder_warnings = _search_request_from_payload(
                request.get_json(force=True)
            )
            config = load_config()
            provider = get_provider(search_request.provider_id)
            warnings = builder_warnings + provider.validate_request(search_request, config)
            validate_live_search_ready(search_request, config, provider)

            job_id = _start_automated_search_job(
                search_request,
                config=config,
                provider=provider,
                warnings=warnings,
            )
            return jsonify({"ok": True, "job_id": job_id})
        except (ValueError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/manual/import")
    def manual_import():
        try:
            uploaded = request.files.get("file")
            if uploaded is None or not uploaded.filename:
                raise ValueError("Choose a metadata export file to import.")

            source_entry = ManualSourceEntry.from_mapping(request.form.to_dict())
            config = load_config()
            provider = get_provider(source_entry.provider_id)
            if provider.descriptor.mode != "manual":
                raise ValueError("The selected source is not configured for manual acquisition.")

            raw = uploaded.read()
            if not raw:
                raise ValueError("The uploaded metadata export is empty.")

            records, imported_format = parse_uploaded_metadata(
                uploaded.filename,
                uploaded.content_type or "",
                raw,
            )
            if not records:
                raise ValueError("No metadata records could be parsed from the uploaded export.")

            unique_records, duplicates = deduplicate_records(records)
            enriched = attach_provenance(
                unique_records,
                source_entry=source_entry,
                provider_name=provider.descriptor.name,
                imported_filename=uploaded.filename,
                imported_format=imported_format,
            )

            search_request = SearchRequest(
                provider_id=source_entry.provider_id,
                query=source_entry.query,
                year_from=source_entry.year_from,
                year_to=source_entry.year_to,
                max_results=max(1, len(enriched)),
                output_label=source_entry.output_label,
            )
            csv_path, manifest_path = planned_output_paths(search_request, config, unique=True)
            write_raw_csv(csv_path, enriched)
            write_manual_import_manifest(
                manifest_path,
                source_entry=source_entry.to_dict(),
                provider_name=provider.descriptor.name,
                records_imported=len(records),
                records_after_dedup=len(enriched),
                duplicates_removed=len(duplicates),
                csv_path=csv_path,
                imported_filename=uploaded.filename,
                imported_format=imported_format,
            )

            return jsonify({
                "ok": True,
                "manual_acquisition": True,
                "provider": source_entry.provider_id,
                "provider_name": provider.descriptor.name,
                "records_imported": len(records),
                "records_retrieved": len(enriched),
                "duplicates_removed": len(duplicates),
                "duplicate_preview": duplicates[:100],
                "preview_records": enriched[:100],
                "request": search_request.to_dict(),
                "source_entry": source_entry.to_dict(),
                "output": {"csv": str(csv_path), "manifest": str(manifest_path)},
                "message": (
                    f"Imported {len(records)} records from {provider.descriptor.name}; "
                    f"kept {len(enriched)} after removing {len(duplicates)} duplicates."
                ),
            })
        except (ValueError, KeyError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/history")
    def search_history():
        try:
            return jsonify({"history": list_history(load_config())})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/history/<history_id>/results")
    def reopen_history_results(history_id: str):
        try:
            data = load_saved_results(load_config(), history_id)
            entry = data["history"]
            return jsonify({
                "ok": True,
                "history_id": history_id,
                "provider": entry.get("provider_id", ""),
                "provider_name": entry.get("provider_name", ""),
                "acquisition_mode": entry.get("acquisition_mode", ""),
                "request": {
                    "provider_id": entry.get("provider_id", ""),
                    "query": entry.get("generated_query") or entry.get("query", ""),
                    "provider_parameters": entry.get("provider_parameters") or {},
                    "query_builder": entry.get("query_builder") or {},
                    "query_mode": entry.get("query_mode") or "raw",
                    "year_from": entry.get("year_from"),
                    "year_to": entry.get("year_to"),
                    "max_results": entry.get("max_results") or data["records_retrieved"],
                    "output_label": entry.get("output_label", ""),
                },
                "records_retrieved": data["records_retrieved"],
                "preview_records": data["preview_records"],
                "output": data["output"],
                "message": (
                    f"Reopened {data['records_retrieved']} saved records "
                    f"from {entry.get('provider_name') or entry.get('provider_id')}."
                ),
            })
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/history/<history_id>/repeat")
    def repeat_history_search(history_id: str):
        try:
            config = load_config()
            entry = get_history_entry(config, history_id)

            if entry.get("acquisition_mode") == "manual_export_import":
                return jsonify({
                    "ok": True,
                    "manual": True,
                    "history_id": history_id,
                    "source_entry": {
                        "provider_id": entry.get("provider_id", ""),
                        "query": entry.get("query", ""),
                        "year_from": entry.get("year_from"),
                        "year_to": entry.get("year_to"),
                        "output_label": entry.get("output_label", ""),
                        "search_url": entry.get("search_url", ""),
                        "search_date": entry.get("search_date", ""),
                        "notes": entry.get("notes", ""),
                    },
                    "message": (
                        "Manual acquisition parameters restored. "
                        "Run the source search again and import the new export."
                    ),
                })

            search_request = SearchRequest.from_mapping({
                "provider_id": entry.get("provider_id", ""),
                "query": entry.get("generated_query") or entry.get("query", ""),
                "provider_parameters": entry.get("provider_parameters") or {},
                "query_builder": entry.get("query_builder") or {},
                "query_mode": entry.get("query_mode") or "raw",
                "year_from": entry.get("year_from"),
                "year_to": entry.get("year_to"),
                "max_results": entry.get("max_results") or 1000,
                "output_label": entry.get("output_label", ""),
            })
            provider = get_provider(search_request.provider_id)
            warnings = provider.validate_request(search_request, config)
            validate_live_search_ready(search_request, config, provider)

            job_id = _start_automated_search_job(
                search_request,
                config=config,
                provider=provider,
                warnings=warnings,
            )
            return jsonify({
                "ok": True,
                "manual": False,
                "history_id": history_id,
                "job_id": job_id,
                "request": search_request.to_dict(),
            })
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/history/<history_id>/open-csv")
    def open_history_csv(history_id: str):
        try:
            path = open_csv_file(load_config(), history_id)
            return jsonify({"ok": True, "path": path})
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/jobs/<job_id>")
    def get_job(job_id: str):
        job = JOB_MANAGER.get(job_id)
        if job is None:
            return jsonify({"error": "Job not found."}), 404
        return jsonify(job)

    @app.post("/api/jobs/<job_id>/cancel")
    def cancel_job(job_id: str):
        if not JOB_MANAGER.request_cancel(job_id):
            return jsonify({"error": "Job not found."}), 404
        return jsonify({"ok": True, "job_id": job_id})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8770, debug=False)
