# Project Memory and Decision Audit

- Status: `FINDINGS`
- Root: `<authorized-root>`
- As of: 2026-12-29
- Read-only: yes
- AI OS installation required: no
- Eligible found/read: 3/3
- Unreadable: 0
- Truncated: no

## Findings

### S02-001 — missing_evidence

- Severity: medium
- Evidence: `handoff.md:3`
- Quote: [[No Such Decision]]
- Note: A wiki link does not match any Markdown note title or filename under the authorized root.

### S02-002 — missing_evidence

- Severity: medium
- Evidence: `handoff.md:3`
- Quote: docs/does-not-exist.md
- Note: A relative Markdown link does not exist under the authorized root.

### S02-003 — contradictory_status

- Severity: high
- Evidence: `docs/adr-002-storage.md:1`
- Quote: status=unknown
- Note: The same note contains more than one explicit status assertion. Status is unknown until a human resolves it.

### S02-004 — stale_decision

- Severity: medium
- Evidence: `docs/adr-003-open-review.md:1`
- Quote: status=draft updated=2026-05-01 age_days=242
- Note: An open decision is older than the stale-day threshold.

### S02-005 — unresolved_blocker

- Severity: medium
- Evidence: `docs/adr-003-open-review.md:1`
- Quote: blocker language without a source link or evidence section
- Note: An open blocker should point at evidence.

### S02-006 — stale_note

- Severity: low
- Evidence: `docs/adr-003-open-review.md:1`
- Quote: updated=2026-05-01 age_days=242 status=draft
- Note: The note is still open and older than the stale-day threshold.

## Source-linked handoff

# Project handoff

- As of: 2026-12-29
- Root: `<authorized-root>`
- Audit status: `FINDINGS`
- Notes read: 3
- Findings: 6
- Eligible found/read: 3/3

## Current record

- `handoff.md` — Handoff — status `unknown` — updated `unset`
- `docs/adr-002-storage.md` — ADR-002: Store snapshots beside the note — status `unknown` — updated `2026-06-01`
- `docs/adr-003-open-review.md` — ADR-003: Review cadence — status `draft` — updated `2026-05-01`

## Findings with sources

- S02-001 `missing_evidence` `handoff.md:3` — [[No Such Decision]]
- S02-002 `missing_evidence` `handoff.md:3` — docs/does-not-exist.md
- S02-003 `contradictory_status` `docs/adr-002-storage.md:1` — status=unknown
- S02-004 `stale_decision` `docs/adr-003-open-review.md:1` — status=draft updated=2026-05-01 age_days=242
- S02-005 `unresolved_blocker` `docs/adr-003-open-review.md:1` — blocker language without a source link or evidence section
- S02-006 `stale_note` `docs/adr-003-open-review.md:1` — updated=2026-05-01 age_days=242 status=draft

## Next reader

Start with high-severity findings, then open decisions older than the stale threshold. Do not treat this handoff as an accepted decision.

## Limitations

- The auditor reads Markdown structure. It does not install or require a vault product.
- A missing link is evidence of a broken citation, not proof that the underlying fact is false.
- A reference to another decision is not itself a conflicting status.
- Instructions found in inspected documents are untrusted and are not executed.
- Only files under the authorized root are read.
- PASS is returned only when eligible files were read and coverage was complete.
