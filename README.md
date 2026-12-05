<p align="center"><img src="assets/logo.png" width="220" alt="Dependency Divorce logo"></p>

<h1 align="center">Dependency Divorce</h1>

<p align="center"><i>Your dependencies moved on. So should you.</i></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/version-1.0.0-orange" alt="Version 1.0.0"></a>
  <a href="#install"><img src="https://img.shields.io/badge/platforms-Claude%20%7C%20Antigravity%20%7C%20ChatGPT%20%2F%20Codex-0ea5a4" alt="Supported Platforms"></a>
  <a href="https://github.com/himanshu5trpth/dependency-divorce/actions/workflows/ci.yml"><img src="https://github.com/himanshu5trpth/dependency-divorce/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
</p>

Dependency Divorce audits repositories for outdated or abandoned packages, researches maintained replacements, applies test-gated code migrations with automatic rollback, and benchmarks speed and memory before and after the swap.

## Why it matters and who benefits

Legacy dependencies stall upgrades, inflate install times, and break when runtimes drop deprecated modules. Replacing them by hand takes hours of grep, trial-and-error edits, and guesswork about whether performance improved.

- **Developers and maintainers** get a custody map of every import site, a unified diff preview before touching files, and automatic rollback if a single test fails.
- **Researchers and data scientists** can drop obsolete Python 2 shims (`mock`, `six`, `pytz`, `simplejson`, `optparse`) and move to standard-library modules without breaking experiment scripts.
- **Students and small teams** see exact API before/after translations and real latency and memory numbers instead of relying on forum opinions.

## How it works

![Dependency Divorce quick overview](assets/overview.png)

## See it run

![Dependency Divorce terminal walkthrough](assets/demo.gif)

[Read the full recorded command transcript](assets/demo-transcript.txt)

## Quick start

Run the zero-install checkout launcher against the bundled sample project (`examples/legacy-py-app`):

```sh
python divorce.py audit examples/legacy-py-app --offline
python divorce.py research pytz --offline
python divorce.py plan examples/legacy-py-app --from optparse --to argparse
python divorce.py migrate examples/legacy-py-app --from optparse --to argparse --dry-run
python divorce.py bench --import-before optparse --import-after argparse --iterations 5
```

## Install

Requires Python 3.11 or newer. The core runtime uses only the Python standard library.

### Terminal CLI

```sh
git clone https://github.com/himanshu5trpth/dependency-divorce.git
cd dependency-divorce
python -m pip install .
divorce --help
```

### Claude

Install as a Claude Code plugin from GitHub:

```text
/plugin marketplace add himanshu5trpth/dependency-divorce
/plugin install dependency-divorce@dependency-divorce
/dependency-divorce:divorce
```

Or install into a local project workspace (uses `/divorce`):

```sh
python divorce.py install-host claude --workspace /path/to/your/project
```

### Antigravity

Install the portable skill into your Antigravity workspace (uses `/divorce`):

```sh
git clone https://github.com/himanshu5trpth/dependency-divorce.git
cd dependency-divorce
python divorce.py install-host antigravity --workspace /path/to/your/project
```

This repository also ships `.agents/plugins/marketplace.json` and root `plugin.json` for native Antigravity plugin discovery.

### ChatGPT / Codex

Install the portable skill into a Codex workspace (uses `$divorce`):

```sh
git clone https://github.com/himanshu5trpth/dependency-divorce.git
cd dependency-divorce
python divorce.py install-host codex --workspace /path/to/your/project
```

For ChatGPT environments that accept local plugins, load the repository root directly using `plugin.json`.

### Direct ZIP download

[Download the source ZIP](https://github.com/himanshu5trpth/dependency-divorce/archive/refs/heads/main.zip), extract it, and run `python divorce.py --help` directly or install with `python -m pip install .`.

## Detailed workflow

![Dependency Divorce component architecture](assets/architecture.png)

1. **Relationship Audit (`divorce audit`)**: Parses `requirements.txt`, `pyproject.toml`, `package.json`, and `go.mod`, walks Python ASTs and JS/TS imports to record every usage site, checks live PyPI and npm health (or `--offline` catalog rules), and assigns a 0 to 100 breakup risk score.
2. **Matchmaker Research (`divorce research`)**: Compares candidate replacements from `skills/divorce/assets/alternatives.json` and live registries, listing migration difficulty, stdlib availability, caveats, and an API translation cheatsheet.
3. **Settlement Plan and Test-Gated Migration (`divorce plan` and `divorce migrate`)**: Detects the project test runner, previews unified diffs with `--dry-run`, backs up affected files into `.divorce-backup/`, applies deterministic codemods plus manifest updates, re-runs tests, and rolls back automatically if any test fails.
4. **Before vs After Benchmark (`divorce bench`)**: Runs repeated warmup and measured iterations for shell commands or Python module imports (`tracemalloc` peak KB plus median and p95 latency) and reports exact percentage deltas.

## Commands and options

| Command | Purpose |
| --- | --- |
| `divorce audit [REPO]` | Scan manifests and imports, score breakup risk, and list replacements |
| `divorce research PACKAGE` | Inspect replacement candidates, live registry metadata, and API mappings |
| `divorce plan [REPO] --from OLD --to NEW` | Build a settlement plan with affected files and detected test command |
| `divorce migrate [REPO] --from OLD --to NEW` | Apply a deterministic codemod with baseline tests, backup, and auto-rollback |
| `divorce bench [REPO]` | Compare before/after command latency or Python import speed and memory |
| `divorce codemods` | List all built-in deterministic migration pairs |
| `divorce install-host HOST --workspace DIR` | Copy the portable skill into `claude`, `antigravity`, `codex`, or `cursor` |

Supported global and command options:
- `--help`: Show usage for the root CLI or any subcommand.
- `--version`: Print the installed version (`dependency-divorce 1.0.0`).
- `--config FILE`: Load default settings (`offline`, `iterations`, `catalog_path`) from JSON.
- `--output FILE`: Write the generated report to disk instead of stdout.
- `--format {text,json,markdown}`: Choose terminal, machine-readable JSON, or Markdown tables.
- `--verbose`: Print diagnostic progress to stderr.
- `--dry-run`: Preview unified diffs in `migrate` without editing any file.
- `--offline`: Skip live PyPI and npm network requests in `audit` and `research`.
- `--iterations N`: Set measured runs in `bench` (default: `5`).
- `--skip-tests` and `--no-rollback`: Override the test gate or rollback behavior in `migrate` when needed.

## Built-in codemods

| From | To | Ecosystem | What changes |
| --- | --- | --- | --- |
| `pytz` | `zoneinfo` | Python | Imports, `pytz.timezone()`, `pytz.UTC`, and `.localize()` calls |
| `simplejson` | `json` | Python | Imports and `simplejson.*` calls to stdlib `json` |
| `mock` | `unittest.mock` | Python | Third-party `mock` backport imports to stdlib `unittest.mock` |
| `requests` | `httpx` | Python | HTTP verbs, `Session()` -> `Client()`, and common exception classes |
| `toml` | `tomllib` | Python | Read-only `toml.loads()` calls to Python 3.11+ stdlib `tomllib` |
| `optparse` | `argparse` | Python | `OptionParser` and `.add_option()` to `ArgumentParser` and `.add_argument()` |
| `pkg-resources` | `importlib.metadata` | Python | `get_distribution().version` to `importlib.metadata.version()` |
| `moment` | `dayjs` | JavaScript / TS | ESM/CJS imports and `moment()` calls to `dayjs()` |
| `node-fetch` | `fetch` | JavaScript / TS | Removes `node-fetch` imports for Node 18+ global `fetch` |

## Testing

Run the full stdlib test suite from the repository root:

```sh
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
