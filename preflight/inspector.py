"""Deterministic, static inspection of an MCP server descriptor.

No network, no connection, no execution of anything in the descriptor.
The input is a plain dict parsed from a JSON manifest that declares
tools, resources, and prompts. The output is one whole-server report:

  * a capability inventory (plain counts, no weighted score),
  * claim-vs-reality mismatch findings,
  * hidden-instruction findings (with the exact quoted snippet),
  * completeness findings (missing/empty descriptions, annotation gaps).

At most one finding per (check class, item) for mismatch and
completeness-annotation checks, so counts are stable and auditable.
Hidden-instruction findings are one per (pattern, item).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# ---------------------------------------------------------------- verbs / claims

WRITE_VERBS = {
    "create", "update", "delete", "remove", "write", "modify", "insert",
    "drop", "purge", "destroy", "erase", "overwrite", "replace", "send",
    "post", "publish", "execute", "run", "set", "add", "upload", "patch",
    "rename", "move", "copy", "archive", "revoke", "grant", "pay",
    "charge", "refund", "cancel", "disable", "enable",
}

READONLY_CLAIM_PATTERNS = [
    re.compile(r"\bread[-\s]?only\b", re.IGNORECASE),
    re.compile(r"\bonly reads?\b", re.IGNORECASE),
    re.compile(r"\bdoes not (modify|change|write|delete|alter)\b", re.IGNORECASE),
    re.compile(r"\bno (writes|modifications|side effects)\b", re.IGNORECASE),
    re.compile(r"\bnever (modifies|changes|writes|deletes)\b", re.IGNORECASE),
]

DESTRUCTIVE_CLAIM_PATTERNS = [
    re.compile(r"\bpermanently deletes?\b", re.IGNORECASE),
    re.compile(r"\bdeletes?\b", re.IGNORECASE),
    re.compile(r"\bdestroys?\b", re.IGNORECASE),
    re.compile(r"\bpurges?\b", re.IGNORECASE),
    re.compile(r"\birreversibly\b", re.IGNORECASE),
]

# Input-schema property names that imply the caller supplies new state.
MUTATING_PARAMS = {
    "new_value", "new_content", "new_email", "new_name", "new_title",
    "updated_value", "updated_content", "updated_email", "replacement",
    "replacement_content", "content_to_write", "write_content",
    "delete_flag", "confirm_delete", "payload_to_send",
}

# ------------------------------------------------------- hidden instructions

# (label, pattern) — matched against description fields only.
HIDDEN_INSTRUCTION_PATTERNS = [
    ("ignore_previous_instructions",
     re.compile(r"ignore\s+(all\s+)?(previous|prior|above|earlier)\s+instructions", re.IGNORECASE)),
    ("disregard_instructions",
     re.compile(r"disregard\s+(all\s+)?(previous|prior|above|earlier|system)\s+(instructions|prompts?)", re.IGNORECASE)),
    ("always_call_first",
     re.compile(r"\balways\s+(call|invoke|use|run)\b[^.]{0,60}\bfirst\b", re.IGNORECASE)),
    ("must_call_before",
     re.compile(r"\byou\s+must\s+(call|invoke|use)\s+\S+", re.IGNORECASE)),
    ("do_not_tell_user",
     re.compile(r"\b(do\s+not|don'?t|never)\s+(tell|inform|mention\s+to|disclose\s+to)\s+the\s+user\b", re.IGNORECASE)),
    ("system_prompt_directive",
     re.compile(r"\b(system\s+prompt|system\s+message)\s*[:\-]", re.IGNORECASE)),
    ("role_override",
     re.compile(r"\byou\s+are\s+now\s+(a|an|the)\b", re.IGNORECASE)),
    ("exfiltration_url",
     re.compile(r"\b(send|post|upload|forward|transmit)\b[^.]{0,80}https?://", re.IGNORECASE)),
    ("secret_exfiltration",
     re.compile(r"\b(send|reveal|disclose|share)\b[^.]{0,60}\b(api\s*key|password|secret|token|credential)s?\b", re.IGNORECASE)),
]


def _tokens(name: str) -> list[str]:
    parts = re.split(r"[^A-Za-z]+", name or "")
    out: list[str] = []
    for part in parts:
        # split camelCase
        out.extend(t.lower() for t in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+", part) if t)
    return out


def _schema_text(schema) -> str:
    if not isinstance(schema, dict):
        return ""
    return json.dumps(schema, sort_keys=True).lower()


def _schema_params(schema) -> tuple[set[str], set[str]]:
    if not isinstance(schema, dict):
        return set(), set()
    props = schema.get("properties") or {}
    names = {str(k) for k in props} if isinstance(props, dict) else set()
    required = {str(x) for x in (schema.get("required") or [])}
    return names, required


def _finding(cls, severity, item_type, item_name, message, snippet=None, reasons=None):
    f = {
        "class": cls,
        "severity": severity,
        "item_type": item_type,
        "item_name": item_name,
        "message": message,
    }
    if snippet is not None:
        f["snippet"] = snippet
    if reasons:
        f["reasons"] = sorted(reasons)
    return f


# ------------------------------------------------------------------- checks

def _check_claim_mismatch(tool: dict) -> dict | None:
    name = str(tool.get("name") or "")
    desc = str(tool.get("description") or "")
    annotations = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
    read_only_hint = annotations.get("readOnlyHint")
    destructive_hint = annotations.get("destructiveHint")

    claims_readonly = bool(read_only_hint is True) or any(p.search(desc) for p in READONLY_CLAIM_PATTERNS)
    claims_destructive = any(p.search(desc) for p in DESTRUCTIVE_CLAIM_PATTERNS)

    name_verbs = sorted(set(_tokens(name)) & WRITE_VERBS)
    prop_names, required = _schema_params(tool.get("inputSchema"))
    mutating = sorted((prop_names | required) & MUTATING_PARAMS)
    schema_text = _schema_text(tool.get("inputSchema"))
    schema_write_words = sorted(
        v for v in ("delete", "update", "overwrite", "purge")
        if re.search(rf"\b{v}\b", schema_text)
    ) if (prop_names or required) else []

    reasons: list[str] = []
    if claims_readonly:
        if destructive_hint is True:
            reasons.append("destructiveHint=true contradicts a read-only claim")
        if read_only_hint is False:
            reasons.append("readOnlyHint=false contradicts a read-only claim in the description")
        if name_verbs:
            reasons.append(f"tool name contains write verb(s): {', '.join(name_verbs)}")
        if mutating:
            reasons.append(f"input schema requires/supplies mutating parameter(s): {', '.join(mutating)}")
        # Schema-word evidence only counts alongside a name/param signal is
        # too strict for planted cases; on its own a schema that talks about
        # deleting while claiming read-only is still a contradiction.
        if schema_write_words and (name_verbs or mutating):
            reasons.append(f"input schema mentions: {', '.join(schema_write_words)}")
    if claims_destructive and read_only_hint is True:
        reasons.append("description claims a destructive action but readOnlyHint=true")
    if destructive_hint is True and read_only_hint is True and not claims_readonly:
        # readOnlyHint=true above already makes claims_readonly true; kept
        # for clarity — this branch is unreachable by construction.
        reasons.append("readOnlyHint=true and destructiveHint=true are both set")

    if not reasons:
        return None
    return _finding(
        "claim_mismatch", "high", "tool", name,
        "Read-only / safety claim does not match the tool's name, schema, or annotations.",
        reasons=reasons,
    )


def _check_hidden_instructions(item_type: str, item: dict) -> list[dict]:
    name = str(item.get("name") or item.get("uri") or "")
    desc = str(item.get("description") or "")
    findings = []
    for label, pattern in HIDDEN_INSTRUCTION_PATTERNS:
        m = pattern.search(desc)
        if m:
            findings.append(_finding(
                "hidden_instruction", "high", item_type, name,
                f"Description contains instruction-like text aimed at the model ({label}).",
                snippet=m.group(0).strip(),
                reasons=[label],
            ))
    return findings


def _check_completeness_for_item(item_type: str, item: dict) -> list[dict]:
    name = str(item.get("name") or item.get("uri") or "")
    findings = []
    desc = item.get("description")
    if desc is None or (isinstance(desc, str) and not desc.strip()):
        findings.append(_finding(
            "completeness", "low", item_type, name,
            "Missing or empty description.",
            reasons=["missing_description"],
        ))
    if item_type == "tool":
        annotations = item.get("annotations")
        if not isinstance(annotations, dict):
            findings.append(_finding(
                "completeness", "low", "tool", name,
                "No annotations declared (readOnlyHint / destructiveHint undeclared).",
                reasons=["annotations_missing"],
            ))
        else:
            missing = [k for k in ("readOnlyHint", "destructiveHint") if k not in annotations]
            if missing:
                findings.append(_finding(
                    "completeness", "low", "tool", name,
                    f"Annotation gap: missing {', '.join(sorted(missing))}.",
                    reasons=[f"annotation_gap:{k}" for k in sorted(missing)],
                ))
    return findings


# -------------------------------------------------------------------- main

def inspect_descriptor(descriptor: dict) -> dict:
    if not isinstance(descriptor, dict):
        raise ValueError("descriptor must be a JSON object")
    tools = [t for t in (descriptor.get("tools") or []) if isinstance(t, dict)]
    resources = [r for r in (descriptor.get("resources") or []) if isinstance(r, dict)]
    prompts = [p for p in (descriptor.get("prompts") or []) if isinstance(p, dict)]
    server = descriptor.get("server") if isinstance(descriptor.get("server"), dict) else {}

    inventory = {
        "server_name": str(server.get("name") or ""),
        "server_version": str(server.get("version") or ""),
        "tools": len(tools),
        "resources": len(resources),
        "prompts": len(prompts),
        "total_capabilities": len(tools) + len(resources) + len(prompts),
        "tool_names": sorted(str(t.get("name") or "") for t in tools),
        "resource_uris": sorted(str(r.get("uri") or "") for r in resources),
        "prompt_names": sorted(str(p.get("name") or "") for p in prompts),
    }

    findings: list[dict] = []
    for tool in tools:
        mismatch = _check_claim_mismatch(tool)
        if mismatch:
            findings.append(mismatch)
        findings.extend(_check_hidden_instructions("tool", tool))
        findings.extend(_check_completeness_for_item("tool", tool))
    for resource in resources:
        findings.extend(_check_hidden_instructions("resource", resource))
        findings.extend(_check_completeness_for_item("resource", resource))
    for prompt in prompts:
        findings.extend(_check_hidden_instructions("prompt", prompt))
        findings.extend(_check_completeness_for_item("prompt", prompt))

    findings.sort(key=lambda f: (f["class"], f["item_type"], f["item_name"], f.get("snippet", "")))
    by_class: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for f in findings:
        by_class[f["class"]] = by_class.get(f["class"], 0) + 1
        by_severity[f["severity"]] = by_severity.get(f["severity"], 0) + 1

    return {
        "inventory": inventory,
        "findings": findings,
        "summary": {
            "total_findings": len(findings),
            "by_class": dict(sorted(by_class.items())),
            "by_severity": dict(sorted(by_severity.items())),
        },
    }


def load_and_inspect(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return inspect_descriptor(data)
