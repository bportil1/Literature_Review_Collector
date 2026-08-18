# Research Paper Searcher

Standalone companion application for acquiring raw literature-search results.

This repository/module is intentionally independent of the Paper Manager. The
Paper Manager may launch it, but the searcher does not import Paper Manager
internals.

## Sprint 1

Sprint 1 established the standalone Flask application and detached Research
Search window.

## Sprint 2 — provider/search infrastructure

Sprint 2 adds the shared infrastructure that later provider implementations use:

- typed `SearchRequest`, `ProviderDescriptor`, and `SearchPage` models;
- a common `SearchProvider` interface and provider registry;
- provider capability/API-key readiness reporting;
- environment/config-file API-key handling without exposing secrets to the UI;
- a shared background `JobManager` with progress, errors, and cancellation flags;
- backend search preview/validation;
- planned output-path generation for raw CSV and search-manifest files;
- tests for request validation, provider registration, preview, and jobs.

Sprint 2 intentionally performs **no external literature retrieval**. OpenAlex is
the first live provider planned for Sprint 3.

## Configuration

Secrets should normally be supplied through environment variables:

```bash
export OPENALEX_API_KEY="..."      # optional, recommended for larger OpenAlex searches
export IEEE_XPLORE_API_KEY="..."
export SPRINGER_NATURE_API_KEY="..."
export SEMANTIC_SCHOLAR_API_KEY="..."
```

Optional configuration file:

```text
~/.config/literature-review-collector/config.json
```

or set:

```bash
export LRC_CONFIG=/path/to/config.json
```

See `config.example.json`. API-key values are never returned by the public
configuration endpoint; only configured/not-configured status is exposed.

## Run independently

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open:

```text
http://127.0.0.1:8770/research-search
```

## Tests

```bash
pytest -q
```

## Sprint 3 — OpenAlex live retrieval

Sprint 3 enables the first complete live provider path using OpenAlex:

- Boolean/full-text OpenAlex work search;
- optional year-range filtering;
- cursor pagination with 100 records per request;
- optional `OPENALEX_API_KEY` use;
- background progress and cancellation;
- HTTP 429 backoff/retry handling;
- source-faithful flattened CSV rows plus a `RawJSON` column;
- atomic raw CSV export and `.search.json` manifest;
- up to 100 retrieved records previewed in the Results tab.

Other providers remain intentionally disabled until their dedicated sprints.

## Sprint 4 — IEEE Xplore live retrieval

Sprint 4 enables IEEE Xplore as the second live automated provider:

- official IEEE Xplore Metadata Search API;
- required `IEEE_XPLORE_API_KEY` authentication;
- `querytext` Boolean/free-text searches;
- `start_year` / `end_year` publication-year filtering;
- paging with up to 200 records per request using `start_record`;
- background progress and cancellation through the existing shared job system;
- retry/backoff for rate limits and transient server errors;
- source-faithful raw CSV export with a complete `RawJSON` column;
- normalized preview fields for title, authors, venue, DOI, abstract, IEEE terms,
  access type, citation counts, and IEEE URLs.

OpenAlex and IEEE Xplore are now live. Other automated providers remain disabled
until their dedicated sprints.


## Sprint 5 — Springer Nature live retrieval

Sprint 5 enables Springer Nature as the third live automated provider:

- official Springer Nature Meta API v2 JSON endpoint;
- required `SPRINGER_NATURE_API_KEY` authentication;
- native Springer Boolean query submission;
- Basic-plan compatible `datefrom:` / `dateto:` publication-date constraints for year ranges;
- pagination using Springer `s` (start) and `p` (page size) parameters;
- shared background progress and cancellation;
- retry/backoff for rate limits and transient server errors;
- source-faithful raw CSV export with complete `RawJSON`;
- normalized preview fields for title, DOI, authors, journal/book, abstract,
  keywords, subjects, disciplines, access status, and source URLs.

OpenAlex, IEEE Xplore, and Springer Nature are now live.


## Sprint 6 — Semantic Scholar live retrieval

Sprint 6 enables Semantic Scholar as the fourth live automated provider:

- Academic Graph `/paper/search/bulk` endpoint for bulk literature acquisition;
- optional `SEMANTIC_SCHOLAR_API_KEY`, sent through the `x-api-key` header when configured;
- Semantic Scholar bulk-query syntax passed through unchanged;
- native `year` range filtering;
- continuation-token pagination;
- shared background progress and cancellation;
- retry/backoff for rate limits and transient server errors;
- raw CSV export with complete `RawJSON`;
- metadata including Semantic Scholar/Corpus IDs, DOI and other external IDs,
  title, authors, venue/journal, abstract, fields of study, publication type,
  citation/reference counts, open-access status, and PDF URL.

OpenAlex, IEEE Xplore, Springer Nature, and Semantic Scholar are now live.


## Sprint 7 — Crossref live retrieval

Sprint 7 enables Crossref as the fifth live automated provider:

- public Crossref REST `/works` endpoint;
- `query.bibliographic` search;
- publication-year filtering with `from-pub-date` / `until-pub-date`;
- cursor pagination with up to 1000 rows per request;
- optional `CROSSREF_MAILTO` polite-pool identification;
- optional `CROSSREF_API_TOKEN` for Metadata Plus access;
- shared background progress and cancellation;
- retry/backoff for rate limits and transient server errors;
- raw CSV export with complete `RawJSON`.


## Sprint 8 — manual Google Scholar and ACM acquisition

Sprint 8 enables the two manual supplementary sources without scraping them.

For Google Scholar or ACM, record the exact search context in the Search view and
upload the metadata export produced manually by the source. The collector accepts:

- CSV / TSV;
- BibTeX;
- RIS / EndNote-style tagged exports.

The importer normalizes useful metadata for preview/export, preserves the source
record, removes within-import duplicates by DOI first and normalized title/year
second, and attaches provenance fields to every retained row. The output is written
through the same raw CSV + `.search.json` manifest workflow as automated providers.


## Sprint 9 — Persistent search history

Sprint 9 turns completed search manifests into a durable search-history index:

- scans the configured output directory for `.search.json` manifests;
- preserves exact provider, query, year range, maximum-results setting, output
  label, acquisition mode, source URL/date/notes for manual sources, and output paths;
- reopens saved CSV results in the Results view without rerunning the search;
- repeats automated searches directly from the stored parameters;
- restores manual-source search context so a new export can be imported;
- opens exported CSV files with the operating-system default application;
- history survives application restarts because manifests and CSV files remain
  authoritative on disk;
- completed acquisitions use unique timestamped CSV/manifest pairs so repeated
  searches do not overwrite earlier history;
- no additional database is introduced.

The History view now supports Refresh, Reopen Results, Repeat Search, and Open CSV.


## Sprint 10 — Reliability and recovery hardening

Sprint 10 is intentionally feature-neutral. It hardens the acquisition pipeline:

- required provider API keys are rejected before a background job is created;
- output-directory writability is checked before retrieval starts;
- cancellation preserves and exports records already collected;
- provider/network failures after at least one successful page preserve partial
  CSV results and a `partial_failed` manifest;
- automated manifests now record `status`, `error`, and `pages_completed`;
- History surfaces complete, cancelled, and partial-failure acquisitions;
- cancelled jobs expose their saved result set to the UI;
- large searches (10,000+ records) produce explicit warnings;
- broad 5,000+ record searches without a year filter produce a narrowing warning;
- cancellation requests against terminal jobs are rejected rather than mutating
  completed state;
- queued jobs honour cancellation before execution begins.

No new provider, query syntax, or research workflow is introduced in Sprint 10.


## Sprint 11 — Database-aware structured query builder

Sprint 11 adds a provider-aware logical query layer above raw database syntax.

The builder captures, per clause:

- search text or phrase;
- logical field: any, title, abstract, keywords, author, or venue;
- AND/OR relationship;
- include/exclude (`NOT`) state;
- exact-phrase state;
- high/medium/low priority.

The same builder specification is compiled separately for OpenAlex, IEEE Xplore,
Springer Nature, Semantic Scholar, and Crossref. Provider-specific field
parameters are used where this collector has a documented mapping; unsupported
field scopes are retained as query-builder provenance and surfaced as warnings
rather than silently changed.

Every automated manifest now stores:

- the exact generated provider query;
- `query_mode` (`raw` or `builder`);
- the exact provider-specific query parameters;
- the complete structured query-builder specification.

History restores those exact values, so repeating an existing search uses the
same compiled query/parameters rather than recompiling it under potentially
different future translation rules.
