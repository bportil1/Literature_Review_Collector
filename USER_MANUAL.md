# Literature Review Collector — User Manual

**PREPARED & AUTHORED BY BRYAN PORTILLO**  
**Audience:** Researchers, reviewers, systematic-literature-search teams  
**Edition:** December 2026 · Source-aligned to version 0.11.0

## 1. Purpose and interface

Literature Review Collector is the standalone Research Search application. It helps build, run, import, review, and repeat literature acquisitions while retaining the exact search context. It operates independently from the Research Paper Repository Manager, although exported files can support a later paper-management workflow.

The browser presents three views:

| View | Purpose |
| --- | --- |
| **Search** | Choose an automated or manual source, construct a query, preview its execution context, and start or cancel acquisition |
| **Results** | Review normalized previews of retrieved/imported records and the saved output paths |
| **History** | Refresh saved searches, reopen results, repeat automated searches, restore manual context, and open a CSV |

## 2. Selecting a source

**Automated providers:** OpenAlex, IEEE Xplore, Springer Nature, Semantic Scholar and Crossref. Each uses its own API, query conventions, metadata fields, and pagination behavior. The application reports provider readiness and required credentials.

**Manual sources:** Google Scholar and ACM Digital Library. Conduct the search directly in the source, export the metadata yourself, then import the file into Research Search. The application does not scrape these sources.

A provider may be unavailable due to missing API credentials, a network failure, or an upstream access limitation. An unavailable provider does not mean a topic contains no publications.

## 3. Raw query or structured query builder

Raw mode sends a query to the selected provider with supported filters. Builder mode captures clauses with the following attributes:

- Search text or phrase; logical field (any, title, abstract, keywords, author, venue).
- AND/OR relationship, include/exclude (`NOT`), and exact-phrase state.
- High/medium/low clause priority.

Use **Generate Provider Query** to compile the structured specification for a selected provider. The application stores the exact generated query, provider parameters, query mode, and complete builder specification. Unsupported provider field scopes produce warnings rather than silent semantic substitutions.

**Reproducibility note:** A repeated saved search uses the previously stored provider query and parameters; search results may still change as external databases update their records or interfaces.

## 4. Automated acquisition

1. Open **Search**, select a supported automated provider, and confirm its readiness.
2. Enter a raw query or construct and compile the structured query.
3. Set an optional publication-year interval, a maximum result count, and an output label.
4. Choose **Preview Search** to review the effective request, warnings, and planned file paths.
5. Start the acquisition. Watch the progress indicator; use **Cancel** when necessary.
6. Open **Results** to review the preview, saved CSV, and associated manifest.

The application uses background jobs with progress and cancellation. Successful retrieval creates a uniquely named raw CSV and `.search.json` search manifest. It preserves source-faithful fields, including `RawJSON` where the provider supports it, rather than treating every database record as identical.

On cancellation or certain midstream failures, already collected records may be saved with status `cancelled` or `partial_failed`. The History view surfaces these states. Large result sets can produce broad-query warnings; those warnings do not silently truncate the requested search.

## 5. Manual acquisition and deduplication

1. Select **Google Scholar** or **ACM Digital Library** as a manual source.
2. Record the exact query, publication-year context, source URL, search date, and relevant notes.
3. Perform the search externally using the source's website and export metadata as CSV/TSV, BibTeX, or RIS/EndNote-style tags.
4. Import the exported file in Research Search.
5. Review imported, retained, and duplicate counts; inspect the normalized preview.

Deduplication is performed **within the imported file** using DOI first, then a normalized title/year fallback. The imported original record and source provenance are retained in exported data where supported. Do not interpret this as a cross-provider or full-library deduplication guarantee.

## 6. History, repetition, and exported evidence

The History view scans the configured output directory for saved `.search.json` manifests. It can reopen the associated CSV without rerunning the provider, repeat an automated search with its stored parameters, or restore the search context for a manual source. Repeating a manual search still requires you to obtain a new export from that external source.

| Output | Purpose |
| --- | --- |
| `*.csv` | Raw literature metadata rows with normalized preview fields and provider-source data |
| `*.search.json` | Search context, provider, query, filters, acquisition mode, status, and result paths |

Paired outputs are written with unique names so repeated searches do not routinely overwrite earlier history. Preserve the CSV and manifest together when preparing a reproducibility package. A manifest documents acquisition settings; it is not proof that a provider's database has remained unchanged.

## 7. Privacy, access, and scientific interpretation

Automated searches send queries to external provider APIs. Credentials should be set in environment variables or a local configuration file and must not be included in publications or shared screenshots. The public configuration/status endpoint exposes whether keys are configured, not their actual values.

Provider results are bibliographic candidate records, not a quality assessment of the underlying research. Bibliographic completeness, search syntax equivalence, DOI accuracy and duplicate rates must be considered during a formal review. Do not treat `partial_failed` or `cancelled` acquisitions as exhaustive searches.

## 8. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Automated source disabled | Required API key, provider status, access conditions |
| Search returns an error | Raw query syntax or compiled query warnings, rate limit, network availability |
| No History records | `LRC_OUTPUT_DIR`, configured output directory, matching `.search.json` files |
| Import rejected | CSV/TSV/BibTeX/RIS file contents and selected manual source |
| Partial results | Inspect manifest status, error details, and pages completed |
| Port 8770 already in use | Stop the conflicting local service or configure a different launch method |

See [INSTALL.md](INSTALL.md) for setup and environment configuration.

## 9. Attribution

Documentation prepared and authored by **Bryan Portillo**. The metadata retrieved from OpenAlex, IEEE Xplore, Springer Nature, Semantic Scholar, Crossref, Google Scholar, and ACM remains attributed to its respective source. Searchers should cite underlying works and providers as appropriate.

*Literature Review Collector documentation | User Manual*
