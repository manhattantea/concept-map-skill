"""CLI command handlers (lint, outline, extract, sync, context, brief, queue, scaffold, reset, delete, write)."""

from __future__ import annotations

import argparse
from collections import Counter, deque
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any

from .clean import clean_lesson
from .core import (
    BANNED_BOILERPLATE_HEADINGS,
    EXEMPT_SHARED_HEADINGS,
    H2_RE,
    RULE_HINTS,
    SKILL_ROOT,
    MapData,
    dump_json,
    is_length_issue,
    issue_label,
    issue_rule,
    layout_limits_from,
    load_conventions,
    load_map,
    needs_rewrite,
    normalize_heading,
    ordered_card,
    parse_csv,
    parse_plan_input,
    rule_counts,
    split_strict,
    strip_code_fences,
    teaching_variant_for,
)
from .graph import compute_layers, prerequisite_closure, topo_order
from .layout import (
    allowed_section_bounds,
    inspect_lesson_layout,
    inspect_lesson_plan,
    lesson_body,
    max_visual_titles_for,
    word_budget_for,
)
from .terms import find_term_violations
from .validate import cmd_validate, validate_single_card


def _load_or_fail(map_dir_arg: str) -> tuple[MapData | None, int]:
    mdata = load_map(Path(map_dir_arg).resolve())
    if mdata.errors:
        for e in mdata.errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return None, 1
    return mdata, 0


def _read_text_input(
    file_arg: str | None, use_stdin: bool, flag_name: str
) -> tuple[str | None, int]:
    if file_arg:
        return Path(file_arg).read_text(encoding="utf-8"), 0
    if use_stdin:
        return sys.stdin.read(), 0
    print(f"error: provide {flag_name} <path> or --stdin", file=sys.stderr)
    return None, 2


def cmd_lint(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    resolved = mdata.resolve(args.card)
    if not resolved:
        print(
            f"error: card '{args.card}' not found in {mdata.map_dir}", file=sys.stderr
        )
        return 2
    path, orig_card, is_synth = resolved
    rel = str(path.relative_to(mdata.map_dir))

    if args.plan:
        plan_text, irc = _read_text_input(args.lesson_file, args.stdin, "--lesson-file")
        if plan_text is None:
            return irc
        pinfo = inspect_lesson_plan(orig_card, plan_text, rel, schema)
        eff_errors, eff_warnings = split_strict(
            pinfo["errors"], pinfo["warnings"], args.strict
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "card": args.card,
                        "mode": "plan",
                        "planned_words": pinfo["planned_words"],
                        "word_budget": f"{pinfo['budget'][0]}-{pinfo['budget'][1]}"
                        if pinfo["budget"]
                        else None,
                        "content_h2_count": pinfo["content_h2_count"],
                        "allowed_sections": pinfo["allowed_sections"],
                        "targets": len(pinfo["targets"]),
                        "terms": pinfo["terms"],
                        "roadblocks": len(pinfo["roadblocks"]),
                        "errors": eff_errors,
                        "warnings": eff_warnings,
                        "ok": not eff_errors,
                    },
                    indent=2,
                )
            )
        else:
            b_str = (
                f"{pinfo['budget'][0]}-{pinfo['budget'][1]}w"
                if pinfo["budget"]
                else "n/a"
            )
            s_rng = f"{pinfo['allowed_sections'][0]}..{pinfo['allowed_sections'][1]}"
            print(
                f"lint-plan {args.card}: planned_words={pinfo['planned_words']} (budget {b_str}) | "
                f"content_h2={pinfo['content_h2_count']} (allowed {s_rng}) | "
                f"targets={len(pinfo['targets'])} terms={len(pinfo['terms'])} "
                f"roadblocks={len(pinfo['roadblocks'])} | errors={len(eff_errors)} warnings={len(eff_warnings)}"
            )
            for e in eff_errors:
                print(f"  ERROR: {e}")
            for w in eff_warnings:
                print(f"  {issue_label(w, False)} {w}")
        return 0 if not eff_errors else 1

    candidate = dict(orig_card)
    if args.lesson_file or args.stdin:
        text, irc = _read_text_input(args.lesson_file, args.stdin, "--lesson-file")
        if text is None:
            return irc
        candidate["lesson"] = text.strip()
        if candidate.get("status") == "skeleton":
            candidate["status"] = "generated"
    if args.widgets_file:
        wdata = json.loads(Path(args.widgets_file).read_text(encoding="utf-8"))
        if wdata:
            candidate["widgets"] = wdata
        else:
            candidate.pop("widgets", None)

    candidate = ordered_card(candidate, schema["card_field_order"])
    cards_by_id = mdata.cards_by_id
    cards_by_id[args.card] = candidate
    errors, warnings, _, info = validate_single_card(
        args.card,
        candidate,
        rel,
        is_synth,
        schema,
        mdata.concept_ids,
        mdata.synthesis_ids,
        cards_by_id,
    )
    eff_errors, eff_warnings = split_strict(errors, warnings, args.strict)

    if args.json:
        print(
            json.dumps(
                {
                    "card": args.card,
                    "body_words": info["body_words"] if info else 0,
                    "word_budget": f"{info['budget'][0]}-{info['budget'][1]}"
                    if info and info["budget"]
                    else None,
                    "content_h2_count": info["content_h2_count"] if info else 0,
                    "allowed_sections": info["allowed_sections"] if info else None,
                    "visual_titles": info["visual_titles"] if info else 0,
                    "max_visual_titles": info["max_visual_titles"] if info else 0,
                    "sections": info["sections"] if info else [],
                    "errors": eff_errors,
                    "warnings": eff_warnings,
                    "ok": not eff_errors,
                },
                indent=2,
            )
        )
    else:
        b_str = (
            f"{info['budget'][0]}-{info['budget'][1]}w"
            if info and info["budget"]
            else "n/a"
        )
        w_val = info["body_words"] if info else 0
        s_cnt = info["content_h2_count"] if info else 0
        s_rng = (
            f"{info['allowed_sections'][0]}..{info['allowed_sections'][1]}"
            if info
            else "n/a"
        )
        vt = info["visual_titles"] if info else 0
        vt_max = info["max_visual_titles"] if info else 0
        print(
            f"lint {args.card}: words={w_val} (budget {b_str}) | content_h2={s_cnt} (allowed {s_rng}) | "
            f"visual_titles={vt}/{vt_max} | errors={len(eff_errors)} warnings={len(eff_warnings)}"
        )
        for e in eff_errors:
            print(f"  ERROR: {e}")
        for w in eff_warnings:
            print(f"  {issue_label(w, False)} {w}")
    return 0 if not eff_errors else 1


def cmd_outline(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    if args.card_id:
        resolved = mdata.resolve(args.card_id)
        if not resolved:
            print(
                f"error: card '{args.card_id}' not found in {mdata.map_dir}",
                file=sys.stderr,
            )
            return 2
        path, card, _ = resolved
        lesson = card.get("lesson", "")
        if not lesson.strip():
            print(f"{args.card_id} [{card.get('status')}]: (empty lesson)")
            return 0
        rel = str(path.relative_to(mdata.map_dir))
        wdict = card.get("widgets") if isinstance(card.get("widgets"), dict) else {}
        info = inspect_lesson_layout(card, lesson, wdict, rel, schema)
        if args.json:
            print(json.dumps(info, indent=2))
            return 0
        b_str = f"{info['budget'][0]}-{info['budget'][1]}w" if info["budget"] else "n/a"
        print(
            f"{args.card_id} — {card.get('title')} [{card.get('role')}/{card.get('depth_tier')}, status={card.get('status')}]"
        )
        print(
            f"  body_words={info['body_words']} (budget {b_str}) | content_h2={info['content_h2_count']} "
            f"(allowed {info['allowed_sections'][0]}..{info['allowed_sections'][1]}) | "
            f"visual_titles={info['visual_titles']}/{info['max_visual_titles']}"
        )
        for sec in info["sections"]:
            tag = " [exempt]" if sec["exempt"] else ""
            print(
                f"  ## {sec['title']}{tag} — {sec['words']}w, {sec['paragraphs']} prose para(s)"
            )
            for h3 in sec["h3s"]:
                print(f"    ### {h3['title']} — {h3['words']}w")
        for c in info["callouts"]:
            t_disp = f" {c['title']!r}" if c["title"] else ""
            print(f"  > [!{c['type']}]{t_disp} — {c['words']}w")
        for wid, wt in info["titled_widgets"]:
            print(f"  ::widget[{wid}] title={wt!r}")
        return 0

    all_entries = mdata.all_entries()
    cards_by_id = mdata.cards_by_id
    layers = compute_layers(cards_by_id)
    rows: list[dict[str, Any]] = []
    for stem, path, card, is_synth in all_entries:
        if not card.get("lesson", "").strip():
            continue
        rel = str(path.relative_to(mdata.map_dir))
        errs, warns, _, info = validate_single_card(
            stem,
            card,
            rel,
            is_synth,
            schema,
            mdata.concept_ids,
            mdata.synthesis_ids,
            cards_by_id,
            layers,
        )
        if not info:
            continue
        non_exempt = [s["words"] for s in info["sections"] if not s["exempt"]]
        rows.append(
            {
                "id": stem,
                "words": info["body_words"],
                "budget": f"{info['budget'][0]}-{info['budget'][1]}"
                if info["budget"]
                else "n/a",
                "content_h2": info["content_h2_count"],
                "visual_titles": info["visual_titles"],
                "max_visual_titles": info["max_visual_titles"],
                "min_section_words": min(non_exempt) if non_exempt else 0,
                "errors": len(errs),
                "warnings": len(warns),
            }
        )

    if args.json:
        print(
            json.dumps(
                {"map": str(mdata.map_dir), "populated": len(rows), "cards": rows},
                indent=2,
            )
        )
        return 0
    print(f"outline {mdata.map_dir.name}: populated={len(rows)}/{len(all_entries)}")
    for r in rows[: args.limit]:
        flag = (
            "OK"
            if (r["errors"] == 0 and r["warnings"] == 0)
            else f"err={r['errors']},warn={r['warnings']}"
        )
        print(
            f"  - {r['id']}: words={r['words']} ({r['budget']}) h2={r['content_h2']} "
            f"titles={r['visual_titles']}/{r['max_visual_titles']} min_sec={r['min_section_words']}w [{flag}]"
        )
    if len(rows) > args.limit:
        print(f"  ... ({len(rows) - args.limit} more; pass --limit to expand)")
    return 0


def cmd_extract(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    del schema
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    resolved = mdata.resolve(args.card_id)
    if not resolved:
        print(
            f"error: card '{args.card_id}' not found in {mdata.map_dir}",
            file=sys.stderr,
        )
        return 2
    _, card, _ = resolved
    lesson = card.get("lesson", "")
    out_text = lesson.rstrip() + ("\n" if lesson.strip() else "")

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_text, encoding="utf-8")
        print(
            f"extracted {args.card_id} lesson -> {out_path} ({len(lesson.split())} words)"
        )
    else:
        sys.stdout.write(out_text)

    if args.widgets_out and card.get("widgets"):
        w_path = Path(args.widgets_out)
        w_path.parent.mkdir(parents=True, exist_ok=True)
        w_path.write_text(dump_json(card["widgets"]), encoding="utf-8")
        print(f"extracted {args.card_id} widgets -> {w_path}")
    return 0


def cmd_sync(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    req_order: list[str] = schema["card_field_order"]
    reformatted = 0
    for _, path, card, _ in mdata.all_entries():
        canonical = dump_json(ordered_card(card, req_order))
        if path.read_text(encoding="utf-8") != canonical:
            if not args.dry_run:
                path.write_text(canonical, encoding="utf-8")
            reformatted += 1

    terms_content = "\n".join(sorted(mdata.concepts)) + ("\n" if mdata.concepts else "")
    terms_path = mdata.map_dir / "terms.txt"
    terms_changed = (
        not terms_path.exists()
        or terms_path.read_text(encoding="utf-8") != terms_content
    )
    if terms_changed and not args.dry_run:
        terms_path.write_text(terms_content, encoding="utf-8")

    synth_path = mdata.map_dir / "syntheses.txt"
    synth_changed = False
    if mdata.syntheses:
        synth_content = "\n".join(sorted(mdata.syntheses)) + "\n"
        synth_changed = (
            not synth_path.exists()
            or synth_path.read_text(encoding="utf-8") != synth_content
        )
        if synth_changed and not args.dry_run:
            synth_path.write_text(synth_content, encoding="utf-8")
    elif synth_path.exists():
        synth_changed = True
        if not args.dry_run:
            synth_path.unlink()

    tag = "[dry-run] " if args.dry_run else ""
    print(
        f"{tag}sync {mdata.map_dir.name}: concepts={len(mdata.concepts)} syntheses={len(mdata.syntheses)} "
        f"reformatted={reformatted} terms_updated={terms_changed} syntheses_txt_updated={synth_changed}"
    )
    return 0


def _compact_meta(card: dict[str, Any], kind: str) -> dict[str, Any]:
    return {
        "id": card.get("id"),
        "kind": kind,
        "title": card.get("title"),
        "domain": card.get("domain"),
        "role": card.get("role"),
        "depth_tier": card.get("depth_tier"),
        "status": card.get("status"),
        "foundational": card.get("foundational"),
        "description": card.get("description"),
        "prerequisites": card.get("prerequisites", []),
        "composed_of": card.get("composed_of", []),
        "related": card.get("related", []),
    }


def pick_exemplar(card: dict[str, Any]) -> str:
    bag = " ".join(
        [
            str(card.get("domain", "")),
            " ".join(card.get("tags", [])),
            " ".join(card.get("lesson_tags", [])),
        ]
    ).lower()
    framework_keys = (
        "tensorflow",
        "pytorch",
        "jax",
        "imgui",
        "react",
        "vue",
        "django",
        "flask",
        "framework",
        "library",
        "api",
        "code-snippet",
        "programming",
        "python",
        "rust",
        "javascript",
        "typescript",
    )
    math_keys = (
        "arithmetic",
        "math",
        "algebra",
        "calculus",
        "probability",
        "statistics",
        "geometry",
        "linear-algebra",
        "math-formula",
    )
    if any(k in bag for k in framework_keys):
        name = "framework-placeholder.md"
    elif any(k in bag for k in math_keys):
        name = "math-addition.md"
    else:
        name = "systems-key.md"
    return str(SKILL_ROOT / "references" / "exemplars" / name)


def archive_dir_for(map_dir: Path, card_id: str) -> Path:
    return map_dir / ".archive" / card_id


def archive_card(
    map_dir: Path,
    card_id: str,
    card: dict[str, Any],
    info: dict[str, Any] | None,
    errors: list[str],
    warnings: list[str],
    *,
    dry_run: bool = False,
) -> Path:
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    adir = archive_dir_for(map_dir, card_id)
    out_path = adir / f"{stamp}.json"
    suffix = 1
    while out_path.exists():
        out_path = adir / f"{stamp}-{suffix}.json"
        suffix += 1
    payload: dict[str, Any] = {
        "card_id": card_id,
        "archived_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": card.get("status"),
        "body_words": info["body_words"] if info else 0,
        "word_budget": f"{info['budget'][0]}-{info['budget'][1]}"
        if info and info["budget"]
        else None,
        "content_h2_count": info["content_h2_count"] if info else 0,
        "visual_titles": info["visual_titles"] if info else 0,
        "max_visual_titles": info["max_visual_titles"] if info else 0,
        "errors": list(errors),
        "warnings": list(warnings),
        "rule_counts": rule_counts(list(errors) + list(warnings)),
        "lesson": card.get("lesson", ""),
    }
    if card.get("plan"):
        payload["plan"] = card["plan"]
    if card.get("widgets"):
        payload["widgets"] = card["widgets"]
    if not dry_run:
        adir.mkdir(parents=True, exist_ok=True)
        out_path.write_text(dump_json(payload), encoding="utf-8")
    return out_path


def latest_archive_for(map_dir: Path, card_id: str) -> dict[str, Any] | None:
    adir = archive_dir_for(map_dir, card_id)
    if not adir.is_dir():
        return None
    files = sorted(adir.glob("*.json"))
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _format_prior_attempt(arch: dict[str, Any]) -> list[str]:
    ts = arch.get("archived_at", "unknown")
    words, budget = arch.get("body_words", 0), arch.get("word_budget")
    w_str = f"{words}w/{budget}w" if budget else f"{words}w"
    rc = arch.get("rule_counts") or rule_counts(
        list(arch.get("errors", [])) + list(arch.get("warnings", []))
    )
    lines = [
        f"PRIOR ATTEMPT (archived {ts}, {w_str}, content_h2={arch.get('content_h2_count', 0)}, "
        f"visual_titles={arch.get('visual_titles', 0)}/{arch.get('max_visual_titles', 0)}):"
    ]
    for rid, cnt in rc.items():
        lines.append(
            f"  - {rid} (x{cnt}): {RULE_HINTS.get(rid, 'Fix this rule violation.')}"
        )
    return lines


ROLE_MICRO_SNIPPETS: dict[str, str] = {
    "primitive": (
        "Anti-pattern: lexical policing ('not X, not Y' disclaimers), domain-hopping across 5+ examples, or leaking higher-layer algorithms into a root card. "
        "Gold: give a 1-sentence positive definition first, show the literal native value or a compact 5-10 line language-agnostic interface/loop (for boundary/interface primitives), "
        "mutate one axis at a time on ONE shared example so each boundary violation triggers a concrete bug (not naming advice), and verify with a fresh Debug or Construct-from-spec check."
    ),
    "operation": (
        "Anti-pattern: describing the operation in prose without exact intermediate states. "
        "Gold: step through one minimal cast with single-delta changes, repair 2-3 high-yield traps (including a silent failure if possible), "
        "earn any cost/formula by counting steps, and include a Debug or Invert task when applicable."
    ),
    "representation": (
        "Anti-pattern: listing format fields abstractly without showing raw bytes or layout failure. "
        "Gold: show the exact byte/cell layout side-by-side (valid vs broken), state what convention was chosen vs what physics/parsing forces, "
        "and trace reading/writing one concrete payload."
    ),
    "property": (
        "Anti-pattern: stating the property as a memorized definition. "
        "Gold: test the predicate step-by-step on a holding case and a minimally different near-miss failing case (flipping one condition), "
        "then use the property as a diagnostic shortcut in Transfer."
    ),
    "constraint": (
        "Anti-pattern: asserting a rule 'by faith' without showing what breaks if violated. "
        "Gold: feed a concrete violating input on the shared example, show the exact corruption or wrong output, enforce the minimal check, "
        "and note the observable diagnostic symptom in the wild."
    ),
    "composite": (
        "Anti-pattern: treating child components as black boxes or surveying parts without assembly. "
        "Gold: name the exact seam/interface where Component A's output feeds Component B's input, run attempt -> real-scale failure -> minimal patch in prose, "
        "derive key bounds from the cast, and include a minimal Construct-from-spec or Debug task in Transfer."
    ),
}

DEPTH_SCAFFOLDING_HINTS: dict[str, str] = {
    "primer": "Higher guidance: show explicit line-by-line intermediate states on a single-axis cast; Forward + Debug (or two varied Forward) transfer suffices; skip forced reverse-engineering/construction if low-effort.",
    "working": "Medium guidance: trace the novel mechanism in full while compressing elementary prerequisite arithmetic; include at least one applicable non-forward transfer task (Debug, Invert, or Construct-from-spec).",
    "comprehensive": "Low redundant guidance: lead directly with constraints, invariants, and multi-factor trade-offs; emphasize boundary analysis, inversion, and minimal construction over repeating prerequisite steps.",
}

PROBLEM_STYLES: dict[str, str] = {
    "drill-set": (
        "Numbered progressive computation/variation set (3-5 items, e.g., '1. Given x = 100, y = 200, solve for...'): "
        "progress along one axis per item (warm-up -> surface/unit shift -> single-axis twist -> boundary or inverse solve). "
        "Keep every item concrete and solvable on paper."
    ),
    "faded-steps": (
        "Numbered faded worked-example chain (2-3 items): "
        "(1) a worked multi-step derivation with 1 load-bearing expression replaced by `___`, "
        "(2) a second item with 2 blanks removed, and (3) a cold clone with fresh numbers."
    ),
    "debug-trace": (
        "Numbered diagnostic triage / 'spot the first bad line' set (2-3 items): "
        "give a 4-6 line calculation, field/telemetry log, or execution trace that yields a plausible-looking wrong result; "
        "ask the learner to pinpoint the bad line or root cause, name the violated invariant or cheapest discriminating check, and state the minimal fix."
    ),
    "trade-study": (
        "Numbered constraint trade-study & Fermi sanity set (2-3 items): "
        "start from a concrete baseline spec, tighten one real-world constraint (ask which coupled variable moves, why, and where the feasibility cliff sits), "
        "and include one order-of-magnitude sanity check proving or refuting a reported claim with explicit units."
    ),
    "counterexample": (
        "Numbered break-the-rule & construct-from-spec set (2-3 items): "
        "give an over-broad claim and ask for the smallest concrete counterexample plus the missing qualifier, "
        "then give a target outcome with 2-3 hard constraints and ask the learner to construct one minimal valid instance."
    ),
}

VALID_PROBLEM_STYLES = frozenset({"none", "auto", *PROBLEM_STYLES.keys()})


def auto_problem_style_for(card: dict[str, Any]) -> str:
    """Pick one fitting in-lesson problem style from card role, domain, and lesson_tags."""
    role = str(card.get("role", ""))
    bag = " ".join(
        [
            str(card.get("domain", "")),
            " ".join(card.get("tags", [])),
            " ".join(card.get("lesson_tags", [])),
        ]
    ).lower()
    if role in ("property", "constraint"):
        return "counterexample"
    if any(
        k in bag
        for k in (
            "math",
            "arithmetic",
            "algebra",
            "calculus",
            "probability",
            "statistics",
            "linear-algebra",
            "math-formula",
        )
    ):
        return "drill-set" if role in ("primitive", "operation") else "faded-steps"
    if role in ("composite", "representation"):
        return (
            "trade-study"
            if any(
                k in bag
                for k in (
                    "rocket",
                    "propulsion",
                    "aerospace",
                    "agriculture",
                    "agronomy",
                    "irrigation",
                    "soil",
                    "energy",
                    "economics",
                )
            )
            else "debug-trace"
        )
    return "drill-set"


def resolve_problem_styles(
    cli_value: str | None,
    card: dict[str, Any],
    conventions: dict[str, Any] | None,
) -> tuple[list[str], str | None]:
    """Resolve active in-lesson problem styles (CLI flag > conventions.json > none)."""
    raw: Any = cli_value
    if raw is None and isinstance(conventions, dict):
        raw = conventions.get("problem_style")
    if raw is None:
        return [], None
    if isinstance(raw, list):
        tokens = [str(x).strip().lower() for x in raw if str(x).strip()]
    else:
        tokens = [tok.strip().lower() for tok in str(raw).split(",") if tok.strip()]
    if not tokens:
        return [], None
    invalid = [t for t in tokens if t not in VALID_PROBLEM_STYLES]
    if invalid:
        allowed = ", ".join(sorted(VALID_PROBLEM_STYLES))
        return (
            [],
            f"unknown problem style(s): {', '.join(invalid)} (choose from: {allowed})",
        )
    if "none" in tokens:
        if len(tokens) > 1:
            return [], "'none' cannot be combined with other problem styles"
        return [], None
    resolved: list[str] = []
    for tok in tokens:
        style = auto_problem_style_for(card) if tok == "auto" else tok
        if style not in resolved:
            resolved.append(style)
    return resolved[:2], None


def build_context_payload(
    map_dir: Path, card_id: str, depth: int, schema: dict[str, Any]
) -> tuple[dict[str, Any] | None, int]:
    mdata = load_map(map_dir)
    if mdata.errors:
        for e in mdata.errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return None, 1
    resolved = mdata.resolve(card_id)
    if not resolved:
        print(f"error: card '{card_id}' not found in {map_dir}", file=sys.stderr)
        return None, 2
    _, target, is_synth = resolved
    target_kind = "synthesis" if is_synth else "concept"

    cards_only = mdata.cards_by_id
    layers = compute_layers(cards_only)
    ancestor_ids = prerequisite_closure(card_id, cards_only)

    neighbors: dict[str, dict[str, Any]] = {}
    unmaterialized: set[str] = set()
    frontier = deque([(card_id, 0)])
    seen = {card_id}
    while frontier:
        cur_id, d = frontier.popleft()
        if d >= depth:
            continue
        cur = cards_only[cur_id]
        for ref in [
            *cur.get("prerequisites", []),
            *cur.get("composed_of", []),
            *cur.get("related", []),
        ]:
            if ref in seen:
                continue
            seen.add(ref)
            if ref in cards_only:
                n_kind = "synthesis" if ref in mdata.syntheses else "concept"
                meta = _compact_meta(cards_only[ref], n_kind)
                meta["defined_prior"] = ref in ancestor_ids
                meta["layer"] = layers.get(ref, 0)
                neighbors[ref] = meta
                frontier.append((ref, d + 1))
            elif ref in cur.get("prerequisites", []):
                unmaterialized.add(ref)

    prior_terms = [
        {
            "id": pid,
            "title": cards_only[pid].get("title"),
            "description": cards_only[pid].get("description"),
        }
        for pid in topo_order(cards_only, ancestor_ids)
        if pid in cards_only
    ]
    violations_now = find_term_violations(target, cards_only, layers=layers)

    limits = layout_limits_from(schema)
    budget = word_budget_for(target, schema)
    if budget:
        lo_s, _ = allowed_section_bounds(budget[0], limits)
        _, hi_s = allowed_section_bounds(budget[1], limits)
        sec_hint = f"{lo_s}-{hi_s}" if lo_s != hi_s else f"{lo_s}"
        vt_lo, vt_hi = (
            max_visual_titles_for(budget[0], limits),
            max_visual_titles_for(budget[1], limits),
        )
        vt_hint = f"{vt_lo}-{vt_hi}" if vt_lo != vt_hi else f"{vt_lo}"
    else:
        sec_hint, vt_hint = "2-5", "3-12"

    arch = latest_archive_for(map_dir, card_id)
    prior_summary = None
    if arch:
        prior_summary = {
            "archived_at": arch.get("archived_at"),
            "body_words": arch.get("body_words", 0),
            "word_budget": arch.get("word_budget"),
            "content_h2_count": arch.get("content_h2_count", 0),
            "visual_titles": arch.get("visual_titles", 0),
            "max_visual_titles": arch.get("max_visual_titles", 0),
            "rule_counts": arch.get("rule_counts")
            or rule_counts(
                list(arch.get("errors", [])) + list(arch.get("warnings", []))
            ),
        }

    conventions = load_conventions(map_dir)
    cur_layer = layers.get(card_id, 0)
    direct_prereqs = [
        {
            "id": pid,
            "title": cards_only[pid].get("title"),
            "description": cards_only[pid].get("description"),
        }
        for pid in target.get("prerequisites", [])
        if pid in cards_only
    ]
    direct_dependents = sorted(
        cid for cid, c in cards_only.items() if card_id in c.get("prerequisites", [])
    )
    defer_ids = list(dict.fromkeys([*target.get("related", []), *direct_dependents]))
    defers_to = [
        {
            "id": did,
            "title": cards_only[did].get("title"),
            "description": cards_only[did].get("description"),
            "layer": layers.get(did, 0),
        }
        for did in defer_ids
        if did in cards_only
        and did not in ancestor_ids
        and did != card_id
        and layers.get(did, 0) <= cur_layer
        and card_id not in prerequisite_closure(did, cards_only)
    ]
    risk_terms: list[dict[str, Any]] = []
    for cid_other, c_other in sorted(cards_only.items()):
        if cid_other == card_id or cid_other in ancestor_ids:
            continue
        other_layer = layers.get(cid_other, 0)
        is_direct = cid_other in defer_ids
        is_banned = other_layer > cur_layer or (
            card_id in prerequisite_closure(cid_other, cards_only)
        )
        title_str = str(c_other.get("title") or "").strip()
        is_single_word = len(title_str.split()) == 1
        if is_direct:
            priority = 0
        elif is_banned and is_single_word:
            priority = 1
        elif not is_banned and is_single_word:
            priority = 2
        elif not is_banned:
            priority = 3
        else:
            continue
        risk_terms.append(
            {
                "id": cid_other,
                "title": title_str,
                "kind": "BANNED" if is_banned else "GLOSS",
                "priority": priority,
            }
        )
    risk_terms.sort(key=lambda r: (r["priority"], r["kind"], str(r["id"])))
    top_risk_terms = [
        {"id": r["id"], "title": r["title"], "kind": r["kind"]} for r in risk_terms[:16]
    ]

    return {
        "target": {
            **{k: target.get(k) for k in schema["card_field_order"] if k != "lesson"},
            "kind": target_kind,
            "layer": cur_layer,
            "lesson_words": len(lesson_body(target.get("lesson", "")).split())
            if target.get("lesson")
            else 0,
            "word_budget": f"{budget[0]}-{budget[1]}" if budget else None,
            "content_h2_range": sec_hint,
            "max_visual_titles_range": vt_hint,
            "failure_driven": "failure-driven" in target.get("lesson_tags", []),
            "interactive_quiz": "interactive-quiz" in target.get("lesson_tags", []),
            "exemplar": pick_exemplar(target),
        },
        "conventions": conventions,
        "ownership": {
            "owns": f"{card_id}: {target.get('description')}",
            "prereqs_cover": direct_prereqs,
            "defers_to": defers_to[:8],
        },
        "risk_terms": top_risk_terms,
        "neighbors": neighbors,
        "defined_prior_terms": prior_terms,
        "term_violations_in_current_card": violations_now,
        "unmaterialized_prerequisites": sorted(unmaterialized),
        "prior_attempt": prior_summary,
    }, 0


def format_context_lines(payload: dict[str, Any]) -> list[str]:
    t = payload["target"]
    is_fd = bool(t.get("failure_driven"))
    arc_line = (
        "  arc (failure-driven): High-level overview (plain definition, 2-3 moving parts, zero symbol soup, shared example; stop before worked attempts) -> Gradual Work (1-2 standalone sections: reasonable attempt -> real-scale failure -> minimal patch -> why each piece exists) -> Generalize (formal rule, symbol table, boundary flip) -> Transfer (2 unspoiled checks + non-case + recap + 3 self-checks) -> ## References"
        if is_fd
        else "  arc: High-level overview (plain definition, 2-3 moving parts, zero symbol soup, shared example) -> Gradual Work (complete worked trace introducing 2-3 numbers/symbols at a time + 2-3 mistakes/edge cases) -> Generalize (formal rule, symbol table, boundary flip) -> Transfer (2 unspoiled checks + non-case + recap + 3 self-checks) -> ## References"
    )
    lines = [
        f"TARGET [{t['kind']}, L{t['layer']}]: {t['id']} — {t['title']}",
        f"  domain={t['domain']} role={t['role']} tier={t['depth_tier']} "
        f"status={t['status']} foundational={t['foundational']} budget={t['word_budget']}w "
        f"content_h2={t['content_h2_range']} max_titles={t['max_visual_titles_range']} "
        f"failure_driven={is_fd} quiz={t['interactive_quiz']}",
        f"  description: {t['description']}",
        f"  tags: {', '.join(t['tags'])}",
        f"  lesson_tags: {', '.join(t['lesson_tags'])}",
        f"  prerequisites: {', '.join(t['prerequisites']) or '(none)'}",
        f"  composed_of: {', '.join(t['composed_of']) or '(none)'}",
        f"  related: {', '.join(t['related']) or '(none)'}",
        "  term_rule: higher-layer and dependent map terms are HARD-BANNED (no gloss loophole); same/lower-layer out-of-closure terms require an explicit gloss ('term (plain meaning)') or must be avoided.",
        arc_line,
    ]
    prior_terms = payload.get("defined_prior_terms") or []
    if prior_terms:
        lines.append(
            "DEFINED PRIOR TERMS (already defined in prerequisites; safe to use):"
        )
        for pt in prior_terms:
            lines.append(f"  - {pt['id']}: {pt['title']} — {pt['description']}")
    else:
        lines.append(
            "DEFINED PRIOR TERMS: (none — use only neutral everyday language; higher-layer map terms are banned)"
        )

    if violations := payload.get("term_violations_in_current_card"):
        lines.append("TERM VIOLATIONS IN CURRENT CARD:")
        for hit in violations:
            tag = (
                "BANNED higher-layer"
                if hit["kind"] == "banned"
                else "UNDEFINED sibling"
            )
            lines.append(
                f"  - [{tag}] {hit['term']} (card {hit['card_id']}, L{hit['term_layer']}, {hit['where']})"
            )
    if payload["unmaterialized_prerequisites"]:
        lines.append(
            f"  unmaterialized_prereqs: {', '.join(payload['unmaterialized_prerequisites'])}"
        )
    if payload.get("conventions"):
        lines.append(
            "MAP CONVENTIONS (shared spine from conventions.json; align notation/units/fixtures):"
        )
        for ck, cv in payload["conventions"].items():
            val_str = (
                json.dumps(cv, ensure_ascii=False)
                if isinstance(cv, (dict, list))
                else str(cv)
            )
            lines.append(f"  - {ck}: {val_str}")
    if own := payload.get("ownership"):
        lines.append(
            "OWNERSHIP BOUNDARIES (keep self-contained, avoid duplicating neighbor lessons):"
        )
        lines.append(f"  - You own: {own['owns']}")
        if own.get("prereqs_cover"):
            p_list = ", ".join(p["id"] for p in own["prereqs_cover"])
            lines.append(
                f"  - Already covered by prerequisites (ground briefly, link [[id]], do not re-derive): {p_list}"
            )
        if own.get("defers_to"):
            d_list = ", ".join(d["id"] for d in own["defers_to"])
            lines.append(
                f"  - Deferred to related/dependents (1-sentence contrast only, do not teach): {d_list}"
            )
    if rterms := payload.get("risk_terms"):
        formatted_risk = ", ".join(f"{r['title']} [{r['kind']}]" for r in rterms)
        lines.append(
            f"HIGH-RISK TERMS (never use BANNED; gloss or avoid GLOSS): {formatted_risk}"
        )
    if payload["neighbors"]:
        lines.append(
            "NEIGHBORS (metadata only; defined_prior marks usable background):"
        )
        for nid, nm in sorted(payload["neighbors"].items()):
            if nm.get("defined_prior"):
                flag = "PRIOR — safe to use"
            elif nm.get("layer", 0) > t["layer"]:
                flag = f"BANNED (L{nm.get('layer', 0)} > L{t['layer']}) — do not use"
            else:
                flag = "NOT PRIOR — gloss explicitly or avoid"
            lines.append(
                f"  - {nid} [{nm['role']}, {nm['status']}; {flag}]: {nm['description']}"
            )
    if payload.get("prior_attempt"):
        lines.extend(_format_prior_attempt(payload["prior_attempt"]))
    return lines


def cmd_context(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    payload, rc = build_context_payload(
        Path(args.map_dir).resolve(), args.card_id, args.depth, schema
    )
    if rc != 0 or payload is None:
        return rc
    if args.format == "json":
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print("\n".join(format_context_lines(payload)))
    return 0


def cmd_brief(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    payload, rc = build_context_payload(map_dir, args.card_id, args.depth, schema)
    if rc != 0 or payload is None:
        return rc
    t = payload["target"]
    cid, exemplar = t["id"], t["exemplar"]
    is_fd = bool(t.get("failure_driven"))
    synth_flag = " --synthesis" if t["kind"] == "synthesis" else ""
    mode = getattr(args, "mode", "standard") or "standard"

    if mode == "repair":
        raw_errors = ""
        if getattr(args, "errors_file", None):
            raw_errors = Path(args.errors_file).read_text(encoding="utf-8").strip()
        elif getattr(args, "errors", None):
            raw_errors = str(args.errors).strip()
        error_lines = [ln.strip() for ln in raw_errors.splitlines() if ln.strip()]
        seen_rules: list[str] = []
        for ln in error_lines:
            rid, _ = issue_rule(ln)
            if rid != "schema" and rid not in seen_rules:
                seen_rules.append(rid)
        lines = [
            f"# Repair Brief: {cid} ({map_dir.name})",
            "",
            *format_context_lines(payload),
            "",
            "FAILURES TO FIX:",
            *(
                [f"- {ln}" for ln in error_lines]
                if error_lines
                else ["- (See errors passed by coordinator.)"]
            ),
            "",
        ]
        if seen_rules:
            lines.append("RULE HINTS:")
            for rid in seen_rules:
                if hint := RULE_HINTS.get(rid):
                    lines.append(f"- {rid}: {hint}")
            lines.append("")
        lines.extend(
            [
                "REPAIR RULES:",
                "- Make ONLY targeted edits (`edit_file`) to fix the listed failures; NEVER rewrite the entire lesson with `write_file`.",
                "- Do NOT manually hunt em/en dashes, plain-number backticks, filler widget lead-ins, or >75-word paragraph splits — deterministic code (`cmap.py clean` / `write` / `batch-write`) fixes those automatically.",
                "- Focus exclusively on semantic/structural fixes: banned/undefined terms, heading length/overlap, section word floors, missing `## References`, visible code state, or widget schema mismatches.",
                "- After applying 1-2 surgical edits, re-check once if needed and finish immediately.",
            ]
        )
        print("\n".join(lines))
        return 0

    work_rule = (
        "- SELF-CONTAINED SECTIONS & FAILURE-DRIVEN Work: stop Section 1 after declaring the concrete domain surface, ingredients, and shared example (no half-started worked example or cliffhanger hand-off). Every ## section must open on its own feet (never 'Now insert the remaining...' or 'Continuing from above...'). Inside 1-2 standalone Work sections, run the complete arc: reasonable first attempt working on a small case -> push under real pressure until it breaks causally -> apply the smallest repair -> state naturally in prose why each piece exists and what breaks without it. Never use 'Stage N' headings, repeated '*Why needed:*' labels, or bulleted '**Term** — ...' dumps."
        if is_fd
        else "- SELF-CONTAINED SECTIONS & Work: stop Section 1 after declaring the concrete domain surface, ingredients, and shared example. Every ## section must open on its own feet (never as a continuation of the previous section). Work walks through one complete worked trace on the shared example in flowing prose with exact intermediate values and 2-3 realistic mistakes or edge cases, flagged and repaired immediately."
    )
    variant_name = teaching_variant_for(t)
    role_snippet = ROLE_MICRO_SNIPPETS.get(str(t.get("role")), "")
    tier_hint = DEPTH_SCAFFOLDING_HINTS.get(str(t.get("depth_tier")), "")
    problem_styles, ps_err = resolve_problem_styles(
        getattr(args, "problem_style", None), t, payload.get("conventions")
    )
    if ps_err:
        print(f"error: {ps_err}", file=sys.stderr)
        return 2
    problem_rules: list[str] = []
    if problem_styles:
        style_desc = " ".join(f"[{s}] {PROBLEM_STYLES[s]}" for s in problem_styles)
        answer_rule = (
            "Because `interactive-quiz` is ON, include a single `> [!SOLUTION]` callout (>=40w) right after the numbered set with concise step-by-step answers."
            if t.get("interactive_quiz")
            else "Because `interactive-quiz` is OFF, do NOT emit `> [!SOLUTION]`; instead follow the numbered set with 1-2 short plain-prose verification hints (expected unit, sanity bound, or intermediate checkpoint) without spoiling the final answer."
        )
        problem_rules.append(
            f"- IN-LESSON PROBLEM SET ({', '.join(problem_styles)}): inside the final Transfer `##` section (do NOT add an extra `##` heading), include a concrete numbered problem list (`1. ...`, `2. ...`, `3. ...`) following: {style_desc} "
            "Originality & verification: if drawing on a textbook or open source (e.g., OpenStax, NASA NTRS, USDA/FAO), extract only the structural skeleton and instantiate with fresh numbers, wording, and setting (cite the source in `## References`); verify all numeric answers and unit conversions exactly. "
            + answer_rule
        )
    rules_block = [
        "WRITING RULES (do not load SKILL.md or /personal-prose):",
        f"- MULTILINE IN-JSON PLAN (`<slug>.plan.txt`, variant `{variant_name}`): first write a compact plain-text plan to `<slug>.plan.txt` (auto-parsed into a multiline JSON object in `'plan'`, NO Python files) with 4 parts: `terms:` (3-5 active terms), `prereqs_reused:` (`<id> (4-8 word plain-English refresher, zero formulas)`, or `none` — every declared prerequisite MUST be actively reused in Section 2), `step2_new_symbols:` (at most 3 new symbols/variables introduced in Section 2, or `none`), and 4 numbered lines naming your ACTUAL `##` headings (`1. <Heading <=8w> -> <single goal>`). Do NOT write an `avoid:` euphemism list; rely on `HIGH-RISK TERMS` and `defers_to` above to prevent spoilers.",
        "- HUMAN WORKING-MEMORY BUDGET & GRADUAL FLOW: a reader holds only 3-5 active items at once. Section 1 MUST be a calm high-level overview (plain definition, why it matters, <=3-4 moving parts in everyday English, ZERO variables like `n`/`n+1`/`x` or symbol dumps). Section 2 introduces ONLY the <=3 new symbols listed in `step2_new_symbols` (normal compact equation syntax is fine for those <=3 symbols) while actively reusing every declared prerequisite with a 4-8 word plain-English refresher (no formulas inside refreshers).",
        "- ZERO META-JARGON & ZERO ORPHANS: never write internal jargon ('running cast', 'native practitioner surface', 'Bianshi', 'pudian', 'yiti duojie', '<~>') in prose. Every defined term must be processed in at least one concrete step; never print inline answers inside Transfer prompts; never leave thinking-out-loud corrections ('...? No, ...').",
        f"- DYNAMIC APPLICABILITY & SCAFFOLDING ({t['role']}/{t['depth_tier']}, foundational={t['foundational']}): {tier_hint} Apply only techniques that genuinely fit; never force fake failures onto atomic primitives.",
        *([f"- ROLE PATTERN ({t['role']}): {role_snippet}"] if role_snippet else []),
        "- MINIMAL SHARED EXAMPLE & SELF-CONTAINED SECTIONS: declare one small concrete example in Section 1 (binding to conventions.json when present) and reuse it across every section, mutating one axis per twist. Every `##` section opens on its own feet. Show explicit intermediate steps with zero unshown leaps (e.g. `a.append(b) -> a == [1, 2, [3]]`; `258 = 0x0102 -> big-endian, increasing addresses [0x01, 0x02]`; `sqrt(12) = sqrt(4) * sqrt(3) [product rule for nonnegative factors] = 2 * sqrt(3)`).",
        work_rule,
        "- FORMALIZE, COMPARE & CHECK: in Work, include a 1-sentence predict-before-reveal prompt before pivotal failures and fix 2-3 realistic bugs/edge cases (on `comparison` cards, solve the same input two ways + 2-line crossover rule). In Generalize, bridge numbers to formulas with a `Symbol | Meaning | Value in example` table, pair one invariant-preserving change with one single-condition failure, and note the live diagnostic symptom. In Transfer, give 2 unspoiled tasks (at least one non-forward Debug/Invert/Construct task), 1 look-alike non-case (non-BANNED [[related]]), a short full-sentence recap (NO condensed A -> B -> C arrow chains), and 3 checkable self-verification bullets.",
        *problem_rules,
        "- LAYOUT & ERGONOMICS: start at Section 1 `## <Heading>` and end with `## References` (verified URLs, canonical textbook chapters reinterpreted, or neutral lookup keywords). Headings <=8 words, no `: ` or ` -- ` double titles, no card-title echoes, <60% stem overlap; >=140w (>=110w on short foundational cards) and >=2 prose paragraphs per content `##`. Short paragraphs (1-3 sentences, <=75w), zero em/en dashes, backticks only for real code/identifiers, 0-2 sparse callouts (>=40w), no standalone bold-only lines. Deliver every tag in `lesson_tags`.",
        '- WIDGETS (optional): widgets.json MUST be a JSON object keyed by widget id (`{"<id>": {"type": "diagram", ...}}`), matching `::widget[<id>]` in the lesson; diagram edges need 1-3 word causal labels; stepper steps must change visible state with `<=35w` notes and zero filler lead-ins.',
        "- Term grounding (strict): `[BANNED]` higher-layer terms are forbidden even with a gloss (including verb forms like 'returns' or 'state' if `return`/`state` is listed). Non-prerequisite same/lower-layer terms must be glossed (`term (two-or-more-word meaning)`) or replaced with everyday words. Link only declared prerequisites, related ids, or existing cards via `[[card-id]]`.",
    ]

    if mode == "draft":
        lines = [
            f"# Wave-1 Single-Shot Draft Brief: {cid} ({map_dir.name})",
            "",
            *format_context_lines(payload),
            "",
            *rules_block,
            "",
            "SHAPE EXAMPLE (match this compact rhythm; start directly at Section 1):",
            "  ## <Specific Action Heading <=8w>",
            "  **Definition verdict first** in 1-3 short sentences naming what it is, where it lives, and what it answers.",
            "  Concrete domain surface (hex/table/code with `# state == ...` comments) and one minimal shared example.",
            "  - **Parallel item:** short plain-language point.",
            "  ## References",
            "  - Author (Year). *Canonical Textbook Title*, Chapter X, Section Y. (reinterpreted, not copied verbatim)",
            "  - Primary Source (Year). *Title.* https://example.org/spec (or neutral lookup keywords)",
            "",
            "WORKFLOW (SINGLE-SHOT — NO PLAN LINT, NO READ LOOP, NO LINT LOOP):",
            "1. Do NOT read extra files or run shell commands.",
            "2. Write TWO files to the target drafts directory: `<slug>.plan.txt` (compact 7-10 line plain-text plan with `terms:`, `prereqs_reused:`, `step2_new_symbols:`, and 4-step flow; stored directly in the card JSON `'plan'` field) and `<slug>.md` (clean reader-facing lesson, plus optional `<slug>.widgets.json` if you embed ::widget[<id>]).",
            "3. Stop immediately and return the output path(s). Deterministic code will clean mechanical formatting and run batch strict validation; only failing cards enter Wave-2 surgical repair.",
        ]
    else:
        lines = [
            f"# Writer Brief: {cid} ({map_dir.name})",
            "",
            *format_context_lines(payload),
            "",
            f"EXEMPLAR (optional reference for rhythm): {exemplar}",
            "",
            *rules_block,
            "",
            "WORKFLOW:",
            "1. Optional pre-check (skip on straightforward cards; useful on retries/complex cards): pipe a short plan with '- ## <Heading> (~<words>w)' section lines to:",
            f"   python3 scripts/cmap.py lint {args.map_dir} --card {cid} --plan --stdin --strict",
            "2. Write the lesson Markdown once to a temporary file and commit it through the auto-cleaning validator:",
            f"   python3 scripts/cmap.py write {args.map_dir} {cid}{synth_flag} --lesson-file <tmp.md> --strict",
            "3. If `write` reports a remaining structural or term error, patch ONLY the failing lines with `edit_file` (never rewrite the full file) and re-run `write`.",
            "4. Reply with one line: card id, body word count, and any REVIEW/WARN lines.",
        ]
    print("\n".join(lines))
    return 0


def cmd_queue(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    cards = mdata.cards_by_id
    paths = {k: p for k, p, _, _ in mdata.all_entries()}
    statuses = Counter(c.get("status") for c in cards.values())
    unmaterialized = Counter(
        p for c in cards.values() for p in c.get("prerequisites", []) if p not in cards
    )

    if args.mode == "unmaterialized":
        print(
            f"queue {mdata.map_dir.name}: unmaterialized prerequisites = {len(unmaterialized)}"
        )
        for pid, cnt in unmaterialized.most_common(args.limit):
            print(f"  {pid} (referenced by {cnt} card(s))")
        return 0

    subset: set[str] | None = None
    if args.target:
        if args.target not in cards:
            print(
                f"error: target '{args.target}' not found in {mdata.map_dir}",
                file=sys.stderr,
            )
            return 2
        subset = {args.target} | (prerequisite_closure(args.target, cards) & set(cards))

    ordered = topo_order(cards, subset)
    layers = compute_layers(cards)
    selected: list[str] = []
    layout_counts: dict[str, tuple[int, int]] = {}
    rule_hist: Counter[str] = Counter()
    review_only_count = 0

    for cid in ordered:
        c = cards[cid]
        if args.mode == "skeleton" and c.get("status") == "skeleton":
            selected.append(cid)
        elif args.mode == "under-budget" and c.get("status") == "generated":
            b = word_budget_for(c, schema)
            if b and len(lesson_body(c.get("lesson", "")).split()) < b[0]:
                selected.append(cid)
        elif args.mode in ("layout", "review") and c.get("status") in (
            "generated",
            "edited",
        ):
            rel = str(paths[cid].relative_to(mdata.map_dir))
            c_err, c_warn, _, _ = validate_single_card(
                cid,
                c,
                rel,
                cid in mdata.synthesis_ids,
                schema,
                mdata.concept_ids,
                mdata.synthesis_ids,
                cards,
                layers,
            )
            if args.mode == "layout":
                if needs_rewrite(c_err, c_warn):
                    selected.append(cid)
                    layout_counts[cid] = (len(c_err), len(c_warn))
                    for msg in c_err + c_warn:
                        rule_hist[issue_rule(msg)[0]] += 1
                elif any(is_length_issue(w) for w in c_warn):
                    review_only_count += 1
            elif not needs_rewrite(c_err, c_warn) and any(
                is_length_issue(w) for w in c_warn
            ):
                selected.append(cid)
                layout_counts[cid] = (0, len(c_warn))
                for msg in c_warn:
                    rule_hist[issue_rule(msg)[0]] += 1
        elif args.mode == "all":
            selected.append(cid)

    print(
        f"queue {mdata.map_dir.name}: concepts={len(mdata.concepts)} syntheses={len(mdata.syntheses)} "
        f"statuses={dict(statuses)} unmaterialized_prereqs={len(unmaterialized)}"
    )
    if args.by_rule:
        print(f"rule breakdown ({args.mode}, {len(selected)} matching card(s)):")
        for rid, cnt in rule_hist.most_common():
            print(f"  {cnt:4d}  {rid:<24s} {RULE_HINTS.get(rid, '')}")
        if review_only_count:
            print(
                f"  (plus {review_only_count} length-only review card(s); run --mode review to list)"
            )
        return 0

    print(f"matching ({args.mode}, bottom-up topological order): {len(selected)}")
    for cid in selected[: args.limit]:
        c = cards[cid]
        kind = "synthesis" if cid in mdata.syntheses else "concept"
        b = word_budget_for(c, schema)
        extra = ""
        if c.get("status") in ("generated", "edited"):
            w = len(lesson_body(c.get("lesson", "")).split())
            extra = f" words={w}/{b[0]}-{b[1]}" if b else f" words={w}"
        if cid in layout_counts:
            ec, wc = layout_counts[cid]
            extra += f" err={ec} warn={wc}"
        print(
            f"  - {cid} [{kind}, L{layers.get(cid, 0)}, {c.get('role')}, {c.get('status')}{extra}]"
        )
    if len(selected) > args.limit:
        print(f"  ... ({len(selected) - args.limit} more)")
    if review_only_count:
        print(
            f"length-only review candidates: {review_only_count} (run --mode review to inspect)"
        )
    return 0


def build_skeleton_card_dict(
    card_id: str,
    title: str,
    domain: str,
    description: str,
    role: str,
    tier: str,
    tags: list[str],
    lesson_tags: list[str],
    prereqs: list[str],
    composed_of: list[str],
    related: list[str],
    out_of_scope: bool,
    synthesis: bool,
    interactive_quiz: bool,
    schema: dict[str, Any],
) -> dict[str, Any]:
    merged_prereqs = list(dict.fromkeys([*prereqs, *composed_of]))
    merged_tags = (
        ["synthesis", *tags] if (synthesis and "synthesis" not in tags) else list(tags)
    )
    resolved_role = "composite" if (synthesis and not role) else (role or "primitive")
    if lesson_tags:
        merged_ltags = list(lesson_tags)
    else:
        merged_ltags = ["mental-model", "worked-example"]
        if synthesis or resolved_role in ("composite", "representation", "constraint"):
            merged_ltags.append("failure-driven")
    if interactive_quiz and "interactive-quiz" not in merged_ltags:
        merged_ltags.append("interactive-quiz")
    return ordered_card(
        {
            "id": card_id,
            "title": title,
            "domain": domain,
            "description": description,
            "role": resolved_role,
            "depth_tier": tier,
            "in_scope": not out_of_scope,
            "foundational": len(merged_prereqs) == 0,
            "status": "skeleton",
            "tags": merged_tags,
            "lesson_tags": merged_ltags,
            "prerequisites": merged_prereqs,
            "composed_of": list(composed_of),
            "related": list(related),
            "lesson": "",
        },
        schema["card_field_order"],
    )


def cmd_scaffold(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    out_dir = map_dir / ("syntheses" if args.synthesis else "concepts")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{args.card_id}.json"
    if out_path.exists() and not args.force:
        print(
            f"error: {out_path} already exists (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 1

    ordered = build_skeleton_card_dict(
        args.card_id,
        args.title,
        args.domain,
        args.description,
        args.role,
        args.tier,
        parse_csv(args.tags),
        parse_csv(args.lesson_tags),
        parse_csv(args.prereqs),
        parse_csv(args.composed_of),
        parse_csv(args.related),
        args.out_of_scope,
        args.synthesis,
        False,
        schema,
    )
    out_path.write_text(dump_json(ordered), encoding="utf-8")
    cmd_sync(argparse.Namespace(map_dir=str(map_dir), dry_run=False), schema)
    return cmd_validate(
        argparse.Namespace(
            map_dir=str(map_dir),
            card=args.card_id,
            strict=False,
            json=False,
            max_issues=20,
        ),
        schema,
    )


def parse_batch_records(raw_text: str, fmt: str) -> list[dict[str, Any]]:
    stripped = raw_text.strip()
    if not stripped:
        return []
    detected = (
        ("jsonl" if stripped.startswith(("[", "{")) else "tsv")
        if fmt == "auto"
        else fmt
    )
    if detected == "jsonl":
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("JSON batch input starting with '[' must be a list")
            return [dict(item) for item in parsed]
        records: list[dict[str, Any]] = []
        for lineno, line in enumerate(stripped.splitlines(), start=1):
            if not (ln := line.strip()) or ln.startswith("#"):
                continue
            obj = json.loads(ln)
            if not isinstance(obj, dict):
                raise ValueError(f"line {lineno}: expected JSON object")
            records.append(obj)
        return records

    records = []
    for lineno, line in enumerate(raw_text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cols = [c.strip() for c in line.split("\t")]
        if (
            (lineno == 1 or not records)
            and len(cols) >= 4
            and cols[0].lower() == "id"
            and cols[1].lower() == "title"
        ):
            continue
        if len(cols) < 5:
            raise ValueError(
                f"TSV line {lineno}: expected at least 5 tab-separated columns, got {len(cols)}"
            )
        cols += [""] * max(0, 9 - len(cols))
        records.append(
            {
                "id": cols[0],
                "title": cols[1],
                "role": cols[2],
                "description": cols[3],
                "tags": cols[4],
                "lesson_tags": cols[5],
                "prerequisites": cols[6],
                "composed_of": cols[7],
                "related": cols[8],
            }
        )
    return records


def cmd_scaffold_batch(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    raw_text, irc = _read_text_input(args.from_file, args.stdin, "--from")
    if raw_text is None:
        return irc
    try:
        records = parse_batch_records(raw_text, args.format)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"error parsing batch spec: {exc}", file=sys.stderr)
        return 2
    if not records:
        print("error: batch spec contains zero card records", file=sys.stderr)
        return 2

    map_dir = Path(args.map_dir).resolve()
    (map_dir / "concepts").mkdir(parents=True, exist_ok=True)
    staged: list[tuple[Path, dict[str, Any]]] = []
    for idx, rec in enumerate(records, start=1):
        cid, title = str(rec.get("id", "")).strip(), str(rec.get("title", "")).strip()
        domain = str(rec.get("domain") or args.domain or "").strip()
        desc = str(rec.get("description", "")).strip()
        if not (cid and title and domain and desc):
            print(
                f"error: record #{idx} ({cid or 'unnamed'}) missing required id, title, domain, or description",
                file=sys.stderr,
            )
            return 2
        is_synth = bool(rec.get("synthesis", False))
        out_dir = map_dir / ("syntheses" if is_synth else "concepts")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{cid}.json"
        if out_path.exists() and not args.force:
            print(
                f"error: {out_path} already exists (pass --force to overwrite)",
                file=sys.stderr,
            )
            return 1
        out_of_scope = (
            (not bool(rec["in_scope"]))
            if "in_scope" in rec
            else bool(args.out_of_scope)
        )
        card = build_skeleton_card_dict(
            cid,
            title,
            domain,
            desc,
            str(rec.get("role") or "primitive").strip(),
            str(rec.get("depth_tier") or rec.get("tier") or args.tier).strip(),
            parse_csv(rec.get("tags")),
            parse_csv(rec.get("lesson_tags")),
            parse_csv(
                rec["prerequisites"] if "prerequisites" in rec else rec.get("prereqs")
            ),
            parse_csv(rec.get("composed_of")),
            parse_csv(rec.get("related")),
            out_of_scope,
            is_synth,
            bool(args.interactive_quiz),
            schema,
        )
        staged.append((out_path, card))

    for out_path, card in staged:
        out_path.write_text(dump_json(card), encoding="utf-8")
    print(f"scaffold-batch {map_dir.name}: wrote {len(staged)} skeleton card(s)")
    cmd_sync(argparse.Namespace(map_dir=str(map_dir), dry_run=False), schema)
    return cmd_validate(
        argparse.Namespace(
            map_dir=str(map_dir), card=None, strict=False, json=False, max_issues=30
        ),
        schema,
    )


def cmd_reset(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    if not args.card_ids and not args.failing and not args.all:
        print("error: specify card id(s), --failing, or --all", file=sys.stderr)
        return 2
    if args.failing and args.all:
        print("error: --failing and --all are mutually exclusive", file=sys.stderr)
        return 2
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    if args.card_ids:
        candidates = []
        for cid in args.card_ids:
            resolved = mdata.resolve(cid)
            if not resolved:
                print(
                    f"error: card '{cid}' not found in {mdata.map_dir}", file=sys.stderr
                )
                return 2
            candidates.append((cid, *resolved))
    else:
        candidates = mdata.all_entries()

    cards_by_id = mdata.cards_by_id
    layers = compute_layers(cards_by_id)
    reset_done: list[tuple[str, str, int, int]] = []
    skipped_edited: list[str] = []
    skipped_skeleton: list[str] = []
    review_only: list[tuple[str, int, str]] = []
    for cid, path, card, is_synth in candidates:
        status, lesson = card.get("status"), card.get("lesson", "")
        has_plan = bool(card.get("plan"))
        widgets = card.get("widgets") if isinstance(card.get("widgets"), dict) else {}
        if status == "skeleton" and not lesson.strip() and not has_plan and not widgets:
            if args.card_ids:
                skipped_skeleton.append(cid)
            continue

        rel = str(path.relative_to(mdata.map_dir))
        c_err, c_warn, _, info = validate_single_card(
            cid,
            card,
            rel,
            is_synth,
            schema,
            mdata.concept_ids,
            mdata.synthesis_ids,
            cards_by_id,
            layers,
        )
        if args.failing and not needs_rewrite(c_err, c_warn):
            if any(is_length_issue(w) for w in c_warn):
                b = info["budget"] if info else None
                review_only.append(
                    (
                        cid,
                        info["body_words"] if info else 0,
                        f"{b[0]}-{b[1]}w" if b else "n/a",
                    )
                )
            continue
        if status == "edited" and not args.force:
            skipped_edited.append(cid)
            continue

        arch_path = archive_card(
            mdata.map_dir,
            cid,
            card,
            info,
            c_err,
            c_warn,
            dry_run=args.dry_run,
        )
        if not args.dry_run:
            skeleton = dict(card, status="skeleton", lesson="")
            skeleton.pop("plan", None)
            skeleton.pop("widgets", None)
            path.write_text(
                dump_json(ordered_card(skeleton, schema["card_field_order"])),
                encoding="utf-8",
            )
        reset_done.append(
            (cid, str(arch_path.relative_to(mdata.map_dir)), len(c_err), len(c_warn))
        )

    tag = "[dry-run] " if args.dry_run else ""
    print(
        f"{tag}reset {mdata.map_dir.name}: reset={len(reset_done)} skipped_edited={len(skipped_edited)} review_only={len(review_only)}"
    )
    for cid, rel_arch, ec, wc in reset_done[: args.limit]:
        print(f"  - {cid} -> {rel_arch} (err={ec} warn={wc})")
    if len(reset_done) > args.limit:
        print(f"  ... ({len(reset_done) - args.limit} more)")
    if skipped_edited:
        print(
            f"  skipped status=edited ({len(skipped_edited)}; pass --force to include): {', '.join(skipped_edited[:15])}"
        )
    if skipped_skeleton:
        print(f"  already skeleton: {', '.join(skipped_skeleton[:15])}")
    if review_only:
        print(
            f"REVIEW REPORT (length-only warnings, not reset; {len(review_only)} card(s)):"
        )
        for cid, words, b_str in review_only[: args.limit]:
            print(f"  - {cid}: {words}w (budget {b_str})")
    return 0


def cmd_delete(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    if bool(args.lessons) == bool(args.cards):
        print("error: choose exactly one of --lessons or --cards", file=sys.stderr)
        return 2
    if args.all and args.targets:
        print(
            "error: --all cannot be combined with target ids or paths", file=sys.stderr
        )
        return 2
    if not args.all and not args.targets:
        print("error: specify target card ids/paths or --all", file=sys.stderr)
        return 2
    if args.prune_references and not args.cards:
        print("error: --prune-references is only valid with --cards", file=sys.stderr)
        return 2
    if args.dry_run and args.yes:
        print("error: --dry-run and --yes are mutually exclusive", file=sys.stderr)
        return 2

    dry_run = args.dry_run or not args.yes
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    entries = {cid: (p, c, is_s) for cid, p, c, is_s in mdata.all_entries()}
    if args.all:
        selected = dict(entries)
    else:
        paths_to_ids = {p.resolve(): cid for cid, (p, _, _) in entries.items()}
        selected = {}
        for target in args.targets:
            candidate = target if target in entries else None
            if candidate is None:
                tp = Path(target)
                rpath = (
                    tp.resolve()
                    if tp.is_absolute()
                    else (
                        (mdata.map_dir / tp).resolve()
                        if ("/" in target or "\\" in target or target.endswith(".json"))
                        else None
                    )
                )
                candidate = paths_to_ids.get(rpath) if rpath is not None else None
            if candidate is None:
                print(
                    f"error: target '{target}' is not a card id or card JSON path in {mdata.map_dir}",
                    file=sys.stderr,
                )
                return 2
            selected[candidate] = entries[candidate]

    if args.cards:
        removed_ids = set(selected)
        inbound: list[tuple[str, str, str]] = []
        for cid, (path, card, _) in entries.items():
            if cid in removed_ids:
                continue
            rel = str(path.relative_to(mdata.map_dir))
            for field in ("prerequisites", "composed_of", "related"):
                vals = card.get(field, [])
                if isinstance(vals, list):
                    for v in vals:
                        if isinstance(v, str) and v in removed_ids:
                            inbound.append((rel, field, v))
            lesson = card.get("lesson", "")
            if isinstance(lesson, str):
                for tid in sorted(removed_ids):
                    if re.search(rf"\[\[{re.escape(tid)}(?:\|[^\]]+)?\]\]", lesson):
                        inbound.append((rel, "lesson wikilink", tid))
        if inbound and not args.prune_references:
            print(
                "error: selected card(s) are referenced by remaining cards; use --prune-references to remove those links:",
                file=sys.stderr,
            )
            for rel, field, tid in inbound[:30]:
                print(f"  {rel}: {field} -> {tid}", file=sys.stderr)
            if len(inbound) > 30:
                print(f"  ... ({len(inbound) - 30} more)", file=sys.stderr)
            return 1

    reference_updates: dict[Path, dict[str, Any]] = {}
    if args.cards and args.prune_references:
        for cid, (path, card, is_synth) in entries.items():
            if cid in selected:
                continue
            updated = dict(card)
            changed = False
            for field in ("prerequisites", "composed_of", "related"):
                vals = card.get(field, [])
                if isinstance(vals, list):
                    filtered = [
                        v for v in vals if not (isinstance(v, str) and v in selected)
                    ]
                    if filtered != vals:
                        updated[field] = filtered
                        changed = True
            if is_synth and len(updated.get("composed_of", [])) < 2:
                print(
                    f"error: pruning would leave synthesis card '{cid}' with <2 composed_of entries; delete '{cid}' as well",
                    file=sys.stderr,
                )
                return 1
            if "prerequisites" in updated and not is_synth:
                updated["foundational"] = not bool(updated["prerequisites"])
            lesson = card.get("lesson", "")
            if isinstance(lesson, str) and lesson:
                for tid, (_, tcard, _) in selected.items():
                    title = str(tcard.get("title", tid))
                    lesson = re.sub(
                        rf"\[\[{re.escape(tid)}(?:\|([^\]]+))?\]\]",
                        lambda m, fb=title: m.group(1) or fb,
                        lesson,
                    )
                if lesson != card.get("lesson", ""):
                    updated["lesson"] = lesson
                    changed = True
            if changed:
                reference_updates[path] = updated

    tag = "[dry-run] " if dry_run else ""
    if args.lessons:
        affected = [
            cid
            for cid, (_, c, _) in selected.items()
            if (isinstance(c.get("lesson"), str) and c["lesson"].strip())
            or bool(c.get("plan"))
            or c.get("widgets")
        ]
        print(f"{tag}delete lessons {mdata.map_dir.name}: cleared={len(affected)}")
        for cid in affected:
            print(f"  - {selected[cid][0].relative_to(mdata.map_dir)}")
        if not dry_run:
            for cid in affected:
                path, card, _ = selected[cid]
                updated = dict(card, lesson="", status="skeleton")
                updated.pop("plan", None)
                updated.pop("widgets", None)
                path.write_text(
                    dump_json(ordered_card(updated, schema["card_field_order"])),
                    encoding="utf-8",
                )
        return 0

    print(
        f"{tag}delete cards {mdata.map_dir.name}: deleted={len(selected)} references_pruned={len(reference_updates)}"
    )
    for cid, (path, _, _) in sorted(selected.items()):
        print(f"  - {cid} ({path.relative_to(mdata.map_dir)})")
    if not dry_run:
        for path, card in reference_updates.items():
            path.write_text(
                dump_json(ordered_card(card, schema["card_field_order"])),
                encoding="utf-8",
            )
        for path, _, _ in selected.values():
            path.unlink()
        rem_concepts = sorted(mdata.concept_ids - set(selected))
        (mdata.map_dir / "terms.txt").write_text(
            "\n".join(rem_concepts) + ("\n" if rem_concepts else ""), encoding="utf-8"
        )
        rem_synths = sorted(mdata.synthesis_ids - set(selected))
        spath = mdata.map_dir / "syntheses.txt"
        if rem_synths:
            spath.write_text("\n".join(rem_synths) + "\n", encoding="utf-8")
        elif spath.exists():
            spath.unlink()
    return 0


def cmd_write(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    if args.synthesis:
        card_path = mdata.map_dir / "syntheses" / f"{args.card_id}.json"
        is_synth = True
        if not card_path.exists():
            print(f"error: synthesis card not found at {card_path}", file=sys.stderr)
            return 2
    else:
        resolved = mdata.resolve(args.card_id)
        if not resolved:
            print(
                f"error: card '{args.card_id}' not found in {mdata.map_dir}",
                file=sys.stderr,
            )
            return 2
        card_path, _, is_synth = resolved

    card = json.loads(card_path.read_text(encoding="utf-8"))
    if card.get("status") == "edited" and not args.force:
        print(
            f"error: {card_path.name} has status 'edited'; pass --force to overwrite",
            file=sys.stderr,
        )
        return 1

    lesson_text, irc = _read_text_input(args.lesson_file, args.stdin, "--lesson-file")
    if lesson_text is None:
        return irc
    lesson_text = lesson_text.strip()

    plan_obj: dict[str, list[str]] | None = None
    plan_file = getattr(args, "plan_file", None)
    if plan_file:
        pf_path = Path(plan_file)
        if not pf_path.is_file():
            print(f"error: plan file not found: {pf_path}", file=sys.stderr)
            return 2
        plan_obj = parse_plan_input(pf_path.read_text(encoding="utf-8"))

    widgets_obj: dict[str, Any] | None = None
    has_widgets_update = False
    if args.widgets_file:
        widgets_obj = json.loads(Path(args.widgets_file).read_text(encoding="utf-8"))
        has_widgets_update = True
    elif not args.clear_widgets and isinstance(card.get("widgets"), dict):
        widgets_obj = card.get("widgets")

    limits = layout_limits_from(schema)
    clean_note = ""
    if not getattr(args, "no_clean", False):
        lesson_text, cleaned_widgets, creport = clean_lesson(
            lesson_text,
            widgets_obj,
            max_paragraph_words=int(limits.get("max_paragraph_words", 75)),
        )
        if creport.total_fixes:
            clean_note = creport.summary_str()
            if widgets_obj is not None:
                widgets_obj = cleaned_widgets
                has_widgets_update = True

    candidate = dict(card)
    candidate["lesson"] = lesson_text
    candidate["status"] = "edited" if card.get("status") == "edited" else "generated"
    if plan_obj is not None:
        if plan_obj:
            candidate["plan"] = plan_obj
        else:
            candidate.pop("plan", None)
    if args.clear_widgets:
        candidate.pop("widgets", None)
    elif has_widgets_update:
        if widgets_obj:
            candidate["widgets"] = widgets_obj
        else:
            candidate.pop("widgets", None)

    ordered = ordered_card(candidate, schema["card_field_order"])
    rel = str(card_path.relative_to(mdata.map_dir))
    cards_by_id = mdata.cards_by_id
    cards_by_id[args.card_id] = ordered

    errors, warnings, _, info = validate_single_card(
        args.card_id,
        ordered,
        rel,
        is_synth,
        schema,
        mdata.concept_ids,
        mdata.synthesis_ids,
        cards_by_id,
    )
    eff_errors, eff_warnings = split_strict(errors, warnings, args.strict)
    if eff_errors:
        print(
            f"write ABORTED for {args.card_id}: validation failed before touching disk "
            f"(errors={len(eff_errors)} warnings={len(eff_warnings)})",
            file=sys.stderr,
        )
        if clean_note:
            print(f"  auto-cleaned: {clean_note}", file=sys.stderr)
        for e in eff_errors[:25]:
            print(f"  ERROR: {e}", file=sys.stderr)
        for w in eff_warnings[:25]:
            print(f"  {issue_label(w, False)} {w}", file=sys.stderr)
        return 1

    w_cnt = info["body_words"] if info else 0
    h2_cnt = info["content_h2_count"] if info else 0
    vt = info["visual_titles"] if info else 0
    vt_max = info["max_visual_titles"] if info else 0
    clean_suffix = f" cleaned=({clean_note})" if clean_note else ""
    if args.dry_run:
        print(
            f"[dry-run] write {args.card_id}: valid (words={w_cnt}, content_h2={h2_cnt}, visual_titles={vt}/{vt_max}, warnings={len(eff_warnings)}{clean_suffix})"
        )
    else:
        card_path.write_text(dump_json(ordered), encoding="utf-8")
        print(
            f"wrote {rel}: status={ordered['status']} words={w_cnt} content_h2={h2_cnt} visual_titles={vt}/{vt_max} warnings={len(eff_warnings)}{clean_suffix}"
        )
    for w in eff_warnings[:20]:
        print(f"  {issue_label(w, False)} {w}")
    return 0


def cmd_clean(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    limits = layout_limits_from(schema)
    max_pw = int(limits.get("max_paragraph_words", 75))

    # Standalone file mode: clean a draft Markdown file (and optional widgets JSON)
    if args.lesson_file:
        lpath = Path(args.lesson_file)
        if not lpath.exists():
            print(f"error: lesson file not found: {lpath}", file=sys.stderr)
            return 2
        lesson = lpath.read_text(encoding="utf-8")
        widgets: dict[str, Any] | None = None
        wpath = Path(args.widgets_file) if args.widgets_file else None
        if wpath:
            if not wpath.exists():
                print(f"error: widgets file not found: {wpath}", file=sys.stderr)
                return 2
            widgets = json.loads(wpath.read_text(encoding="utf-8"))
        cleaned_lesson, cleaned_widgets, report = clean_lesson(
            lesson, widgets, max_paragraph_words=max_pw
        )
        if not args.dry_run:
            if args.in_place:
                lpath.write_text(cleaned_lesson + "\n", encoding="utf-8")
                if wpath and cleaned_widgets is not None:
                    wpath.write_text(dump_json(cleaned_widgets), encoding="utf-8")
            elif args.output:
                Path(args.output).write_text(cleaned_lesson + "\n", encoding="utf-8")
                if args.widgets_out and cleaned_widgets is not None:
                    Path(args.widgets_out).write_text(
                        dump_json(cleaned_widgets), encoding="utf-8"
                    )
            elif not args.json:
                sys.stdout.write(cleaned_lesson + "\n")
                return 0
        if args.json:
            print(json.dumps({"lesson_file": str(lpath), **report.to_dict()}, indent=2))
        else:
            tag = "[dry-run] " if args.dry_run else ""
            print(f"{tag}clean {lpath.name}: {report.summary_str()}")
        return 0

    # Map mode: clean populated cards in <map_dir>
    if not args.card_ids and not args.all:
        print(
            "error: specify card id(s), --all, or --lesson-file <path>",
            file=sys.stderr,
        )
        return 2
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    if args.card_ids:
        targets = []
        for cid in args.card_ids:
            resolved = mdata.resolve(cid)
            if not resolved:
                print(
                    f"error: card '{cid}' not found in {mdata.map_dir}",
                    file=sys.stderr,
                )
                return 2
            targets.append((cid, *resolved))
    else:
        targets = mdata.all_entries()

    changed_cards: list[dict[str, Any]] = []
    skipped_edited: list[str] = []
    totals: Counter[str] = Counter()

    for cid, path, card, _ in targets:
        lesson = card.get("lesson", "")
        if not isinstance(lesson, str) or not lesson.strip():
            continue
        if card.get("status") == "edited" and not args.force:
            skipped_edited.append(cid)
            continue
        widgets = card.get("widgets") if isinstance(card.get("widgets"), dict) else None
        cleaned_lesson, cleaned_widgets, report = clean_lesson(
            lesson, widgets, max_paragraph_words=max_pw
        )
        if report.total_fixes == 0 and cleaned_lesson == lesson:
            continue
        if not args.dry_run:
            updated = dict(card)
            updated["lesson"] = cleaned_lesson
            if widgets is not None and cleaned_widgets is not None:
                updated["widgets"] = cleaned_widgets
            path.write_text(
                dump_json(ordered_card(updated, schema["card_field_order"])),
                encoding="utf-8",
            )
        rdict = report.to_dict()
        for k, v in rdict.items():
            totals[k] += v
        changed_cards.append({"card_id": cid, "summary": report.summary_str(), **rdict})

    if args.json:
        print(
            json.dumps(
                {
                    "map": mdata.map_dir.name,
                    "dry_run": bool(args.dry_run),
                    "changed": len(changed_cards),
                    "skipped_edited": skipped_edited,
                    "totals": dict(totals),
                    "cards": changed_cards,
                },
                indent=2,
            )
        )
    else:
        tag = "[dry-run] " if args.dry_run else ""
        print(
            f"{tag}clean {mdata.map_dir.name}: changed={len(changed_cards)} "
            f"skipped_edited={len(skipped_edited)} total_fixes={totals.get('total_fixes', 0)}"
        )
        for item in changed_cards[:40]:
            print(f"  - {item['card_id']}: {item['summary']}")
    return 0


def _load_batch_entries(
    drafts_dir: str | None, manifest_path: str | None
) -> tuple[list[dict[str, str]], int]:
    entries: list[dict[str, str]] = []
    if drafts_dir:
        dpath = Path(drafts_dir)
        if not dpath.is_dir():
            print(f"error: drafts directory not found: {dpath}", file=sys.stderr)
            return [], 2
        for md in sorted(dpath.glob("*.md")):
            cid = md.stem
            wfile = dpath / f"{cid}.widgets.json"
            pfile = dpath / f"{cid}.plan.json"
            if not pfile.exists():
                pfile = dpath / f"{cid}.plan.txt"
            entries.append(
                {
                    "card_id": cid,
                    "lesson_path": str(md),
                    "widgets_path": str(wfile) if wfile.exists() else "",
                    "plan_path": str(pfile) if pfile.exists() else "",
                }
            )
        return entries, 0

    if manifest_path:
        mpath = Path(manifest_path)
        if not mpath.exists():
            print(f"error: manifest file not found: {mpath}", file=sys.stderr)
            return [], 2
        raw = json.loads(mpath.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("results"), list):
            raw = raw["results"]
        if isinstance(raw, dict):
            for cid, lpath in sorted(raw.items()):
                entries.append(
                    {"card_id": str(cid), "lesson_path": str(lpath), "widgets_path": ""}
                )
        elif isinstance(raw, list):
            for item in raw:
                if not isinstance(item, dict) or not item.get("card_id"):
                    continue
                if item.get("ok") is False or not item.get("lesson_path"):
                    continue
                entries.append(
                    {
                        "card_id": str(item["card_id"]),
                        "lesson_path": str(item["lesson_path"]),
                        "widgets_path": str(item.get("widgets_path") or ""),
                    }
                )
        else:
            print("error: manifest must be a JSON list or object", file=sys.stderr)
            return [], 2
        return entries, 0

    print("error: provide --dir <drafts_dir> or --manifest <json>", file=sys.stderr)
    return [], 2


def cmd_batch_write(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    entries, erc = _load_batch_entries(args.dir, args.manifest)
    if erc != 0:
        return erc
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc

    limits = layout_limits_from(schema)
    max_pw = int(limits.get("max_paragraph_words", 75))
    cards_by_id = mdata.cards_by_id
    layers = compute_layers(cards_by_id)

    # Index existing content H2 headings on cards outside this batch to catch
    # cross-card duplicate headings during batch triage.
    batch_ids = {item["card_id"] for item in entries}
    h2_seen: dict[str, str] = {}
    for ecid, epath, ecard, _ in mdata.all_entries():
        if ecid in batch_ids:
            continue
        elesson = ecard.get("lesson", "")
        if not isinstance(elesson, str) or not elesson.strip():
            continue
        erel = str(epath.relative_to(mdata.map_dir))
        ebody = strip_code_fences(lesson_body(elesson))
        for m in H2_RE.finditer(ebody):
            nh = normalize_heading(m.group(1).strip())
            if (
                nh not in EXEMPT_SHARED_HEADINGS
                and nh not in BANNED_BOILERPLATE_HEADINGS
            ):
                h2_seen.setdefault(nh, erel)

    passed: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    skipped_edited: list[str] = []

    for item in entries:
        cid = item["card_id"]
        lpath = Path(item["lesson_path"])
        wpath = Path(item["widgets_path"]) if item.get("widgets_path") else None
        ppath = Path(item["plan_path"]) if item.get("plan_path") else None

        resolved = mdata.resolve(cid)
        if not resolved:
            failed.append(
                {
                    "card_id": cid,
                    "lesson_path": str(lpath),
                    "widgets_path": str(wpath) if wpath else "",
                    "errors": [f"card '{cid}' not found in {mdata.map_dir}"],
                    "warnings": [],
                    "rule_counts": {"schema": 1},
                }
            )
            continue
        card_path, card, is_synth = resolved
        if card.get("status") == "edited" and not args.force:
            skipped_edited.append(cid)
            elesson = card.get("lesson", "")
            if isinstance(elesson, str) and elesson.strip():
                erel = str(card_path.relative_to(mdata.map_dir))
                for m in H2_RE.finditer(strip_code_fences(lesson_body(elesson))):
                    nh = normalize_heading(m.group(1).strip())
                    if (
                        nh not in EXEMPT_SHARED_HEADINGS
                        and nh not in BANNED_BOILERPLATE_HEADINGS
                    ):
                        h2_seen.setdefault(nh, erel)
            continue
        if not lpath.exists():
            failed.append(
                {
                    "card_id": cid,
                    "lesson_path": str(lpath),
                    "widgets_path": str(wpath) if wpath else "",
                    "errors": [f"lesson file not found: {lpath}"],
                    "warnings": [],
                    "rule_counts": {"schema": 1},
                }
            )
            continue

        lesson_text = lpath.read_text(encoding="utf-8").strip()
        widgets_obj: dict[str, Any] | None = None
        if wpath and wpath.exists():
            widgets_obj = json.loads(wpath.read_text(encoding="utf-8"))

        cleaned_summary = ""
        if not args.no_clean:
            lesson_text, cleaned_widgets, creport = clean_lesson(
                lesson_text, widgets_obj, max_paragraph_words=max_pw
            )
            if creport.total_fixes:
                cleaned_summary = creport.summary_str()
                if widgets_obj is not None:
                    widgets_obj = cleaned_widgets

        candidate = dict(card)
        candidate["lesson"] = lesson_text
        candidate["status"] = (
            "edited" if card.get("status") == "edited" else "generated"
        )
        if ppath and ppath.is_file():
            plan_obj = parse_plan_input(ppath.read_text(encoding="utf-8"))
            if plan_obj:
                candidate["plan"] = plan_obj
            else:
                candidate.pop("plan", None)
        if widgets_obj:
            candidate["widgets"] = widgets_obj
        else:
            candidate.pop("widgets", None)

        ordered = ordered_card(candidate, schema["card_field_order"])
        rel = str(card_path.relative_to(mdata.map_dir))
        prev_card = cards_by_id.get(cid)
        cards_by_id[cid] = ordered

        errors, warnings, _, info = validate_single_card(
            cid,
            ordered,
            rel,
            is_synth,
            schema,
            mdata.concept_ids,
            mdata.synthesis_ids,
            cards_by_id,
            layers,
        )
        if info:
            for nh, h_title in info.get("content_headings", []):
                if nh not in BANNED_BOILERPLATE_HEADINGS and nh in h2_seen:
                    warnings.append(
                        f"{rel}: repeated H2 heading {h_title!r} across cards (also in {h2_seen[nh]!r}); write a concept-specific heading"
                    )
        eff_errors, eff_warnings = split_strict(errors, warnings, args.strict)
        if eff_errors:
            if prev_card is not None:
                cards_by_id[cid] = prev_card
            failed.append(
                {
                    "card_id": cid,
                    "lesson_path": str(lpath),
                    "widgets_path": str(wpath) if wpath else "",
                    "words": info["body_words"] if info else 0,
                    "cleaned": cleaned_summary,
                    "errors": eff_errors,
                    "warnings": eff_warnings,
                    "rule_counts": rule_counts(eff_errors),
                }
            )
            continue

        if info:
            for nh, _ in info.get("content_headings", []):
                if nh not in BANNED_BOILERPLATE_HEADINGS:
                    h2_seen.setdefault(nh, rel)

        if not args.dry_run:
            card_path.write_text(dump_json(ordered), encoding="utf-8")
        passed.append(
            {
                "card_id": cid,
                "words": info["body_words"] if info else 0,
                "warnings": len(eff_warnings),
                "cleaned": cleaned_summary,
            }
        )

    if args.json:
        print(
            json.dumps(
                {
                    "map": mdata.map_dir.name,
                    "dry_run": bool(args.dry_run),
                    "total": len(entries),
                    "passed_count": len(passed),
                    "failed_count": len(failed),
                    "skipped_edited": skipped_edited,
                    "passed": passed,
                    "failed": failed,
                },
                indent=2,
            )
        )
    else:
        tag = "[dry-run] " if args.dry_run else ""
        print(
            f"{tag}batch-write {mdata.map_dir.name}: passed={len(passed)} "
            f"failed={len(failed)} skipped_edited={len(skipped_edited)}"
        )
        for p in passed:
            c_part = f" cleaned=({p['cleaned']})" if p["cleaned"] else ""
            print(
                f"  OK   {p['card_id']}: {p['words']}w warnings={p['warnings']}{c_part}"
            )
        for f in failed:
            c_part = f" cleaned=({f['cleaned']})" if f["cleaned"] else ""
            print(
                f"  FAIL {f['card_id']}: errors={len(f['errors'])} rules={f['rule_counts']}{c_part}"
            )
            for e in f["errors"][:5]:
                print(f"       ERROR: {e}")

    return 0 if not failed else 1


def cmd_spine(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    """Emit a milestone-grouped study spine (or targeted prerequisite cone) from the DAG."""
    del schema
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    cards = {cid: c for cid, (_, c) in mdata.concepts.items()}
    subset: set[str] | None = None
    if args.goal:
        if args.goal not in cards:
            print(
                f"error: goal card '{args.goal}' not found in concepts/ of {mdata.map_dir}",
                file=sys.stderr,
            )
            return 2
        subset = {args.goal} | (prerequisite_closure(args.goal, cards) & set(cards))

    ordered = topo_order(cards, subset)
    layers = compute_layers(cards)
    max_layer = max((layers.get(cid, 0) for cid in ordered), default=0)

    milestones: list[dict[str, Any]] = [
        {"name": "Milestone 1: Ground Objects & Primitives", "cards": []},
        {"name": "Milestone 2: Core Operations & Mechanics", "cards": []},
        {"name": "Milestone 3: Representations, Properties & Constraints", "cards": []},
        {"name": "Milestone 4: End-to-End Composites & Capstones", "cards": []},
    ]
    for cid in ordered:
        c = cards[cid]
        layer = layers.get(cid, 0)
        role = c.get("role", "primitive")
        entry = {
            "id": cid,
            "title": c.get("title"),
            "role": role,
            "layer": layer,
            "status": c.get("status"),
            "in_scope": bool(c.get("in_scope")),
        }
        if layer == 0 or role == "primitive":
            milestones[0]["cards"].append(entry)
        elif role == "composite" and (layer >= max(2, max_layer - 1)):
            milestones[3]["cards"].append(entry)
        elif role in ("representation", "property", "constraint"):
            milestones[2]["cards"].append(entry)
        elif role == "operation":
            milestones[1]["cards"].append(entry)
        else:
            milestones[3]["cards"].append(entry)

    non_empty = [m for m in milestones if m["cards"]]
    if args.json:
        print(
            json.dumps(
                {
                    "map": mdata.map_dir.name,
                    "goal": args.goal,
                    "total_cards": len(ordered),
                    "milestones": non_empty,
                },
                indent=2,
            )
        )
        return 0

    goal_note = f" (goal={args.goal})" if args.goal else ""
    print(
        f"spine {mdata.map_dir.name}{goal_note}: {len(ordered)} card(s) across {len(non_empty)} milestone(s)"
    )
    for ms in non_empty:
        print(f"\n{ms['name']} ({len(ms['cards'])}):")
        for item in ms["cards"]:
            scope_tag = "" if item["in_scope"] else ", out-of-scope"
            print(
                f"  - {item['id']} ({item['title']}) [L{item['layer']}, {item['role']}, {item['status']}{scope_tag}]"
            )
    return 0


def cmd_suggest_syntheses(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    """Recommend high-value opt-in Mode C synthesis candidates (read-only; never auto-creates)."""
    del schema
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    concepts = {cid: c for cid, (_, c) in mdata.concepts.items()}
    existing_sets = [
        frozenset(c.get("composed_of", [])) for _, c in mdata.syntheses.values()
    ]

    # 1. Interaction candidates: pairs co-occurring in >=2 dependents' prerequisites/composed_of
    pair_dependents: dict[tuple[str, str], list[str]] = {}
    for cid, c in concepts.items():
        in_map_p = sorted(p for p in c.get("prerequisites", []) if p in concepts)
        for i in range(len(in_map_p)):
            for j in range(i + 1, len(in_map_p)):
                pair = (in_map_p[i], in_map_p[j])
                pair_dependents.setdefault(pair, []).append(cid)

    candidates: list[dict[str, Any]] = []
    for (a, b), deps in sorted(
        pair_dependents.items(), key=lambda kv: (-len(kv[1]), kv[0])
    ):
        if len(deps) < 2 or frozenset((a, b)) in existing_sets:
            continue
        slug = f"{a}-and-{b}"
        candidates.append(
            {
                "archetype": "interaction",
                "suggested_id": slug,
                "composed_of": [a, b],
                "score": len(deps),
                "reason": f"Both feed {len(deps)} shared dependent(s): {', '.join(deps[:4])}",
                "command": (
                    f"python3 scripts/cmap.py scaffold {args.map_dir} {slug} --synthesis "
                    f'--composed-of {a},{b} --title "{concepts[a]["title"]} and {concepts[b]["title"]} Interaction" '
                    f'--domain {concepts[a].get("domain", "general")} --description "Interaction between {a} and {b}." '
                    f"--tags synthesis,{concepts[a].get('domain', 'general')}"
                ),
            }
        )

    # 2. System/artifact build candidates: high-degree composites with >=3 in-map composed_of/prereqs
    layers = compute_layers(concepts)
    for cid, c in sorted(
        concepts.items(),
        key=lambda kv: (
            -layers.get(kv[0], 0),
            -len(kv[1].get("prerequisites", [])),
            kv[0],
        ),
    ):
        parts = [
            p
            for p in (c.get("composed_of") or c.get("prerequisites") or [])
            if p in concepts
        ]
        if c.get("role") == "composite" and len(parts) >= 3:
            bundle = list(dict.fromkeys([*parts[:5], cid]))
            if frozenset(bundle) in existing_sets:
                continue
            slug = f"{cid}-end-to-end-build"
            candidates.append(
                {
                    "archetype": "system-build",
                    "suggested_id": slug,
                    "composed_of": bundle,
                    "score": layers.get(cid, 0) + len(bundle),
                    "reason": f"Layer-{layers.get(cid, 0)} composite assembling {len(bundle)} concepts into an end-to-end pipeline",
                    "command": (
                        f"python3 scripts/cmap.py scaffold {args.map_dir} {slug} --synthesis "
                        f'--composed-of {",".join(bundle)} --title "{c["title"]} End-to-End Build" '
                        f'--domain {c.get("domain", "general")} --description "End-to-end build tracing {cid} across its components." '
                        f"--tags synthesis,end-to-end"
                    ),
                }
            )

    candidates.sort(key=lambda x: (-x["score"], x["suggested_id"]))
    top = candidates[: args.limit]
    if args.json:
        print(json.dumps({"map": mdata.map_dir.name, "candidates": top}, indent=2))
        return 0

    print(
        f"suggest-syntheses {mdata.map_dir.name}: {len(top)} candidate(s) (opt-in only; none created)"
    )
    for cand in top:
        print(
            f"  - [{cand['archetype']}] {cand['suggested_id']} ({', '.join(cand['composed_of'])})"
        )
        print(f"    reason: {cand['reason']}")
        print(f"    cmd:    {cand['command']}")
    return 0


def cmd_audit(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    """Deterministically sample highest-risk populated cards for a single batched pedagogical audit."""
    mdata, rc = _load_or_fail(args.map_dir)
    if not mdata:
        return rc
    cards_by_id = mdata.cards_by_id
    layers = compute_layers(cards_by_id)
    scored: list[tuple[int, str, dict[str, Any]]] = []
    for cid, path, card, is_synth in mdata.all_entries():
        if (
            card.get("status") not in ("generated", "edited")
            or not card.get("lesson", "").strip()
        ):
            continue
        rel = str(path.relative_to(mdata.map_dir))
        errs, warns, _, info = validate_single_card(
            cid,
            card,
            rel,
            is_synth,
            schema,
            mdata.concept_ids,
            mdata.synthesis_ids,
            cards_by_id,
            layers,
        )
        risk = (
            len(errs) * 10
            + len(warns) * 3
            + layers.get(cid, 0) * 2
            + (3 if "failure-driven" in card.get("lesson_tags", []) else 0)
            + (2 if card.get("role") in ("composite", "operation") else 0)
        )
        scored.append(
            (
                risk,
                cid,
                {
                    "id": cid,
                    "title": card.get("title"),
                    "role": card.get("role"),
                    "layer": layers.get(cid, 0),
                    "risk_score": risk,
                    "body_words": info["body_words"] if info else 0,
                    "errors": len(errs),
                    "warnings": len(warns),
                    "defined_prior_ids": sorted(prerequisite_closure(cid, cards_by_id)),
                },
            )
        )

    scored.sort(key=lambda x: (-x[0], x[1]))
    sampled = [item[2] for item in scored[: args.sample]]
    rubric = [
        "1. Can a novice trace the Work example step by step without guessing an unshown step?",
        "2. Is there a concrete failing/boundary case showing where the rule stops applying (and no unexplained 'by faith' formula jump)?",
        "3. Could any paragraph be pasted unchanged into a different card (word-salad test)?",
    ]
    if args.json:
        print(
            json.dumps(
                {
                    "map": mdata.map_dir.name,
                    "populated_total": len(scored),
                    "sampled": sampled,
                    "rubric": rubric,
                },
                indent=2,
            )
        )
        return 0

    print(
        f"audit {mdata.map_dir.name}: sampled {len(sampled)}/{len(scored)} highest-risk populated card(s)"
    )
    print("BINARY RUBRIC (route any NO straight into `cmap.py brief --mode repair`):")
    for q in rubric:
        print(f"  {q}")
    print("\nSAMPLED CARDS:")
    for s in sampled:
        print(
            f"  - {s['id']} [L{s['layer']}, {s['role']}, {s['body_words']}w, risk={s['risk_score']}, err={s['errors']}, warn={s['warnings']}]"
        )
    return 0
