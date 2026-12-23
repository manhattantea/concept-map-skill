"""Lesson layout, prose/code quality, heading economy, and plan inspection."""

from __future__ import annotations

import math
import re
from typing import Any

from .core import (
    BANNED_BOILERPLATE_HEADINGS,
    BOLD_LINE_RE,
    CALLOUT_START_RE,
    CODE_FENCE_RE,
    COMMENT_MARK_RE,
    DASH_PUNCTUATION_RE,
    DEEP_HEADING_RE,
    EXEMPT_SHARED_HEADINGS,
    H2_RE,
    H3_RE,
    INLINE_CODE_RE,
    MIN_STATEMENTS_FOR_STATE_CHECK,
    NON_CODE_FENCE_LANGS,
    PLAIN_NUM_BACKTICK_RE,
    SLOP_PATTERNS,
    STACKED_TITLE_RE,
    STAGE_HEADING_RE,
    STEPPER_GENERIC_LABEL_RE,
    TITLE_STOPWORDS,
    TOKEN_RE,
    WIDGET_FILLER_LEADIN_RE,
    WIDGET_MARKER_RE,
    layout_limits_from,
    normalize_heading,
    strip_code_fences,
)

PLAN_SECTION_LINE_RE = re.compile(
    r"^(?:(?:[-*+]|\d+\.)\s+)?##\s+(.+?)(?:\s*(?:\(~?(\d+)\s*w(?:ords?)?\)|[—-]\s*~?(\d+)\s*w(?:ords?)?))?\s*$",
    re.I,
)
PLAN_SECTION_FALLBACK_RE = re.compile(
    r"^(?:[-*+]|\d+\.)\s+(.+?)\s*(?:\(~?(\d+)\s*w(?:ords?)?\)|[—-]\s*~?(\d+)\s*w(?:ords?)?)\s*$",
    re.I,
)
NO_TERMS_MARKERS = frozenset(
    {
        "none",
        "none.",
        "n/a",
        "na",
        "no new terms",
        "no new terms.",
        "none - only pre-defined terms",
        "none — only pre-defined terms",
        "none (only pre-defined terms)",
        "none (only predefined terms)",
    }
)


def stem_token(tok: str) -> str:
    for suffix in ("ing", "tion", "sion", "ment", "ness", "ed", "es", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            return tok[: -len(suffix)]
    return tok


def content_stems(text: str) -> set[str]:
    cleaned = text.lower().replace("'s", " ").replace("’s", " ")
    return {
        stem_token(t)
        for t in TOKEN_RE.findall(cleaned)
        if t not in TITLE_STOPWORDS and len(t) > 1
    }


def concept_normalized_stems(text: str, card_title_stems: set[str]) -> set[str]:
    raw = content_stems(text)
    if not card_title_stems:
        return raw
    return {"<CONCEPT>" if st in card_title_stems else st for st in raw}


def word_budget_for(
    card: dict[str, Any], schema: dict[str, Any]
) -> tuple[int, int] | None:
    ec = schema.get("lesson_contract", {}).get("effort_calibration", {})
    budgets = ec.get("word_budgets", {})
    role, tier = card.get("role"), card.get("depth_tier")
    if role not in budgets or tier not in budgets[role]:
        return None
    lo, hi = map(int, budgets[role][tier].split("-"))
    if card.get("foundational"):
        mult = float(ec.get("foundational_multiplier", 0.75))
        lo, hi = int(lo * mult), int(hi * mult)
    return lo, hi


def allowed_section_bounds(words: int, limits: dict[str, Any]) -> tuple[int, int]:
    lo_cap, hi_cap = limits["min_content_sections"], limits["max_content_sections"]
    if words <= 0:
        return lo_cap, hi_cap
    min_sec = max(
        lo_cap,
        min(hi_cap, math.ceil(words / limits["words_per_section_floor_divisor"])),
    )
    max_sec = max(
        lo_cap, min(hi_cap, words // limits["words_per_section_ceil_divisor"])
    )
    return min(min_sec, max_sec), max_sec


def max_visual_titles_for(words: int, limits: dict[str, Any]) -> int:
    scaled = int(words * limits["max_titles_per_1000_words"] / 1000.0 + 0.5)
    return max(limits["min_title_allowance"], scaled)


def lesson_body(lesson: str) -> str:
    return re.split(r"^##\s+References\b", lesson, maxsplit=1, flags=re.M | re.I)[0]


def section_word_count(section_text: str) -> int:
    lines = [
        s
        for ln in section_text.splitlines()
        if (s := ln.strip())
        and not s.startswith("::widget[")
        and not re.match(r"^\|[\s:-]+\|$", s)
    ]
    return len(" ".join(lines).split())


def count_prose_paragraphs(section_text: str) -> int:
    cleaned = strip_code_fences(section_text)
    count = 0
    for block in re.split(r"\n\s*\n", cleaned.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        if (
            first == "[CODE_BLOCK]"
            or first.startswith(("#", ">", "::widget[", "|", "$$", "---"))
            or BOLD_LINE_RE.match(first)
            or re.match(r"^(?:[-*+]|\d+\.)\s+", first)
        ):
            continue
        if len(" ".join(lines).split()) >= 10:
            count += 1
    return count


def find_long_paragraphs(uncode_text: str, max_words: int) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for block in re.split(r"\n\s*\n", uncode_text.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        if (
            first == "[CODE_BLOCK]"
            or first.startswith(("#", ">", "::widget[", "|", "$$", "---"))
            or BOLD_LINE_RE.match(first)
            or re.match(r"^(?:[-*+]|\d+\.)\s+", first)
        ):
            continue
        prose_lines: list[str] = []
        for ln in lines:
            if re.match(r"^(?:[-*+]|\d+\.)\s+", ln):
                break
            prose_lines.append(ln)
        joined = " ".join(prose_lines)
        words = len(joined.split())
        if words > max_words:
            found.append((words, joined[:50]))
    return found


def _iter_widget_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_iter_widget_strings(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(_iter_widget_strings(v))
    return out


def parse_callouts(uncode_text: str) -> list[dict[str, Any]]:
    callouts: list[dict[str, Any]] = []
    lines = uncode_text.splitlines()
    i = 0
    while i < len(lines):
        m = CALLOUT_START_RE.match(lines[i].strip())
        if not m:
            i += 1
            continue
        ctype, ctitle = m.group(1).upper(), m.group(2).strip()
        body_lines = [ctitle] if ctitle else []
        i += 1
        while i < len(lines) and lines[i].lstrip().startswith(">"):
            if CALLOUT_START_RE.match(lines[i].strip()):
                break
            body_lines.append(re.sub(r"^>\s?", "", lines[i].lstrip()))
            i += 1
        callouts.append(
            {"type": ctype, "title": ctitle, "words": len(" ".join(body_lines).split())}
        )
    return callouts


def find_bold_pseudo_headings(uncode_text: str) -> list[str]:
    found: list[str] = []
    for block in re.split(r"\n\s*\n", uncode_text.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) == 1 and (m := BOLD_LINE_RE.match(lines[0])):
            found.append(m.group(1).strip())
    return found


def prose_and_code_warnings(
    body: str,
    rel_path: str,
    widgets: dict[str, Any] | None = None,
    max_paragraph_words: int = 75,
) -> list[str]:
    warnings: list[str] = []
    uncode = strip_code_fences(body)
    prose = INLINE_CODE_RE.sub(" ", uncode)
    for label, pat in SLOP_PATTERNS:
        hits = [m.group(0) for m in pat.finditer(prose)]
        if hits:
            warnings.append(
                f"{rel_path}: slop phrase ({label}) x{len(hits)}, e.g. {hits[0]!r}"
            )

    dash_hits = DASH_PUNCTUATION_RE.findall(prose)
    if widgets:
        for text in _iter_widget_strings(widgets):
            dash_hits.extend(DASH_PUNCTUATION_RE.findall(INLINE_CODE_RE.sub(" ", text)))
    if dash_hits:
        warnings.append(
            f"{rel_path}: disallowed em/en dash x{len(dash_hits)}; replace with periods, commas, colons, or parentheses"
        )

    meta_hits = re.findall(
        r"\b(?:running cast|native practitioner surface|bianshi|pudian|yiti duojie)\b|<~>",
        prose,
        re.IGNORECASE,
    )
    if meta_hits:
        unique_hits = sorted({h.lower() for h in meta_hits})
        warnings.append(
            f"{rel_path}: internal authoring jargon ({', '.join(repr(h) for h in unique_hits)}) leaked into reader-facing prose; rewrite in plain student-facing language and keep <~> blocks in <slug>.teach.py"
        )

    for p_words, snippet in find_long_paragraphs(uncode, max_paragraph_words):
        warnings.append(
            f"{rel_path}: prose paragraph exceeds {max_paragraph_words} words ({p_words} words, starting {snippet!r}); split into 1-3 sentence chunks or bullets"
        )

    num_backticks = PLAIN_NUM_BACKTICK_RE.findall(uncode)
    if len(num_backticks) > 3:
        samples = ", ".join(num_backticks[:4])
        warnings.append(
            f"{rel_path}: excessive backticks around plain numbers/quantities (x{len(num_backticks)}, e.g. {samples}); write plain prose numbers without backticks"
        )

    prev_nonempty = ""
    for raw_line in uncode.splitlines():
        sline = raw_line.strip()
        if not sline:
            continue
        if WIDGET_MARKER_RE.fullmatch(sline) and prev_nonempty:
            if WIDGET_FILLER_LEADIN_RE.match(prev_nonempty):
                warnings.append(
                    f"{rel_path}: filler widget lead-in {prev_nonempty!r} before {sline!r}; cut it or replace with a 1-sentence prediction hook"
                )
        prev_nonempty = sline

    if widgets:
        _visual_keys = (
            "items",
            "states",
            "pointers",
            "bytes",
            "highlights",
            "spans",
            "state",
            "changed",
            "active_nodes",
            "visited_nodes",
            "active_edges",
            "action",
        )
        for wid, wspec in widgets.items():
            if not isinstance(wspec, dict) or wspec.get("type") != "stepper":
                continue
            steps = wspec.get("steps")
            if not isinstance(steps, list):
                continue
            prev_visual: dict[str, Any] | None = None
            for idx, step in enumerate(steps, start=1):
                if not isinstance(step, dict):
                    continue
                slabel = str(step.get("label") or "").strip()
                if slabel and (
                    len(slabel.split()) > 5 or STEPPER_GENERIC_LABEL_RE.match(slabel)
                ):
                    warnings.append(
                        f"{rel_path}: widget {wid!r} step {idx} stepper step label {slabel!r} is too long or generic (use 2-4 plain action words, max 5)"
                    )
                snote = str(step.get("note") or "").strip()
                if snote and len(snote.split()) > 35:
                    warnings.append(
                        f"{rel_path}: widget {wid!r} step {idx} stepper step note exceeds 35 words ({len(snote.split())} words); keep to 1-2 short causal sentences"
                    )
                cur_visual = {k: step[k] for k in _visual_keys if k in step}
                if prev_visual is not None and cur_visual and cur_visual == prev_visual:
                    warnings.append(
                        f"{rel_path}: widget {wid!r} step {idx} has identical visual state to previous step; every step must advance visible state"
                    )
                prev_visual = cur_visual

    for m in CODE_FENCE_RE.finditer(body):
        lang = m.group(2).strip().split()[0].lower() if m.group(2).strip() else ""
        if lang in NON_CODE_FENCE_LANGS:
            continue
        lines = [ln.strip() for ln in m.group(3).splitlines() if ln.strip()]
        statements = [ln for ln in lines if not COMMENT_MARK_RE.match(ln)]
        if (
            any(COMMENT_MARK_RE.search(ln) for ln in lines)
            or len(statements) < MIN_STATEMENTS_FOR_STATE_CHECK
        ):
            continue
        if body[m.end() :].lstrip().startswith(("```", "~~~")):
            continue
        warnings.append(
            f"{rel_path}: code block ({len(statements)} statements, starting {statements[0][:40]!r}) "
            "shows no resulting state; add inline state comments (e.g. '# a == [1, 2, [3]]') or an output block"
        )
    return warnings


def heading_shape_warnings(
    items: list[tuple[str, str]], rel_path: str, limits: dict[str, Any]
) -> list[str]:
    warnings: list[str] = []
    for h_kind, h_title in items:
        h_words = len(h_title.split())
        if h_words > limits["max_heading_words"]:
            warnings.append(
                f"{rel_path}: heading '{h_kind} {h_title}' exceeds {limits['max_heading_words']} words ({h_words} words)"
            )
        if STACKED_TITLE_RE.search(h_title):
            warnings.append(
                f"{rel_path}: heading '{h_kind} {h_title}' stacks two titles with ': ' or ' — '; state one single idea"
            )
    return warnings


def title_overlap_warnings(
    card: dict[str, Any],
    titled_items: list[tuple[str, str]],
    rel_path: str,
    limits: dict[str, Any],
) -> list[str]:
    warnings: list[str] = []
    card_title = (card.get("title") or "").strip()
    card_stems = content_stems(card_title)
    norm_sets: list[tuple[str, str, set[str]]] = []
    for kind, text in titled_items:
        nstems = concept_normalized_stems(text, card_stems)
        if card_stems and not (nstems - {"<CONCEPT>"}):
            warnings.append(
                f"{rel_path}: {kind} title {text!r} merely echoes card title {card_title!r} without adding a distinct subgoal"
            )
        norm_sets.append((kind, text, nstems))

    jaccard_cap = limits["max_title_stem_jaccard"]
    for i, (k1, t1, s1) in enumerate(norm_sets):
        if not s1:
            continue
        for k2, t2, s2 in norm_sets[i + 1 :]:
            if not s2:
                continue
            sim = len(s1 & s2) / len(s1 | s2)
            if sim >= jaccard_cap:
                warnings.append(
                    f"{rel_path}: repeated/overlapping titles ({int(sim * 100)}% stem overlap >= {int(jaccard_cap * 100)}%): {k1} {t1!r} vs {k2} {t2!r}"
                )
    return warnings


def inspect_lesson_layout(
    card: dict[str, Any],
    lesson: str,
    widgets: dict[str, Any] | None,
    rel_path: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    limits = layout_limits_from(schema)
    errors: list[str] = []
    warnings: list[str] = []
    content_headings: list[tuple[str, str]] = []

    stripped = lesson.lstrip()
    first_line = stripped.splitlines()[0] if stripped else ""
    if first_line.startswith("# "):
        errors.append(
            f"{rel_path}: lesson starts with H1 ('# '); must start at Section 1 '## ' heading"
        )
    elif not first_line.startswith("## "):
        warnings.append(
            f"{rel_path}: lesson has unheaded text before Section 1 '## ' heading"
        )

    uncode_full = strip_code_fences(lesson)
    all_h2s = [m.group(1).strip() for m in H2_RE.finditer(uncode_full)]
    if not any(normalize_heading(h) == "references" for h in all_h2s):
        errors.append(f"{rel_path}: missing mandatory bottom '## References' section")

    body = lesson_body(lesson)
    uncode_body = strip_code_fences(body)
    body_words = len(body.split())
    budget = word_budget_for(card, schema)

    if budget:
        if body_words < budget[0]:
            warnings.append(
                f"{rel_path}: body prose under budget ({body_words} words < {budget[0]} floor for {card.get('role')}/{card.get('depth_tier')})"
            )
        upper_cap = int(budget[1] * limits["word_budget_upper_multiplier"])
        if body_words > upper_cap:
            warnings.append(
                f"{rel_path}: body prose exceeds soft ceiling ({body_words} words > {upper_cap} max for {card.get('role')}/{card.get('depth_tier')})"
            )

    body_h2s = list(H2_RE.finditer(uncode_body))
    raw_h2s = list(H2_RE.finditer(body))
    use_raw = len(raw_h2s) == len(body_h2s)
    min_sec_words = (
        limits["min_section_words_short_foundational"]
        if (card.get("foundational") and budget and budget[0] < 600)
        else limits["min_section_words"]
    )

    content_h2_titles: list[str] = []
    sections_report: list[dict[str, Any]] = []

    for idx, m in enumerate(body_h2s):
        h_title = m.group(1).strip()
        nh = normalize_heading(h_title)
        if nh in BANNED_BOILERPLATE_HEADINGS or STAGE_HEADING_RE.match(h_title):
            errors.append(f"{rel_path}: banned boilerplate H2 heading '## {h_title}'")

        u_end = (
            body_h2s[idx + 1].start() if idx + 1 < len(body_h2s) else len(uncode_body)
        )
        uncode_sec = uncode_body[m.end() : u_end]
        if use_raw:
            r_end = raw_h2s[idx + 1].start() if idx + 1 < len(raw_h2s) else len(body)
            raw_sec = body[raw_h2s[idx].end() : r_end]
        else:
            raw_sec = uncode_sec

        sec_words = section_word_count(raw_sec)
        pcount = count_prose_paragraphs(raw_sec)
        sub_h3s = list(H3_RE.finditer(uncode_sec))
        h3_reports = [
            {
                "title": sm.group(1).strip(),
                "words": section_word_count(
                    uncode_sec[
                        sm.end() : (
                            sub_h3s[s_idx + 1].start()
                            if s_idx + 1 < len(sub_h3s)
                            else len(uncode_sec)
                        )
                    ]
                ),
            }
            for s_idx, sm in enumerate(sub_h3s)
        ]

        exempt = nh in EXEMPT_SHARED_HEADINGS
        sections_report.append(
            {
                "title": h_title,
                "exempt": exempt,
                "words": sec_words,
                "paragraphs": pcount,
                "h3s": h3_reports,
            }
        )
        if exempt:
            continue

        content_headings.append((nh, h_title))
        content_h2_titles.append(h_title)
        if pcount < limits["min_prose_paragraphs_per_section"]:
            warnings.append(
                f"{rel_path}: section '## {h_title}' has only {pcount} full prose paragraph(s) (target >= {limits['min_prose_paragraphs_per_section']})"
            )
        if sec_words < min_sec_words:
            warnings.append(
                f"{rel_path}: section '## {h_title}' is too thin ({sec_words} words < {min_sec_words} minimum)"
            )
        if sub_h3s and sec_words < limits["min_section_words_for_h3"]:
            warnings.append(
                f"{rel_path}: section '## {h_title}' uses ### subheadings inside a <{limits['min_section_words_for_h3']}-word section ({sec_words} words)"
            )
        for hr in h3_reports:
            if hr["words"] < limits["min_h3_words"]:
                warnings.append(
                    f"{rel_path}: subheading '### {hr['title']}' is too thin ({hr['words']} words < {limits['min_h3_words']} minimum)"
                )

    min_sec, max_sec = allowed_section_bounds(body_words, limits)
    if not (min_sec <= len(content_h2_titles) <= max_sec):
        warnings.append(
            f"{rel_path}: content ## section count ({len(content_h2_titles)}) outside length-calibrated range [{min_sec}..{max_sec}] for {body_words} body words"
        )

    for dm in DEEP_HEADING_RE.finditer(uncode_body):
        warnings.append(
            f"{rel_path}: deep heading '{dm.group(0).strip()}' disallowed (max heading depth is ###)"
        )

    all_h3_titles = [m.group(1).strip() for m in H3_RE.finditer(uncode_body)]
    warnings.extend(
        heading_shape_warnings(
            [("##", t) for t in content_h2_titles]
            + [("###", t) for t in all_h3_titles],
            rel_path,
            limits,
        )
    )

    callouts = parse_callouts(uncode_body)
    non_solution = [c for c in callouts if c["type"] != "SOLUTION"]
    max_callouts = (
        limits["max_callouts_comprehensive"]
        if (
            card.get("depth_tier") == "comprehensive"
            and card.get("role") in ("operation", "composite")
        )
        else limits["max_callouts_default"]
    )
    if len(non_solution) > max_callouts:
        warnings.append(
            f"{rel_path}: too many callout boxes ({len(non_solution)} > {max_callouts} limit); prefer flowing prose"
        )
    for c in non_solution:
        if c["words"] < limits["min_callout_words"]:
            warnings.append(
                f"{rel_path}: callout [!{c['type']}] is too brief ({c['words']} words < {limits['min_callout_words']} minimum); fold short remarks into prose"
            )

    bold_pseudo = find_bold_pseudo_headings(uncode_body)
    for bp in bold_pseudo:
        warnings.append(
            f"{rel_path}: standalone bold line '**{bp}**' acts as a pseudo-heading; integrate into paragraph prose"
        )
    widget_dict = widgets if isinstance(widgets, dict) else {}
    warnings.extend(
        prose_and_code_warnings(
            body,
            rel_path,
            widgets=widget_dict,
            max_paragraph_words=int(limits.get("max_paragraph_words", 75)),
        )
    )
    titled_widgets = [
        (wid, wt)
        for wid, wspec in widget_dict.items()
        if isinstance(wspec, dict) and (wt := (wspec.get("title") or "").strip())
    ]

    non_ref_h2 = sum(1 for h in all_h2s if normalize_heading(h) != "references")
    visual_titles = (
        non_ref_h2
        + len(all_h3_titles)
        + len(callouts)
        + len(bold_pseudo)
        + len(titled_widgets)
    )
    max_titles = max_visual_titles_for(body_words, limits)
    if visual_titles > max_titles:
        warnings.append(
            f"{rel_path}: visual title count ({visual_titles}: h2={non_ref_h2}, h3={len(all_h3_titles)}, callouts={len(callouts)}, widgets={len(titled_widgets)}, bold={len(bold_pseudo)}) exceeds budget ({max_titles} max for {body_words} words)"
        )

    titled_items: list[tuple[str, str]] = (
        [("##", t) for t in content_h2_titles]
        + [("###", t) for t in all_h3_titles]
        + [(f"[!{c['type']}]", c["title"]) for c in callouts if c["title"]]
        + [(f"widget:{wid}", wt) for wid, wt in titled_widgets]
    )
    warnings.extend(title_overlap_warnings(card, titled_items, rel_path, limits))

    # Duplicate paragraph detection (catches stitched-tail / copy-pasted blocks)
    seen_paras: dict[str, str] = {}
    for para in re.split(r"\n\s*\n", uncode_body):
        p = para.strip()
        words = p.split()
        if (
            not p
            or p.startswith(("#", ">", "-", "*", "|", "::widget["))
            or len(words) < 15
            or len({w.lower() for w in words}) < 5
        ):
            continue
        norm_p = re.sub(r"\s+", " ", p).lower()
        if norm_p in seen_paras:
            warnings.append(
                f"{rel_path}: duplicate paragraph detected ({p[:55]!r}...); remove repeated prose"
            )
        else:
            seen_paras[norm_p] = p

    # Broken LaTeX detection (double-escaped commands or control-char corruption)
    for m_math in re.finditer(
        r"(\$\$[\s\S]*?\$\$|\$(?!\s)[^$\n]+?(?<!\s)\$)", uncode_body
    ):
        span = m_math.group(0)
        if re.search(r"\\\\[A-Za-z]+|[\x07\x08\x0c]|\t(?:heta|imes|ext|au)", span):
            errors.append(
                f"{rel_path}: broken LaTeX escaping in {span[:45]!r} (double backslash or control character)"
            )
            break

    # Arrow-chain recap check on the final non-exempt content ## section
    h2_matches = list(H2_RE.finditer(uncode_body))
    final_content_text = ""
    for idx_m, hm in enumerate(h2_matches):
        h_name = hm.group(1).strip()
        if normalize_heading(h_name) in EXEMPT_SHARED_HEADINGS:
            continue
        end_pos = (
            h2_matches[idx_m + 1].start()
            if idx_m + 1 < len(h2_matches)
            else len(uncode_body)
        )
        final_content_text = uncode_body[hm.end() : end_pos]
    if final_content_text:
        for raw_ln in final_content_text.splitlines():
            clean_ln = INLINE_CODE_RE.sub(" ", raw_ln).strip()
            if not clean_ln or clean_ln.startswith(("#", "|", "::widget[")):
                continue
            if len(re.findall(r"(?:->|→)", clean_ln)) >= 2:
                warnings.append(
                    f"{rel_path}: condensed arrow chain in closing section ({clean_ln[:55]!r}...); write full causal sentences instead"
                )
                break

    # Self-wikilink detection
    card_id = (card.get("id") or "").strip()
    if card_id and re.search(
        rf"\[\[{re.escape(card_id)}(?:\|[^\]\n]+)?\]\]", uncode_body
    ):
        warnings.append(
            f"{rel_path}: self-wikilink '[[{card_id}]]' inside its own lesson body"
        )

    return {
        "errors": errors,
        "warnings": warnings,
        "content_headings": content_headings,
        "body_words": body_words,
        "budget": budget,
        "allowed_sections": (min_sec, max_sec),
        "content_h2_count": len(content_h2_titles),
        "visual_titles": visual_titles,
        "max_visual_titles": max_titles,
        "sections": sections_report,
        "callouts": callouts,
        "titled_widgets": titled_widgets,
        "bold_pseudo": bold_pseudo,
    }


def inspect_lesson_plan(
    card: dict[str, Any],
    plan_text: str,
    rel_path: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Validate a pre-writing lesson plan before prose is drafted."""
    limits = layout_limits_from(schema)
    errors: list[str] = []
    warnings: list[str] = []

    buckets: dict[str, list[str]] = {
        "terms": [],
        "definition": [],
        "cast": [],
        "targets": [],
        "roadblocks": [],
        "contrast": [],
        "non_case": [],
    }
    sections: list[tuple[str, int | None]] = []
    has_terms_header = False
    mode = ""

    header_specs = (
        (
            "terms",
            r"^(?:new\s+)?terms?(?:\s+to\s+define(?:\s+on\s+first\s+use)?)?\s*:\s*(.*)$",
        ),
        ("definition", r"^(?:definition|what\s+it\s+is|core\s+definition)\s*:\s*(.*)$"),
        ("cast", r"^(?:minimal\s+)?(?:running\s+)?cast\s*:\s*(.*)$"),
        ("targets", r"^(?:can-?do\s+)?targets?\s*:\s*(.*)$"),
        ("roadblocks", r"^roadblocks?\s*:\s*(.*)$"),
        (
            "contrast",
            r"^(?:contrast|boundary(?:\s+case)?|counter-?example)\s*:\s*(.*)$",
        ),
        ("non_case", r"^(?:non-?case|look-?alike(?:\s+non-?case)?)\s*:\s*(.*)$"),
    )

    for raw_line in plan_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched_header = False
        for key, pat in header_specs:
            if m := re.match(pat, line, re.I):
                if key == "terms":
                    has_terms_header = True
                if rest := m.group(1).strip():
                    buckets[key].append(rest)
                mode = key
                matched_header = True
                break
        if matched_header:
            continue
        if re.match(r"^(?:sections?|headings?|outline)\s*:\s*$", line, re.I):
            mode = "sections"
            continue
        if sm := PLAN_SECTION_LINE_RE.match(line):
            w_str = sm.group(2) or sm.group(3)
            sections.append((sm.group(1).strip(), int(w_str) if w_str else None))
            continue
        if mode == "sections" and (sm := PLAN_SECTION_FALLBACK_RE.match(line)):
            w_str = sm.group(2) or sm.group(3)
            sections.append((sm.group(1).strip(), int(w_str) if w_str else None))
            continue

        item = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", line).strip()
        if not item:
            continue
        if mode in buckets:
            buckets[mode].append(item)
        elif mode == "sections":
            warnings.append(
                f"{rel_path}: plan: section line {line!r} should start with '## <Heading> (~<words>w)'"
            )

    content_titles = [
        t for t, _ in sections if normalize_heading(t) not in EXEMPT_SHARED_HEADINGS
    ]
    if not content_titles:
        errors.append(
            f"{rel_path}: plan: no sections found (add '## <Heading> (~<words>w)' lines)"
        )
    for t in content_titles:
        if normalize_heading(
            t
        ) in BANNED_BOILERPLATE_HEADINGS or STAGE_HEADING_RE.match(t):
            errors.append(f"{rel_path}: banned boilerplate H2 heading '## {t}'")

    h2_pairs = [("##", t) for t in content_titles]
    warnings.extend(heading_shape_warnings(h2_pairs, rel_path, limits))
    warnings.extend(title_overlap_warnings(card, h2_pairs, rel_path, limits))

    budget = word_budget_for(card, schema)
    planned_total = sum(
        w
        for t, w in sections
        if w is not None and normalize_heading(t) not in EXEMPT_SHARED_HEADINGS
    )
    ref_words = planned_total or (int((budget[0] + budget[1]) / 2) if budget else 1000)
    min_sec, max_sec = allowed_section_bounds(ref_words, limits)
    if content_titles and not (min_sec <= len(content_titles) <= max_sec):
        warnings.append(
            f"{rel_path}: content ## section count ({len(content_titles)}) outside length-calibrated range [{min_sec}..{max_sec}] for {ref_words} body words"
        )

    min_sec_words = (
        limits["min_section_words_short_foundational"]
        if (card.get("foundational") and budget and budget[0] < 600)
        else limits["min_section_words"]
    )
    for t, w in sections:
        if (
            normalize_heading(t) not in EXEMPT_SHARED_HEADINGS
            and w is not None
            and w < min_sec_words
        ):
            warnings.append(
                f"{rel_path}: section '## {t}' is too thin ({w} words < {min_sec_words} minimum)"
            )
    if budget and planned_total > 0:
        if planned_total < budget[0]:
            warnings.append(
                f"{rel_path}: body prose under budget ({planned_total} words < {budget[0]} floor for {card.get('role')}/{card.get('depth_tier')})"
            )
        upper_cap = int(budget[1] * limits["word_budget_upper_multiplier"])
        if planned_total > upper_cap:
            warnings.append(
                f"{rel_path}: body prose exceeds soft ceiling ({planned_total} words > {upper_cap} max for {card.get('role')}/{card.get('depth_tier')})"
            )

    meaningful_terms = [
        cleaned
        for raw_item in buckets["terms"]
        if (cleaned := re.sub(r"^(?:[-*+]|\d+\.)\s+", "", raw_item).strip())
        and normalize_heading(cleaned) not in NO_TERMS_MARKERS
    ]
    if not has_terms_header or not buckets["terms"]:
        warnings.append(
            f"{rel_path}: plan: terms list missing (add 'Terms: none' or list each new non-prior term with a plain-language gloss)"
        )
    else:
        for term_item in meaningful_terms:
            if not re.search(r"(?:[:=]|—|–|\s-\s)\s*\S", term_item):
                warnings.append(
                    f"{rel_path}: plan: terms entry {term_item!r} must pair the term with a plain-language definition ('term: gloss')"
                )

    definition_text = " ".join(d.strip() for d in buckets["definition"] if d.strip())
    if not definition_text:
        warnings.append(
            f"{rel_path}: plan: missing opening definition (add 'Definition: <plain-language what-it-is, where-it-lives, what-it-answers sentence>')"
        )
    cast_text = " ".join(c.strip() for c in buckets["cast"] if c.strip())
    if "failure-driven" in (card.get("lesson_tags") or []) and not cast_text:
        warnings.append(
            f"{rel_path}: plan: missing running cast (add 'Cast: <minimal domain cast reused across sections>')"
        )
    if not (1 <= len(buckets["targets"]) <= 3):
        warnings.append(
            f"{rel_path}: plan: can-do targets count ({len(buckets['targets'])}) must be 1..3"
        )
    if not (2 <= len(buckets["roadblocks"]) <= 3):
        warnings.append(
            f"{rel_path}: plan: roadblocks count ({len(buckets['roadblocks'])}) must be 2..3"
        )
    if not buckets["contrast"]:
        warnings.append(f"{rel_path}: plan: missing contrast/boundary case")
    if not buckets["non_case"]:
        warnings.append(f"{rel_path}: plan: missing non-case (look-alike)")

    return {
        "errors": errors,
        "warnings": warnings,
        "definition": definition_text,
        "cast": cast_text,
        "targets": buckets["targets"],
        "sections": [{"title": t, "planned_words": w} for t, w in sections],
        "terms": meaningful_terms,
        "content_h2_count": len(content_titles),
        "allowed_sections": (min_sec, max_sec),
        "planned_words": planned_total,
        "budget": budget,
        "roadblocks": buckets["roadblocks"],
        "contrast": buckets["contrast"],
        "non_case": buckets["non_case"],
    }
