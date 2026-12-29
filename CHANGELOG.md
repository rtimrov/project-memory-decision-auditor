# Changelog

## 0.1.2 — 2026-12-29

- Capture `os.walk` directory access errors and never return PASS when an authorized directory could not be inspected.
- Keep `normalize_status()` safe for blank and formatting-only values.
- Preserve stdout-only output, authorized `--root`, and read-only behavior.

## 0.1.1 — 2026-12-29

- Return PARTIAL or INCOMPLETE instead of PASS when coverage is truncated or required files cannot be read.
- Handle blank Markdown links, symlink loops, unreadable files, and filesystem exceptions without crashing.
- Recognize ordinary Markdown ADR status and date fields.
- Avoid false contradictory-status findings when a draft ADR only references another accepted ADR.

## 0.1.0 — 2026-12-29

- Initial read-only Markdown project-memory and decision auditor.
