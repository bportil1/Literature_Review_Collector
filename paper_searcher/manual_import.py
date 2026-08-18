from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(slots=True, frozen=True)
class ManualSourceEntry:
    provider_id: str
    query: str
    search_url: str = ""
    search_date: str = ""
    year_from: int | None = None
    year_to: int | None = None
    output_label: str = ""
    notes: str = ""

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "ManualSourceEntry":
        provider_id = str(data.get("provider_id", "") or "").strip()
        query = str(data.get("query", "") or "").strip()
        search_url = str(data.get("search_url", "") or "").strip()
        search_date = str(data.get("search_date", "") or "").strip()
        output_label = str(data.get("output_label", "") or "").strip()
        notes = str(data.get("notes", "") or "").strip()

        def optional_year(name: str) -> int | None:
            raw = data.get(name)
            if raw in (None, ""):
                return None
            return int(raw)

        entry = cls(
            provider_id=provider_id,
            query=query,
            search_url=search_url,
            search_date=search_date,
            year_from=optional_year("year_from"),
            year_to=optional_year("year_to"),
            output_label=output_label,
            notes=notes,
        )
        entry.validate()
        return entry

    def validate(self) -> None:
        if self.provider_id not in {"google_scholar", "acm"}:
            raise ValueError("Manual import is currently supported for Google Scholar and ACM only.")
        if not self.query:
            raise ValueError("Enter the exact search query used for the manual source.")
        if self.year_from is not None and not 1800 <= self.year_from <= 2100:
            raise ValueError("year_from must be between 1800 and 2100.")
        if self.year_to is not None and not 1800 <= self.year_to <= 2100:
            raise ValueError("year_to must be between 1800 and 2100.")
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise ValueError("Year from may not be later than year to.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_COLUMN_ALIASES = {
    "title": "Title",
    "paper title": "Title",
    "document title": "Title",
    "author": "Authors",
    "authors": "Authors",
    "creator": "Authors",
    "year": "PublicationYear",
    "publication year": "PublicationYear",
    "publicationyear": "PublicationYear",
    "date": "PublicationDate",
    "publication date": "PublicationDate",
    "doi": "DOI",
    "digital object identifier": "DOI",
    "abstract": "Abstract",
    "abstract note": "Abstract",
    "keywords": "Keywords",
    "keyword": "Keywords",
    "journal": "Source",
    "journal title": "Source",
    "booktitle": "Source",
    "publication title": "Source",
    "venue": "Source",
    "publisher": "Publisher",
    "url": "URL",
    "link": "URL",
    "citation url": "URL",
}


def _clean_key(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("_", " ").replace("-", " ").strip().lower())


def _canonical_field(name: str) -> str | None:
    raw = str(name or "").strip()
    if raw in {"Title", "Authors", "PublicationYear", "PublicationDate", "DOI", "Abstract", "Keywords", "Source", "Publisher", "URL"}:
        return raw
    return _COLUMN_ALIASES.get(_clean_key(raw))


def _strip_braces(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("{", "").replace("}", "")).strip()


def _parse_csv(text: str) -> list[dict[str, Any]]:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows: list[dict[str, Any]] = []
    for raw in reader:
        if not raw or not any(str(v or "").strip() for v in raw.values()):
            continue
        normalized: dict[str, Any] = {}
        extras: dict[str, Any] = {}
        for key, value in raw.items():
            if key is None:
                continue
            value = str(value or "").strip()
            canonical = _canonical_field(key)
            if canonical and value and not normalized.get(canonical):
                normalized[canonical] = value
            elif value:
                extras[str(key)] = value
        normalized["SourceRawJSON"] = json.dumps(dict(raw), ensure_ascii=False, separators=(",", ":"))
        if extras:
            normalized["SourceExtraJSON"] = json.dumps(extras, ensure_ascii=False, separators=(",", ":"))
        rows.append(normalized)
    return rows


def _split_bib_entries(text: str) -> list[str]:
    entries: list[str] = []
    index = 0
    while True:
        start = text.find("@", index)
        if start < 0:
            break
        brace = text.find("{", start)
        if brace < 0:
            break
        depth = 0
        for pos in range(brace, len(text)):
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
                if depth == 0:
                    entries.append(text[start:pos + 1])
                    index = pos + 1
                    break
        else:
            break
    return entries


def _parse_bib_entry(entry: str) -> dict[str, str] | None:
    header = re.match(r"@\s*(\w+)\s*\{\s*([^,\s]+)\s*,", entry, re.DOTALL)
    if not header:
        return None
    result: dict[str, str] = {"EntryType": header.group(1), "BibKey": header.group(2)}
    body = entry[header.end():].rstrip()
    if body.endswith("}"):
        body = body[:-1]
    index = 0
    while index < len(body):
        while index < len(body) and (body[index].isspace() or body[index] == ","):
            index += 1
        start = index
        while index < len(body) and (body[index].isalnum() or body[index] in "_-"):
            index += 1
        field = body[start:index].lower().strip()
        if not field:
            index += 1
            continue
        while index < len(body) and body[index].isspace():
            index += 1
        if index >= len(body) or body[index] != "=":
            while index < len(body) and body[index] not in ",\n":
                index += 1
            continue
        index += 1
        while index < len(body) and body[index].isspace():
            index += 1
        if index < len(body) and body[index] == "{":
            depth = 1
            index += 1
            chars: list[str] = []
            while index < len(body) and depth:
                char = body[index]
                if char == "{":
                    depth += 1
                    if depth > 1:
                        chars.append(char)
                elif char == "}":
                    depth -= 1
                    if depth > 0:
                        chars.append(char)
                else:
                    chars.append(char)
                index += 1
            value = "".join(chars)
        elif index < len(body) and body[index] == '"':
            index += 1
            chars = []
            escaped = False
            while index < len(body):
                char = body[index]
                if char == '"' and not escaped:
                    index += 1
                    break
                chars.append(char)
                escaped = char == "\\" and not escaped
                if char != "\\":
                    escaped = False
                index += 1
            value = "".join(chars)
        else:
            start_value = index
            while index < len(body) and body[index] not in ",\n":
                index += 1
            value = body[start_value:index]
        result[field] = _strip_braces(value)
    return result


def _parse_bibtex(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for block in _split_bib_entries(text):
        entry = _parse_bib_entry(block)
        if not entry:
            continue
        row = {
            "Title": entry.get("title", ""),
            "Authors": entry.get("author", ""),
            "PublicationYear": entry.get("year", ""),
            "PublicationDate": entry.get("date", ""),
            "DOI": entry.get("doi", ""),
            "Abstract": entry.get("abstract", ""),
            "Keywords": entry.get("keywords", entry.get("keyword", "")),
            "Source": entry.get("journal", "") or entry.get("booktitle", ""),
            "Publisher": entry.get("publisher", ""),
            "URL": entry.get("url", ""),
            "BibKey": entry.get("BibKey", ""),
            "EntryType": entry.get("EntryType", ""),
            "SourceRawJSON": json.dumps(entry, ensure_ascii=False, separators=(",", ":")),
        }
        rows.append(row)
    return rows


def _parse_ris(text: str) -> list[dict[str, Any]]:
    records: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r\n")
        match = re.match(r"^([A-Z0-9]{2})\s{0,2}-\s?(.*)$", line)
        if not match:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "TY" and current:
            records.append(current)
            current = {}
        current.setdefault(tag, []).append(value)
        if tag == "ER":
            records.append(current)
            current = {}
    if current:
        records.append(current)

    rows: list[dict[str, Any]] = []
    for rec in records:
        title = (rec.get("TI") or rec.get("T1") or rec.get("CT") or [""])[0]
        authors = rec.get("AU") or rec.get("A1") or []
        year = (rec.get("PY") or rec.get("Y1") or [""])[0]
        source = (rec.get("JO") or rec.get("JF") or rec.get("T2") or [""])[0]
        doi = (rec.get("DO") or [""])[0]
        abstract = (rec.get("AB") or rec.get("N2") or [""])[0]
        keywords = rec.get("KW") or []
        url = (rec.get("UR") or rec.get("L1") or [""])[0]
        publisher = (rec.get("PB") or [""])[0]
        rows.append({
            "Title": title,
            "Authors": "; ".join(authors),
            "PublicationYear": year[:4] if year else "",
            "PublicationDate": year,
            "DOI": doi,
            "Abstract": abstract,
            "Keywords": "; ".join(keywords),
            "Source": source,
            "Publisher": publisher,
            "URL": url,
            "SourceRawJSON": json.dumps(rec, ensure_ascii=False, separators=(",", ":")),
        })
    return rows


def detect_import_format(filename: str, content_type: str, text: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in {".bib", ".bibtex"} or text.lstrip().startswith("@"):
        return "bibtex"
    if suffix in {".ris", ".enw", ".nbib"} or re.search(r"(?m)^TY\s*-", text[:4096]):
        return "ris"
    if suffix in {".csv", ".tsv", ".txt"} or "csv" in str(content_type or "").lower():
        return "csv"
    raise ValueError("Unsupported metadata export. Use CSV/TSV, BibTeX, or RIS/EndNote format.")


def parse_uploaded_metadata(filename: str, content_type: str, raw: bytes) -> tuple[list[dict[str, Any]], str]:
    text = raw.decode("utf-8-sig", errors="replace")
    fmt = detect_import_format(filename, content_type, text)
    if fmt == "bibtex":
        rows = _parse_bibtex(text)
    elif fmt == "ris":
        rows = _parse_ris(text)
    else:
        rows = _parse_csv(text)
    return rows, fmt


def _normalized_doi(value: Any) -> str:
    doi = str(value or "").strip().lower()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
    return doi.strip()


def _normalized_title(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).split())


def _year(value: Any) -> str:
    match = re.search(r"\b(18|19|20|21)\d{2}\b", str(value or ""))
    return match.group(0) if match else ""


def deduplicate_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    unique: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    seen: dict[tuple[str, ...], int] = {}

    for record in records:
        doi = _normalized_doi(record.get("DOI"))
        title = _normalized_title(record.get("Title"))
        year = _year(record.get("PublicationYear") or record.get("PublicationDate"))
        if doi:
            key = ("doi", doi)
            reason = "DOI"
        elif title:
            key = ("title_year", title, year)
            reason = "normalized title + year"
        else:
            key = ("row", str(len(unique)))
            reason = ""

        if key in seen and key[0] != "row":
            duplicates.append({
                "duplicate_index": len(unique) + len(duplicates),
                "kept_index": seen[key],
                "reason": reason,
                "Title": record.get("Title", ""),
                "DOI": record.get("DOI", ""),
            })
            continue

        seen[key] = len(unique)
        unique.append(record)

    return unique, duplicates


def attach_provenance(
    records: list[dict[str, Any]],
    *,
    source_entry: ManualSourceEntry,
    provider_name: str,
    imported_filename: str,
    imported_format: str,
) -> list[dict[str, Any]]:
    imported_at = datetime.now(timezone.utc).isoformat()
    provenance = {
        "acquisition_mode": "manual_export_import",
        "provider_id": source_entry.provider_id,
        "provider_name": provider_name,
        "query": source_entry.query,
        "search_url": source_entry.search_url,
        "search_date": source_entry.search_date,
        "year_from": source_entry.year_from,
        "year_to": source_entry.year_to,
        "notes": source_entry.notes,
        "imported_filename": imported_filename,
        "imported_format": imported_format,
        "imported_at": imported_at,
    }
    encoded = json.dumps(provenance, ensure_ascii=False, separators=(",", ":"))
    result: list[dict[str, Any]] = []
    for row in records:
        merged = dict(row)
        merged.update({
            "AcquisitionMode": "manual_export_import",
            "SourceProviderID": source_entry.provider_id,
            "SourceProvider": provider_name,
            "SourceQuery": source_entry.query,
            "SourceSearchURL": source_entry.search_url,
            "SourceSearchDate": source_entry.search_date,
            "SourceYearFrom": source_entry.year_from or "",
            "SourceYearTo": source_entry.year_to or "",
            "ImportedFilename": imported_filename,
            "ImportedFormat": imported_format,
            "ImportedAt": imported_at,
            "ProvenanceJSON": encoded,
        })
        result.append(merged)
    return result
