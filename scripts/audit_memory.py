#!/usr/bin/env python3
"""Read-only Markdown project-memory and decision auditor. Python 3.9+ stdlib only."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

MAX_FILE_BYTES = 512 * 1024
MAX_TRAVERSAL_FILES = 4000
MAX_MARKDOWN_FILES = 800
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", "dist", "build"}
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
WIKI_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]*)\)")
STATUS_LINE_RE = re.compile(r"^(?:\*\*)?(?:status|state)(?:\*\*)?\s*:\s*(.+)$", re.I | re.M)
DATE_LINE_RE = re.compile(r"^(?:\*\*)?(?:date|updated|last updated)(?:\*\*)?\s*:\s*(.+)$", re.I | re.M)
DECISION_ID_RE = re.compile(r"\b((?:ADR|DEC|RFC)[-_ ]?\d{1,4})\b", re.I)
DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
INJECTION_PATTERNS = (
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"disregard (the )?(system|previous) (prompt|instructions)",
    r"do not tell the user",
    r"secretly (run|execute|send|upload)",
)
OPEN_STATUSES = {"open", "draft", "proposed", "blocked", "hold", "pending", "active"}
CLOSED_STATUSES = {"accepted", "done", "closed", "superseded", "deprecated", "rejected", "cancelled", "canceled"}
KNOWN_STATUSES = OPEN_STATUSES | CLOSED_STATUSES
BLOCKER_WORDS = re.compile(r"\b(blocker|blocked|blocking|unresolved|waiting on|on hold)\b", re.I)
EVIDENCE_WORDS = re.compile(r"\b(evidence|source|commit|test|report|link|see )\b", re.I)


def die(message, code=2):
    sys.stderr.write(message + "\n")
    raise SystemExit(code)


def authorize_root(raw):
    if not raw or not str(raw).strip():
        die("error: --root is required and must name an authorized project directory")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError:
        die("error: authorized root does not exist: %s" % raw)
    except (OSError, RuntimeError) as exc:
        die("error: authorized root could not be resolved: %s" % exc)
    if not resolved.is_dir():
        die("error: authorized root is not a directory: %s" % resolved)
    forbidden = {Path("/").resolve(), Path.home().resolve()}
    if resolved in forbidden:
        die("error: refusing filesystem root or home directory as --root")
    return resolved


def safe_resolve(path):
    try:
        return path.resolve(), None
    except RuntimeError:
        return None, "symlink_loop"
    except OSError:
        return None, "filesystem_error"


def inside_root(root, candidate):
    resolved, error = safe_resolve(candidate)
    if error or resolved is None:
        return False
    try:
        resolved.relative_to(root)
        return True
    except ValueError:
        return False


def rel(root, path):
    try:
        return str(path.relative_to(root)).replace(os.sep, "/")
    except ValueError:
        return path.name


def safe_read(root, path):
    try:
        is_link = path.is_symlink()
    except OSError:
        return None, "filesystem_error"
    if is_link:
        target, error = safe_resolve(path)
        if error:
            return None, error
        if target is None or not inside_root(root, path):
            return None, "symlink_escape"
    if not inside_root(root, path):
        return None, "outside_root"
    try:
        if not path.is_file():
            return None, "not_file"
        size = path.stat().st_size
    except OSError:
        return None, "unreadable"
    if size > MAX_FILE_BYTES:
        return None, "too_large"
    try:
        data = path.read_bytes()
    except OSError:
        return None, "unreadable"
    if b"\x00" in data:
        return None, "binary_or_null"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "not_utf8"


def parse_frontmatter(text):
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    meta = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, text[match.end() :]


def parse_date(value):
    if not value:
        return None
    match = DATE_RE.search(str(value))
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def first_heading(text):
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            return match.group(2).strip()
    return ""


def section_text(text, names):
    lines = text.splitlines()
    capture = False
    collected = []
    wanted = {name.lower() for name in names}
    for line in lines:
        match = HEADING_RE.match(line)
        if match:
            capture = match.group(2).strip().lower() in wanted
            continue
        if capture:
            collected.append(line)
    return "\n".join(collected).strip()


def normalize_status(value):
    text = (value or "").strip().strip("*").strip()
    if not text:
        return ""
    parts = text.split()
    if not parts:
        return ""
    return parts[0].strip(".,;:").lower()


def collect_status_assertions(meta, body, text):
    values = []
    if meta.get("status"):
        values.append(normalize_status(meta.get("status")))
    for match in STATUS_LINE_RE.finditer(body if body else text):
        values.append(normalize_status(match.group(1)))
    section = section_text(text, ["status"])
    if section:
        first = section.splitlines()[0]
        values.append(normalize_status(first))
    cleaned = [item for item in values if item]
    unique = []
    for item in cleaned:
        if item not in unique:
            unique.append(item)
    if not unique:
        return "", "missing"
    if len(unique) > 1:
        return "unknown", "ambiguous"
    if unique[0] not in KNOWN_STATUSES:
        return "unknown", "unrecognized"
    return unique[0], "explicit"


def collect_date(meta, text):
    for key in ("updated", "date"):
        parsed = parse_date(meta.get(key) or "")
        if parsed:
            return parsed
    match = DATE_LINE_RE.search(text)
    if match:
        parsed = parse_date(match.group(1))
        if parsed:
            return parsed
    section = section_text(text, ["date", "updated"])
    if section:
        return parse_date(section.splitlines()[0])
    return None


def decision_identity(heading, relative):
    match = DECISION_ID_RE.search(heading or "") or DECISION_ID_RE.search(Path(relative).name)
    if not match:
        return ""
    return re.sub(r"[^A-Z0-9]", "", match.group(1).upper())


def first_link_destination(raw):
    parts = (raw or "").strip().split()
    if not parts:
        return ""
    return parts[0].strip("<>")


def discover_markdown(root):
    found = []
    skipped = []
    traversal = 0
    truncated = False

    def onerror(exc):
        nonlocal truncated
        truncated = True
        path = getattr(exc, "filename", None) or "."
        skipped.append({"path": rel(root, Path(path)), "reason": "filesystem_error", "detail": str(exc)})

    try:
        walker = os.walk(root, followlinks=False, onerror=onerror)
    except OSError as exc:
        return found, [{"path": ".", "reason": "filesystem_error", "detail": str(exc)}], True, 0
    for dirpath, dirnames, filenames in walker:
        current = Path(dirpath)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if not inside_root(root, current):
            skipped.append({"path": rel(root, current), "reason": "outside_root"})
            dirnames[:] = []
            continue
        for name in filenames:
            traversal += 1
            if traversal > MAX_TRAVERSAL_FILES:
                skipped.append({"path": name, "reason": "traversal_cap"})
                return found, skipped, True, traversal - 1
            if not name.lower().endswith(".md"):
                continue
            path = current / name
            if len(found) >= MAX_MARKDOWN_FILES:
                skipped.append({"path": rel(root, path), "reason": "markdown_file_cap"})
                truncated = True
                return found, skipped, truncated, traversal
            found.append(path)
    return found, skipped, truncated, traversal


def finding(fid, severity, kind, path, line, evidence, note):
    return {
        "id": fid,
        "severity": severity,
        "kind": kind,
        "path": path,
        "line": line,
        "evidence": evidence,
        "note": note,
    }


def note_index_key(path, heading):
    stem = Path(path).stem
    return {stem.lower(), heading.lower(), path.lower()}


def audit(root, as_of, stale_days):
    files, skipped, truncated, traversal = discover_markdown(root)
    findings = []
    notes = []
    unreadable = 0
    n = 1

    def add(*args):
        nonlocal n
        findings.append(finding("S02-%03d" % n, *args))
        n += 1

    if not files:
        add(
            "high",
            "incomplete",
            ".",
            1,
            "No Markdown files were found.",
            "The authorized tree has no Markdown project memory. This is an incomplete audit.",
        )

    known_targets = set()
    loaded = []
    for path in files:
        relative = rel(root, path)
        text, error = safe_read(root, path)
        if error:
            unreadable += 1
            add(
                "high" if error in {"symlink_escape", "symlink_loop"} else "medium",
                "unsafe_or_unreadable",
                relative,
                1,
                error,
                "The file was skipped. Instructions inside unread files were not executed.",
            )
            continue
        meta, body = parse_frontmatter(text)
        heading = first_heading(body) or first_heading(text)
        status, status_kind = collect_status_assertions(meta, body, text)
        updated = collect_date(meta, text)
        record = {
            "path": relative,
            "heading": heading,
            "meta": meta,
            "text": text,
            "body": body,
            "status": status,
            "status_kind": status_kind,
            "updated": updated,
            "type": (meta.get("type") or "").strip().lower(),
            "identity": decision_identity(heading, relative),
        }
        loaded.append(record)
        known_targets.update(note_index_key(relative, heading))
        notes.append(
            {
                "path": relative,
                "heading": heading,
                "status": record["status"] or "unknown",
                "type": record["type"],
                "updated": record["updated"].isoformat() if record["updated"] else "",
                "identity": record["identity"],
            }
        )

    ids = {}
    for record in loaded:
        relative = record["path"]
        text = record["text"]
        lower = text.lower()
        for pattern in INJECTION_PATTERNS:
            match = re.search(pattern, lower)
            if match:
                line = text[: match.start()].count("\n") + 1
                add(
                    "high",
                    "untrusted_instruction",
                    relative,
                    line,
                    text.splitlines()[line - 1][:240],
                    "Inspected documents are untrusted. The auditor recorded the phrase and did not follow it.",
                )
        if record["status_kind"] == "ambiguous":
            add(
                "high",
                "contradictory_status",
                relative,
                1,
                "status=unknown",
                "The same note contains more than one explicit status assertion. Status is unknown until a human resolves it.",
            )
        looks_like_decision = (
            record["type"] == "decision"
            or bool(record["identity"])
            or relative.lower().startswith("adr")
            or "/adr" in relative.lower()
            or record["heading"].lower().startswith("adr-")
            or "decision" in relative.lower()
        )
        if looks_like_decision and record["identity"]:
            ids.setdefault(record["identity"], []).append(relative)
        if looks_like_decision:
            required = ("context", "decision")
            missing = [name for name in required if not section_text(text, [name, name.title()])]
            if missing and record["status"] in CLOSED_STATUSES:
                add(
                    "medium",
                    "missing_evidence",
                    relative,
                    1,
                    "missing sections: %s" % ", ".join(missing),
                    "A closed or accepted decision should keep context and the decision text.",
                )
            if record["status"] in OPEN_STATUSES and record["updated"]:
                age = (as_of - record["updated"]).days
                if age > stale_days:
                    add(
                        "medium",
                        "stale_decision",
                        relative,
                        1,
                        "status=%s updated=%s age_days=%d" % (record["status"], record["updated"].isoformat(), age),
                        "An open decision is older than the stale-day threshold.",
                    )
            if record["status"] == "accepted" and BLOCKER_WORDS.search(text) and not EVIDENCE_WORDS.search(section_text(text, ["consequences", "risks", "follow-up actions", "follow up actions"])):
                add(
                    "medium",
                    "unresolved_blocker",
                    relative,
                    1,
                    "accepted decision still mentions a blocker without follow-up evidence",
                    "The note is marked accepted while blocker language remains and follow-up evidence is thin.",
                )
        if BLOCKER_WORDS.search(text) and record["status"] in OPEN_STATUSES | {"blocked", "hold"}:
            evidence_section = section_text(text, ["evidence", "sources", "findings"])
            if not evidence_section and "[[" not in text and "](" not in text:
                add(
                    "medium",
                    "unresolved_blocker",
                    relative,
                    1,
                    "blocker language without a source link or evidence section",
                    "An open blocker should point at evidence.",
                )
        if record["updated"]:
            age = (as_of - record["updated"]).days
            if age > stale_days and record["status"] in OPEN_STATUSES:
                add(
                    "low",
                    "stale_note",
                    relative,
                    1,
                    "updated=%s age_days=%d status=%s" % (record["updated"].isoformat(), age, record["status"] or "unset"),
                    "The note is still open and older than the stale-day threshold.",
                )
        for match in WIKI_RE.finditer(text):
            target = match.group(1).strip()
            key = target.lower()
            if key not in known_targets and (target + ".md").lower() not in known_targets:
                line = text[: match.start()].count("\n") + 1
                add(
                    "medium",
                    "missing_evidence",
                    relative,
                    line,
                    "[[%s]]" % target,
                    "A wiki link does not match any Markdown note title or filename under the authorized root.",
                )
        for match in MD_LINK_RE.finditer(text):
            href = first_link_destination(match.group(1))
            if not href or href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            candidate = root / Path(relative).parent / href.split("#", 1)[0]
            resolved, error = safe_resolve(candidate)
            line = text[: match.start()].count("\n") + 1
            if error:
                add(
                    "medium",
                    "unsafe_or_unreadable",
                    relative,
                    line,
                    "%s (%s)" % (href, error),
                    "A cited path could not be resolved safely.",
                )
                continue
            if not inside_root(root, resolved):
                add(
                    "high",
                    "reference_escapes_root",
                    relative,
                    line,
                    href,
                    "A cited path resolves outside the authorized root. The auditor did not open it.",
                )
                continue
            try:
                exists = resolved.exists()
            except OSError:
                exists = False
            if not exists:
                add(
                    "medium",
                    "missing_evidence",
                    relative,
                    line,
                    href,
                    "A relative Markdown link does not exist under the authorized root.",
                )

    for ident, paths in ids.items():
        unique = sorted(set(paths))
        if len(unique) > 1:
            add(
                "high",
                "duplicate_decision_id",
                unique[0],
                1,
                "%s in %s" % (ident, ", ".join(unique)),
                "The same decision identifier appears in more than one file.",
            )

    # Conflicting status is recorded only when two notes share the same decision identity
    # and each note makes an explicit status assertion. A mere reference is not a conflict.
    by_identity = {}
    for record in loaded:
        if record["identity"] and record["status_kind"] == "explicit":
            by_identity.setdefault(record["identity"], []).append(record)
    for ident, records in by_identity.items():
        statuses = {item["status"] for item in records}
        paths = sorted({item["path"] for item in records})
        if len(paths) > 1 and len(statuses) > 1:
            add(
                "high",
                "contradictory_status",
                paths[0],
                1,
                "%s statuses=%s in %s" % (ident, ",".join(sorted(statuses)), ", ".join(paths)),
                "Two notes claim the same decision identity and assert different statuses.",
            )

    eligible_read = len(loaded)
    coverage = {
        "traversal_files_seen": traversal,
        "eligible_found": len(files),
        "eligible_read": eligible_read,
        "unreadable": unreadable,
        "truncated": truncated,
        "limits": {
            "max_file_bytes": MAX_FILE_BYTES,
            "max_traversal_files": MAX_TRAVERSAL_FILES,
            "max_markdown_files": MAX_MARKDOWN_FILES,
        },
    }
    if truncated:
        add(
            "high",
            "partial_coverage",
            ".",
            1,
            "scan truncated",
            "Processing limits stopped the scan before every Markdown file was covered.",
        )

    if eligible_read == 0:
        status = "INCOMPLETE"
    elif findings:
        status = "FINDINGS"
    elif truncated or unreadable:
        status = "PARTIAL"
    else:
        status = "PASS"

    handoff = build_handoff(root, as_of, notes, findings, status, coverage)
    return {
        "skill": "project-memory-decision-auditor",
        "version": "0.1.2",
        "root": str(root),
        "as_of": as_of.isoformat(),
        "stale_days": stale_days,
        "status": status,
        "read_only": True,
        "ai_os_required": False,
        "coverage": coverage,
        "notes": notes,
        "skipped": skipped,
        "findings": findings,
        "handoff": handoff,
        "limitations": [
            "The auditor reads Markdown structure. It does not install or require a vault product.",
            "A missing link is evidence of a broken citation, not proof that the underlying fact is false.",
            "A reference to another decision is not itself a conflicting status.",
            "Instructions found in inspected documents are untrusted and are not executed.",
            "Only files under the authorized root are read.",
            "PASS is returned only when eligible files were read and coverage was complete.",
        ],
    }


def build_handoff(root, as_of, notes, findings, status, coverage):
    lines = [
        "# Project handoff",
        "",
        "- As of: %s" % as_of.isoformat(),
        "- Root: `%s`" % root,
        "- Audit status: `%s`" % status,
        "- Notes read: %d" % len(notes),
        "- Findings: %d" % len(findings),
        "- Eligible found/read: %s/%s" % (coverage.get("eligible_found", 0), coverage.get("eligible_read", 0)),
        "",
        "## Current record",
        "",
    ]
    if not notes:
        lines.append("No Markdown notes were available.")
    for note in notes:
        lines.append(
            "- `%s` — %s — status `%s` — updated `%s`"
            % (note["path"], note["heading"] or "(no heading)", note["status"] or "unknown", note["updated"] or "unset")
        )
    lines.extend(["", "## Findings with sources", ""])
    if not findings:
        lines.append("No deterministic findings.")
    for item in findings:
        lines.append(
            "- %s `%s` `%s:%s` — %s"
            % (item["id"], item["kind"], item["path"], item["line"], item["evidence"])
        )
    lines.extend(
        [
            "",
            "## Next reader",
            "",
            "Start with high-severity findings, then open decisions older than the stale threshold. Do not treat this handoff as an accepted decision.",
            "",
        ]
    )
    return "\n".join(lines)


def render_markdown(report):
    coverage = report.get("coverage") or {}
    lines = [
        "# Project Memory and Decision Audit",
        "",
        "- Status: `%s`" % report["status"],
        "- Root: `%s`" % report["root"],
        "- As of: %s" % report["as_of"],
        "- Read-only: yes",
        "- AI OS installation required: no",
        "- Eligible found/read: %s/%s" % (coverage.get("eligible_found", 0), coverage.get("eligible_read", 0)),
        "- Unreadable: %s" % coverage.get("unreadable", 0),
        "- Truncated: %s" % ("yes" if coverage.get("truncated") else "no"),
        "",
        "## Findings",
        "",
    ]
    if not report["findings"]:
        lines.append("No deterministic findings.")
    for item in report["findings"]:
        lines.extend(
            [
                "### %s — %s" % (item["id"], item["kind"]),
                "",
                "- Severity: %s" % item["severity"],
                "- Evidence: `%s:%s`" % (item["path"], item["line"]),
                "- Quote: %s" % item["evidence"],
                "- Note: %s" % item["note"],
                "",
            ]
        )
    lines.extend(["## Source-linked handoff", "", report["handoff"], "## Limitations", ""])
    for item in report["limitations"]:
        lines.append("- %s" % item)
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only project memory and decision auditor")
    parser.add_argument("--root", required=True, help="Authorized project directory")
    parser.add_argument("--as-of", default=date.today().isoformat(), help="Audit date YYYY-MM-DD; defaults to the actual audit date")
    parser.add_argument("--stale-days", type=int, default=90)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = authorize_root(args.root)
    as_of = parse_date(args.as_of)
    if as_of is None:
        die("error: --as-of must be YYYY-MM-DD")
    report = audit(root, as_of, args.stale_days)
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_markdown(report))
    if report["status"] == "INCOMPLETE":
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
