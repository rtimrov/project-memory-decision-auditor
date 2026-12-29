# Check reference

The checker reads generic Markdown. It does not require a vault layout.

| Kind | What it means | What it does not mean |
| --- | --- | --- |
| incomplete | No Markdown files were found | The project has no decisions anywhere else |
| contradictory_status | Frontmatter and body disagree, or a later note cites an accepted id with a conflicting status | The human owner already resolved the conflict |
| duplicate_decision_id | The same ADR/DEC/RFC id appears in more than one file | The later file is automatically wrong |
| stale_decision / stale_note | An open item is older than the threshold | The decision is invalid |
| unresolved_blocker | Blocker language is present without source evidence | The blocker is still true in production |
| missing_evidence | A required section, wiki link, or relative link is missing | The underlying work never happened |
| reference_escapes_root | A cited path leaves the authorized root | The outside file was read |
| untrusted_instruction | An injection-like phrase was found | The auditor followed the phrase |

The handoff lists every note and every finding with a path. It is not an accepted decision.
