---
name: divorce
description: "Dependency Divorce (/divorce): Your dependencies moved on. So should you. Audit repositories for outdated and abandoned libraries, research modern alternatives, migrate code safely with test-gated codemods and automatic rollback, and measure performance before and after migration. Use when replacing deprecated packages, auditing dependency health, modernizing legacy imports, or benchmarking a library swap."
metadata:
  version: "1.0.0"
  command: "/divorce"
  author: "Himanshu Tripathi"
---

# Dependency Divorce (`/divorce`)

*Your dependencies moved on. So should you.*

Use this skill to break up with outdated, abandoned, or redundant libraries cleanly. Every migration follows a four-stage prenup: **Audit -> Research -> Migrate & Verify -> Benchmark**.

## Voice & Safety Rules

- Keep terminal commentary and summary headings lightly witty and dry (divorce-counselor tone), while keeping diffs, commands, risk scores, and error messages exact and actionable.
- Never apply a migration without running baseline tests first (unless the user explicitly approves `--skip-tests`).
- Always preview with `--dry-run` before editing files when the user has not asked to apply changes directly.
- Never leave a broken test suite behind. Roll back automatically if post-migration tests fail.
- Never invent benchmark numbers. Run real before/after measurements and report median, p95, and memory deltas.

## Reusable Helper Script & Catalog

Prefer the bundled CLI and assets so you do not spend tokens rewriting scanners or codemods:

- **CLI launcher**: `python divorce.py <subcommand>` (or `divorce <subcommand>` when installed)
- **Portable script**: `scripts/divorce_helper.py`
- **Curated catalog**: `assets/alternatives.json`
- **Worked examples**: `references/worked-examples.md`
- **Report template**: `references/decree-template.md`

## Four-Stage Workflow

### Stage 1: Relationship Audit (`audit`)
Scan manifests (`requirements.txt`, `pyproject.toml`, `package.json`, `go.mod`) and source imports (AST for Python, import/require scan for JS/TS) to build a **Custody Map** and score breakup risk from 0 to 100.

```sh
python divorce.py audit <repo> --format markdown
# Offline mode (uses curated catalog only):
python divorce.py audit <repo> --offline
```

### Stage 2: Matchmaker Research (`research`)
Compare candidate replacements by maintenance cadence, stdlib availability, bundle/import weight, migration difficulty, and API differences.

```sh
python divorce.py research pytz --format markdown
python divorce.py research moment --ecosystem javascript
```

### Stage 3: Settlement Plan & Test-Gated Migration (`plan` & `migrate`)
1. Draft the settlement plan and inspect affected files:
   ```sh
   python divorce.py plan <repo> --from optparse --to argparse
   ```
2. Preview the unified diff without editing files:
   ```sh
   python divorce.py migrate <repo> --from optparse --to argparse --dry-run
   ```
3. Apply the codemod with automatic baseline test check, `.divorce-backup/` snapshot, post-migration test verification, and automatic rollback on failure:
   ```sh
   python divorce.py migrate <repo> --from optparse --to argparse
   ```
4. If no built-in codemod exists for the pair (`python divorce.py codemods`), perform a careful manual/AST refactor one file at a time while keeping the same test-gated rollback discipline.

### Stage 4: Before vs After Benchmark (`bench`)
Measure real latency (median, p95) and traced memory deltas before and after the swap:

```sh
# Compare Python import speed and peak memory:
python divorce.py bench --import-before optparse --import-after argparse --iterations 7

# Compare arbitrary before/after commands:
python divorce.py bench <repo> --before "<old command>" --after "<new command>" --iterations 7 --format markdown
```

## Final Deliverable

Present the final **Divorce Decree** following `references/decree-template.md`:
1. Flagged dependency summary and risk verdict
2. Chosen replacement and why
3. Unified diff / files changed and test verification status
4. Before vs after benchmark table with exact deltas
5. Remaining manual follow-ups or caveats
