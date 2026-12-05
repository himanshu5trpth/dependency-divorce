# Worked Examples

Concrete input/output pairs showing how Dependency Divorce structures each stage.

## 1. Audit (`divorce audit examples/legacy-py-app --offline`)

```text
=== DEPENDENCY DIVORCE :: RELATIONSHIP AUDIT ===
Pull up a chair. Let's talk about the packages you're still texting at 2 AM.
Repo: examples/legacy-py-app
Scanned: 5 dependencies | Flagged: 5 | Codemod-ready: 5

- mock (python ==4.0.3) | Risk 84/100 | Ghosted & Abandoned [CODEMOD]
  Verdict: File the papers today. Zero commits, zero closure.
  Evidence: Python 2 backport of unittest.mock; unnecessary on Python 3.3+.
  Custody sites: 0 | Better matches: unittest.mock
- optparse (python stdlib) | Risk 76/100 | Irreconcilable Differences [CODEMOD]
  Verdict: Deprecated or outpaced. Start packing your imports.
  Evidence: Deprecated since Python 3.2; lacks subcommands and modern help formatting.
  Custody sites: 1 | Better matches: argparse
```

## 2. Research (`divorce research pytz --offline`)

```text
=== DEPENDENCY DIVORCE :: MATCHMAKER (pytz) ===
It's not you. Actually, it's definitely the package last updated in 2019.
Ecosystem: python | Status: legacy
Why leave: Deprecated in favor of Python 3.9+ stdlib zoneinfo; requires non-standard .localize() calls.

Recommended rebounds:
- zoneinfo (stdlib, zero extra installs) [drop-in]
  Why: Built into Python 3.9+ stdlib, uses IANA tzdata, and avoids pytz .localize() footguns.

API translation cheatsheet:
  import pytz  ->  from zoneinfo import ZoneInfo
  pytz.timezone('America/Chicago')  ->  ZoneInfo('America/Chicago')
  pytz.UTC  ->  ZoneInfo('UTC')
  tz.localize(dt)  ->  dt.replace(tzinfo=tz)
```

## 3. Dry-Run Migration (`divorce migrate examples/legacy-py-app --from optparse --to argparse --dry-run`)

```diff
--- a/app.py
+++ b/app.py
@@ -2,11 +2,11 @@
 
 from __future__ import annotations
 
-import optparse
+import argparse
 
 
-def build_parser() -> optparse.OptionParser:
-    parser = optparse.OptionParser(description="Legacy greeting utility")
-    parser.add_option("-n", "--name", default="world", help="Name to greet")
-    parser.add_option("-u", "--upper", action="store_true", default=False, help="Uppercase output")
+def build_parser() -> argparse.ArgumentParser:
+    parser = argparse.ArgumentParser(description="Legacy greeting utility")
+    parser.add_argument("-n", "--name", default="world", help="Name to greet")
+    parser.add_argument("-u", "--upper", action="store_true", default=False, help="Uppercase output")
     return parser
```

## 4. Before vs After Benchmark (`divorce bench --import-before optparse --import-after argparse --iterations 5`)

```markdown
| Metric | Before | After | Delta |
| --- | ---: | ---: | ---: |
| Median latency (ms) | 4.82 | 4.41 | -8.51% |
| P95 latency (ms) | 5.20 | 4.78 | -0.420 ms |
| Peak traced memory (KB) | 412.5 | 398.1 | -3.49% |
```
