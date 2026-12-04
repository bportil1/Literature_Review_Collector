# Literature Review Collector — Installation Guide

**PREPARED & AUTHORED BY BRYAN PORTILLO**  
**Edition:** December 2026 · Version 0.11.0

## Requirements

- Python 3.10 or newer and a local Python virtual environment.
- Flask 3.x (`Flask>=3.0,<4` is declared by the package).
- A browser on the same machine for the standalone interface.
- Network connectivity for automated literature retrieval; provider credentials where required.
- A writable directory for raw CSV files and `.search.json` manifests.

The application does not require PAH Core or Research Paper Repository Manager to start. Its package is named `research-paper-searcher` and its import package is `paper_searcher`.

## Standalone source installation

From the repository root:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-build-isolation -e .
python run.py
```

Open `http://127.0.0.1:8770/research-search`. The default standalone server binds to `127.0.0.1` on port `8770`, without Flask debug mode. `--no-build-isolation` uses locally available build tools and does not itself download missing dependencies.

An alternative source installation using `python -m pip install -r requirements.txt` is supported when the import package is accessed from the checkout root. The editable package installation is preferable for a managed Python environment.

## Local configuration and output directory

By default, the application reads configuration from:

```text
~/.config/literature-review-collector/config.json
```

Copy the repository's `config.example.json` as a starting point, or set `LRC_CONFIG` to a specific JSON configuration file. Use `LRC_OUTPUT_DIR` to override the configured output directory, especially when running from a different working directory.

The default output path is `raw_exports/` under the process's current working directory. Choose a dedicated writable directory for each independent search workspace. Configuration values are loaded in the running process and outputs persist on disk after restart.

## Provider credentials

| Environment variable | Provider / usage |
| --- | --- |
| `OPENALEX_API_KEY` | Optional OpenAlex authentication |
| `IEEE_XPLORE_API_KEY` | IEEE Xplore API credentials |
| `SPRINGER_NATURE_API_KEY` | Springer Nature API credentials |
| `SEMANTIC_SCHOLAR_API_KEY` | Optional Semantic Scholar authentication |
| `CROSSREF_MAILTO` | Crossref polite-pool contact |
| `CROSSREF_API_TOKEN` | Optional Crossref Metadata Plus token (`CROSSREF_API_KEY` fallback) |

For example, set `LRC_OUTPUT_DIR=/path/to/your/search-results` before launching. Avoid committing keys or your local configuration file to Git. Key values are not included in the public readiness response.

## Independent use versus PAH integration

Research Search is a standalone companion service. Research Paper Repository Manager may start a Research Search window and use exported bibliographic results, but the uploaded version has **no discoverable `pah.runtimes` adapter or `process_launch_spec()` hook**. Consequently, a generic PAH multi-instance launch cannot be promised for this version.

The standalone launcher uses `127.0.0.1:8770` and serves `/research-search`. If another instance is already running there, avoid overlapping fixed-port launches; isolate the processes and their output directories using explicit deployment configuration before expecting safe parallel operation. PAH does not own the searcher's provider logic or outputs.

**Reference Manager compatibility:** its current Research Search launcher still looks for a *nested* `modules/paper_searcher/run.py` in the Reference Manager repository if port `8770` is not already open. It does not discover this standalone checkout by package entry point or sibling directory. Launch Literature Review Collector from its own checkout using `python run.py` and visit `http://127.0.0.1:8770/research-search` directly. The older Reference Manager launcher may recognize an existing service listening at that address; it does not validate which application owns the port. Do not run the obsolete recursive-submodule instruction from its error message.

## Local testing and troubleshooting

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The test dependency installation may require locally available packages or access to an approved package source. No provider-network test is needed to validate static documentation or basic module imports.

| Problem | Diagnostic |
| --- | --- |
| `ModuleNotFoundError: flask` | Install the declared Flask dependency into the active environment |
| Cannot bind to port 8770 | Check for another running Research Search process |
| Empty provider readiness or missing key | Check the relevant environment variables or `LRC_CONFIG` |
| Raw exports land in an unexpected folder | Check the process working directory and `LRC_OUTPUT_DIR` |
| Search history shows no output | Preserve CSV/manifest pairs and confirm the configured output directory |

For operation and provenance of acquired records, see [USER_MANUAL.md](USER_MANUAL.md).

*Literature Review Collector documentation | Installation Guide*
