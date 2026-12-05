---
name: dependency-divorce
description: "Dependency Divorce (/divorce): Your dependencies moved on. So should you. Audit repositories for outdated and abandoned libraries, research modern alternatives, migrate code safely with test-gated codemods and automatic rollback, and measure performance before and after migration."
metadata:
  version: "1.0.0"
  command: "/divorce"
  author: "Himanshu Tripathi"
---

# Dependency Divorce (`/divorce`)

This root skill mirrors `skills/divorce/SKILL.md` for direct ZIP download and CLI checkout usage.

Run the zero-install launcher from the repository root:

```sh
python divorce.py --help
python divorce.py audit examples/legacy-py-app --offline
python divorce.py research pytz --offline
python divorce.py plan examples/legacy-py-app --from optparse --to argparse
python divorce.py migrate examples/legacy-py-app --from optparse --to argparse --dry-run
python divorce.py bench --import-before optparse --import-after argparse --iterations 5
```

See `skills/divorce/SKILL.md` for the full four-stage workflow, `skills/divorce/references/worked-examples.md` for sample outputs, and `skills/divorce/references/decree-template.md` for the final report structure.
