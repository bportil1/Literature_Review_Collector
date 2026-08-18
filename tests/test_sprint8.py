from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from paper_searcher.manual_import import (
    ManualSourceEntry,
    attach_provenance,
    deduplicate_records,
    parse_uploaded_metadata,
)
from paper_searcher.providers import get_provider


def test_google_scholar_bibtex_import_and_provenance():
    raw = b'''@article{alpha,\n title={Example Paper},\n author={Ada Author and Grace Researcher},\n year={2025},\n doi={10.1000/example},\n journal={Example Journal},\n url={https://example.test/paper}\n}\n'''
    rows, fmt = parse_uploaded_metadata("scholar.bib", "text/plain", raw)
    assert fmt == "bibtex"
    assert rows[0]["Title"] == "Example Paper"
    assert rows[0]["DOI"] == "10.1000/example"

    source = ManualSourceEntry(
        provider_id="google_scholar",
        query='"interactive machine learning"',
        search_url="https://scholar.google.com/scholar?q=example",
        search_date="2026-08-18",
    )
    enriched = attach_provenance(
        rows,
        source_entry=source,
        provider_name="Google Scholar",
        imported_filename="scholar.bib",
        imported_format=fmt,
    )
    assert enriched[0]["SourceProvider"] == "Google Scholar"
    assert enriched[0]["SourceQuery"] == '"interactive machine learning"'
    assert json.loads(enriched[0]["ProvenanceJSON"])["imported_filename"] == "scholar.bib"


def test_acm_ris_import():
    raw = b'''TY  - CONF\nTI  - A Conference Paper\nAU  - Ada Author\nAU  - Grace Researcher\nPY  - 2024\nT2  - Proceedings of Example\nDO  - 10.1145/1234567\nAB  - Example abstract.\nKW  - visualization\nKW  - machine learning\nUR  - https://dl.acm.org/doi/10.1145/1234567\nER  - \n'''
    rows, fmt = parse_uploaded_metadata("acm.ris", "application/x-research-info-systems", raw)
    assert fmt == "ris"
    assert rows[0]["Title"] == "A Conference Paper"
    assert rows[0]["Authors"] == "Ada Author; Grace Researcher"
    assert rows[0]["Source"] == "Proceedings of Example"
    assert rows[0]["DOI"] == "10.1145/1234567"


def test_csv_import_preserves_source_record():
    sio = io.StringIO()
    writer = csv.DictWriter(sio, fieldnames=["Title", "Authors", "Year", "DOI", "Custom Field"])
    writer.writeheader()
    writer.writerow({
        "Title": "CSV Paper",
        "Authors": "A. Author",
        "Year": "2023",
        "DOI": "10.1/csv",
        "Custom Field": "keep me",
    })
    rows, fmt = parse_uploaded_metadata("results.csv", "text/csv", sio.getvalue().encode())
    assert fmt == "csv"
    assert rows[0]["PublicationYear"] == "2023"
    assert "Custom Field" in rows[0]["SourceRawJSON"]


def test_deduplication_prefers_doi_then_title_year():
    rows = [
        {"Title": "Paper A", "PublicationYear": "2025", "DOI": "https://doi.org/10.1/A"},
        {"Title": "Different title", "PublicationYear": "2024", "DOI": "10.1/a"},
        {"Title": "Paper B: A Study", "PublicationYear": "2023", "DOI": ""},
        {"Title": "Paper B - A Study", "PublicationYear": "2023", "DOI": ""},
    ]
    unique, duplicates = deduplicate_records(rows)
    assert len(unique) == 2
    assert len(duplicates) == 2
    assert {d["reason"] for d in duplicates} == {"DOI", "normalized title + year"}


def test_manual_providers_are_enabled():
    assert get_provider("google_scholar").descriptor.enabled is True
    assert get_provider("acm").descriptor.enabled is True
    assert get_provider("google_scholar").descriptor.mode == "manual"
