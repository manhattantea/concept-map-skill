"""Layer-aware banned-term and undefined-term detection."""

from __future__ import annotations

import re
from typing import Any

from .core import INLINE_CODE_RE, strip_code_fences
from .graph import compute_layers, prerequisite_closure

WIKILINK_FULL_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
LATEX_BLOCK_RE = re.compile(r"\$\$[\s\S]*?\$\$")
LATEX_INLINE_RE = re.compile(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)\$")
EMPHASIS_RE = re.compile(r"(?:\*\*|__|(?<!\w)\*|\*(?!\w))")
SENTENCE_BOUNDARY_RE = re.compile(r"(?:(?<=[.!?])\s+|\n+)")
WORD_SPAN_RE = re.compile(r"[a-z0-9]+", re.I)

IRREGULAR_PLURALS: dict[str, tuple[str, ...]] = {
    "matrix": ("matrix", "matrices", "matrixes"),
    "index": ("index", "indexes", "indices"),
    "vertex": ("vertex", "vertexes", "vertices"),
    "axis": ("axis", "axes"),
    "basis": ("basis", "bases"),
    "analysis": ("analysis", "analyses"),
    "criterion": ("criterion", "criteria"),
    "datum": ("datum", "data"),
}

VERB_AMBIGUOUS_TERMS = frozenset(
    {
        "return",
        "state",
        "weight",
        "record",
        "index",
        "layer",
        "bias",
        "tag",
    }
)
DETERMINER_BEFORE_RE = re.compile(
    r"\b(?:a|an|the|this|that|these|those|each|every|its|their|our|your|my|one|"
    r"total|expected|discounted|cumulative|monte\s+carlo|n-step|initial|terminal|"
    r"current|next|previous|hidden|synaptic|learned|model|hash|inverted|secondary|"
    r"clustered|covering|bitmap|composite|expression|full-text|sorted|primary|raw|"
    r"single|individual|scalar|positive|negative|zero|nonzero|unit)\s+$",
    re.I,
)


def wikilink_visible_text(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        label = (m.group(2) or "").strip()
        return label if label else m.group(1).replace("-", " ")

    return WIKILINK_FULL_RE.sub(_repl, text)


def sanitize_for_term_scan(text: str) -> str:
    """Strip code, math, link URLs, and emphasis markers while preserving prose."""
    s = strip_code_fences(text)
    s = LATEX_BLOCK_RE.sub(" ", s)
    s = LATEX_INLINE_RE.sub(" ", s)
    s = INLINE_CODE_RE.sub(" ", s)
    s = MD_LINK_RE.sub(r"\1", s)
    s = wikilink_visible_text(s)
    s = EMPHASIS_RE.sub("", s)
    return s


def term_title_variants(card: dict[str, Any]) -> list[str]:
    """Canonical title plus parenthetical aliases (e.g. 'Policy Network (Actor)')."""
    title = str(card.get("title") or "").strip()
    if not title:
        return []
    aliases = re.findall(r"\(([^()]+)\)", title)
    base = re.sub(r"\s*\([^()]*\)", "", title).strip()
    out: list[str] = []
    seen: set[str] = set()
    for raw in [base, *aliases]:
        cleaned = re.sub(r"\s+", " ", raw).strip(" ,")
        norm = cleaned.lower()
        if len(re.sub(r"[^a-z0-9]", "", norm)) < 3 or norm in seen:
            continue
        seen.add(norm)
        out.append(cleaned)
    return out


def _plural_forms(tok: str) -> tuple[str, ...]:
    if tok in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[tok]
    if tok.endswith("y") and len(tok) > 1:
        return (tok, tok[:-1] + "ies")
    if tok.endswith("s"):
        return (tok, tok + "es")
    return (tok, tok + "s", tok + "es")


def _variant_ngrams(raw_term: str) -> list[tuple[str, ...]]:
    tokens = WORD_SPAN_RE.findall(raw_term.lower())
    if not tokens:
        return []
    prefix = tuple(tokens[:-1])
    return [(*prefix, form) for form in _plural_forms(tokens[-1])]


def term_match_pattern(raw_term: str) -> str | None:
    tokens = WORD_SPAN_RE.findall(raw_term.lower())
    if not tokens:
        return None
    parts = [re.escape(t) for t in tokens[:-1]]
    last_forms = _plural_forms(tokens[-1])
    parts.append("(?:" + "|".join(re.escape(f) for f in last_forms) + ")")
    return r"(?<![a-z0-9-])" + r"[\s-]+".join(parts) + r"(?![a-z0-9-])"


def _is_common_verb_use(text: str, start: int, end: int, raw_term: str) -> bool:
    base = raw_term.lower().strip()
    if base not in VERB_AMBIGUOUS_TERMS:
        return False
    matched = text[start:end].lower()
    before = text[max(0, start - 40) : start]
    after = text[end : min(len(text), end + 30)]

    if DETERMINER_BEFORE_RE.search(before):
        return False
    if base == "state" and re.match(r"^\s+that\b", after, re.I):
        return True
    if base == "return" and matched == "returns":
        return True
    if base == "record" and matched == "records":
        return True
    if base == "weight" and re.match(
        r"^\s+(?:each|every|the|all|outcomes|terms|samples|errors|values)\b",
        after,
        re.I,
    ):
        return True
    return False


def sentence_around(text: str, pos: int) -> str:
    start = 0
    for m in SENTENCE_BOUNDARY_RE.finditer(text[:pos]):
        start = m.end()
    m = SENTENCE_BOUNDARY_RE.search(text, pos)
    return text[start : (m.start() if m else len(text))]


def strict_gloss(sentence: str, raw_term: str) -> bool:
    """True only when the term has an explicit plain-language gloss in the sentence.

    Accepts:
      - 'term (two or more words)'
      - 'term — two or more words' / 'term – two or more words'
      - 'called / defined as / known as / termed ... term'
    Rejects bare predications ('term is 5', 'term was ...', 'term: ...').
    """
    tpat = term_match_pattern(raw_term)
    if not tpat:
        return False
    s = sentence.lower()
    patterns = (
        rf"{tpat}\s*\([^)]*\b[a-z]{{2,}}\b[^)]*\b[a-z]{{2,}}\b[^)]*\)",
        rf"{tpat}\s*[—–]\s*[a-z][^.!?;]{{4,}}\b[a-z]{{2,}}\b",
        rf"\b(?:call(?:ed|s)?|define[ds]?\s+as|known\s+as|referred\s+to\s+as|term(?:ed)?)\b[^.!?\n]{{0,60}}{tpat}",
    )
    return any(re.search(p, s) for p in patterns)


def _lesson_body(lesson: str) -> str:
    return re.split(r"^##\s+References\b", lesson, maxsplit=1, flags=re.M | re.I)[0]


def find_term_violations(
    card: dict[str, Any],
    cards_by_id: dict[str, dict[str, Any]],
    layers: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Find higher-layer banned terms and unglossed out-of-closure terms.

    Rules:
      - Allowed freely: card's own title/aliases + transitive prerequisite closure.
      - Hard-banned (kind='banned', no gloss loophole): cards at a strictly higher
        topological layer OR transitive dependents of this card.
      - Undefined out-of-closure (kind='undefined', strict gloss required):
        same-layer or lower-layer non-prerequisite cards.
    """
    card_id = str(card.get("id") or "")
    if not cards_by_id or card_id not in cards_by_id:
        return []

    layer_map = layers if layers is not None else compute_layers(cards_by_id)
    card_layer = layer_map.get(card_id, 0)
    allowed_ids = prerequisite_closure(card_id, cards_by_id)

    allowed_ngrams: set[tuple[str, ...]] = set()
    for raw in term_title_variants(card):
        allowed_ngrams.update(_variant_ngrams(raw))
    for pid in allowed_ids:
        if pid in cards_by_id:
            for raw in term_title_variants(cards_by_id[pid]):
                allowed_ngrams.update(_variant_ngrams(raw))

    allowed_compound_tokens: set[str] = set()
    for ng in allowed_ngrams:
        if len(ng) >= 2:
            for tok in ng:
                allowed_compound_tokens.add(tok)
                for vng in _variant_ngrams(tok):
                    if len(vng) == 1:
                        allowed_compound_tokens.add(vng[0])

    lexicon_ngrams: dict[tuple[str, ...], tuple[str, str]] = {}
    for cid, other in sorted(cards_by_id.items()):
        if cid == card_id or cid in allowed_ids:
            continue
        other_layer = layer_map.get(cid, 0)
        is_banned_card = (other_layer > card_layer) or (
            card_id in prerequisite_closure(cid, cards_by_id)
        )
        for raw in term_title_variants(other):
            for ng in _variant_ngrams(raw):
                if (
                    not is_banned_card
                    and len(ng) == 1
                    and ng[0] in allowed_compound_tokens
                ):
                    continue
                lexicon_ngrams.setdefault(ng, (cid, raw))
    if not lexicon_ngrams:
        return []

    max_n = max(
        max((len(ng) for ng in lexicon_ngrams), default=1),
        max((len(ng) for ng in allowed_ngrams), default=1),
    )

    def _scan_segment(raw_segment: str) -> tuple[dict[str, tuple[int, str]], str]:
        if not raw_segment:
            return {}, ""
        clean = sanitize_for_term_scan(raw_segment)
        spans = [
            (m.group(0).lower(), m.start(), m.end())
            for m in WORD_SPAN_RE.finditer(clean)
        ]
        words = [w for w, _, _ in spans]
        first: dict[str, tuple[int, str]] = {}
        i, total = 0, len(words)
        while i < total:
            matched_len = 0
            for n in range(min(max_n, total - i), 0, -1):
                ng = tuple(words[i : i + n])
                if ng in allowed_ngrams:
                    matched_len = n
                    break
                if ng in lexicon_ngrams:
                    cid, raw = lexicon_ngrams[ng]
                    start_pos = spans[i][1]
                    end_pos = spans[i + n - 1][2]
                    if cid not in first and not _is_common_verb_use(
                        clean, start_pos, end_pos, raw
                    ):
                        first[cid] = (start_pos, raw)
                    matched_len = n
                    break
            i += matched_len or 1
        return first, clean

    desc_raw = str(card.get("description") or "")
    lesson_raw = str(card.get("lesson") or "")
    body_raw = _lesson_body(lesson_raw) if lesson_raw else ""

    hits: list[dict[str, Any]] = []
    glossed_in_desc: set[str] = set()

    for where, segment in (("description", desc_raw), ("lesson", body_raw)):
        found, clean_text = _scan_segment(segment)
        for cid, (pos, raw) in sorted(found.items(), key=lambda kv: kv[1][0]):
            term_layer = layer_map.get(cid, 0)
            is_banned = (term_layer > card_layer) or (
                card_id in prerequisite_closure(cid, cards_by_id)
            )
            if is_banned:
                hits.append(
                    {
                        "kind": "banned",
                        "card_id": cid,
                        "term": raw,
                        "where": where,
                        "card_layer": card_layer,
                        "term_layer": term_layer,
                    }
                )
                continue
            if where == "lesson" and cid in glossed_in_desc:
                continue
            if strict_gloss(sentence_around(clean_text, pos), raw):
                if where == "description":
                    glossed_in_desc.add(cid)
                continue
            hits.append(
                {
                    "kind": "undefined",
                    "card_id": cid,
                    "term": raw,
                    "where": where,
                    "card_layer": card_layer,
                    "term_layer": term_layer,
                }
            )

    return hits
