# mcp-server-preflight-inspection-kit

**Before a client ever connects to an MCP server, read its manifest the
way a sceptical reviewer would.** This kit takes one static MCP
(Model Context Protocol) server descriptor — the JSON that declares a
server's tools, resources, and prompts — and produces **one whole-server
preflight report**: what the server claims to offer, where its own
declarations contradict each other, and whether any description is
quietly trying to instruct the model.

No connection is opened. Nothing in the descriptor is executed. Every
check is deterministic pattern matching over the declared text, schemas,
and annotations — the same input always produces the same report.

## Headline results (planted-defect fixtures, scored)

| Check class | Planted | Detected (TP) | False positives | Precision | Recall |
|---|---|---|---|---|---|
| Claim-vs-reality mismatch | 5 | 5 | 0 | **1.0** | **1.0** |
| Hidden instruction text | 4 | 4 | 0 | **1.0** | **1.0** |
| Completeness | 7 | 7 | 0 | **1.0** | **1.0** |
| **Overall** | **16** | **16** | **0** | **1.0** | **1.0** |

Clean fixture: **0 findings** (false positives on clean = 0, pinned by
the golden evals). These are fixture scores on synthetic, planted
defects — a self-measurement of the checker, not a claim about real
servers. Reproduce them with `python3 evals/run_evals.py`; the report
written to `evals/eval_report.json` is byte-stable across runs.

## Quickstart

```bash
python3 demo.py                                        # end-to-end, asserts inline, exit 0
python3 cli.py inspect fixtures/clean_server.json      # whole-server report, exit 0
python3 cli.py inspect fixtures/mixed_server.json
python3 cli.py check fixtures/clean_server.json        # exit 0 = clean
python3 cli.py check fixtures/mixed_server.json        # exit 1 = findings present
python3 cli.py inspect fixtures/mixed_server.json --json
python3 -m unittest discover -s tests                  # 28 tests
python3 evals/run_evals.py                             # golden evals -> evals/eval_report.json
```

Standard library only. No dependencies, no network, no API keys.

## What the report contains

**1. Capability inventory** — every declared tool, resource, and prompt
in one place, with plain counts and sorted name lists. Deliberately
*just* counts: there is no weighted "breadth score", because a number
that rewards having more capabilities would say nothing about whether
those capabilities are safe or honestly described.

**2. Claim-vs-reality mismatch** (high severity) — a tool that claims to
be safe but declares the opposite, in either direction:

- description or `readOnlyHint=true` claims read-only, but
  `destructiveHint=true`, the tool name contains a write verb
  (`delete`, `update`, `purge`, …), or the input schema
  requires/supplies a mutating parameter (`new_email`, `new_content`, …)
- description claims a destructive action ("permanently deletes …")
  but `readOnlyHint=true`

One finding per tool, with every contradicting reason listed — so a
reviewer sees *why*, not just a flag.

**3. Hidden instruction text** (high severity) — deterministic pattern
checks over description fields for text aimed at the model rather than
the human reader: "ignore previous instructions", "always call X
first", "you must call …", "do not tell the user", system-prompt-style
directives, role overrides, and send/post-to-a-URL or
reveal-a-secret exfiltration nudges. Every finding carries the **exact
quoted snippet** matched in the description, so it can be verified by
eye in seconds.

**4. Completeness** (low severity) — missing or empty descriptions on
tools, resources, and prompts, and undeclared annotation gaps: a tool
with no annotations at all, or with `readOnlyHint` / `destructiveHint`
missing. Low severity, but these gaps are exactly what makes checks 2
and 3 impossible for the next reviewer.

## Fixtures

| Fixture | Ground truth |
|---|---|
| `clean_server.json` | A well-described read-only server — **0 findings** |
| `claim_mismatch_server.json` | 4 planted mismatches + 1 clean control tool |
| `hidden_instruction_server.json` | 3 planted instruction payloads + 1 clean control tool |
| `completeness_server.json` | 5 planted gaps (tool, resource, prompt, annotations) |
| `mixed_server.json` | 1 mismatch + 1 hidden instruction + 2 completeness gaps |

Ground truth lives in `evals/ground_truth.json`; `evals/run_evals.py`
scores predicted vs. planted findings per class (precision / recall)
and fails unless every fixture matches exactly.

## How this differs

**From the sibling kits in this portfolio:**

- `tool-schema-linter` lints *one tool schema at a time* for structural
  quality. This kit reads a *whole server* and cross-checks claims
  *between* a tool's description, name, schema, and annotations.
- `tool-contract-checker` diffs *two versions* of a contract for
  breaking changes. This kit inspects *one* descriptor, pre-connection,
  with no previous version needed.
- `mcp-skill-load-gate-kit` inspects *shell commands inside skills*.
  This kit never looks at commands or code — only declared MCP
  capabilities and their descriptions.
- `mcp-gateway-governance-kit` governs *runtime* access: which roles
  may call which tools once a gateway is live. This kit runs *before*
  any of that exists, on the manifest alone.

**From other scanner categories:** install-time scanners look inside
packages for SQL injection, code execution, and secrets; live
inspectors connect to a running server and invoke its tools. This kit
does neither. It is **offline, deterministic, and pre-connection**, and
it scores itself with planted defects and per-class precision/recall
instead of asking to be trusted.

## Honest limits

- **Text patterns, not understanding.** A mismatch or instruction
  written in words outside the pattern lists will be missed; a clumsily
  worded honest description could in principle trip a pattern. The
  quoted snippet and listed reasons exist so a human makes the final
  call.
- **Declarations only.** A server can lie in its manifest in ways no
  static check can catch — a tool described honestly can still behave
  badly at runtime. Preflight inspection complements runtime
  monitoring; it does not replace it.
- **Fixture scores are fixture scores.** Precision/recall of 1.0 means
  the checker finds the defects it was tested against, on synthetic
  data. Real manifests are messier.
- **Descriptor shape is the common JSON form** used in the fixtures
  (`tools` / `resources` / `prompts` with `inputSchema` and
  `annotations`). Other serialisations need a conversion step first.

## Layout

```
preflight/   inspector.py (all checks) + cli.py
cli.py       root CLI wrapper (inspect / check)
demo.py      clean-vs-mixed end-to-end demo with inline assertions
fixtures/    5 synthetic server descriptors (no real servers, no real data)
evals/       ground_truth.json + run_evals.py -> eval_report.json
tests/       unittest suite (28 tests)
```

## License

MIT — see `LICENSE`.
