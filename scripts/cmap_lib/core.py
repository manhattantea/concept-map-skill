"""Core schema, constants, map loading, and lint-rule helpers."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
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
STAGE_HEADING_RE = re.compile(r"^stage\s+\d+(?:\b|$)", re.I)
STEPPER_GENERIC_LABEL_RE = re.compile(r"^(?:step|stage)\s+\d+(?:\b|$)", re.I)
WIDGET_FILLER_LEADIN_RE = re.compile(
    r"^(?:step|walk|click|use|follow)\s+through\b.*\bbelow[.!:]?$", re.I
)
DASH_PUNCTUATION_RE = re.compile(r"[—–]")
PLAIN_NUM_BACKTICK_RE = re.compile(
    r"`[+-]?\d+(?:[.,]\d+)?(?:\s*(?:%|x|GB|MB|KB|GiB|MiB|KiB|TB|ms|ns|bytes?|bits?))?`"
)
TOKEN_RE = re.compile(r"[a-z0-9]+")
CODE_FENCE_RE = re.compile(r"^([`~]{3,})([^\n]*)\n(.*?)\n\1[ \t]*$", re.M | re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
COMMENT_MARK_RE = re.compile(r"(#|//|--|/\*)")

NON_CODE_FENCE_LANGS = frozenset(
    {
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
)
MIN_STATEMENTS_FOR_STATE_CHECK = 3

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

# Stable rule ids: (rule_id, category, regex). "length" is review-only.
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
        ("banned-term", "terms", r"banned higher-layer term"),
        ("undefined-term", "terms", r"undefined term"),
        ("prose-slop", "prose", r"slop phrase"),
        ("meta-jargon-leak", "prose", r"internal authoring jargon"),
        ("dash-punctuation", "prose", r"disallowed em/en dash"),
        ("long-paragraph", "prose", r"prose paragraph exceeds"),
        ("backtick-noise", "prose", r"excessive backticks around plain numbers"),
        ("widget-filler-leadin", "prose", r"filler widget lead-in"),
        ("code-state", "prose", r"shows no resulting state"),
        ("stepper-label-length", "widgets", r"stepper step label"),
        ("stepper-note-length", "widgets", r"stepper step note"),
        ("stepper-noop-step", "widgets", r"identical visual state to previous step"),
        ("arrow-chain-recap", "prose", r"condensed arrow chain in closing section"),
        ("orphan-card", "advisory", r"graph-health: orphan in-scope card"),
        ("prerequisite-depth-spike", "advisory", r"graph-health: layer jump"),
        ("prereq-fan-in", "advisory", r"graph-health: high prerequisite fan-in"),
        ("missing-role-coverage", "advisory", r"graph-health: missing role coverage"),
        (
            "unmaterialized-hotspot",
            "advisory",
            r"graph-health: unmaterialized prerequisite hotspot",
        ),
        ("plan-terms", "plan", r"plan: terms"),
        ("plan-definition", "plan", r"plan: missing opening definition"),
        ("plan-cast", "plan", r"plan: missing running cast"),
        ("plan-targets", "plan", r"plan: can-do targets"),
        ("plan-roadblocks", "plan", r"plan: roadblocks"),
        ("plan-contrast", "plan", r"plan: missing (?:contrast|non-case)"),
        ("plan-format", "plan", r"plan: (?:no sections|section line)"),
        ("cycle", "graph", r"prerequisite cycle"),
        ("duplicate-paragraph", "ergonomics", r"duplicate paragraph detected"),
        ("broken-latex", "ergonomics", r"broken LaTeX escaping"),
        ("self-link", "graph", r"self-wikilink"),
        ("widgets", "schema", r"widget|SOLUTION|quiz"),
    )
]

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
    "duplicate-paragraph": "A paragraph was repeated verbatim; cut duplicated blocks and stitched tails.",
    "broken-latex": "Math contained double-escaped commands (\\\\gamma) or control characters; use single-backslash LaTeX.",
    "self-link": "Remove self-referencing [[<own-id>]] wikilinks inside the card's own lesson.",
    "banned-term": "A higher-layer or dependent map term appeared on a lower-layer card; remove it and use neutral everyday examples instead.",
    "undefined-term": "A same/lower-layer map term outside the prerequisite closure appeared without an explicit gloss; gloss it ('term (plain meaning)'), add it to prerequisites, or avoid it.",
    "prose-slop": "Prose used filler phrases; open on the concrete point and state claims plainly.",
    "meta-jargon-leak": "Remove internal authoring jargon ('running cast', 'native practitioner surface', 'Bianshi', 'pudian', 'yiti duojie', '<~>') from reader-facing prose.",
    "dash-punctuation": "Replace em/en dashes with periods, commas, colons, or parentheses.",
    "long-paragraph": "Split dense paragraphs (>75 words) into 1-to-3-sentence chunks (one idea per paragraph, line break after '.') or a bulleted list.",
    "backtick-noise": "Remove inline backticks around ordinary prose numbers/units (e.g. 8, 50 GB, 1%); reserve backticks for code identifiers, hex addresses, literals, and expressions.",
    "widget-filler-leadin": "Remove filler lead-ins like 'Step through ... below.' right before ::widget[...]; drop straight into the widget or use a 1-sentence prediction hook.",
    "stepper-label-length": "Shorten stepper step labels to 2-4 plain action words (max 5 words, never 'Step N' or 'Stage N') so named Next/Prev buttons stay crisp.",
    "stepper-note-length": "Tighten stepper step notes to 1-2 short causal sentences (<=35 words) stating the operation and visible result.",
    "stepper-noop-step": "Every stepper step after step 1 must change at least one visible state element (items, states, highlights, pointers, bytes, spans, state, changed, active_nodes, active_edges).",
    "arrow-chain-recap": "Replace condensed 'A -> B -> C' arrow chains in the closing section with 2-4 full plain-English causal sentences.",
    "orphan-card": "Connect this isolated in-scope card to the prerequisite DAG or remove it if out of scope.",
    "prerequisite-depth-spike": "Check whether a bridge/glue concept is missing between these distant topological layers.",
    "prereq-fan-in": "Consider extracting an intermediate composite concept to reduce high prerequisite fan-in.",
    "missing-role-coverage": "Consider adding missing constraint, property, or operation cards so the map covers lifecycle and failure boundaries.",
    "unmaterialized-hotspot": "Several cards share this unmaterialized prerequisite; consider bringing it in-scope or scaffolding it first.",
    "code-state": "Code blocks hid their resulting state; show values after each changing line with inline comments or an output block.",
    "plan-terms": "The plan omitted or malformed its Terms list; write 'Terms: none' or pair each new non-prior term with a plain-language gloss ('term: gloss').",
    "plan-definition": "The plan omitted the opening definition: add a 'Definition:' line stating plainly what the concept is, where it lives, and what it answers.",
    "plan-cast": "Failure-driven plans must declare a 'Cast:' line naming the minimal running cast reused across sections.",
    "plan-targets": "The plan must list 1 to 3 concrete can-do targets.",
    "plan-roadblocks": "The plan must list 2 to 3 realistic technical mistakes or edge cases.",
    "plan-contrast": "The plan must include both a contrasting boundary case ('Contrast:') and a look-alike non-case ('Non-case:').",
    "plan-format": "The plan needs '## <Heading> (~<words>w)' section lines.",
    "cycle": "Prerequisite graph contains a cycle; break the cycle so prerequisites form a DAG.",
    "schema": "Card failed schema checks; fix the reported fields.",
    "widgets": "Widget markers and the widgets object disagreed; keep them in sync.",
}

BANNED_BOILERPLATE_HEADINGS = frozenset(
    {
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
)

EXEMPT_SHARED_HEADINGS = frozenset({"references", "check your understanding"})

TITLE_STOPWORDS = frozenset(
    {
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
)


@dataclass
class MapData:
    map_dir: Path
    concepts: dict[str, tuple[Path, dict[str, Any]]] = field(default_factory=dict)
    syntheses: dict[str, tuple[Path, dict[str, Any]]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def concept_ids(self) -> set[str]:
        return set(self.concepts.keys())

    @property
    def synthesis_ids(self) -> set[str]:
        return set(self.syntheses.keys())

    @property
    def cards_by_id(self) -> dict[str, dict[str, Any]]:
        out = {k: v[1] for k, v in self.concepts.items()}
        out.update({k: v[1] for k, v in self.syntheses.items()})
        return out

    def all_entries(self) -> list[tuple[str, Path, dict[str, Any], bool]]:
        return [(k, p, d, False) for k, (p, d) in sorted(self.concepts.items())] + [
            (k, p, d, True) for k, (p, d) in sorted(self.syntheses.items())
        ]

    def resolve(self, card_id: str) -> tuple[Path, dict[str, Any], bool] | None:
        if card_id in self.concepts:
            p, d = self.concepts[card_id]
            return p, d, False
        if card_id in self.syntheses:
            p, d = self.syntheses[card_id]
            return p, d, True
        return None


def load_schema() -> dict[str, Any]:
    if not SCHEMA_PATH.exists():
        raise SystemExit(f"error: schema not found at {SCHEMA_PATH}")
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def layout_limits_from(schema: dict[str, Any]) -> dict[str, Any]:
    raw = schema.get("lesson_contract", {}).get("layout_limits", {})
    defaults: dict[str, Any] = {
        "min_content_sections": 2,
        "max_content_sections": 5,
        "words_per_section_floor_divisor": 650,
        "words_per_section_ceil_divisor": 170,
        "min_section_words": 140,
        "min_section_words_short_foundational": 110,
        "min_prose_paragraphs_per_section": 2,
        "max_paragraph_words": 75,
        "max_heading_words": 8,
        "max_titles_per_1000_words": 6.0,
        "min_title_allowance": 4,
        "max_title_stem_jaccard": 0.6,
        "max_callouts_default": 2,
        "max_callouts_comprehensive": 3,
        "min_callout_words": 40,
        "min_section_words_for_h3": 550,
        "min_h3_words": 150,
        "word_budget_upper_multiplier": 1.35,
    }
    return {
        k: (float(raw.get(k, v)) if isinstance(v, float) else int(raw.get(k, v)))
        for k, v in defaults.items()
    }


def load_map(map_dir: Path) -> MapData:
    data = MapData(map_dir=map_dir)
    for subdir, target, required in (
        ("concepts", data.concepts, True),
        ("syntheses", data.syntheses, False),
    ):
        folder = map_dir / subdir
        if not folder.is_dir():
            if required:
                data.errors.append(f"missing {subdir}/ directory in {map_dir}")
            continue
        for path in sorted(folder.glob("*.json")):
            try:
                target[path.stem] = (path, json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError as exc:
                data.errors.append(f"{path.relative_to(map_dir)}: invalid JSON ({exc})")
    return data


def normalize_heading(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def strip_code_fences(text: str) -> str:
    return FENCE_RE.sub("\n[CODE_BLOCK]\n", text)


def ordered_card(data: dict[str, Any], field_order: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {k: data[k] for k in field_order if k in data}
    if data.get("plan"):
        out["plan"] = data["plan"]
    if data.get("widgets"):
        out["widgets"] = data["widgets"]
    for k, v in data.items():
        if k not in out and k not in ("plan", "widgets"):
            out[k] = v
    return out


def dump_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def teaching_variant_for(card: dict[str, Any]) -> str:
    """Map card metadata to one of the 4 dynamic variants in references/teaching-template.py."""
    ltags = set(card.get("lesson_tags") or [])
    role = str(card.get("role") or "primitive")
    tier = str(card.get("depth_tier") or "primer")
    if "failure-driven" in ltags:
        return "FAILURE_DRIVEN_DESIGN"
    if role in ("constraint", "property") or "comparison" in ltags:
        return "BOUNDARY_TRADEOFF_SYNTHESIS"
    if role == "primitive" and tier == "primer":
        return "ATOMIC_PRIMER"
    if role in ("operation", "representation"):
        return "PROCEDURAL_TRACE"
    if role == "composite":
        return "FAILURE_DRIVEN_DESIGN"
    return "ATOMIC_PRIMER" if card.get("foundational") else "PROCEDURAL_TRACE"


def parse_plan_input(raw_text: str) -> dict[str, Any]:
    """Parse a .plan.json or plain-text .plan.txt into a clean multiline JSON object."""
    text = raw_text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            out: dict[str, Any] = {}
            for key in (
                "terms",
                "prereqs_reused",
                "step2_new_symbols",
                "avoid",
                "steps",
            ):
                val = parsed.get(key)
                if key == "prereqs_reused" and isinstance(val, dict):
                    cleaned_map = {
                        str(k).strip(): str(v).strip()
                        for k, v in val.items()
                        if str(k).strip()
                    }
                    if cleaned_map:
                        out[key] = cleaned_map
                elif isinstance(val, list):
                    items = [str(x).strip() for x in val if str(x).strip()]
                    if items:
                        out[key] = items
                elif isinstance(val, str) and val.strip():
                    out[key] = [val.strip()]
            return out
    terms: list[str] = []
    prereq_list: list[str] = []
    prereq_map: dict[str, str] = {}
    step2_symbols: list[str] = []
    avoid: list[str] = []
    steps: list[str] = []
    in_prereq_block = False

    def _add_prereq_entry(chunk: str) -> None:
        item = chunk.strip().lstrip("-* ").strip()
        if not item or item.lower() in ("none", "(none)"):
            return
        if m := re.match(r"^([a-z0-9-]+)\s*:\s*(.+)$", item):
            prereq_map[m.group(1).strip()] = m.group(2).strip()
        elif m := re.match(r"^([a-z0-9-]+)\s*\(([^)]+)\)$", item):
            prereq_map[m.group(1).strip()] = m.group(2).strip()
        else:
            prereq_list.append(item)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            in_prereq_block = False
            continue
        low = line.lower()
        if low.startswith("terms:"):
            in_prereq_block = False
            val = line.split(":", 1)[1].strip()
            if val.lower() not in ("", "none", "(none)"):
                terms.extend(x.strip() for x in val.split(",") if x.strip())
        elif low.startswith("prereqs_reused:") or low.startswith("prereqs:"):
            val = line.split(":", 1)[1].strip()
            if not val:
                in_prereq_block = True
            else:
                in_prereq_block = False
                if val.lower() not in ("none", "(none)"):
                    for part in val.split(","):
                        _add_prereq_entry(part)
        elif low.startswith("step2_new_symbols:") or low.startswith("step2_symbols:"):
            in_prereq_block = False
            val = line.split(":", 1)[1].strip()
            if val.lower() not in ("", "none", "(none)"):
                step2_symbols.extend(x.strip() for x in val.split(",") if x.strip())
        elif low.startswith("avoid:"):
            in_prereq_block = False
            val = line.split(":", 1)[1].strip()
            if val.lower() not in ("", "none", "(none)"):
                avoid.extend(x.strip() for x in val.split(",") if x.strip())
        elif in_prereq_block and (
            line.startswith("-")
            or line.startswith("*")
            or re.match(r"^[a-z0-9-]+\s*:", line)
        ):
            _add_prereq_entry(line)
        else:
            in_prereq_block = False
            steps.append(line)
    out = {}
    if terms:
        out["terms"] = terms
    if prereq_map:
        for pid in prereq_list:
            prereq_map.setdefault(pid, "")
        out["prereqs_reused"] = prereq_map
    elif prereq_list:
        out["prereqs_reused"] = prereq_list
    if step2_symbols:
        out["step2_new_symbols"] = step2_symbols
    if avoid:
        out["avoid"] = avoid
    if steps:
        out["steps"] = steps
    return out


def parse_csv(val: str | list[str] | None) -> list[str]:
    if not val:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return [x.strip() for x in val.split(",") if x.strip()]


def issue_rule(message: str) -> tuple[str, str]:
    for rid, cat, pat in ISSUE_RULES:
        if pat.search(message):
            return rid, cat
    return "schema", "schema"


def load_conventions(map_dir: Path) -> dict[str, Any] | None:
    """Load optional map-level conventions.json (<=400 tokens of shared spine metadata)."""
    cpath = map_dir / "conventions.json"
    if not cpath.is_file():
        return None
    try:
        data = json.loads(cpath.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def is_length_issue(message: str) -> bool:
    return issue_rule(message)[1] == "length"


def is_advisory_issue(message: str) -> bool:
    return issue_rule(message)[1] == "advisory"


def is_non_blocking_issue(message: str) -> bool:
    return issue_rule(message)[1] in ("length", "advisory")


def split_strict(
    errors: list[str], warnings: list[str], strict: bool
) -> tuple[list[str], list[str]]:
    if not strict:
        return list(errors), list(warnings)
    promoted = [w for w in warnings if not is_non_blocking_issue(w)]
    review = [w for w in warnings if is_non_blocking_issue(w)]
    return list(errors) + promoted, review


def needs_rewrite(errors: list[str], warnings: list[str]) -> bool:
    return bool(errors) or any(not is_non_blocking_issue(w) for w in warnings)


def rule_counts(messages: list[str]) -> dict[str, int]:
    return dict(Counter(issue_rule(m)[0] for m in messages).most_common())


def issue_label(message: str, is_error: bool) -> str:
    if is_error:
        return "ERROR: "
    if is_length_issue(message):
        return "REVIEW:"
    if is_advisory_issue(message):
        return "ADVISORY:"
    return "WARN:  "
