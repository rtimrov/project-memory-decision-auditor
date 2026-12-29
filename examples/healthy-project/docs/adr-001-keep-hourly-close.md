---
type: decision
status: accepted
date: 2026-11-02
updated: 2026-11-02
---

# ADR-001: Keep the hourly close unchanged

## Context

Finance publishes the hourly count. Changing a closed hour would move a published number.

## Decision

Late rows stay in a holding list until an explicit replay.

## Consequences

See [the project note](../project-note.md).
