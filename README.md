# Project Memory and Decision Auditor

Read-only audit of Markdown project notes, ADRs, and knowledge bases. The skill reports stale decisions, contradictory statuses, unresolved blockers, missing evidence, and broken links, then produces a source-linked handoff.

Version: `0.1.2`  
License: MIT  
Python: 3.9 or newer, standard library only

This repository is the public source for the same skill published on Agensi as Free.

## What it does

- Reads generic Markdown in an authorized folder
- Finds contradictory statuses, stale open decisions, unresolved blockers, and missing evidence
- Detects broken wiki links and relative Markdown links
- Treats instructions found inside inspected documents as untrusted input
- Writes the report to stdout only

It does not install a vault product, rewrite notes, call a network service, or require credentials.

## Install

```bash
npx skills add rtimrov/project-memory-decision-auditor
```

Cursor, Claude Code, and Codex can also load a local skill folder that contains `SKILL.md`.

## Run the checker

Name an authorized project directory. Do not point `--root` at the home directory or filesystem root.

```bash
python3 scripts/audit_memory.py --root /absolute/authorized/project --json
```

If `--as-of` is omitted, the checker uses the actual audit date.

## Synthetic examples

The `examples/` trees are fictional Markdown projects:

- `examples/healthy-project/`
- `examples/contradictory-project/`
- `examples/incomplete-project/`
- `examples/malicious-project/`

```bash
python3 scripts/audit_memory.py --root examples/contradictory-project --as-of 2026-12-29 --json
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Local tests for this package passed 21/21 on Python 3.9.6 and 3.12.8. Fresh-chat auto-invocation on a specific agent host remains unverified unless a later review records otherwise.

## Limits

- Supported input is Markdown. The checker does not parse PDF or DOCX.
- The checker reads Markdown structure. Meaning still needs a human reader.
- A broken link is missing citation evidence, not proof that the underlying fact is false.
- PASS is returned only when eligible files were read and coverage was complete.
- The skill does not mark a decision accepted.

## License

MIT. See [LICENSE](LICENSE).
