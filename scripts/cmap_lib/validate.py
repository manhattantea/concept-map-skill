"""Card and map validation (schema, DAG cycles, layout, and term grounding)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any

from .core import (
    BANNED_BOILERPLATE_HEADINGS,
    KEBAB_RE,
    WIDGET_MARKER_RE,
    WIKILINK_RE,
    issue_label,
    load_map,
    split_strict,
    strip_code_fences,
)
from .graph import compute_layers, find_cycles
from .layout import inspect_lesson_layout
from .terms import find_term_violations


def validate_single_card(
    stem: str,
    card: dict[str, Any],
    rel_path: str,
    is_synthesis: bool,
    schema: dict[str, Any],
    all_concept_ids: set[str],
    all_synthesis_ids: set[str],
    cards_by_id: dict[str, dict[str, Any]] | None = None,
    layers: dict[str, int] | None = None,
) -> tuple[list[str], list[str], list[tuple[str, str]], dict[str, Any] | None]:
    errors: list[str] = []
    warnings: list[str] = []
    content_headings: list[tuple[str, str]] = []
    layout_info: dict[str, Any] | None = None

    req_order: list[str] = schema["card_field_order"]
    keys = list(card.keys())
    expected_keys = req_order + [k for k in ("plan", "widgets") if k in keys]
    if keys != expected_keys:
        missing = [k for k in req_order if k not in card]
        extra = [k for k in keys if k not in req_order and k not in ("plan", "widgets")]
        if missing or extra:
            errors.append(
                f"{rel_path}: schema keys mismatch (missing={missing}, extra={extra})"
            )
        else:
            errors.append(f"{rel_path}: keys are out of canonical schema order")
    if "plan" in card:
        pv = card["plan"]
        if isinstance(pv, str):
            if not pv.strip():
                errors.append(
                    f"{rel_path}: optional 'plan' field must be a non-empty string or object"
                )
        elif isinstance(pv, dict):
            valid_plan = bool(pv)
            for k, v in pv.items():
                if not isinstance(k, str):
                    valid_plan = False
                elif k == "prereqs_reused" and isinstance(v, dict):
                    if not all(
                        isinstance(pk, str) and isinstance(pdesc, str)
                        for pk, pdesc in v.items()
                    ):
                        valid_plan = False
                elif isinstance(v, list):
                    if not all(isinstance(item, str) for item in v):
                        valid_plan = False
                else:
                    valid_plan = False
            if not valid_plan:
                errors.append(
                    f"{rel_path}: optional 'plan' object must map string keys to lists of strings (or prereqs_reused map)"
                )
            else:
                s2_syms = pv.get("step2_new_symbols")
                if isinstance(s2_syms, list) and len(s2_syms) > 3:
                    errors.append(
                        f"{rel_path}: plan step2_new_symbols has {len(s2_syms)} items (max 3 new symbols in Section 2)"
                    )
                pr_val = pv.get("prereqs_reused")
                declared_prereqs = set(card.get("prerequisites") or [])
                if isinstance(pr_val, dict):
                    for pid, ref in pr_val.items():
                        if declared_prereqs and pid not in declared_prereqs:
                            warnings.append(
                                f"{rel_path}: plan prereqs_reused '{pid}' is not listed in prerequisites"
                            )
                        if ref and re.search(r"[=<>±∑∫∂∇*]|/(?![a-z])", ref):
                            warnings.append(
                                f"{rel_path}: plan prereqs_reused refresher for '{pid}' contains formula/symbol; use 4-8 plain words"
                            )
                elif isinstance(pr_val, list):
                    for pid in pr_val:
                        if declared_prereqs and pid not in declared_prereqs:
                            warnings.append(
                                f"{rel_path}: plan prereqs_reused '{pid}' is not listed in prerequisites"
                            )
        else:
            errors.append(
                f"{rel_path}: optional 'plan' field must be a non-empty string or object"
            )

    cid = card.get("id")
    if not isinstance(cid, str) or cid != stem:
        errors.append(f"{rel_path}: id {cid!r} must match filename stem {stem!r}")
    elif not KEBAB_RE.match(cid):
        errors.append(f"{rel_path}: id {cid!r} is not kebab-case")

    if not isinstance(card.get("title"), str) or not card["title"].strip():
        errors.append(f"{rel_path}: title must be a non-empty string")
    if not isinstance(card.get("domain"), str) or not KEBAB_RE.match(card["domain"]):
        errors.append(f"{rel_path}: domain {card.get('domain')!r} must be kebab-case")

    desc = card.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append(f"{rel_path}: description must be non-empty")
    elif len(desc.split()) > 20:
        errors.append(
            f"{rel_path}: description exceeds 20 words ({len(desc.split())} words)"
        )

    if card.get("role") not in schema["roles"]:
        errors.append(f"{rel_path}: invalid role {card.get('role')!r}")
    if card.get("depth_tier") not in schema["depth_tiers"]:
        errors.append(f"{rel_path}: invalid depth_tier {card.get('depth_tier')!r}")
    if not isinstance(card.get("in_scope"), bool):
        errors.append(f"{rel_path}: in_scope must be boolean")
    if not isinstance(card.get("foundational"), bool):
        errors.append(f"{rel_path}: foundational must be boolean")
    status = card.get("status")
    if status not in schema["status_values"]:
        errors.append(f"{rel_path}: invalid status {status!r}")

    tags = card.get("tags")
    if not isinstance(tags, list) or not (2 <= len(tags) <= 5):
        errors.append(f"{rel_path}: tags must contain 2-5 kebab-case strings")
    elif bad_tags := [
        t for t in tags if not isinstance(t, str) or not KEBAB_RE.match(t)
    ]:
        errors.append(f"{rel_path}: non-kebab tags {bad_tags}")

    ltags = card.get("lesson_tags")
    if not isinstance(ltags, list) or len(ltags) < 1:
        errors.append(f"{rel_path}: lesson_tags must contain at least 1 valid enum")
    elif bad_ltags := [t for t in ltags if t not in schema["lesson_tags"]]:
        errors.append(f"{rel_path}: invalid lesson_tags {bad_ltags}")

    prereqs, comp, related = (
        card.get("prerequisites"),
        card.get("composed_of"),
        card.get("related"),
    )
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
        if missing_comp := [c for c in comp if c not in prereqs]:
            errors.append(
                f"{rel_path}: composed_of entries missing from prerequisites: {missing_comp}"
            )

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
        if isinstance(comp, list) and (
            srefs := [c for c in comp if c in all_synthesis_ids]
        ):
            errors.append(
                f"{rel_path}: synthesis composed_of must point to regular concepts, not syntheses {srefs}"
            )
    else:
        for fname, val in (("prerequisites", prereqs), ("composed_of", comp)):
            if isinstance(val, list) and (
                bad := [x for x in val if x in all_synthesis_ids]
            ):
                errors.append(
                    f"{rel_path}: regular concept cannot reference synthesis card(s) in {fname}: {bad}"
                )

    lesson, widgets = card.get("lesson"), card.get("widgets")
    if not isinstance(lesson, str):
        errors.append(f"{rel_path}: lesson must be a string")
        return errors, warnings, content_headings, None

    if status == "skeleton":
        if lesson != "":
            errors.append(f"{rel_path}: skeleton card must have empty lesson")
        if widgets:
            errors.append(f"{rel_path}: skeleton card must not define widgets")
    elif status in ("generated", "edited"):
        if not lesson.strip():
            errors.append(f"{rel_path}: {status} card must have non-empty lesson")
        else:
            uncode_full = strip_code_fences(lesson)
            markers = WIDGET_MARKER_RE.findall(uncode_full)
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
                "> [!SOLUTION]" in uncode_full
                and isinstance(ltags, list)
                and "interactive-quiz" not in ltags
            ):
                errors.append(
                    f"{rel_path}: > [!SOLUTION] emitted without 'interactive-quiz' in lesson_tags"
                )

            layout_info = inspect_lesson_layout(
                card, lesson, widget_dict, rel_path, schema
            )
            errors.extend(layout_info["errors"])
            warnings.extend(layout_info["warnings"])
            content_headings.extend(layout_info["content_headings"])

            known = (
                all_concept_ids
                | all_synthesis_ids
                | set(prereqs or [])
                | set(related or [])
            )
            for link in sorted(set(WIKILINK_RE.findall(uncode_full)) - known):
                warnings.append(
                    f"{rel_path}: wikilink [[{link}]] does not match any card or declared prerequisite/related id"
                )

    if cards_by_id:
        for hit in find_term_violations(card, cards_by_id, layers=layers):
            if hit["kind"] == "banned":
                warnings.append(
                    f"{rel_path}: {hit['where']}: banned higher-layer term '{hit['term']}' "
                    f"(card '{hit['card_id']}' is at L{hit['term_layer']} vs current L{hit['card_layer']}); "
                    "remove it and use neutral everyday examples instead"
                )
            else:
                warnings.append(
                    f"{rel_path}: {hit['where']}: undefined term '{hit['term']}' "
                    f"(card '{hit['card_id']}' at L{hit['term_layer']} is not in prerequisite closure); "
                    "gloss it explicitly ('term (plain meaning)'), add it to prerequisites, or avoid it"
                )

    return errors, warnings, content_headings, layout_info


def _check_index_file(
    path: Path, expected_ids: set[str], label: str, required: bool
) -> list[str]:
    if not path.exists():
        return [f"missing {label}"] if required else []
    listed = [
        ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    expected = sorted(expected_ids)
    if listed == expected:
        return []
    missing = sorted(expected_ids - set(listed))
    extra = sorted(set(listed) - expected_ids)
    return [
        f"{label} out of sync (listed={len(listed)}, expected={len(expected)}, missing={missing[:5]}, extra={extra[:5]})"
    ]


def graph_health_advisories(mdata: Any, layers: dict[str, int]) -> list[str]:
    """Non-blocking Mode A / map-wide curriculum-shape advisories."""
    advisories: list[str] = []
    concepts = {cid: card for cid, (_, card) in mdata.concepts.items()}
    in_scope = {cid: c for cid, c in concepts.items() if c.get("in_scope")}
    if len(in_scope) < 4:
        return advisories

    out_deg: dict[str, int] = defaultdict(int)
    unmat_refs: dict[str, int] = defaultdict(int)
    for cid, card in concepts.items():
        for p in card.get("prerequisites", []):
            if p in concepts:
                out_deg[p] += 1
            else:
                unmat_refs[p] += 1

    for cid, card in sorted(in_scope.items()):
        prereqs = card.get("prerequisites", [])
        in_map_prereqs = [p for p in prereqs if p in concepts]
        if not in_map_prereqs and out_deg.get(cid, 0) == 0:
            advisories.append(
                f"concepts/{cid}.json: graph-health: orphan in-scope card (0 in-map prerequisites and 0 dependents)"
            )
        if len(prereqs) > 6:
            advisories.append(
                f"concepts/{cid}.json: graph-health: high prerequisite fan-in ({len(prereqs)} > 6); consider an intermediate composite"
            )
        cur_layer = layers.get(cid, 0)
        for p in in_map_prereqs:
            jump = cur_layer - layers.get(p, 0)
            if jump >= 3:
                advisories.append(
                    f"concepts/{cid}.json: graph-health: layer jump L{layers.get(p, 0)} -> L{cur_layer} from '{p}' (gap={jump}); check for missing bridge concept"
                )
                break

    tiers = {c.get("depth_tier") for c in in_scope.values()}
    if tiers & {"working", "comprehensive"}:
        roles_present = {c.get("role") for c in in_scope.values()}
        missing_roles = [
            r for r in ("operation", "constraint", "property") if r not in roles_present
        ]
        if missing_roles:
            advisories.append(
                f"map: graph-health: missing role coverage for working/comprehensive map ({', '.join(missing_roles)})"
            )

    for pid, cnt in sorted(unmat_refs.items(), key=lambda kv: (-kv[1], kv[0])):
        if cnt >= 3:
            advisories.append(
                f"map: graph-health: unmaterialized prerequisite hotspot '{pid}' referenced by {cnt} cards"
            )
    return advisories


def cmd_validate(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    mdata = load_map(map_dir)
    errors = list(mdata.errors)
    warnings: list[str] = []

    if not args.card:
        errors.extend(
            _check_index_file(
                map_dir / "terms.txt", mdata.concept_ids, "terms.txt", True
            )
        )
        if mdata.syntheses:
            errors.extend(
                _check_index_file(
                    map_dir / "syntheses.txt",
                    mdata.synthesis_ids,
                    "syntheses.txt",
                    True,
                )
            )

    if args.card:
        resolved = mdata.resolve(args.card)
        if not resolved:
            print(f"error: card '{args.card}' not found in {map_dir}", file=sys.stderr)
            return 2
        targets = [(args.card, *resolved)]
    else:
        targets = mdata.all_entries()

    cards_by_id = mdata.cards_by_id
    layers = compute_layers(cards_by_id)
    titles_seen: dict[str, list[str]] = defaultdict(list)
    h2_seen: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for stem, path, card, is_synth in targets:
        rel = str(path.relative_to(map_dir))
        c_err, c_warn, headings, _ = validate_single_card(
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
        errors.extend(c_err)
        warnings.extend(c_warn)
        if title := (card.get("title") or "").strip().lower():
            titles_seen[title].append(rel)
        for nh, raw_h in headings:
            h2_seen[nh].append((rel, raw_h))

    if not args.card:
        for cyc in find_cycles(cards_by_id):
            errors.append(f"prerequisite cycle detected: {' -> '.join(cyc)}")
        for norm_title, files in sorted(titles_seen.items()):
            if len(files) > 1:
                errors.append(
                    f"duplicate card title {norm_title!r} within map: {files}"
                )
        for norm_h, entries in sorted(h2_seen.items()):
            if len(entries) > 1 and norm_h not in BANNED_BOILERPLATE_HEADINGS:
                warnings.append(
                    f"repeated H2 heading {entries[0][1]!r} across {len(entries)} cards (e.g. {[f for f, _ in entries[:4]]})"
                )
        warnings.extend(graph_health_advisories(mdata, layers))

    errors, warnings = split_strict(errors, warnings, args.strict)

    if args.json:
        print(
            json.dumps(
                {
                    "map": str(map_dir),
                    "cards_checked": len(targets),
                    "concepts": len(mdata.concepts),
                    "syntheses": len(mdata.syntheses),
                    "errors": errors,
                    "warnings": warnings,
                    "ok": len(errors) == 0,
                },
                indent=2,
            )
        )
    else:
        print(
            f"validate {map_dir.name}: checked={len(targets)} (concepts={len(mdata.concepts)}, "
            f"syntheses={len(mdata.syntheses)}) | errors={len(errors)} warnings={len(warnings)}"
        )
        for e in errors[: args.max_issues]:
            print(f"  ERROR: {e}")
        if len(errors) > args.max_issues:
            print(f"  ... and {len(errors) - args.max_issues} more errors")
        for w in warnings[: args.max_issues]:
            print(f"  {issue_label(w, False)} {w}")
        if len(warnings) > args.max_issues:
            print(f"  ... and {len(warnings) - args.max_issues} more warnings")
    return 0 if not errors else 1
