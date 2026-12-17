#!/usr/bin/env python3
"""cmap.py - Zero-dependency CLI for concept-map authoring, validation, and token-efficient workflows.

Designed to live inside the concept-map skill folder (`scripts/cmap.py`) so it installs
and travels with the skill via `npx skills add` or `git clone`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = SKILL_ROOT / "references" / "schema.json"

KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
H2_RE = re.compile(r"^##\s+(.+)$", re.M)
WIDGET_MARKER_RE = re.compile(r"::widget\[([a-zA-Z0-9_-]+)\]")
WIKILINK_RE = re.compile(r"\[\[([a-z0-9-]+)(?:\|[^\]]+)?\]\]")
FENCE_RE = re.compile(r"```.*?```", re.S)

BANNED_BOILERPLATE_HEADINGS = {
    "motivation & core mental model",
    "structure, parts & formal model",
    "step-by-step mechanism & worked derivation",
    "invariants, failure modes & trade-offs",
    "problem & core concept",
    "anatomy & formal model",
    "step-by-step mechanism & worked trace",
    "mechanism & worked trace",
    "overview",
    "details",
    "introduction",
    "summary",
}

EXEMPT_SHARED_HEADINGS = {
    "references",
    "check your understanding",
}


def load_schema() -> dict[str, Any]:
    if not SCHEMA_PATH.exists():
        raise SystemExit(f"error: schema not found at {SCHEMA_PATH}")
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def normalize_heading(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def ordered_card(data: dict[str, Any], field_order: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in field_order:
        if key in data:
            out[key] = data[key]
    if "widgets" in data and data["widgets"]:
        out["widgets"] = data["widgets"]
    for key in data:
        if key not in out and key != "widgets":
            out[key] = data[key]
    return out


def dump_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def word_budget_for(
    card: dict[str, Any], schema: dict[str, Any]
) -> tuple[int, int] | None:
    ec = schema.get("lesson_contract", {}).get("effort_calibration", {})
    budgets = ec.get("word_budgets", {})
    role = card.get("role")
    tier = card.get("depth_tier")
    if role not in budgets or tier not in budgets[role]:
        return None
    lo, hi = map(int, budgets[role][tier].split("-"))
    if card.get("foundational"):
        mult = float(ec.get("foundational_multiplier", 0.75))
        lo, hi = int(lo * mult), int(hi * mult)
    return lo, hi


def lesson_body(lesson: str) -> str:
    parts = re.split(r"^##\s+References\b", lesson, maxsplit=1, flags=re.M | re.I)
    return parts[0]


def count_prose_paragraphs(section_text: str) -> int:
    # Strip fenced code blocks before splitting paragraphs
    cleaned = FENCE_RE.sub("", section_text)
    blocks = re.split(r"\n\s*\n", cleaned.strip())
    count = 0
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        if (
            first.startswith("#")
            or first.startswith(">")
            or first.startswith("::widget[")
            or first.startswith("|")
            or first.startswith("$$")
            or first.startswith("---")
            or re.match(r"^[-*+]\s+", first)
            or re.match(r"^\d+\.\s+", first)
        ):
            continue
        if len(" ".join(lines).split()) >= 15:
            count += 1
    return count


def load_map(
    map_dir: Path,
) -> tuple[
    dict[str, tuple[Path, dict[str, Any]]],
    dict[str, tuple[Path, dict[str, Any]]],
    list[str],
]:
    errors: list[str] = []
    concepts: dict[str, tuple[Path, dict[str, Any]]] = {}
    syntheses: dict[str, tuple[Path, dict[str, Any]]] = {}

    concepts_dir = map_dir / "concepts"
    if concepts_dir.is_dir():
        for path in sorted(concepts_dir.glob("*.json")):
            try:
                concepts[path.stem] = (
                    path,
                    json.loads(path.read_text(encoding="utf-8")),
                )
            except json.JSONDecodeError as exc:
                errors.append(f"{path.relative_to(map_dir)}: invalid JSON ({exc})")
    else:
        errors.append(f"missing concepts/ directory in {map_dir}")

    syntheses_dir = map_dir / "syntheses"
    if syntheses_dir.is_dir():
        for path in sorted(syntheses_dir.glob("*.json")):
            try:
                syntheses[path.stem] = (
                    path,
                    json.loads(path.read_text(encoding="utf-8")),
                )
            except json.JSONDecodeError as exc:
                errors.append(f"{path.relative_to(map_dir)}: invalid JSON ({exc})")

    return concepts, syntheses, errors


def validate_single_card(
    stem: str,
    card: dict[str, Any],
    rel_path: str,
    is_synthesis: bool,
    schema: dict[str, Any],
    all_concept_ids: set[str],
    all_synthesis_ids: set[str],
) -> tuple[list[str], list[str], list[tuple[str, str]]]:
    errors: list[str] = []
    warnings: list[str] = []
    content_headings: list[tuple[str, str]] = []

    req_order: list[str] = schema["card_field_order"]
    valid_roles = set(schema["roles"].keys())
    valid_tiers = set(schema["depth_tiers"].keys())
    valid_statuses = set(schema["status_values"].keys())
    valid_ltags = set(schema["lesson_tags"].keys())

    keys = list(card.keys())
    expected_keys = req_order + (["widgets"] if "widgets" in keys else [])
    if keys != expected_keys:
        missing = [k for k in req_order if k not in card]
        extra = [k for k in keys if k not in req_order and k != "widgets"]
        if missing or extra:
            errors.append(
                f"{rel_path}: schema keys mismatch (missing={missing}, extra={extra})"
            )
        else:
            errors.append(f"{rel_path}: keys are out of canonical schema order")

    cid = card.get("id")
    if not isinstance(cid, str) or cid != stem:
        errors.append(f"{rel_path}: id {cid!r} must match filename stem {stem!r}")
    elif not KEBAB_RE.match(cid):
        errors.append(f"{rel_path}: id {cid!r} is not kebab-case")

    title = card.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(f"{rel_path}: title must be a non-empty string")

    domain = card.get("domain")
    if not isinstance(domain, str) or not KEBAB_RE.match(domain):
        errors.append(f"{rel_path}: domain {domain!r} must be kebab-case")

    desc = card.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append(f"{rel_path}: description must be non-empty")
    elif len(desc.split()) > 20:
        errors.append(
            f"{rel_path}: description exceeds 20 words ({len(desc.split())} words)"
        )

    if card.get("role") not in valid_roles:
        errors.append(f"{rel_path}: invalid role {card.get('role')!r}")
    if card.get("depth_tier") not in valid_tiers:
        errors.append(f"{rel_path}: invalid depth_tier {card.get('depth_tier')!r}")
    if not isinstance(card.get("in_scope"), bool):
        errors.append(f"{rel_path}: in_scope must be boolean")
    if not isinstance(card.get("foundational"), bool):
        errors.append(f"{rel_path}: foundational must be boolean")
    status = card.get("status")
    if status not in valid_statuses:
        errors.append(f"{rel_path}: invalid status {status!r}")

    tags = card.get("tags")
    if not isinstance(tags, list) or not (2 <= len(tags) <= 5):
        errors.append(f"{rel_path}: tags must contain 2-5 kebab-case strings")
    else:
        bad_tags = [t for t in tags if not isinstance(t, str) or not KEBAB_RE.match(t)]
        if bad_tags:
            errors.append(f"{rel_path}: non-kebab tags {bad_tags}")

    ltags = card.get("lesson_tags")
    if not isinstance(ltags, list) or len(ltags) < 1:
        errors.append(f"{rel_path}: lesson_tags must contain at least 1 valid enum")
    else:
        bad_ltags = [t for t in ltags if t not in valid_ltags]
        if bad_ltags:
            errors.append(f"{rel_path}: invalid lesson_tags {bad_ltags}")

    prereqs = card.get("prerequisites")
    comp = card.get("composed_of")
    related = card.get("related")
    for field_name, val in (
        ("prerequisites", prereqs),
        ("composed_of", comp),
        ("related", related),
    ):
        if not isinstance(val, list) or any(
            not isinstance(x, str) or not KEBAB_RE.match(x) for x in val
        ):
            errors.append(f"{rel_path}: {field_name} must be a list of kebab-case ids")

    if isinstance(prereqs, list) and isinstance(card.get("foundational"), bool):
        if card["foundational"] != (len(prereqs) == 0):
            errors.append(
                f"{rel_path}: foundational={card['foundational']} disagrees with prerequisites count={len(prereqs)}"
            )
    if isinstance(prereqs, list) and isinstance(comp, list):
        missing_comp = [c for c in comp if c not in prereqs]
        if missing_comp:
            errors.append(
                f"{rel_path}: composed_of entries missing from prerequisites: {missing_comp}"
            )

    # Synthesis isolation checks
    if is_synthesis:
        if isinstance(tags, list) and "synthesis" not in tags:
            errors.append(
                f"{rel_path}: synthesis card must include 'synthesis' in tags"
            )
        if not isinstance(comp, list) or len(comp) < 2:
            errors.append(
                f"{rel_path}: synthesis card must list at least 2 concepts in composed_of"
            )
        if card.get("foundational") is True:
            errors.append(f"{rel_path}: synthesis card cannot be foundational")
        if stem in all_concept_ids:
            errors.append(
                f"{rel_path}: synthesis id {stem!r} collides with concepts/{stem}.json"
            )
        if isinstance(comp, list):
            synth_refs = [c for c in comp if c in all_synthesis_ids]
            if synth_refs:
                errors.append(
                    f"{rel_path}: synthesis composed_of must point to regular concepts, not syntheses {synth_refs}"
                )
    else:
        if isinstance(prereqs, list):
            bad_p = [p for p in prereqs if p in all_synthesis_ids]
            if bad_p:
                errors.append(
                    f"{rel_path}: regular concept cannot depend on synthesis card(s) in prerequisites: {bad_p}"
                )
        if isinstance(comp, list):
            bad_c = [c for c in comp if c in all_synthesis_ids]
            if bad_c:
                errors.append(
                    f"{rel_path}: regular concept cannot reference synthesis card(s) in composed_of: {bad_c}"
                )

    lesson = card.get("lesson")
    widgets = card.get("widgets")
    if not isinstance(lesson, str):
        errors.append(f"{rel_path}: lesson must be a string")
        return errors, warnings, content_headings

    if status == "skeleton":
        if lesson != "":
            errors.append(f"{rel_path}: skeleton card must have empty lesson")
        if widgets:
            errors.append(f"{rel_path}: skeleton card must not define widgets")
    elif status in ("generated", "edited"):
        if not lesson.strip():
            errors.append(f"{rel_path}: {status} card must have non-empty lesson")
        else:
            first_line = lesson.lstrip().splitlines()[0]
            if first_line.startswith("# "):
                errors.append(
                    f"{rel_path}: lesson starts with H1 ('# '); must start at Section 1 '## ' heading"
                )
            elif not first_line.startswith("## "):
                warnings.append(
                    f"{rel_path}: lesson has unheaded text before Section 1 '## ' heading"
                )

            h2s = [m.group(1).strip() for m in H2_RE.finditer(lesson)]
            has_refs = any(normalize_heading(h) == "references" for h in h2s)
            if not has_refs:
                errors.append(
                    f"{rel_path}: missing mandatory bottom '## References' section"
                )

            for h in h2s:
                nh = normalize_heading(h)
                if nh in BANNED_BOILERPLATE_HEADINGS:
                    errors.append(f"{rel_path}: banned boilerplate H2 heading '## {h}'")
                if nh not in EXEMPT_SHARED_HEADINGS:
                    content_headings.append((nh, h))

            # Widget sync & opt-in quiz check
            markers = WIDGET_MARKER_RE.findall(lesson)
            widget_dict = widgets if isinstance(widgets, dict) else {}
            if widgets is not None and not isinstance(widgets, dict):
                errors.append(f"{rel_path}: widgets must be a JSON object")
            for wid in markers:
                if wid not in widget_dict:
                    errors.append(
                        f"{rel_path}: ::widget[{wid}] has no matching entry in widgets"
                    )
            for wid, wspec in widget_dict.items():
                if wid not in markers:
                    errors.append(
                        f"{rel_path}: widgets[{wid!r}] is not referenced via ::widget[{wid}]"
                    )
                if isinstance(wspec, dict) and wspec.get("type") == "quiz":
                    if isinstance(ltags, list) and "interactive-quiz" not in ltags:
                        errors.append(
                            f"{rel_path}: quiz widget emitted without 'interactive-quiz' in lesson_tags"
                        )

            if (
                "> [!SOLUTION]" in lesson
                and isinstance(ltags, list)
                and "interactive-quiz" not in ltags
            ):
                errors.append(
                    f"{rel_path}: > [!SOLUTION] emitted without 'interactive-quiz' in lesson_tags"
                )

            # Pedagogy checks (warnings unless --strict)
            body = lesson_body(lesson)
            words = len(body.split())
            budget = word_budget_for(card, schema)
            if budget and words < budget[0]:
                warnings.append(
                    f"{rel_path}: body prose under budget ({words} words < {budget[0]} floor for {card.get('role')}/{card.get('depth_tier')})"
                )

            if "> [!WALKTHROUGH]" not in body:
                warnings.append(
                    f"{rel_path}: missing > [!WALKTHROUGH] worked derivation"
                )
            if (
                card.get("role") in ("operation", "constraint", "property", "composite")
                and "> [!WARNING]" not in body
            ):
                warnings.append(
                    f"{rel_path}: missing > [!WARNING] concrete failure/near-miss trace"
                )

            # Check per-section paragraph density
            sec_splits = list(H2_RE.finditer(body))
            for idx, m in enumerate(sec_splits):
                sec_title = m.group(1).strip()
                if normalize_heading(sec_title) in EXEMPT_SHARED_HEADINGS:
                    continue
                start = m.end()
                end = (
                    sec_splits[idx + 1].start()
                    if idx + 1 < len(sec_splits)
                    else len(body)
                )
                pcount = count_prose_paragraphs(body[start:end])
                if pcount < 2:
                    warnings.append(
                        f"{rel_path}: section '## {sec_title}' has only {pcount} full prose paragraph(s) (target >= 2)"
                    )

            # Check wikilinks resolve to known card or declared prereq/related
            known = (
                all_concept_ids
                | all_synthesis_ids
                | set(prereqs or [])
                | set(related or [])
            )
            for link in set(WIKILINK_RE.findall(lesson)):
                if link not in known:
                    warnings.append(
                        f"{rel_path}: wikilink [[{link}]] does not match any card or declared prerequisite/related id"
                    )

    return errors, warnings, content_headings


def cmd_validate(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    errors: list[str] = list(load_errors)
    warnings: list[str] = []

    all_concept_ids = set(concepts.keys())
    all_synthesis_ids = set(syntheses.keys())

    # Index file sync checks (skip when validating a single --card)
    if not args.card:
        terms_path = map_dir / "terms.txt"
        if not terms_path.exists():
            errors.append("missing terms.txt")
        else:
            terms = [
                ln.strip()
                for ln in terms_path.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            expected_terms = sorted(all_concept_ids)
            if terms != expected_terms:
                missing = sorted(all_concept_ids - set(terms))
                extra = sorted(set(terms) - all_concept_ids)
                errors.append(
                    f"terms.txt out of sync (terms={len(terms)}, concepts={len(expected_terms)}, missing={missing[:5]}, extra={extra[:5]})"
                )

        synth_dir = map_dir / "syntheses"
        synth_txt = map_dir / "syntheses.txt"
        if synth_dir.is_dir() and syntheses:
            if not synth_txt.exists():
                errors.append(
                    "missing syntheses.txt (required when syntheses/ contains cards)"
                )
            else:
                s_terms = [
                    ln.strip()
                    for ln in synth_txt.read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
                expected_s = sorted(all_synthesis_ids)
                if s_terms != expected_s:
                    errors.append(
                        f"syntheses.txt out of sync (listed={len(s_terms)}, files={len(expected_s)})"
                    )

    targets: list[tuple[str, Path, dict[str, Any], bool]] = []
    if args.card:
        if args.card in concepts:
            p, d = concepts[args.card]
            targets.append((args.card, p, d, False))
        elif args.card in syntheses:
            p, d = syntheses[args.card]
            targets.append((args.card, p, d, True))
        else:
            print(f"error: card '{args.card}' not found in {map_dir}", file=sys.stderr)
            return 2
    else:
        for stem, (p, d) in sorted(concepts.items()):
            targets.append((stem, p, d, False))
        for stem, (p, d) in sorted(syntheses.items()):
            targets.append((stem, p, d, True))

    titles_seen: dict[str, list[str]] = defaultdict(list)
    h2_seen: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for stem, path, card, is_synth in targets:
        rel = str(path.relative_to(map_dir))
        c_err, c_warn, headings = validate_single_card(
            stem, card, rel, is_synth, schema, all_concept_ids, all_synthesis_ids
        )
        errors.extend(c_err)
        warnings.extend(c_warn)

        title = (card.get("title") or "").strip().lower()
        if title:
            titles_seen[title].append(rel)
        for nh, raw_h in headings:
            h2_seen[nh].append((rel, raw_h))

    if not args.card:
        for norm_title, files in sorted(titles_seen.items()):
            if len(files) > 1:
                errors.append(
                    f"duplicate card title {norm_title!r} within map: {files}"
                )
        for norm_h, entries in sorted(h2_seen.items()):
            if len(entries) > 1 and norm_h not in BANNED_BOILERPLATE_HEADINGS:
                sample = [f for f, _ in entries[:4]]
                warnings.append(
                    f"repeated H2 heading {entries[0][1]!r} across {len(entries)} cards (e.g. {sample})"
                )

    if args.strict:
        errors.extend(warnings)
        warnings = []

    if args.json:
        print(
            json.dumps(
                {
                    "map": str(map_dir),
                    "cards_checked": len(targets),
                    "concepts": len(concepts),
                    "syntheses": len(syntheses),
                    "errors": errors,
                    "warnings": warnings,
                    "ok": len(errors) == 0,
                },
                indent=2,
            )
        )
    else:
        print(
            f"validate {map_dir.name}: checked={len(targets)} (concepts={len(concepts)}, syntheses={len(syntheses)}) | "
            f"errors={len(errors)} warnings={len(warnings)}"
        )
        for e in errors[: args.max_issues]:
            print(f"  ERROR: {e}")
        if len(errors) > args.max_issues:
            print(f"  ... and {len(errors) - args.max_issues} more errors")
        for w in warnings[: args.max_issues]:
            print(f"  WARN:  {w}")
        if len(warnings) > args.max_issues:
            print(f"  ... and {len(warnings) - args.max_issues} more warnings")

    return 0 if not errors else 1


def cmd_sync(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, errors = load_map(map_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    req_order: list[str] = schema["card_field_order"]
    reformatted = 0
    for group in (concepts, syntheses):
        for _, (path, card) in sorted(group.items()):
            canonical = dump_json(ordered_card(card, req_order))
            if path.read_text(encoding="utf-8") != canonical:
                if not args.dry_run:
                    path.write_text(canonical, encoding="utf-8")
                reformatted += 1

    terms_content = "\n".join(sorted(concepts.keys())) + ("\n" if concepts else "")
    terms_path = map_dir / "terms.txt"
    terms_changed = (
        not terms_path.exists()
        or terms_path.read_text(encoding="utf-8") != terms_content
    )
    if terms_changed and not args.dry_run:
        terms_path.write_text(terms_content, encoding="utf-8")

    synth_changed = False
    if syntheses:
        synth_content = "\n".join(sorted(syntheses.keys())) + "\n"
        synth_path = map_dir / "syntheses.txt"
        synth_changed = (
            not synth_path.exists()
            or synth_path.read_text(encoding="utf-8") != synth_content
        )
        if synth_changed and not args.dry_run:
            synth_path.write_text(synth_content, encoding="utf-8")

    tag = "[dry-run] " if args.dry_run else ""
    print(
        f"{tag}sync {map_dir.name}: concepts={len(concepts)} syntheses={len(syntheses)} "
        f"reformatted={reformatted} terms_updated={terms_changed} syntheses_txt_updated={synth_changed}"
    )
    return 0


def compact_meta(card: dict[str, Any], kind: str) -> dict[str, Any]:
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


def cmd_context(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, errors = load_map(map_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if args.card_id in concepts:
        _, target = concepts[args.card_id]
        target_kind = "concept"
    elif args.card_id in syntheses:
        _, target = syntheses[args.card_id]
        target_kind = "synthesis"
    else:
        print(f"error: card '{args.card_id}' not found in {map_dir}", file=sys.stderr)
        return 2

    all_cards: dict[str, tuple[str, dict[str, Any]]] = {
        k: ("concept", v[1]) for k, v in concepts.items()
    }
    all_cards.update({k: ("synthesis", v[1]) for k, v in syntheses.items()})

    # BFS up to --depth hops for compact neighbor summaries (stripping lesson/widgets!)
    neighbors: dict[str, dict[str, Any]] = {}
    unmaterialized: set[str] = set()
    frontier = deque([(args.card_id, 0)])
    seen = {args.card_id}

    while frontier:
        cur_id, d = frontier.popleft()
        if d >= args.depth:
            continue
        _, cur = all_cards[cur_id]
        for ref in (
            list(cur.get("prerequisites", []))
            + list(cur.get("composed_of", []))
            + list(cur.get("related", []))
        ):
            if ref in seen:
                continue
            seen.add(ref)
            if ref in all_cards:
                n_kind, n_card = all_cards[ref]
                neighbors[ref] = compact_meta(n_card, n_kind)
                frontier.append((ref, d + 1))
            else:
                if ref in cur.get("prerequisites", []):
                    unmaterialized.add(ref)

    budget = word_budget_for(target, schema)
    payload = {
        "target": {
            **{k: target.get(k) for k in schema["card_field_order"] if k != "lesson"},
            "kind": target_kind,
            "lesson_words": len(lesson_body(target.get("lesson", "")).split())
            if target.get("lesson")
            else 0,
            "word_budget": f"{budget[0]}-{budget[1]}" if budget else None,
            "interactive_quiz": "interactive-quiz" in target.get("lesson_tags", []),
        },
        "neighbors": neighbors,
        "unmaterialized_prerequisites": sorted(unmaterialized),
    }

    if args.format == "json":
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        t = payload["target"]
        print(f"TARGET [{t['kind']}]: {t['id']} — {t['title']}")
        print(
            f"  domain={t['domain']} role={t['role']} tier={t['depth_tier']} "
            f"status={t['status']} foundational={t['foundational']} budget={t['word_budget']}w quiz={t['interactive_quiz']}"
        )
        print(f"  description: {t['description']}")
        print(f"  tags: {', '.join(t['tags'])}")
        print(f"  lesson_tags: {', '.join(t['lesson_tags'])}")
        print(f"  prerequisites: {', '.join(t['prerequisites']) or '(none)'}")
        print(f"  composed_of: {', '.join(t['composed_of']) or '(none)'}")
        print(f"  related: {', '.join(t['related']) or '(none)'}")
        if payload["unmaterialized_prerequisites"]:
            print(
                f"  unmaterialized_prereqs: {', '.join(payload['unmaterialized_prerequisites'])}"
            )
        if neighbors:
            print("NEIGHBORS (metadata only):")
            for nid, nm in sorted(neighbors.items()):
                print(f"  - {nid} [{nm['role']}, {nm['status']}]: {nm['description']}")
    return 0


def topo_order(
    cards: dict[str, dict[str, Any]], subset: set[str] | None = None
) -> list[str]:
    nodes = set(cards.keys()) if subset is None else (subset & set(cards.keys()))
    indeg: dict[str, int] = {n: 0 for n in nodes}
    dependents: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        for p in cards[n].get("prerequisites", []):
            if p in nodes:
                indeg[n] += 1
                dependents[p].append(n)

    ready = sorted(n for n, deg in indeg.items() if deg == 0)
    order: list[str] = []
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for dep in dependents[cur]:
            indeg[dep] -= 1
            if indeg[dep] == 0:
                ready.append(dep)
                ready.sort()
    # Append any cycle participants deterministically
    remaining = sorted(nodes - set(order))
    order.extend(remaining)
    return order


def cmd_queue(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, errors = load_map(map_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    cards: dict[str, dict[str, Any]] = {k: v[1] for k, v in concepts.items()}
    cards.update({k: v[1] for k, v in syntheses.items()})

    statuses = Counter(c.get("status") for c in cards.values())
    unmaterialized: Counter[str] = Counter()
    for c in cards.values():
        for p in c.get("prerequisites", []):
            if p not in cards:
                unmaterialized[p] += 1

    subset: set[str] | None = None
    if args.target:
        if args.target not in cards:
            print(
                f"error: target '{args.target}' not found in {map_dir}", file=sys.stderr
            )
            return 2
        subset = set()
        q = deque([args.target])
        while q:
            cur = q.popleft()
            if cur in subset or cur not in cards:
                continue
            subset.add(cur)
            for p in cards[cur].get("prerequisites", []):
                if p in cards and p not in subset:
                    q.append(p)

    ordered = topo_order(cards, subset)
    selected: list[str] = []
    for cid in ordered:
        c = cards[cid]
        if args.mode == "skeleton" and c.get("status") == "skeleton":
            selected.append(cid)
        elif args.mode == "under-budget" and c.get("status") == "generated":
            b = word_budget_for(c, schema)
            w = len(lesson_body(c.get("lesson", "")).split())
            if b and w < b[0]:
                selected.append(cid)
        elif args.mode == "all":
            selected.append(cid)

    if args.mode == "unmaterialized":
        print(
            f"queue {map_dir.name}: unmaterialized prerequisites = {len(unmaterialized)}"
        )
        for pid, cnt in unmaterialized.most_common(args.limit):
            print(f"  {pid} (referenced by {cnt} card(s))")
        return 0

    print(
        f"queue {map_dir.name}: concepts={len(concepts)} syntheses={len(syntheses)} "
        f"statuses={dict(statuses)} unmaterialized_prereqs={len(unmaterialized)}"
    )
    print(f"matching ({args.mode}, bottom-up topological order): {len(selected)}")
    for cid in selected[: args.limit]:
        c = cards[cid]
        kind = "synthesis" if cid in syntheses else "concept"
        b = word_budget_for(c, schema)
        extra = ""
        if c.get("status") == "generated":
            w = len(lesson_body(c.get("lesson", "")).split())
            extra = f" words={w}/{b[0]}-{b[1]}" if b else f" words={w}"
        print(f"  - {cid} [{kind}, {c.get('role')}, {c.get('status')}{extra}]")
    if len(selected) > args.limit:
        print(f"  ... ({len(selected) - args.limit} more)")
    return 0


def parse_csv(val: str | None) -> list[str]:
    if not val:
        return []
    return [x.strip() for x in val.split(",") if x.strip()]


def cmd_scaffold(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    subdir = "syntheses" if args.synthesis else "concepts"
    out_dir = map_dir / subdir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{args.card_id}.json"

    if out_path.exists() and not args.force:
        print(
            f"error: {out_path} already exists (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 1

    prereqs = parse_csv(args.prereqs)
    composed = parse_csv(args.composed_of)
    for c in composed:
        if c not in prereqs:
            prereqs.append(c)
    related = parse_csv(args.related)
    tags = parse_csv(args.tags)
    if args.synthesis and "synthesis" not in tags:
        tags = ["synthesis", *tags]
    ltags = parse_csv(args.lesson_tags) or ["mental-model", "worked-example"]

    card = {
        "id": args.card_id,
        "title": args.title,
        "domain": args.domain,
        "description": args.description,
        "role": "composite"
        if args.synthesis and not args.role
        else (args.role or "primitive"),
        "depth_tier": args.tier,
        "in_scope": not args.out_of_scope,
        "foundational": len(prereqs) == 0,
        "status": "skeleton",
        "tags": tags,
        "lesson_tags": ltags,
        "prerequisites": prereqs,
        "composed_of": composed,
        "related": related,
        "lesson": "",
    }
    ordered = ordered_card(card, schema["card_field_order"])
    out_path.write_text(dump_json(ordered), encoding="utf-8")

    # Sync index files and validate the new card
    sync_ns = argparse.Namespace(map_dir=str(map_dir), dry_run=False)
    cmd_sync(sync_ns, schema)
    val_ns = argparse.Namespace(
        map_dir=str(map_dir), card=args.card_id, strict=False, json=False, max_issues=20
    )
    return cmd_validate(val_ns, schema)


def cmd_write(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    subdir = "syntheses" if args.synthesis else "concepts"
    card_path = map_dir / subdir / f"{args.card_id}.json"
    if not card_path.exists():
        # Auto-detect if user omitted --synthesis
        alt = (
            map_dir
            / ("concepts" if args.synthesis else "syntheses")
            / f"{args.card_id}.json"
        )
        if alt.exists():
            card_path = alt
        else:
            print(f"error: card not found at {card_path}", file=sys.stderr)
            return 2

    card = json.loads(card_path.read_text(encoding="utf-8"))
    if card.get("status") == "edited" and not args.force:
        print(
            f"error: {card_path.name} has status 'edited'; pass --force to overwrite",
            file=sys.stderr,
        )
        return 1

    if args.lesson_file:
        lesson_text = Path(args.lesson_file).read_text(encoding="utf-8").strip()
    elif args.stdin:
        lesson_text = sys.stdin.read().strip()
    else:
        print("error: provide --lesson-file <path> or --stdin", file=sys.stderr)
        return 2

    card["lesson"] = lesson_text
    card["status"] = "generated"

    if args.widgets_file:
        widgets = json.loads(Path(args.widgets_file).read_text(encoding="utf-8"))
        if widgets:
            card["widgets"] = widgets
        else:
            card.pop("widgets", None)
    elif args.clear_widgets:
        card.pop("widgets", None)

    card_path.write_text(
        dump_json(ordered_card(card, schema["card_field_order"])), encoding="utf-8"
    )
    val_ns = argparse.Namespace(
        map_dir=str(map_dir),
        card=args.card_id,
        strict=args.strict,
        json=False,
        max_issues=20,
    )
    return cmd_validate(val_ns, schema)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cmap",
        description="Zero-dependency CLI for validating, syncing, and authoring concept maps.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser(
        "validate",
        help="Validate schema, graph invariants, headings, and pedagogy rules",
    )
    p_val.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_val.add_argument("--card", help="Validate a single card id")
    p_val.add_argument(
        "--strict", action="store_true", help="Treat pedagogy warnings as errors"
    )
    p_val.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )
    p_val.add_argument(
        "--max-issues", type=int, default=30, help="Max issues printed per category"
    )

    p_sync = sub.add_parser(
        "sync",
        help="Canonicalize JSON key order and rewrite sorted terms.txt / syntheses.txt",
    )
    p_sync.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_sync.add_argument(
        "--dry-run", action="store_true", help="Report changes without modifying files"
    )

    p_ctx = sub.add_parser(
        "context", help="Emit a token-efficient Mode B context pack for a target card"
    )
    p_ctx.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_ctx.add_argument("card_id", help="Target card id")
    p_ctx.add_argument(
        "--depth", type=int, default=1, help="Neighbor hop depth (default: 1)"
    )
    p_ctx.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format"
    )

    p_q = sub.add_parser(
        "queue", help="Show map stats and topological generation queue"
    )
    p_q.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_q.add_argument(
        "--target", help="Restrict queue to prerequisite subgraph of this card id"
    )
    p_q.add_argument(
        "--mode",
        choices=("skeleton", "under-budget", "unmaterialized", "all"),
        default="skeleton",
        help="Queue filter mode",
    )
    p_q.add_argument("--limit", type=int, default=25, help="Max items printed")

    p_sc = sub.add_parser(
        "scaffold",
        help="Create a schema-valid skeleton card in concepts/ or syntheses/",
    )
    p_sc.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_sc.add_argument("card_id", help="Kebab-case card id")
    p_sc.add_argument("--title", required=True)
    p_sc.add_argument("--domain", required=True)
    p_sc.add_argument("--description", required=True)
    p_sc.add_argument("--role", default="")
    p_sc.add_argument(
        "--tier", default="primer", choices=("primer", "working", "comprehensive")
    )
    p_sc.add_argument("--tags", required=True, help="Comma-separated kebab-case tags")
    p_sc.add_argument(
        "--lesson-tags",
        default="mental-model,worked-example",
        help="Comma-separated lesson_tags",
    )
    p_sc.add_argument("--prereqs", default="", help="Comma-separated prerequisite ids")
    p_sc.add_argument(
        "--composed-of", default="", help="Comma-separated composed_of ids"
    )
    p_sc.add_argument("--related", default="", help="Comma-separated related ids")
    p_sc.add_argument("--out-of-scope", action="store_true", help="Set in_scope: false")
    p_sc.add_argument(
        "--synthesis",
        action="store_true",
        help="Create standalone synthesis card in syntheses/",
    )
    p_sc.add_argument("--force", action="store_true", help="Overwrite existing card")

    p_wr = sub.add_parser(
        "write",
        help="Safely write lesson + widgets into a card, protecting status=edited",
    )
    p_wr.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_wr.add_argument("card_id", help="Target card id")
    p_wr.add_argument("--lesson-file", help="Path to Markdown lesson file")
    p_wr.add_argument(
        "--stdin", action="store_true", help="Read Markdown lesson from stdin"
    )
    p_wr.add_argument(
        "--widgets-file", help="Optional path to JSON file defining widgets object"
    )
    p_wr.add_argument(
        "--clear-widgets", action="store_true", help="Remove existing widgets key"
    )
    p_wr.add_argument(
        "--synthesis", action="store_true", help="Target syntheses/<id>.json"
    )
    p_wr.add_argument(
        "--force",
        action="store_true",
        help="Allow overwriting a card with status=edited",
    )
    p_wr.add_argument(
        "--strict", action="store_true", help="Fail if pedagogy warnings occur"
    )

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    schema = load_schema()

    if args.cmd == "validate":
        return cmd_validate(args, schema)
    if args.cmd == "sync":
        return cmd_sync(args, schema)
    if args.cmd == "context":
        return cmd_context(args, schema)
    if args.cmd == "queue":
        return cmd_queue(args, schema)
    if args.cmd == "scaffold":
        return cmd_scaffold(args, schema)
    if args.cmd == "write":
        return cmd_write(args, schema)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
