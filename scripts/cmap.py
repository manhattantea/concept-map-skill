#!/usr/bin/env python3
"""cmap.py — Bundled zero-dependency CLI for the `concept-map` skill.

Commands:
  validate        Validate schema, graph invariants, title economy, and pedagogy rules.
  lint            Pre-flight validate & title-economy lint a candidate lesson before writing.
  outline         Inspect the title tree and per-section word counts of a card or map.
  sync            Canonicalize JSON key order and deterministically regenerate terms.txt / syntheses.txt.
  context         Emit a compact, token-efficient context pack for Mode B lesson generation.
  queue           Compute topological generation queue, layout-upgrade queue, or missing prerequisites.
  scaffold        Deterministically create a schema-valid skeleton card (regular or synthesis).
  scaffold-batch  Create or update many skeleton cards at once from compact TSV or JSONL/JSON.
  extract         Export a card's Markdown lesson (and optional widgets JSON) for editing.
  write           Validate first, then safely inject Markdown lesson (and optional widgets) into a card.
  delete          Permanently clear selected lessons or delete selected cards.
  reset           Archive failing or selected lessons and revert cards to valid skeletons.
  brief           Emit a self-contained single-card writer prompt for a fresh subagent.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = SKILL_ROOT / "references" / "schema.json"

KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.M)
H2_RE = re.compile(r"^##\s+(.+)$", re.M)
H3_RE = re.compile(r"^###\s+(.+)$", re.M)
DEEP_HEADING_RE = re.compile(r"^#{4,}\s+(.+)$", re.M)
WIDGET_MARKER_RE = re.compile(r"::widget\[([a-zA-Z0-9_-]+)\]")
WIKILINK_RE = re.compile(r"\[\[([a-z0-9-]+)(?:\|[^\]]+)?\]\]")
FENCE_RE = re.compile(r"^([`~]{3,})[^\n]*\n.*?\n\1[ \t]*$", re.M | re.S)
CALLOUT_START_RE = re.compile(r"^>\s*\[!([A-Z]+)\][ \t]*(.*)$")
BOLD_LINE_RE = re.compile(r"^\*\*([^*\n]{2,90})\*\*:?[ \t]*$")
STACKED_TITLE_RE = re.compile(r"(?::\s+|\s+—\s+|\s+--\s+)")
TOKEN_RE = re.compile(r"[a-z0-9]+")
CODE_FENCE_RE = re.compile(r"^([`~]{3,})([^\n]*)\n(.*?)\n\1[ \t]*$", re.M | re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
COMMENT_MARK_RE = re.compile(r"(#|//|--|/\*)")
NON_CODE_FENCE_LANGS = {
    "text",
    "txt",
    "plaintext",
    "console",
    "output",
    "shell-session",
    "json",
    "yaml",
    "yml",
    "toml",
    "csv",
    "diff",
    "markdown",
    "md",
    "mermaid",
    "math",
}
MIN_STATEMENTS_FOR_STATE_CHECK = 3

# Mechanical anti-slop phrases (warnings only; kept narrow to avoid false positives).
SLOP_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "syllabus opener",
        re.compile(
            r"\b(?:in this (?:section|lesson|chapter|card)|by the end of this|"
            r"now that we(?:'ve| have)? (?:covered|seen|learned)|"
            r"let'?s (?:dive|explore|take a (?:closer )?look))\b",
            re.I,
        ),
    ),
    (
        "hype word",
        re.compile(
            r"\b(?:delve[sd]?|delving|tapestry|pivotal|paramount|seamless(?:ly)?|"
            r"game-?changer|unlock(?:s|ing)? the power)\b",
            re.I,
        ),
    ),
    (
        "telegraphed contrast",
        re.compile(
            r"\b(?:it'?s|it is|this is|that'?s) not (?:just |merely |only )?"
            r"[^.;:!?\n]{1,40}?[,;—–]\s*(?:it'?s|it is|but)\b",
            re.I,
        ),
    ),
]

# Stable rule ids for lint messages: (rule_id, category, message pattern).
# Category "length" is review-only: it never blocks --strict and never triggers a reset.
ISSUE_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (rid, cat, re.compile(pat))
    for rid, cat, pat in (
        ("under-budget", "length", r"body prose under budget"),
        ("over-ceiling", "length", r"exceeds soft ceiling"),
        ("boilerplate-heading", "structure", r"banned boilerplate H2"),
        ("h1-start", "structure", r"starts with H1"),
        ("unheaded-intro", "structure", r"unheaded text before"),
        ("missing-references", "structure", r"missing mandatory bottom"),
        ("section-count", "structure", r"content ## section count"),
        ("thin-paragraphs", "depth", r"full prose paragraph"),
        ("thin-section", "depth", r"section '## .*' is too thin"),
        ("thin-subheading", "depth", r"subheading '### .*' is too thin"),
        ("h3-in-short-section", "titles", r"uses ### subheadings"),
        ("deep-heading", "titles", r"deep heading"),
        ("long-heading", "titles", r"heading '.*' exceeds \d+ words"),
        ("stacked-title", "titles", r"stacks two titles"),
        ("too-many-callouts", "titles", r"too many callout boxes"),
        ("short-callout", "titles", r"callout \[!.*is too brief"),
        ("bold-pseudo-heading", "titles", r"standalone bold line"),
        ("title-budget", "titles", r"visual title count"),
        ("title-echo", "titles", r"merely echoes card title"),
        ("title-overlap", "titles", r"repeated/overlapping titles"),
        ("repeated-h2-across-cards", "titles", r"repeated H2 heading"),
        ("wikilink", "links", r"wikilink \[\["),
        ("undefined-term", "terms", r"undefined term"),
        ("prose-slop", "prose", r"slop phrase"),
        ("code-state", "prose", r"shows no resulting state"),
        ("plan-terms", "plan", r"plan: terms"),
        ("plan-targets", "plan", r"plan: can-do targets"),
        ("plan-roadblocks", "plan", r"plan: roadblocks"),
        ("plan-contrast", "plan", r"plan: missing (?:contrast|non-case)"),
        ("plan-format", "plan", r"plan: (?:no sections|section line)"),
        ("widgets", "schema", r"widget|SOLUTION|quiz"),
    )
]

# One-line repair hints per rule id. Never quote the failing text back to the writer.
RULE_HINTS: dict[str, str] = {
    "under-budget": "Lesson ran short; add depth through a sharper boundary case or richer transfer, never filler.",
    "over-ceiling": "Lesson ran long; cut repetition and side tangents.",
    "boilerplate-heading": "Headings were stamped template labels; name what each section does for this specific concept.",
    "h1-start": "Start directly with the first '## ' heading.",
    "unheaded-intro": "Start directly with the first '## ' heading; no preamble.",
    "missing-references": "End with '## References' listing verified sources.",
    "section-count": "Section count did not fit the lesson length; merge or split sections to match the allowed range.",
    "thin-paragraphs": "Sections leaned on lists or callouts; give each section at least 2 full prose paragraphs.",
    "thin-section": "Some sections were thin; merge them or develop the worked trace.",
    "thin-subheading": "Subsections were thin; fold them into the parent section's prose.",
    "h3-in-short-section": "Subheadings appeared in short sections; use plain prose transitions instead.",
    "deep-heading": "Use only '##' and '###' headings.",
    "long-heading": "Headings were too long; keep each heading to one idea in 8 words or fewer.",
    "stacked-title": "Headings glued two titles with ': ' or ' — '; keep one idea per heading.",
    "too-many-callouts": "Too many callout boxes; move worked traces and warnings into prose.",
    "short-callout": "Callouts were too short; fold short remarks into prose.",
    "bold-pseudo-heading": "Standalone bold lines acted as headings; integrate them into paragraphs.",
    "title-budget": "Too many visual titles; use fewer headings, callouts, and titled widgets.",
    "title-echo": "Headings only restated the card title; give each a distinct subgoal.",
    "title-overlap": "Headings repeated each other's wording; vary them by naming each section's job.",
    "repeated-h2-across-cards": "Headings were copied across cards; write concept-specific headings.",
    "wikilink": "Wikilinks pointed at unknown ids; link only to declared prerequisites, related cards, or existing cards.",
    "undefined-term": "A map term outside the prerequisite closure appeared without a plain-language first-use definition; define it on first use, add it to prerequisites, or avoid it.",
    "prose-slop": "Prose used filler phrases; open on the concrete point and state claims plainly.",
    "code-state": "Code blocks hid their resulting state; show values after each changing line with inline comments or an output block.",
    "plan-terms": "The plan omitted or malformed its Terms list; write 'Terms: none' or pair each new non-prior term with a plain-language gloss ('term: gloss').",
    "schema": "Card failed schema checks; fix the reported fields.",
    "widgets": "Widget markers and the widgets object disagreed; keep them in sync.",
}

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
    "orient",
    "orientation",
    "work",
    "worked example",
    "generalize",
    "generalization",
    "transfer",
    "application",
}

EXEMPT_SHARED_HEADINGS = {
    "references",
    "check your understanding",
}

TITLE_STOPWORDS = {
    "a",
    "an",
    "the",
    "of",
    "in",
    "on",
    "at",
    "to",
    "for",
    "by",
    "with",
    "from",
    "into",
    "across",
    "over",
    "under",
    "between",
    "through",
    "about",
    "after",
    "before",
    "during",
    "without",
    "within",
    "and",
    "or",
    "vs",
    "versus",
    "is",
    "are",
    "was",
    "were",
    "be",
    "being",
    "been",
    "as",
    "it",
    "its",
    "this",
    "that",
    "these",
    "those",
    "what",
    "how",
    "why",
    "when",
    "where",
    "which",
    "who",
    "you",
    "your",
    "we",
    "our",
    "can",
    "let",
    "lets",
    "do",
    "does",
}


def load_schema() -> dict[str, Any]:
    if not SCHEMA_PATH.exists():
        raise SystemExit(f"error: schema not found at {SCHEMA_PATH}")
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def layout_limits_from(schema: dict[str, Any]) -> dict[str, Any]:
    raw = schema.get("lesson_contract", {}).get("layout_limits", {})
    return {
        "min_content_sections": int(raw.get("min_content_sections", 2)),
        "max_content_sections": int(raw.get("max_content_sections", 5)),
        "words_per_section_floor_divisor": int(
            raw.get("words_per_section_floor_divisor", 750)
        ),
        "words_per_section_ceil_divisor": int(
            raw.get("words_per_section_ceil_divisor", 250)
        ),
        "min_section_words": int(raw.get("min_section_words", 220)),
        "min_section_words_short_foundational": int(
            raw.get("min_section_words_short_foundational", 200)
        ),
        "min_prose_paragraphs_per_section": int(
            raw.get("min_prose_paragraphs_per_section", 2)
        ),
        "max_heading_words": int(raw.get("max_heading_words", 8)),
        "max_titles_per_1000_words": float(raw.get("max_titles_per_1000_words", 5.0)),
        "min_title_allowance": int(raw.get("min_title_allowance", 3)),
        "max_title_stem_jaccard": float(raw.get("max_title_stem_jaccard", 0.6)),
        "max_callouts_default": int(raw.get("max_callouts_default", 2)),
        "max_callouts_comprehensive": int(raw.get("max_callouts_comprehensive", 3)),
        "min_callout_words": int(raw.get("min_callout_words", 40)),
        "min_section_words_for_h3": int(raw.get("min_section_words_for_h3", 550)),
        "min_h3_words": int(raw.get("min_h3_words", 150)),
        "word_budget_upper_multiplier": float(
            raw.get("word_budget_upper_multiplier", 1.35)
        ),
    }


def normalize_heading(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def strip_code_fences(text: str) -> str:
    return FENCE_RE.sub("\n[CODE_BLOCK]\n", text)


def cards_by_id_from(
    concepts: dict[str, tuple[Path, dict[str, Any]]],
    syntheses: dict[str, tuple[Path, dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    cards: dict[str, dict[str, Any]] = {k: v[1] for k, v in concepts.items()}
    cards.update({k: v[1] for k, v in syntheses.items()})
    return cards


def prerequisite_closure(
    card_id: str, cards_by_id: dict[str, dict[str, Any]]
) -> set[str]:
    """All transitive prerequisites of card_id (excluding card_id itself)."""
    seen: set[str] = set()
    stack = list(cards_by_id.get(card_id, {}).get("prerequisites", []))
    while stack:
        pid = stack.pop()
        if pid == card_id or pid in seen:
            continue
        seen.add(pid)
        parent = cards_by_id.get(pid)
        if parent:
            stack.extend(parent.get("prerequisites", []))
    return seen


def term_title_variants(card: dict[str, Any]) -> list[str]:
    """Canonical title plus parenthetical aliases (for example 'Policy Network (Actor)')."""
    title = str(card.get("title") or "").strip()
    if not title:
        return []
    aliases = re.findall(r"\(([^()]+)\)", title)
    base = re.sub(r"\s*\([^()]*\)", "", title).strip()
    candidates = [base, *aliases]
    out: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        cleaned = re.sub(r"\s+", " ", raw).strip(" ,")
        norm = cleaned.lower()
        if len(re.sub(r"[^a-z0-9]", "", norm)) < 3:
            continue
        if norm not in seen:
            seen.add(norm)
            out.append(cleaned)
    return out


def term_match_pattern(raw_term: str) -> str | None:
    tokens = re.findall(r"[a-z0-9]+", raw_term.lower())
    if not tokens:
        return None
    parts: list[str] = []
    for idx, tok in enumerate(tokens):
        if idx == len(tokens) - 1:
            if tok.endswith("y") and len(tok) > 1:
                parts.append(re.escape(tok[:-1]) + r"(?:y|ies)")
            elif tok.endswith("s"):
                parts.append(re.escape(tok) + r"(?:es)?")
            else:
                parts.append(re.escape(tok) + r"(?:s|es)?")
        else:
            parts.append(re.escape(tok))
    return (
        r"(?<![a-z0-9-])"
        + r"[\s-]+".join(parts)
        + r"(?![a-z0-9-])"
    )


def build_term_lexicon(
    cards_by_id: dict[str, dict[str, Any]],
    exclude_card_id: str,
    allowed_card_ids: set[str],
) -> list[tuple[str, str, str]]:
    """Return (card_id, raw_variant, regex_pattern) for all map terms not defined prior."""
    lexicon: list[tuple[str, str, str]] = []
    for cid, card in sorted(cards_by_id.items()):
        if cid == exclude_card_id or cid in allowed_card_ids:
            continue
        for raw in term_title_variants(card):
            pat = term_match_pattern(raw)
            if pat:
                lexicon.append((cid, raw, pat))
    return lexicon


SENTENCE_BOUNDARY_RE = re.compile(r"(?:(?<=[.!?])\s+|\n+)")


def sentence_around(text: str, pos: int) -> str:
    start = 0
    for m in SENTENCE_BOUNDARY_RE.finditer(text[:pos]):
        start = m.end()
    m = SENTENCE_BOUNDARY_RE.search(text, pos)
    end = m.start() if m else len(text)
    return text[start:end]


def locally_defined(sentence: str, raw_term: str) -> bool:
    """Heuristic: is the term given a plain-language definition in this sentence?"""
    tpat = term_match_pattern(raw_term)
    if not tpat:
        return False
    s = sentence.lower()
    patterns = (
        rf"{tpat}\s+(?:is|are|was|were|means|refers to|denotes|describes|represents|measures|signals|expresses|stands for|captures|tracks|counts|records|gives|holds|names)\b",
        rf"{tpat}\s*(?:\([^)]{{2,}}\)|—|–|\s-\s|,\s*(?:a|an|the|meaning|which|or|i\.e\.)\b)",
        rf"{tpat}\s*:\s+\S",
        rf"\b(?:call(?:ed|s)?|define[ds]?|name[ds]?|term(?:ed)?|known as|referred to as)\b[^.!?\n]{{0,80}}{tpat}",
        rf"\(\s*(?:a|an|the)\s+{tpat}\s*\)",
    )
    return any(re.search(p, s) for p in patterns)


WIKILINK_FULL_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def wikilink_visible_text(text: str) -> str:
    """Replace wikilinks with their visible label so hidden targets are not scanned."""
    def repl(m: re.Match[str]) -> str:
        label = (m.group(2) or "").strip()
        if label:
            return label
        return m.group(1).replace("-", " ")

    return WIKILINK_FULL_RE.sub(repl, text)


def find_undefined_terms(
    card: dict[str, Any],
    cards_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Find map-card terms used in description/lesson without prior definition."""
    card_id = str(card.get("id") or "")
    if not cards_by_id:
        return []
    allowed = prerequisite_closure(card_id, cards_by_id)
    lexicon = build_term_lexicon(cards_by_id, card_id, allowed)
    if not lexicon:
        return []

    desc = wikilink_visible_text(str(card.get("description") or ""))
    lesson = str(card.get("lesson") or "")
    body = (
        wikilink_visible_text(strip_code_fences(lesson_body(lesson)))
        if lesson
        else ""
    )

    def first_occurrences(segment: str) -> dict[str, tuple[int, str]]:
        found: dict[str, tuple[int, str]] = {}
        if not segment:
            return found
        for cid, raw, pat in lexicon:
            m = re.search(pat, segment, re.I)
            if not m:
                continue
            prev = found.get(cid)
            if prev is None or m.start() < prev[0]:
                found[cid] = (m.start(), raw)
        return found

    hits: list[dict[str, str]] = []
    defined_in_desc: set[str] = set()
    for cid, (pos, raw) in sorted(
        first_occurrences(desc).items(), key=lambda kv: kv[1][0]
    ):
        if locally_defined(sentence_around(desc, pos), raw):
            defined_in_desc.add(cid)
        else:
            hits.append(
                {"card_id": cid, "term": raw, "where": "description"}
            )

    for cid, (pos, raw) in sorted(
        first_occurrences(body).items(), key=lambda kv: kv[1][0]
    ):
        if cid in defined_in_desc:
            continue
        if locally_defined(sentence_around(body, pos), raw):
            continue
        hits.append({"card_id": cid, "term": raw, "where": "lesson"})

    return hits


def stem_token(tok: str) -> str:
    for suffix in ("ing", "tion", "sion", "ment", "ness", "ed", "es", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            return tok[: -len(suffix)]
    return tok


def content_stems(text: str) -> set[str]:
    cleaned = text.lower().replace("'s", " ").replace("’s", " ")
    tokens = TOKEN_RE.findall(cleaned)
    return {stem_token(t) for t in tokens if t not in TITLE_STOPWORDS and len(t) > 1}


def concept_normalized_stems(text: str, card_title_stems: set[str]) -> set[str]:
    raw = content_stems(text)
    if not card_title_stems:
        return raw
    out: set[str] = set()
    for st in raw:
        if st in card_title_stems:
            out.add("<CONCEPT>")
        else:
            out.add(st)
    return out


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


def allowed_section_bounds(words: int, limits: dict[str, Any]) -> tuple[int, int]:
    lo_cap = limits["min_content_sections"]
    hi_cap = limits["max_content_sections"]
    if words <= 0:
        return lo_cap, hi_cap
    min_sec = max(
        lo_cap,
        min(hi_cap, math.ceil(words / limits["words_per_section_floor_divisor"])),
    )
    max_sec = max(
        lo_cap, min(hi_cap, words // limits["words_per_section_ceil_divisor"])
    )
    if min_sec > max_sec:
        min_sec = max_sec
    return min_sec, max_sec


def max_visual_titles_for(words: int, limits: dict[str, Any]) -> int:
    scaled = int(words * limits["max_titles_per_1000_words"] / 1000.0 + 0.5)
    return max(limits["min_title_allowance"], scaled)


def lesson_body(lesson: str) -> str:
    parts = re.split(r"^##\s+References\b", lesson, maxsplit=1, flags=re.M | re.I)
    return parts[0]


def section_word_count(section_text: str) -> int:
    lines: list[str] = []
    for ln in section_text.splitlines():
        stripped = ln.strip()
        if not stripped:
            continue
        if stripped.startswith("::widget["):
            continue
        if re.match(r"^\|[\s:-]+\|$", stripped):
            continue
        lines.append(stripped)
    return len(" ".join(lines).split())


def count_prose_paragraphs(section_text: str) -> int:
    cleaned = strip_code_fences(section_text)
    blocks = re.split(r"\n\s*\n", cleaned.strip())
    count = 0
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        if (
            first == "[CODE_BLOCK]"
            or first.startswith("#")
            or first.startswith(">")
            or first.startswith("::widget[")
            or first.startswith("|")
            or first.startswith("$$")
            or first.startswith("---")
            or BOLD_LINE_RE.match(first)
            or re.match(r"^[-*+]\s+", first)
            or re.match(r"^\d+\.\s+", first)
        ):
            continue
        if len(" ".join(lines).split()) >= 15:
            count += 1
    return count


def parse_callouts(uncode_text: str) -> list[dict[str, Any]]:
    callouts: list[dict[str, Any]] = []
    lines = uncode_text.splitlines()
    i = 0
    while i < len(lines):
        m = CALLOUT_START_RE.match(lines[i].strip())
        if not m:
            i += 1
            continue
        ctype = m.group(1).upper()
        ctitle = m.group(2).strip()
        body_lines: list[str] = []
        if ctitle:
            body_lines.append(ctitle)
        i += 1
        while i < len(lines) and lines[i].lstrip().startswith(">"):
            inner = re.sub(r"^>\s?", "", lines[i].lstrip())
            if CALLOUT_START_RE.match(lines[i].strip()):
                break
            body_lines.append(inner)
            i += 1
        words = len(" ".join(body_lines).split())
        callouts.append({"type": ctype, "title": ctitle, "words": words})
    return callouts


def find_bold_pseudo_headings(uncode_text: str) -> list[str]:
    found: list[str] = []
    blocks = re.split(r"\n\s*\n", uncode_text.strip())
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) == 1:
            m = BOLD_LINE_RE.match(lines[0])
            if m:
                found.append(m.group(1).strip())
    return found


def issue_rule(message: str) -> tuple[str, str]:
    """Map a lint message to its stable (rule_id, category)."""
    for rid, cat, pat in ISSUE_RULES:
        if pat.search(message):
            return rid, cat
    return "schema", "schema"


def is_length_issue(message: str) -> bool:
    return issue_rule(message)[1] == "length"


def split_strict(
    errors: list[str], warnings: list[str], strict: bool
) -> tuple[list[str], list[str]]:
    """Promote warnings to errors under --strict, except review-only length issues."""
    if not strict:
        return list(errors), list(warnings)
    promoted = [w for w in warnings if not is_length_issue(w)]
    review = [w for w in warnings if is_length_issue(w)]
    return list(errors) + promoted, review


def needs_rewrite(errors: list[str], warnings: list[str]) -> bool:
    """True when a card has errors or any non-length warning."""
    return bool(errors) or any(not is_length_issue(w) for w in warnings)


def rule_counts(messages: list[str]) -> dict[str, int]:
    return dict(Counter(issue_rule(m)[0] for m in messages).most_common())


def issue_label(message: str, is_error: bool) -> str:
    if is_error:
        return "ERROR: "
    return "REVIEW:" if is_length_issue(message) else "WARN:  "


def prose_and_code_warnings(body: str, rel_path: str) -> list[str]:
    """Flag mechanical slop phrases in prose and code blocks that hide their state."""
    warnings: list[str] = []
    prose = INLINE_CODE_RE.sub(" ", strip_code_fences(body))
    for label, pat in SLOP_PATTERNS:
        hits = [m.group(0) for m in pat.finditer(prose)]
        if hits:
            warnings.append(
                f"{rel_path}: slop phrase ({label}) x{len(hits)}, e.g. {hits[0]!r}"
            )

    for m in CODE_FENCE_RE.finditer(body):
        lang = m.group(2).strip().split()[0].lower() if m.group(2).strip() else ""
        if lang in NON_CODE_FENCE_LANGS:
            continue
        lines = [ln.strip() for ln in m.group(3).splitlines() if ln.strip()]
        has_comment = any(COMMENT_MARK_RE.search(ln) for ln in lines)
        statements = [ln for ln in lines if not COMMENT_MARK_RE.match(ln)]
        if has_comment or len(statements) < MIN_STATEMENTS_FOR_STATE_CHECK:
            continue
        after = body[m.end() :].lstrip()
        if after.startswith(("```", "~~~")):
            continue
        warnings.append(
            f"{rel_path}: code block ({len(statements)} statements, starting {statements[0][:40]!r}) "
            "shows no resulting state; add inline state comments (e.g. '# a == [1, 2, [3]]') or an output block"
        )
    return warnings


def heading_shape_warnings(
    items: list[tuple[str, str]], rel_path: str, limits: dict[str, Any]
) -> list[str]:
    """Flag over-long headings and colon/dash-stacked double titles."""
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
    """Flag bare card-title echoes and pairwise stem overlap between titles."""
    warnings: list[str] = []
    card_title = (card.get("title") or "").strip()
    card_stems = content_stems(card_title)
    norm_sets: list[tuple[str, str, set[str]]] = []
    for kind, text in titled_items:
        nstems = concept_normalized_stems(text, card_stems)
        extra = nstems - {"<CONCEPT>"}
        if card_stems and not extra:
            warnings.append(
                f"{rel_path}: {kind} title {text!r} merely echoes card title {card_title!r} without adding a distinct subgoal"
            )
        norm_sets.append((kind, text, nstems))

    jaccard_cap = limits["max_title_stem_jaccard"]
    for i in range(len(norm_sets)):
        k1, t1, s1 = norm_sets[i]
        if not s1:
            continue
        for j in range(i + 1, len(norm_sets)):
            k2, t2, s2 = norm_sets[j]
            if not s2:
                continue
            union = s1 | s2
            if not union:
                continue
            sim = len(s1 & s2) / len(union)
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

    stripped_lesson = lesson.lstrip()
    first_line = stripped_lesson.splitlines()[0] if stripped_lesson else ""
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
    has_refs = any(normalize_heading(h) == "references" for h in all_h2s)
    if not has_refs:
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

    body_h2_matches = list(H2_RE.finditer(uncode_body))
    content_h2_titles: list[str] = []
    sections_report: list[dict[str, Any]] = []

    raw_body_h2_matches = list(H2_RE.finditer(body))
    use_raw_slices = len(raw_body_h2_matches) == len(body_h2_matches)

    min_sec_words = (
        limits["min_section_words_short_foundational"]
        if (card.get("foundational") and budget and budget[0] < 600)
        else limits["min_section_words"]
    )

    for idx, m in enumerate(body_h2_matches):
        h_title = m.group(1).strip()
        nh = normalize_heading(h_title)
        if nh in BANNED_BOILERPLATE_HEADINGS:
            errors.append(f"{rel_path}: banned boilerplate H2 heading '## {h_title}'")

        u_start = m.end()
        u_end = (
            body_h2_matches[idx + 1].start()
            if idx + 1 < len(body_h2_matches)
            else len(uncode_body)
        )
        uncode_sec = uncode_body[u_start:u_end]

        if use_raw_slices:
            r_start = raw_body_h2_matches[idx].end()
            r_end = (
                raw_body_h2_matches[idx + 1].start()
                if idx + 1 < len(raw_body_h2_matches)
                else len(body)
            )
            raw_sec = body[r_start:r_end]
        else:
            raw_sec = uncode_sec

        sec_words = section_word_count(raw_sec)
        pcount = count_prose_paragraphs(raw_sec)
        sub_h3s = list(H3_RE.finditer(uncode_sec))
        h3_reports: list[dict[str, Any]] = []

        for s_idx, sm in enumerate(sub_h3s):
            sh_title = sm.group(1).strip()
            s_start = sm.end()
            s_end = (
                sub_h3s[s_idx + 1].start()
                if s_idx + 1 < len(sub_h3s)
                else len(uncode_sec)
            )
            sh_words = section_word_count(uncode_sec[s_start:s_end])
            h3_reports.append({"title": sh_title, "words": sh_words})

        sections_report.append(
            {
                "title": h_title,
                "exempt": nh in EXEMPT_SHARED_HEADINGS,
                "words": sec_words,
                "paragraphs": pcount,
                "h3s": h3_reports,
            }
        )

        if nh in EXEMPT_SHARED_HEADINGS:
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
    if len(content_h2_titles) < min_sec or len(content_h2_titles) > max_sec:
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
    non_solution_callouts = [c for c in callouts if c["type"] != "SOLUTION"]
    max_callouts = (
        limits["max_callouts_comprehensive"]
        if (
            card.get("depth_tier") == "comprehensive"
            and card.get("role") in ("operation", "composite")
        )
        else limits["max_callouts_default"]
    )
    if len(non_solution_callouts) > max_callouts:
        warnings.append(
            f"{rel_path}: too many callout boxes ({len(non_solution_callouts)} > {max_callouts} limit); prefer flowing prose"
        )
    for c in non_solution_callouts:
        if c["words"] < limits["min_callout_words"]:
            warnings.append(
                f"{rel_path}: callout [!"
                f"{c['type']}] is too brief ({c['words']} words < {limits['min_callout_words']} minimum); fold short remarks into prose"
            )

    bold_pseudo = find_bold_pseudo_headings(uncode_body)
    for bp in bold_pseudo:
        warnings.append(
            f"{rel_path}: standalone bold line '**{bp}**' acts as a pseudo-heading; integrate into paragraph prose"
        )
    warnings.extend(prose_and_code_warnings(body, rel_path))

    widget_dict = widgets if isinstance(widgets, dict) else {}
    titled_widgets: list[tuple[str, str]] = []
    for wid, wspec in widget_dict.items():
        if isinstance(wspec, dict):
            wt = (wspec.get("title") or "").strip()
            if wt:
                titled_widgets.append((wid, wt))

    non_ref_h2_count = sum(1 for h in all_h2s if normalize_heading(h) != "references")
    visual_titles = (
        non_ref_h2_count
        + len(all_h3_titles)
        + len(callouts)
        + len(bold_pseudo)
        + len(titled_widgets)
    )
    max_titles = max_visual_titles_for(body_words, limits)
    if visual_titles > max_titles:
        warnings.append(
            f"{rel_path}: visual title count ({visual_titles}: h2={non_ref_h2_count}, h3={len(all_h3_titles)}, callouts={len(callouts)}, widgets={len(titled_widgets)}, bold={len(bold_pseudo)}) exceeds budget ({max_titles} max for {body_words} words)"
        )

    # Card-title echo and pairwise title overlap checks
    titled_items: list[tuple[str, str]] = []
    for t in content_h2_titles:
        titled_items.append(("##", t))
    for t in all_h3_titles:
        titled_items.append(("###", t))
    for c in callouts:
        if c["title"]:
            titled_items.append((f"[!{c['type']}]", c["title"]))
    for wid, wt in titled_widgets:
        titled_items.append((f"widget:{wid}", wt))
    warnings.extend(title_overlap_warnings(card, titled_items, rel_path, limits))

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
    cards_by_id: dict[str, dict[str, Any]] | None = None,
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
            for link in set(WIKILINK_RE.findall(uncode_full)):
                if link not in known:
                    warnings.append(
                        f"{rel_path}: wikilink [[{link}]] does not match any card or declared prerequisite/related id"
                    )

    if cards_by_id:
        for hit in find_undefined_terms(card, cards_by_id):
            warnings.append(
                f"{rel_path}: {hit['where']}: undefined term '{hit['term']}' "
                f"(card '{hit['card_id']}' is not in prerequisite closure and has no plain-language definition at first use); "
                "define it on first use, add it to prerequisites, or avoid it"
            )

    return errors, warnings, content_headings


def cmd_validate(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    errors: list[str] = list(load_errors)
    warnings: list[str] = []

    all_concept_ids = set(concepts.keys())
    all_synthesis_ids = set(syntheses.keys())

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
    cards_by_id = cards_by_id_from(concepts, syntheses)

    for stem, path, card, is_synth in targets:
        rel = str(path.relative_to(map_dir))
        c_err, c_warn, headings = validate_single_card(
            stem,
            card,
            rel,
            is_synth,
            schema,
            all_concept_ids,
            all_synthesis_ids,
            cards_by_id,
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

    errors, warnings = split_strict(errors, warnings, args.strict)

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
            print(f"  {issue_label(w, False)} {w}")
        if len(warnings) > args.max_issues:
            print(f"  ... and {len(warnings) - args.max_issues} more warnings")

    return 0 if not errors else 1


def resolve_card_entry(
    map_dir: Path,
    card_id: str,
    concepts: dict[str, tuple[Path, dict[str, Any]]],
    syntheses: dict[str, tuple[Path, dict[str, Any]]],
) -> tuple[Path, dict[str, Any], bool] | None:
    if card_id in concepts:
        p, d = concepts[card_id]
        return p, d, False
    if card_id in syntheses:
        p, d = syntheses[card_id]
        return p, d, True
    return None


PLAN_SECTION_LINE_RE = re.compile(
    r"^(?:[-*+]\s+)?##\s+(.+?)(?:\s*(?:\(~?(\d+)\s*w(?:ords?)?\)|[—-]\s*~?(\d+)\s*w(?:ords?)?))?\s*$",
    re.I,
)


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

    targets: list[str] = []
    sections: list[tuple[str, int | None]] = []
    terms_items: list[str] = []
    has_terms_header = False
    roadblocks: list[str] = []
    contrast_items: list[str] = []
    non_case_items: list[str] = []

    mode = ""
    for raw_line in plan_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()

        def _capture_inline(prefix_re: str, dest: list[str]) -> bool:
            m = re.match(prefix_re, line, re.I)
            if not m:
                return False
            rest = m.group(1).strip()
            if rest:
                dest.append(rest)
            return True

        if _capture_inline(
            r"^(?:new\s+)?terms?(?:\s+to\s+define(?:\s+on\s+first\s+use)?)?\s*:\s*(.*)$",
            terms_items,
        ):
            has_terms_header = True
            mode = "terms"
            continue
        if _capture_inline(r"^(?:can-?do\s+)?targets?\s*:\s*(.*)$", targets):
            mode = "targets"
            continue
        if re.match(r"^(?:sections?|headings?|outline)\s*:\s*$", low):
            mode = "sections"
            continue
        if _capture_inline(r"^roadblocks?\s*:\s*(.*)$", roadblocks):
            mode = "roadblocks"
            continue
        if _capture_inline(
            r"^(?:contrast|boundary(?:\s+case)?|counter-?example)\s*:\s*(.*)$",
            contrast_items,
        ):
            mode = "contrast"
            continue
        if _capture_inline(
            r"^(?:non-?case|look-?alike(?:\s+non-?case)?)\s*:\s*(.*)$",
            non_case_items,
        ):
            mode = "non_case"
            continue

        sm = PLAN_SECTION_LINE_RE.match(line)
        if sm:
            title = sm.group(1).strip()
            w_str = sm.group(2) or sm.group(3)
            sections.append((title, int(w_str) if w_str else None))
            continue

        item = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", line).strip()
        if not item:
            continue
        if mode == "targets":
            targets.append(item)
        elif mode == "terms":
            terms_items.append(item)
        elif mode == "roadblocks":
            roadblocks.append(item)
        elif mode == "contrast":
            contrast_items.append(item)
        elif mode == "non_case":
            non_case_items.append(item)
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
        if normalize_heading(t) in BANNED_BOILERPLATE_HEADINGS:
            errors.append(f"{rel_path}: banned boilerplate H2 heading '## {t}'")

    warnings.extend(
        heading_shape_warnings([("##", t) for t in content_titles], rel_path, limits)
    )
    warnings.extend(
        title_overlap_warnings(
            card, [("##", t) for t in content_titles], rel_path, limits
        )
    )

    budget = word_budget_for(card, schema)
    planned_words_list = [
        w
        for t, w in sections
        if w is not None and normalize_heading(t) not in EXEMPT_SHARED_HEADINGS
    ]
    planned_total = sum(planned_words_list)
    ref_words = (
        planned_total
        if planned_total > 0
        else (int((budget[0] + budget[1]) / 2) if budget else 1000)
    )
    min_sec, max_sec = allowed_section_bounds(ref_words, limits)
    if content_titles and (
        len(content_titles) < min_sec or len(content_titles) > max_sec
    ):
        warnings.append(
            f"{rel_path}: content ## section count ({len(content_titles)}) outside length-calibrated range [{min_sec}..{max_sec}] for {ref_words} body words"
        )

    min_sec_words = (
        limits["min_section_words_short_foundational"]
        if (card.get("foundational") and budget and budget[0] < 600)
        else limits["min_section_words"]
    )
    for t, w in sections:
        if normalize_heading(t) in EXEMPT_SHARED_HEADINGS:
            continue
        if w is not None and w < min_sec_words:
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

    no_terms_markers = {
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
    meaningful_terms: list[str] = []
    for raw_term_item in terms_items:
        cleaned = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", raw_term_item).strip()
        if not cleaned or normalize_heading(cleaned) in no_terms_markers:
            continue
        meaningful_terms.append(cleaned)

    if not has_terms_header or not terms_items:
        warnings.append(
            f"{rel_path}: plan: terms list missing (add 'Terms: none' or list each new non-prior term with a plain-language gloss)"
        )
    else:
        for term_item in meaningful_terms:
            if not re.search(r"(?:[:=]|—|–|\s-\s)\s*\S", term_item):
                warnings.append(
                    f"{rel_path}: plan: terms entry {term_item!r} must pair the term with a plain-language definition ('term: gloss')"
                )

    if not (1 <= len(targets) <= 3):
        warnings.append(
            f"{rel_path}: plan: can-do targets count ({len(targets)}) must be 1..3"
        )
    if not (2 <= len(roadblocks) <= 3):
        warnings.append(
            f"{rel_path}: plan: roadblocks count ({len(roadblocks)}) must be 2..3"
        )
    if not contrast_items:
        warnings.append(f"{rel_path}: plan: missing contrast/boundary case")
    if not non_case_items:
        warnings.append(f"{rel_path}: plan: missing non-case (look-alike)")

    return {
        "errors": errors,
        "warnings": warnings,
        "targets": targets,
        "sections": [{"title": t, "planned_words": w} for t, w in sections],
        "terms": meaningful_terms,
        "content_h2_count": len(content_titles),
        "allowed_sections": (min_sec, max_sec),
        "planned_words": planned_total,
        "budget": budget,
        "roadblocks": roadblocks,
        "contrast": contrast_items,
        "non_case": non_case_items,
    }


def cmd_lint(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for e in load_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    resolved = resolve_card_entry(map_dir, args.card, concepts, syntheses)
    if not resolved:
        print(f"error: card '{args.card}' not found in {map_dir}", file=sys.stderr)
        return 2
    path, orig_card, is_synth = resolved
    rel = str(path.relative_to(map_dir))

    if args.plan:
        if args.lesson_file:
            plan_text = Path(args.lesson_file).read_text(encoding="utf-8")
        elif args.stdin:
            plan_text = sys.stdin.read()
        else:
            print(
                "error: --plan requires --lesson-file <path> or --stdin",
                file=sys.stderr,
            )
            return 2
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
                        "word_budget": (
                            f"{pinfo['budget'][0]}-{pinfo['budget'][1]}"
                            if pinfo["budget"]
                            else None
                        ),
                        "content_h2_count": pinfo["content_h2_count"],
                        "allowed_sections": pinfo["allowed_sections"],
                        "targets": len(pinfo["targets"]),
                        "terms": pinfo["terms"],
                        "roadblocks": len(pinfo["roadblocks"]),
                        "errors": eff_errors,
                        "warnings": eff_warnings,
                        "ok": len(eff_errors) == 0,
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
                f"roadblocks={len(pinfo['roadblocks'])} | "
                f"errors={len(eff_errors)} warnings={len(eff_warnings)}"
            )
            for e in eff_errors:
                print(f"  ERROR: {e}")
            for w in eff_warnings:
                print(f"  {issue_label(w, False)} {w}")
        return 0 if not eff_errors else 1

    candidate = dict(orig_card)

    if args.lesson_file:
        candidate["lesson"] = Path(args.lesson_file).read_text(encoding="utf-8").strip()
        if candidate.get("status") == "skeleton":
            candidate["status"] = "generated"
    elif args.stdin:
        candidate["lesson"] = sys.stdin.read().strip()
        if candidate.get("status") == "skeleton":
            candidate["status"] = "generated"

    if args.widgets_file:
        wdata = json.loads(Path(args.widgets_file).read_text(encoding="utf-8"))
        if wdata:
            candidate["widgets"] = wdata
        else:
            candidate.pop("widgets", None)

    candidate = ordered_card(candidate, schema["card_field_order"])
    rel = str(path.relative_to(map_dir))

    errors, warnings, _ = validate_single_card(
        args.card,
        candidate,
        rel,
        is_synth,
        schema,
        set(concepts.keys()),
        set(syntheses.keys()),
        cards_by_id_from(concepts, syntheses),
    )
    info = (
        inspect_lesson_layout(
            candidate,
            candidate.get("lesson", ""),
            candidate.get("widgets")
            if isinstance(candidate.get("widgets"), dict)
            else {},
            rel,
            schema,
        )
        if candidate.get("lesson", "").strip()
        else None
    )

    eff_errors, eff_warnings = split_strict(errors, warnings, args.strict)

    if args.json:
        print(
            json.dumps(
                {
                    "card": args.card,
                    "body_words": info["body_words"] if info else 0,
                    "word_budget": (
                        f"{info['budget'][0]}-{info['budget'][1]}"
                        if info and info["budget"]
                        else None
                    ),
                    "content_h2_count": info["content_h2_count"] if info else 0,
                    "allowed_sections": info["allowed_sections"] if info else None,
                    "visual_titles": info["visual_titles"] if info else 0,
                    "max_visual_titles": info["max_visual_titles"] if info else 0,
                    "sections": info["sections"] if info else [],
                    "errors": eff_errors,
                    "warnings": eff_warnings,
                    "ok": len(eff_errors) == 0,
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
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for e in load_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if args.card_id:
        resolved = resolve_card_entry(map_dir, args.card_id, concepts, syntheses)
        if not resolved:
            print(
                f"error: card '{args.card_id}' not found in {map_dir}", file=sys.stderr
            )
            return 2
        path, card, _ = resolved
        lesson = card.get("lesson", "")
        if not lesson.strip():
            print(f"{args.card_id} [{card.get('status')}]: (empty lesson)")
            return 0
        rel = str(path.relative_to(map_dir))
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

    # Map-wide summary
    all_entries: list[tuple[str, Path, dict[str, Any], bool]] = [
        (k, p, d, False) for k, (p, d) in sorted(concepts.items())
    ] + [(k, p, d, True) for k, (p, d) in sorted(syntheses.items())]

    rows: list[dict[str, Any]] = []
    cards_for_validation = cards_by_id_from(concepts, syntheses)
    for stem, path, card, is_synth in all_entries:
        lesson = card.get("lesson", "")
        if not lesson.strip():
            continue
        rel = str(path.relative_to(map_dir))
        wdict = card.get("widgets") if isinstance(card.get("widgets"), dict) else {}
        info = inspect_lesson_layout(card, lesson, wdict, rel, schema)
        errs, warns, _ = validate_single_card(
            stem,
            card,
            rel,
            is_synth,
            schema,
            set(concepts.keys()),
            set(syntheses.keys()),
            cards_for_validation,
        )
        non_exempt = [s["words"] for s in info["sections"] if not s["exempt"]]
        min_sw = min(non_exempt) if non_exempt else 0
        rows.append(
            {
                "id": stem,
                "words": info["body_words"],
                "budget": (
                    f"{info['budget'][0]}-{info['budget'][1]}"
                    if info["budget"]
                    else "n/a"
                ),
                "content_h2": info["content_h2_count"],
                "visual_titles": info["visual_titles"],
                "max_visual_titles": info["max_visual_titles"],
                "min_section_words": min_sw,
                "errors": len(errs),
                "warnings": len(warns),
            }
        )

    if args.json:
        print(
            json.dumps(
                {"map": str(map_dir), "populated": len(rows), "cards": rows}, indent=2
            )
        )
        return 0

    print(f"outline {map_dir.name}: populated={len(rows)}/{len(all_entries)}")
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
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for e in load_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    resolved = resolve_card_entry(map_dir, args.card_id, concepts, syntheses)
    if not resolved:
        print(f"error: card '{args.card_id}' not found in {map_dir}", file=sys.stderr)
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

    if args.widgets_out and "widgets" in card and card["widgets"]:
        w_path = Path(args.widgets_out)
        w_path.parent.mkdir(parents=True, exist_ok=True)
        w_path.write_text(dump_json(card["widgets"]), encoding="utf-8")
        print(f"extracted {args.card_id} widgets -> {w_path}")
    return 0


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


def format_prior_attempt(arch: dict[str, Any]) -> list[str]:
    """Render archived failure rules without quoting verbatim bad headings or prose."""
    ts = arch.get("archived_at", "unknown")
    words = arch.get("body_words", 0)
    budget = arch.get("word_budget")
    w_str = f"{words}w/{budget}w" if budget else f"{words}w"
    h2 = arch.get("content_h2_count", 0)
    vt = arch.get("visual_titles", 0)
    vt_max = arch.get("max_visual_titles", 0)
    rc = arch.get("rule_counts")
    if not isinstance(rc, dict) or not rc:
        rc = rule_counts(list(arch.get("errors", [])) + list(arch.get("warnings", [])))
    lines = [
        f"PRIOR ATTEMPT (archived {ts}, {w_str}, content_h2={h2}, visual_titles={vt}/{vt_max}):"
    ]
    for rid, cnt in rc.items():
        hint = RULE_HINTS.get(rid, "Fix this rule violation.")
        lines.append(f"  - {rid} (x{cnt}): {hint}")
    return lines


def pick_exemplar(card: dict[str, Any]) -> str:
    """Choose the single best-matching exemplar file for a card's domain."""
    bag = " ".join(
        [
            str(card.get("domain", "")),
            " ".join(card.get("tags", [])),
            " ".join(card.get("lesson_tags", [])),
        ]
    ).lower()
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
    if any(k in bag for k in framework_keys):
        return "references/exemplars/framework-placeholder.md"
    if any(k in bag for k in math_keys):
        return "references/exemplars/math-addition.md"
    return "references/exemplars/systems-key.md"


def build_context_payload(
    map_dir: Path, card_id: str, depth: int, schema: dict[str, Any]
) -> tuple[dict[str, Any] | None, int]:
    concepts, syntheses, errors = load_map(map_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return None, 1

    if card_id in concepts:
        _, target = concepts[card_id]
        target_kind = "concept"
    elif card_id in syntheses:
        _, target = syntheses[card_id]
        target_kind = "synthesis"
    else:
        print(f"error: card '{card_id}' not found in {map_dir}", file=sys.stderr)
        return None, 2

    all_cards: dict[str, tuple[str, dict[str, Any]]] = {
        k: ("concept", v[1]) for k, v in concepts.items()
    }
    all_cards.update({k: ("synthesis", v[1]) for k, v in syntheses.items()})
    cards_only = {k: v[1] for k, v in all_cards.items()}
    ancestor_ids = prerequisite_closure(card_id, cards_only)

    neighbors: dict[str, dict[str, Any]] = {}
    unmaterialized: set[str] = set()
    frontier = deque([(card_id, 0)])
    seen = {card_id}

    while frontier:
        cur_id, d = frontier.popleft()
        if d >= depth:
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
                meta = compact_meta(n_card, n_kind)
                meta["defined_prior"] = ref in ancestor_ids
                neighbors[ref] = meta
                frontier.append((ref, d + 1))
            else:
                if ref in cur.get("prerequisites", []):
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
    undefined_now = find_undefined_terms(target, cards_only)

    limits = layout_limits_from(schema)
    budget = word_budget_for(target, schema)
    if budget:
        lo_s, _ = allowed_section_bounds(budget[0], limits)
        _, hi_s = allowed_section_bounds(budget[1], limits)
        sec_hint = f"{lo_s}-{hi_s}" if lo_s != hi_s else f"{lo_s}"
        vt_lo = max_visual_titles_for(budget[0], limits)
        vt_hi = max_visual_titles_for(budget[1], limits)
        vt_hint = f"{vt_lo}-{vt_hi}" if vt_lo != vt_hi else f"{vt_lo}"
    else:
        sec_hint = "2-5"
        vt_hint = "3-12"

    arch = latest_archive_for(map_dir, card_id)
    prior_summary = None
    if arch:
        rc = arch.get("rule_counts") or rule_counts(
            list(arch.get("errors", [])) + list(arch.get("warnings", []))
        )
        prior_summary = {
            "archived_at": arch.get("archived_at"),
            "body_words": arch.get("body_words", 0),
            "word_budget": arch.get("word_budget"),
            "content_h2_count": arch.get("content_h2_count", 0),
            "visual_titles": arch.get("visual_titles", 0),
            "max_visual_titles": arch.get("max_visual_titles", 0),
            "rule_counts": rc,
        }

    payload = {
        "target": {
            **{k: target.get(k) for k in schema["card_field_order"] if k != "lesson"},
            "kind": target_kind,
            "lesson_words": (
                len(lesson_body(target.get("lesson", "")).split())
                if target.get("lesson")
                else 0
            ),
            "word_budget": f"{budget[0]}-{budget[1]}" if budget else None,
            "content_h2_range": sec_hint,
            "max_visual_titles_range": vt_hint,
            "interactive_quiz": "interactive-quiz" in target.get("lesson_tags", []),
            "exemplar": pick_exemplar(target),
        },
        "neighbors": neighbors,
        "defined_prior_terms": prior_terms,
        "undefined_terms_in_current_card": undefined_now,
        "unmaterialized_prerequisites": sorted(unmaterialized),
        "prior_attempt": prior_summary,
    }
    return payload, 0


def format_context_lines(payload: dict[str, Any]) -> list[str]:
    t = payload["target"]
    lines = [
        f"TARGET [{t['kind']}]: {t['id']} — {t['title']}",
        f"  domain={t['domain']} role={t['role']} tier={t['depth_tier']} "
        f"status={t['status']} foundational={t['foundational']} budget={t['word_budget']}w "
        f"content_h2={t['content_h2_range']} max_titles={t['max_visual_titles_range']} quiz={t['interactive_quiz']}",
        f"  description: {t['description']}",
        f"  tags: {', '.join(t['tags'])}",
        f"  lesson_tags: {', '.join(t['lesson_tags'])}",
        f"  prerequisites: {', '.join(t['prerequisites']) or '(none)'}",
        f"  composed_of: {', '.join(t['composed_of']) or '(none)'}",
        f"  related: {', '.join(t['related']) or '(none)'}",
        "  term_rule: use only this card's title, defined_prior_terms, or a term glossed in plain language on first use; any other in-map term is NOT defined prior and must not be used bare (including as an example).",
        "  arc: pre-flight 1-3 can-do targets -> Orient -> Work (2-3 flagged roadblocks in prose) -> Generalize (contrasting case) -> Transfer (2 fresh contexts + non-case) -> ## References",
    ]
    prior_terms = payload.get("defined_prior_terms") or []
    if prior_terms:
        lines.append("DEFINED PRIOR TERMS (already defined in prerequisites; safe to use):")
        for pt in prior_terms:
            lines.append(f"  - {pt['id']}: {pt['title']} — {pt['description']}")
    else:
        lines.append(
            "DEFINED PRIOR TERMS: (none — every domain term used must be glossed in plain language on first use)"
        )
    if payload.get("undefined_terms_in_current_card"):
        lines.append("UNDEFINED TERMS IN CURRENT CARD (fix: define on first use, add prerequisite, or remove):")
        for hit in payload["undefined_terms_in_current_card"]:
            lines.append(
                f"  - {hit['term']} (card {hit['card_id']}, {hit['where']})"
            )
    if payload["unmaterialized_prerequisites"]:
        lines.append(
            f"  unmaterialized_prereqs: {', '.join(payload['unmaterialized_prerequisites'])}"
        )
    if payload["neighbors"]:
        lines.append("NEIGHBORS (metadata only; defined_prior marks usable background):")
        for nid, nm in sorted(payload["neighbors"].items()):
            prior_flag = (
                "PRIOR — safe to use"
                if nm.get("defined_prior")
                else "NOT PRIOR — define on first use or avoid"
            )
            lines.append(
                f"  - {nid} [{nm['role']}, {nm['status']}; {prior_flag}]: {nm['description']}"
            )
    if payload.get("prior_attempt"):
        lines.extend(format_prior_attempt(payload["prior_attempt"]))
    return lines


def cmd_context(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    payload, rc = build_context_payload(map_dir, args.card_id, args.depth, schema)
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
    exemplar = t["exemplar"]
    map_arg = args.map_dir
    cid = t["id"]
    synth_flag = " --synthesis" if t["kind"] == "synthesis" else ""

    lines = [
        f"# Writer Brief: {cid} ({map_dir.name})",
        "",
        *format_context_lines(payload),
        "",
        f"EXEMPLAR (read this single file first to match rhythm): {exemplar}",
        "",
        "WRITING RULES (do not load SKILL.md or /personal-prose):",
        "- Start directly at Section 1 '## <Heading>'; end with '## References' (visible URLs or neutral lookup keywords).",
        "- Follow Orient -> Work -> Generalize -> Transfer across the allowed content_h2 count (>=220w and >=2 prose paragraphs per section).",
        "- Every heading <=8 words, one idea, zero ': ' or ' — ' double titles, zero boilerplate labels, zero bare card-title echoes, <60% stem overlap.",
        "- Work traces run in flowing prose through 2-3 realistic roadblocks, flagged and repaired immediately with exact values.",
        "- Generalize pairs formal rules/API contract with a concrete contrasting boundary case; Transfer uses 2 varied fresh contexts + 1 look-alike non-case.",
        "- Callouts optional and sparse (0-2 default, >=40w); no ####+ headings; no standalone bold pseudo-headings; no slop phrases ('In this section', 'delve', 'It is not X, it is Y').",
        "- Zero unshown leaps (anti-curse-of-knowledge): unpack unfamiliar terms, objects, operations, representations, and derivations at the point of use; never rely on the reader to supply a mental picture or an 'obvious' step:",
        "    Code:  a = [1, 2]; b = [3]; a.append(b) -> a == [1, 2, [3]] (nested, not extended); b.append(4) -> a == [1, 2, [3, 4]] (aliased).",
        "    Data:  258 as 16 bits = 0x0102 -> big-endian, increasing addresses [0x01, 0x02]; little-endian [0x02, 0x01].",
        "    Math:  sqrt(12) = sqrt(4 * 3) [factor 4] = sqrt(4) * sqrt(3) [product rule for nonnegative factors] = 2 * sqrt(3) [sqrt(4) = 2].",
        "- Term grounding (strict, blocks --strict): use only this card's title, DEFINED PRIOR TERMS, or a term glossed in plain language at first use. Any other in-map term is NOT defined prior — including related/sibling/descendant cards and examples — so define it in the same sentence as first use ('X is ...', 'X (gloss)', 'X—gloss', 'call ... X') or avoid it. A [[wikilink]] is navigation, not a definition. BAD: 'a reward of 3' on a card with no reward prerequisite/gloss. GOOD: 'a reward (scalar feedback signal) of 3' or drop the example.",
        "- Link only to declared prerequisites, related ids, or existing cards via [[card-id]].",
        "",
        "WORKFLOW:",
        f"1. Draft a short plan (Targets, Sections with ~word targets, Terms with plain-language glosses or 'Terms: none', Roadblocks, Contrast, Non-case) and verify it:",
        f"   python3 scripts/cmap.py lint {map_arg} --card {cid} --plan --stdin --strict",
        f"2. Read {exemplar}.",
        f"3. Write the lesson Markdown to a temporary file and commit it through the validator:",
        f"   python3 scripts/cmap.py write {map_arg} {cid}{synth_flag} --lesson-file <tmp.md> --strict",
        "4. Reply with one line: card id, body word count, and any REVIEW/WARN lines.",
    ]
    print("\n".join(lines))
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

    ready = sorted([n for n, d in indeg.items() if d == 0])
    q = deque(ready)
    out: list[str] = []
    while q:
        cur = q.popleft()
        out.append(cur)
        for dep in sorted(dependents[cur]):
            indeg[dep] -= 1
            if indeg[dep] == 0:
                q.append(dep)

    if len(out) < len(nodes):
        rem = sorted(nodes - set(out))
        out.extend(rem)
    return out


def cmd_queue(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, errors = load_map(map_dir)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    cards: dict[str, dict[str, Any]] = {k: v[1] for k, v in concepts.items()}
    cards.update({k: v[1] for k, v in syntheses.items()})
    paths: dict[str, Path] = {k: v[0] for k, v in concepts.items()}
    paths.update({k: v[0] for k, v in syntheses.items()})

    all_concept_ids = set(concepts.keys())
    all_synthesis_ids = set(syntheses.keys())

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
    layout_counts: dict[str, tuple[int, int]] = {}
    rule_hist: Counter[str] = Counter()
    review_only_count = 0
    for cid in ordered:
        c = cards[cid]
        if args.mode == "skeleton" and c.get("status") == "skeleton":
            selected.append(cid)
        elif args.mode == "under-budget" and c.get("status") == "generated":
            b = word_budget_for(c, schema)
            w = len(lesson_body(c.get("lesson", "")).split())
            if b and w < b[0]:
                selected.append(cid)
        elif args.mode in ("layout", "review") and c.get("status") in (
            "generated",
            "edited",
        ):
            rel = str(paths[cid].relative_to(map_dir))
            c_err, c_warn, _ = validate_single_card(
                cid,
                c,
                rel,
                cid in all_synthesis_ids,
                schema,
                all_concept_ids,
                all_synthesis_ids,
                cards,
            )
            if args.mode == "layout":
                if needs_rewrite(c_err, c_warn):
                    selected.append(cid)
                    layout_counts[cid] = (len(c_err), len(c_warn))
                    for msg in c_err + c_warn:
                        rule_hist[issue_rule(msg)[0]] += 1
                elif any(is_length_issue(w) for w in c_warn):
                    review_only_count += 1
            else:  # review
                if not needs_rewrite(c_err, c_warn) and any(
                    is_length_issue(w) for w in c_warn
                ):
                    selected.append(cid)
                    layout_counts[cid] = (0, len(c_warn))
                    for msg in c_warn:
                        rule_hist[issue_rule(msg)[0]] += 1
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
    if args.by_rule:
        print(f"rule breakdown ({args.mode}, {len(selected)} matching card(s)):")
        for rid, cnt in rule_hist.most_common():
            hint = RULE_HINTS.get(rid, "")
            print(f"  {cnt:4d}  {rid:<24s} {hint}")
        if review_only_count:
            print(
                f"  (plus {review_only_count} length-only review card(s); run --mode review to list)"
            )
        return 0

    print(f"matching ({args.mode}, bottom-up topological order): {len(selected)}")
    for cid in selected[: args.limit]:
        c = cards[cid]
        kind = "synthesis" if cid in syntheses else "concept"
        b = word_budget_for(c, schema)
        extra = ""
        if c.get("status") in ("generated", "edited"):
            w = len(lesson_body(c.get("lesson", "")).split())
            extra = f" words={w}/{b[0]}-{b[1]}" if b else f" words={w}"
        if cid in layout_counts:
            ec, wc = layout_counts[cid]
            extra += f" err={ec} warn={wc}"
        print(f"  - {cid} [{kind}, {c.get('role')}, {c.get('status')}{extra}]")
    if len(selected) > args.limit:
        print(f"  ... ({len(selected) - args.limit} more)")
    if review_only_count:
        print(
            f"length-only review candidates: {review_only_count} (run --mode review to inspect)"
        )
    return 0


def parse_csv(val: str | list[str] | None) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if not val:
        return []
    return [x.strip() for x in val.split(",") if x.strip()]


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
    merged_prereqs = list(prereqs)
    for c in composed_of:
        if c not in merged_prereqs:
            merged_prereqs.append(c)
    merged_tags = list(tags)
    if synthesis and "synthesis" not in merged_tags:
        merged_tags = ["synthesis", *merged_tags]
    merged_ltags = (
        list(lesson_tags) if lesson_tags else ["mental-model", "worked-example"]
    )
    if interactive_quiz and "interactive-quiz" not in merged_ltags:
        merged_ltags.append("interactive-quiz")
    resolved_role = "composite" if (synthesis and not role) else (role or "primitive")

    card = {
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
    }
    return ordered_card(card, schema["card_field_order"])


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

    ordered = build_skeleton_card_dict(
        card_id=args.card_id,
        title=args.title,
        domain=args.domain,
        description=args.description,
        role=args.role,
        tier=args.tier,
        tags=parse_csv(args.tags),
        lesson_tags=parse_csv(args.lesson_tags),
        prereqs=parse_csv(args.prereqs),
        composed_of=parse_csv(args.composed_of),
        related=parse_csv(args.related),
        out_of_scope=args.out_of_scope,
        synthesis=args.synthesis,
        interactive_quiz=False,
        schema=schema,
    )
    out_path.write_text(dump_json(ordered), encoding="utf-8")

    sync_ns = argparse.Namespace(map_dir=str(map_dir), dry_run=False)
    cmd_sync(sync_ns, schema)
    val_ns = argparse.Namespace(
        map_dir=str(map_dir), card=args.card_id, strict=False, json=False, max_issues=20
    )
    return cmd_validate(val_ns, schema)


def parse_batch_records(raw_text: str, fmt: str) -> list[dict[str, Any]]:
    stripped = raw_text.strip()
    if not stripped:
        return []

    detected = fmt
    if detected == "auto":
        if stripped.startswith("[") or stripped.startswith("{"):
            detected = "jsonl"
        else:
            detected = "tsv"

    records: list[dict[str, Any]] = []
    if detected == "jsonl":
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("JSON batch input starting with '[' must be a list")
            return [dict(item) for item in parsed]
        for lineno, line in enumerate(stripped.splitlines(), start=1):
            ln = line.strip()
            if not ln or ln.startswith("#"):
                continue
            obj = json.loads(ln)
            if not isinstance(obj, dict):
                raise ValueError(f"line {lineno}: expected JSON object")
            records.append(obj)
        return records

    # TSV format: id \t title \t role \t description \t tags \t lesson_tags \t prereqs \t composed_of \t related
    for lineno, line in enumerate(raw_text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cols = [c.strip() for c in line.split("\t")]
        if lineno == 1 or not records:
            if (
                cols[0].lower() == "id"
                and len(cols) >= 4
                and cols[1].lower() == "title"
            ):
                continue
        if len(cols) < 5:
            raise ValueError(
                f"TSV line {lineno}: expected at least 5 tab-separated columns (id, title, role, description, tags), got {len(cols)}"
            )
        while len(cols) < 9:
            cols.append("")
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
    if args.from_file:
        raw_text = Path(args.from_file).read_text(encoding="utf-8")
    elif args.stdin:
        raw_text = sys.stdin.read()
    else:
        print("error: provide --from <file> or --stdin", file=sys.stderr)
        return 2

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
        cid = str(rec.get("id", "")).strip()
        title = str(rec.get("title", "")).strip()
        domain = str(rec.get("domain") or args.domain or "").strip()
        desc = str(rec.get("description", "")).strip()
        if not (cid and title and domain and desc):
            print(
                f"error: record #{idx} ({cid or 'unnamed'}) missing required id, title, domain (or --domain), or description",
                file=sys.stderr,
            )
            return 2
        is_synth = bool(rec.get("synthesis", False))
        subdir = "syntheses" if is_synth else "concepts"
        out_dir = map_dir / subdir
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{cid}.json"
        if out_path.exists() and not args.force:
            print(
                f"error: {out_path} already exists (pass --force to overwrite)",
                file=sys.stderr,
            )
            return 1

        out_of_scope = (
            not bool(rec["in_scope"]) if "in_scope" in rec else bool(args.out_of_scope)
        )
        card = build_skeleton_card_dict(
            card_id=cid,
            title=title,
            domain=domain,
            description=desc,
            role=str(rec.get("role") or "primitive").strip(),
            tier=str(rec.get("depth_tier") or rec.get("tier") or args.tier).strip(),
            tags=parse_csv(rec.get("tags")),
            lesson_tags=parse_csv(rec.get("lesson_tags")),
            prereqs=parse_csv(
                rec.get("prerequisites")
                if "prerequisites" in rec
                else rec.get("prereqs")
            ),
            composed_of=parse_csv(rec.get("composed_of")),
            related=parse_csv(rec.get("related")),
            out_of_scope=out_of_scope,
            synthesis=is_synth,
            interactive_quiz=bool(args.interactive_quiz),
            schema=schema,
        )
        staged.append((out_path, card))

    for out_path, card in staged:
        out_path.write_text(dump_json(card), encoding="utf-8")

    print(f"scaffold-batch {map_dir.name}: wrote {len(staged)} skeleton card(s)")
    sync_ns = argparse.Namespace(map_dir=str(map_dir), dry_run=False)
    cmd_sync(sync_ns, schema)
    val_ns = argparse.Namespace(
        map_dir=str(map_dir), card=None, strict=False, json=False, max_issues=30
    )
    return cmd_validate(val_ns, schema)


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
        "word_budget": (
            f"{info['budget'][0]}-{info['budget'][1]}"
            if info and info["budget"]
            else None
        ),
        "content_h2_count": info["content_h2_count"] if info else 0,
        "visual_titles": info["visual_titles"] if info else 0,
        "max_visual_titles": info["max_visual_titles"] if info else 0,
        "errors": list(errors),
        "warnings": list(warnings),
        "rule_counts": rule_counts(list(errors) + list(warnings)),
        "lesson": card.get("lesson", ""),
    }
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


def cmd_reset(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    if not args.card_ids and not args.failing and not args.all:
        print(
            "error: specify card id(s), --failing, or --all",
            file=sys.stderr,
        )
        return 2
    if args.failing and args.all:
        print("error: --failing and --all are mutually exclusive", file=sys.stderr)
        return 2

    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for e in load_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    all_concept_ids = set(concepts.keys())
    all_synthesis_ids = set(syntheses.keys())
    cards_by_id = cards_by_id_from(concepts, syntheses)

    candidates: list[tuple[str, Path, dict[str, Any], bool]] = []
    if args.card_ids:
        for cid in args.card_ids:
            resolved = resolve_card_entry(map_dir, cid, concepts, syntheses)
            if not resolved:
                print(f"error: card '{cid}' not found in {map_dir}", file=sys.stderr)
                return 2
            p, d, is_s = resolved
            candidates.append((cid, p, d, is_s))
    else:
        for cid, (p, d) in sorted(concepts.items()):
            candidates.append((cid, p, d, False))
        for cid, (p, d) in sorted(syntheses.items()):
            candidates.append((cid, p, d, True))

    reset_done: list[tuple[str, str, int, int]] = []
    skipped_edited: list[str] = []
    skipped_skeleton: list[str] = []
    review_only: list[tuple[str, int, str]] = []

    for cid, path, card, is_synth in candidates:
        status = card.get("status")
        lesson = card.get("lesson", "")
        widgets = card.get("widgets") if isinstance(card.get("widgets"), dict) else {}
        if status == "skeleton" and not lesson.strip() and not widgets:
            if args.card_ids:
                skipped_skeleton.append(cid)
            continue

        rel = str(path.relative_to(map_dir))
        c_err, c_warn, _ = validate_single_card(
            cid,
            card,
            rel,
            is_synth,
            schema,
            all_concept_ids,
            all_synthesis_ids,
            cards_by_id,
        )
        info = (
            inspect_lesson_layout(card, lesson, widgets, rel, schema)
            if lesson.strip()
            else None
        )

        if args.failing:
            if not needs_rewrite(c_err, c_warn):
                if any(is_length_issue(w) for w in c_warn):
                    b = info["budget"] if info else None
                    b_str = f"{b[0]}-{b[1]}w" if b else "n/a"
                    review_only.append((cid, info["body_words"] if info else 0, b_str))
                continue

        if status == "edited" and not args.force:
            skipped_edited.append(cid)
            continue

        arch_path = archive_card(
            map_dir, cid, card, info, c_err, c_warn, dry_run=args.dry_run
        )
        if not args.dry_run:
            skeleton = dict(card)
            skeleton["status"] = "skeleton"
            skeleton["lesson"] = ""
            skeleton.pop("widgets", None)
            ordered = ordered_card(skeleton, schema["card_field_order"])
            path.write_text(dump_json(ordered), encoding="utf-8")

        rel_arch = str(arch_path.relative_to(map_dir))
        reset_done.append((cid, rel_arch, len(c_err), len(c_warn)))

    tag = "[dry-run] " if args.dry_run else ""
    print(
        f"{tag}reset {map_dir.name}: reset={len(reset_done)} "
        f"skipped_edited={len(skipped_edited)} review_only={len(review_only)}"
    )
    for cid, rel_arch, ec, wc in reset_done[: args.limit]:
        print(f"  - {cid} -> {rel_arch} (err={ec} warn={wc})")
    if len(reset_done) > args.limit:
        print(f"  ... ({len(reset_done) - args.limit} more)")
    if skipped_edited:
        print(
            f"  skipped status=edited ({len(skipped_edited)}; pass --force to include): "
            f"{', '.join(skipped_edited[:15])}"
        )
    if skipped_skeleton:
        print(f"  already skeleton: {', '.join(skipped_skeleton[:15])}")
    if review_only:
        print(
            f"REVIEW REPORT (length-only warnings, not reset; {len(review_only)} card(s)):"
        )
        for cid, words, b_str in review_only[: args.limit]:
            print(f"  - {cid}: {words}w (budget {b_str})")
        if len(review_only) > args.limit:
            print(f"  ... ({len(review_only) - args.limit} more)")
    return 0


def cmd_delete(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    if bool(args.lessons) == bool(args.cards):
        print("error: choose exactly one of --lessons or --cards", file=sys.stderr)
        return 2
    if args.all and args.targets:
        print("error: --all cannot be combined with target ids or paths", file=sys.stderr)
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

    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for error in load_errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    groups = (concepts, syntheses)
    entries = {
        cid: (path, card, is_synthesis)
        for group, is_synthesis in zip(groups, (False, True))
        for cid, (path, card) in group.items()
    }
    selected: dict[str, tuple[Path, dict[str, Any], bool]] = {}
    if args.all:
        selected = dict(entries)
    else:
        paths_to_ids = {path.resolve(): cid for cid, (path, _, _) in entries.items()}
        for target in args.targets:
            candidate = None
            if target in entries:
                candidate = target
            else:
                target_path = Path(target)
                if target_path.is_absolute():
                    resolved_path = target_path.resolve()
                elif "/" in target or "\\" in target or target.endswith(".json"):
                    resolved_path = (map_dir / target_path).resolve()
                else:
                    resolved_path = None
                if resolved_path is not None:
                    candidate = paths_to_ids.get(resolved_path)
            if candidate is None:
                print(
                    f"error: target '{target}' is not a card id or card JSON path in {map_dir}",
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
            for field in ("prerequisites", "composed_of", "related"):
                values = card.get(field, [])
                if isinstance(values, list) and any(
                    isinstance(value, str) and value in removed_ids for value in values
                ):
                    inbound.append((cid, field, str(path.relative_to(map_dir))))
            lesson = card.get("lesson", "")
            if isinstance(lesson, str) and any(
                re.search(rf"\[\[{re.escape(target_id)}(?:\|[^\]]+)?\]\]", lesson)
                for target_id in removed_ids
            ):
                inbound.append((cid, "lesson wikilink", str(path.relative_to(map_dir))))
        if inbound and not args.prune_references:
            print(
                "error: selected card(s) are referenced by remaining cards; "
                "use --prune-references to remove those links:",
                file=sys.stderr,
            )
            for cid, field, rel_path in inbound[:30]:
                print(f"  {rel_path}: {field} -> {cid}", file=sys.stderr)
            if len(inbound) > 30:
                print(f"  ... ({len(inbound) - 30} more)", file=sys.stderr)
            return 1

    reference_updates: dict[Path, dict[str, Any]] = {}
    if args.cards and args.prune_references:
        for cid, (path, card, _) in entries.items():
            if cid in selected:
                continue
            updated = dict(card)
            changed = False
            for field in ("prerequisites", "composed_of", "related"):
                values = card.get(field, [])
                if isinstance(values, list):
                    filtered = [
                        value
                        for value in values
                        if not (isinstance(value, str) and value in selected)
                    ]
                    if filtered != values:
                        updated[field] = filtered
                        changed = True
            if "prerequisites" in updated:
                updated["foundational"] = not bool(updated["prerequisites"])
            lesson = card.get("lesson", "")
            if isinstance(lesson, str) and lesson:
                for target_id, (_, target_card, _) in selected.items():
                    title = str(target_card.get("title", target_id))
                    link_re = re.compile(
                        rf"\[\[{re.escape(target_id)}(?:\|([^\]]+))?\]\]"
                    )
                    lesson = link_re.sub(
                        lambda match, fallback=title: match.group(1) or fallback,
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
            for cid, (_, card, _) in selected.items()
            if (
                isinstance(card.get("lesson"), str)
                and card["lesson"].strip()
            )
            or card.get("widgets")
        ]
        print(f"{tag}delete lessons {map_dir.name}: cleared={len(affected)}")
        for cid in affected:
            print(f"  - {selected[cid][0].relative_to(map_dir)}")
        if not dry_run:
            for cid in affected:
                path, card, _ = selected[cid]
                updated = dict(card)
                updated["lesson"] = ""
                updated["status"] = "skeleton"
                updated.pop("widgets", None)
                path.write_text(
                    dump_json(ordered_card(updated, schema["card_field_order"])),
                    encoding="utf-8",
                )
        return 0

    print(
        f"{tag}delete cards {map_dir.name}: deleted={len(selected)} "
        f"references_pruned={len(reference_updates)}"
    )
    for cid, (path, _, _) in sorted(selected.items()):
        print(f"  - {cid} ({path.relative_to(map_dir)})")
    if not dry_run:
        field_order = schema["card_field_order"]
        for path, card in reference_updates.items():
            path.write_text(
                dump_json(ordered_card(card, field_order)), encoding="utf-8"
            )
        for path, _, _ in selected.values():
            path.unlink()

        remaining_concepts = sorted(set(concepts) - set(selected))
        (map_dir / "terms.txt").write_text(
            "\n".join(remaining_concepts) + ("\n" if remaining_concepts else ""),
            encoding="utf-8",
        )
        remaining_syntheses = sorted(set(syntheses) - set(selected))
        syntheses_path = map_dir / "syntheses.txt"
        if remaining_syntheses:
            syntheses_path.write_text(
                "\n".join(remaining_syntheses) + "\n", encoding="utf-8"
            )
        elif syntheses_path.exists():
            syntheses_path.unlink()
    return 0


def cmd_write(args: argparse.Namespace, schema: dict[str, Any]) -> int:
    map_dir = Path(args.map_dir).resolve()
    concepts, syntheses, load_errors = load_map(map_dir)
    if load_errors:
        for e in load_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    subdir = "syntheses" if args.synthesis else "concepts"
    card_path = map_dir / subdir / f"{args.card_id}.json"
    is_synth = bool(args.synthesis)
    if not card_path.exists():
        alt_synth = not is_synth
        alt = (
            map_dir
            / ("syntheses" if alt_synth else "concepts")
            / f"{args.card_id}.json"
        )
        if alt.exists():
            card_path = alt
            is_synth = alt_synth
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

    candidate = dict(card)
    candidate["lesson"] = lesson_text
    candidate["status"] = "generated"

    if args.widgets_file:
        widgets = json.loads(Path(args.widgets_file).read_text(encoding="utf-8"))
        if widgets:
            candidate["widgets"] = widgets
        else:
            candidate.pop("widgets", None)
    elif args.clear_widgets:
        candidate.pop("widgets", None)

    ordered = ordered_card(candidate, schema["card_field_order"])
    rel = str(card_path.relative_to(map_dir))

    errors, warnings, _ = validate_single_card(
        args.card_id,
        ordered,
        rel,
        is_synth,
        schema,
        set(concepts.keys()),
        set(syntheses.keys()),
        cards_by_id_from(concepts, syntheses),
    )
    eff_errors, eff_warnings = split_strict(errors, warnings, args.strict)

    if eff_errors:
        print(
            f"write ABORTED for {args.card_id}: validation failed before touching disk "
            f"(errors={len(eff_errors)} warnings={len(eff_warnings)})",
            file=sys.stderr,
        )
        for e in eff_errors[:25]:
            print(f"  ERROR: {e}", file=sys.stderr)
        for w in eff_warnings[:25]:
            print(f"  {issue_label(w, False)} {w}", file=sys.stderr)
        return 1

    wdict = ordered.get("widgets") if isinstance(ordered.get("widgets"), dict) else {}
    info = inspect_lesson_layout(ordered, lesson_text, wdict, rel, schema)

    if args.dry_run:
        print(
            f"[dry-run] write {args.card_id}: valid (words={info['body_words']}, "
            f"content_h2={info['content_h2_count']}, visual_titles={info['visual_titles']}/{info['max_visual_titles']}, "
            f"warnings={len(eff_warnings)})"
        )
        for w in eff_warnings[:20]:
            print(f"  {issue_label(w, False)} {w}")
        return 0

    card_path.write_text(dump_json(ordered), encoding="utf-8")
    print(
        f"wrote {rel}: status=generated words={info['body_words']} "
        f"content_h2={info['content_h2_count']} visual_titles={info['visual_titles']}/{info['max_visual_titles']} "
        f"warnings={len(eff_warnings)}"
    )
    for w in eff_warnings[:20]:
        print(f"  {issue_label(w, False)} {w}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cmap",
        description="Zero-dependency CLI for validating, linting, syncing, and authoring concept maps.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser(
        "validate",
        help="Validate schema, graph invariants, title economy, and pedagogy rules",
    )
    p_val.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_val.add_argument("--card", help="Validate a single card id")
    p_val.add_argument(
        "--strict", action="store_true", help="Treat pedagogy/layout warnings as errors"
    )
    p_val.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )
    p_val.add_argument(
        "--max-issues", type=int, default=30, help="Max issues printed per category"
    )

    p_lint = sub.add_parser(
        "lint",
        help="Pre-flight lint a candidate or stored lesson for title economy and layout rules",
    )
    p_lint.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_lint.add_argument("--card", required=True, help="Target card id")
    p_lint.add_argument("--lesson-file", help="Candidate Markdown lesson file to lint")
    p_lint.add_argument(
        "--stdin", action="store_true", help="Read candidate Markdown lesson from stdin"
    )
    p_lint.add_argument(
        "--widgets-file", help="Optional candidate JSON file defining widgets object"
    )
    p_lint.add_argument(
        "--plan",
        action="store_true",
        help="Lint a pre-writing lesson plan (targets, headings, roadblocks, contrast, non-case) instead of full prose",
    )
    p_lint.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero on layout/pedagogy warnings",
    )
    p_lint.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_out = sub.add_parser(
        "outline",
        help="Inspect the heading/callout/widget outline and section word counts",
    )
    p_out.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_out.add_argument("card_id", nargs="?", help="Optional single card id to inspect")
    p_out.add_argument(
        "--limit", type=int, default=40, help="Max rows printed in map-wide mode"
    )
    p_out.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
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
        "queue", help="Show map stats and topological generation or layout-repair queue"
    )
    p_q.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_q.add_argument(
        "--target", help="Restrict queue to prerequisite subgraph of this card id"
    )
    p_q.add_argument(
        "--mode",
        choices=(
            "skeleton",
            "under-budget",
            "layout",
            "review",
            "unmaterialized",
            "all",
        ),
        default="skeleton",
        help="Queue filter mode ('layout' lists cards needing rewrite; 'review' lists length-only warnings)",
    )
    p_q.add_argument(
        "--by-rule",
        action="store_true",
        help="Print a failure frequency table grouped by rule id",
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

    p_sb = sub.add_parser(
        "scaffold-batch",
        help="Batch-create skeleton cards from compact TSV or JSONL/JSON and sync/validate",
    )
    p_sb.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_sb.add_argument("--from", dest="from_file", help="Path to TSV or JSONL/JSON spec")
    p_sb.add_argument(
        "--stdin", action="store_true", help="Read TSV or JSONL/JSON spec from stdin"
    )
    p_sb.add_argument(
        "--format",
        choices=("auto", "tsv", "jsonl"),
        default="auto",
        help="Input spec format (default: auto)",
    )
    p_sb.add_argument("--domain", default="", help="Default kebab-case domain slug")
    p_sb.add_argument(
        "--tier",
        default="primer",
        choices=("primer", "working", "comprehensive"),
        help="Default depth_tier",
    )
    p_sb.add_argument(
        "--interactive-quiz",
        action="store_true",
        help="Append 'interactive-quiz' to lesson_tags on all emitted cards",
    )
    p_sb.add_argument(
        "--out-of-scope",
        action="store_true",
        help="Default in_scope: false unless overridden per record",
    )
    p_sb.add_argument("--force", action="store_true", help="Overwrite existing cards")

    p_ex = sub.add_parser(
        "extract",
        help="Export a card's Markdown lesson (and optional widgets JSON) for editing",
    )
    p_ex.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_ex.add_argument("card_id", help="Target card id")
    p_ex.add_argument(
        "-o", "--output", help="Output Markdown file path (default: stdout)"
    )
    p_ex.add_argument(
        "--widgets-out", help="Optional path to write the card's widgets JSON"
    )

    p_wr = sub.add_parser(
        "write",
        help="Validate first, then safely write lesson + widgets into a card (protecting status=edited)",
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
        "--strict",
        action="store_true",
        help="Abort write without modifying disk if layout/pedagogy warnings occur",
    )
    p_wr.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate candidate write without modifying files on disk",
    )

    p_rst = sub.add_parser(
        "reset",
        help="Archive failing or selected lessons into .archive/ and revert cards to skeletons",
    )
    p_rst.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_rst.add_argument("card_ids", nargs="*", help="Specific card ids to reset")
    p_rst.add_argument(
        "--failing",
        action="store_true",
        help="Reset cards failing layout/schema rules (length-only cards are reported, not reset)",
    )
    p_rst.add_argument(
        "--all",
        action="store_true",
        help="Reset all populated cards in the map",
    )
    p_rst.add_argument(
        "--force",
        action="store_true",
        help="Also reset cards with status=edited",
    )
    p_rst.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be archived and reset without modifying files",
    )
    p_rst.add_argument("--limit", type=int, default=40, help="Max rows printed")

    p_del = sub.add_parser(
        "delete",
        help="Permanently clear selected lessons or delete selected card files",
    )
    p_del.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_del.add_argument(
        "targets",
        nargs="*",
        help="Card ids or paths relative to the map (for example concepts/foo.json)",
    )
    delete_kind = p_del.add_mutually_exclusive_group(required=True)
    delete_kind.add_argument(
        "--lessons",
        action="store_true",
        help="Clear lesson/widgets and return cards to skeleton status, retaining card metadata",
    )
    delete_kind.add_argument(
        "--cards", action="store_true", help="Delete entire selected card JSON files"
    )
    p_del.add_argument(
        "--all", action="store_true", help="Target every regular and synthesis card"
    )
    p_del.add_argument(
        "--prune-references",
        action="store_true",
        help="For card deletion, remove inbound graph links and lesson wikilinks",
    )
    p_del.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview exact changes without modifying files",
    )
    p_del.add_argument(
        "--yes", action="store_true", help="Confirm permanent changes"
    )

    p_br = sub.add_parser(
        "brief",
        help="Emit a self-contained single-card writer prompt for a fresh subagent",
    )
    p_br.add_argument("map_dir", help="Path to <domain>-concept-map directory")
    p_br.add_argument("card_id", help="Target card id")
    p_br.add_argument(
        "--depth", type=int, default=1, help="Neighbor hop depth (default: 1)"
    )

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    schema = load_schema()

    dispatch = {
        "validate": cmd_validate,
        "lint": cmd_lint,
        "outline": cmd_outline,
        "sync": cmd_sync,
        "context": cmd_context,
        "queue": cmd_queue,
        "scaffold": cmd_scaffold,
        "scaffold-batch": cmd_scaffold_batch,
        "extract": cmd_extract,
        "write": cmd_write,
        "delete": cmd_delete,
        "reset": cmd_reset,
        "brief": cmd_brief,
    }
    return dispatch[args.cmd](args, schema)


if __name__ == "__main__":
    raise SystemExit(main())
