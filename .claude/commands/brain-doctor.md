---
description: Audit the brain/ vault for broken links, orphans, and unreciprocated edges.
---

You are running the 2nd-brain integrity check.

Execute:
```
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli doctor --vault brain
```

Parse the JSON output and present a human-readable report:

- **Broken links:** total count + a table (source → edge → target). Top 20 only.
- **Orphan notes:** total count + list of slugs. Top 20 only.
- **Unreciprocated edges:** total count + table (from → forward-edge → to / missing reverse-edge). Top 20 only.

End with a one-line verdict:
- Zero issues → `"Brain is healthy."`
- Issues → `"Brain has <X> integrity issues. See above for details."`
