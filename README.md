# Literature Review Collector — Research Search

**Standalone academic literature acquisition and search-history application**  
**Version:** 0.11.0 · **Python:** 3.10+  
**Prepared & authored by:** **Bryan Portillo** (documentation)

Literature Review Collector provides the independent **Research Search** interface (`paper_searcher`). It retrieves bibliographic metadata from supported literature services, imports manually exported metadata from supplementary sources, and preserves search parameters alongside exported results for review and repetition.

It does not require Research Paper Repository Manager or PAH to run. Those applications may integrate or launch it separately; it does not import their internal engines.

## Capabilities

| Acquisition method | Available sources |
| --- | --- |
| Automated provider retrieval | OpenAlex, IEEE Xplore, Springer Nature, Semantic Scholar, Crossref |
| Manual export/import | Google Scholar and ACM Digital Library (no scraping) |
| Query modes | Exact raw provider query or structured query builder with provider-specific compilation and warnings |
| Output and history | Raw CSV plus `.search.json` manifest; persistent History view; repeat/reopen actions |
| Reliability | Background jobs, progress, cancellation, partial-result preservation, retry/backoff for provider/network errors |

The interface has **Search**, **Results**, and **History** views. Manual imports accept CSV/TSV, BibTeX, and RIS/EndNote-style tagged records. Duplicates within a manual import are reviewed by DOI first, then normalized title/year.

**Network notice:** Automated literature retrieval contacts external bibliographic APIs and may require provider credentials. Manual imports and saved result review are local operations. Review each provider's access and data-handling requirements before enabling it.

## Quick start

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-build-isolation -e .
python run.py
```

Open `http://127.0.0.1:8770/research-search`.

By default output files are placed in `raw_exports/` relative to the process's working directory, or in the directory specified by `LRC_OUTPUT_DIR` / the config file. Results are retained on disk between application restarts.

See [USER_MANUAL.md](USER_MANUAL.md) for workflows and [INSTALL.md](INSTALL.md) for configuration, credentials, deployment and troubleshooting.

## Independent operation and integrations

The Research Search interface can be used without PAH. A parent research application may open the standalone service and later consume exported CSV/manifests, but **this source snapshot does not expose a generic `pah.runtimes` multi-instance adapter**. Do not assume the PAH Instance Manager can launch independent copies automatically. The default `run.py` also uses a fixed local port (`8770`).

## Attribution

Documentation prepared and authored by **Bryan Portillo**. Search providers and bibliographic databases are independent services; their source metadata, query languages, and access conditions remain provider-defined. The application records provenance rather than claiming authorship of externally acquired literature.

*Literature Review Collector documentation · Release-facing overview*
