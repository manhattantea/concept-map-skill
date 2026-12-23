"""Deterministic prose and widget cleaner for concept-map lessons.

Fixes mechanical style/ergonomics lint violations in pure code (zero LLM tokens):
- Em/en dashes (dash-punctuation) in lesson prose and widget strings
- Backticks around plain numbers/quantities (backtick-noise)
- Filler lead-in sentences immediately before ::widget[...] (widget-filler-leadin)
- Overlong prose paragraphs > max_paragraph_words (long-paragraph) via balanced
  sentence-boundary splitting
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import re
from typing import Any

from .core import (
    BOLD_LINE_RE,
    DASH_PUNCTUATION_RE,
    FENCE_RE,
    PLAIN_NUM_BACKTICK_RE,
    WIDGET_FILLER_LEADIN_RE,
    WIDGET_MARKER_RE,
)

# Inline spans that must never be altered by dash/punctuation cleaning.
_PROTECTED_SPAN_RE = re.compile(
    r"`[^`\n]+`"  # inline code
    r"|\$\$[^$\n]+?\$\$"  # inline display math on one line
    r"|\$(?!\s)[^$\n]+?(?<!\s)\$"  # inline math
    r"|https?://\S+"  # URLs
    r"|\[\[[^\]\n]+\]\]"  # wikilinks
)

_BULLET_BOLD_DASH_RE = re.compile(r"^(\s*(?:[-*+]|\d+\.)\s+\*\*[^*\n]+\*\*)\s*[—–]\s*")
_NUMERIC_RANGE_DASH_RE = re.compile(
    r"\b([A-Za-z]?\d+)[–—]([A-Za-z]?\d+)\b"
    r"|\b([A-Z])[–—]([A-Z])\b"
    r"|\b([a-z])–([a-z])\b"
)
_PAIRED_DASH_RE = re.compile(r"(\S)\s*[—–]\s*([^—–.!?\n()]{2,140}?)\s*[—–]\s*(\S)")
_SPACED_OR_BARE_DASH_RE = re.compile(r"\s*[—–]\s*")

_ABBREV_RE = re.compile(
    r"(?:^|[\s(])(?:e\.g|i\.e|vs|etc|fig|figs|no|nos|dr|mr|mrs|ms|st|prof|inc|ltd|"
    r"approx|min|max|dept|vol|ch|sec|pp|al|eq|ref)\.$",
    re.I,
)
_REFS_SPLIT_RE = re.compile(r"(^##\s+References\b)", re.M | re.I)


@dataclass
class CleanReport:
    dashes_fixed: int = 0
    widget_dashes_fixed: int = 0
    backticks_stripped: int = 0
    filler_leadins_removed: int = 0
    paragraphs_split: int = 0
    latex_escapes_fixed: int = 0

    @property
    def total_fixes(self) -> int:
        return (
            self.dashes_fixed
            + self.widget_dashes_fixed
            + self.backticks_stripped
            + self.filler_leadins_removed
            + self.paragraphs_split
            + self.latex_escapes_fixed
        )

    def to_dict(self) -> dict[str, int]:
        d = asdict(self)
        d["total_fixes"] = self.total_fixes
        return d

    def summary_str(self) -> str:
        parts: list[str] = []
        if self.dashes_fixed:
            parts.append(f"dashes={self.dashes_fixed}")
        if self.widget_dashes_fixed:
            parts.append(f"widget_dashes={self.widget_dashes_fixed}")
        if self.backticks_stripped:
            parts.append(f"backticks={self.backticks_stripped}")
        if self.filler_leadins_removed:
            parts.append(f"filler_leadins={self.filler_leadins_removed}")
        if self.paragraphs_split:
            parts.append(f"paragraphs_split={self.paragraphs_split}")
        return " ".join(parts) if parts else "no-op"


def _clean_dashes_plain(text: str) -> tuple[str, int]:
    """Replace em/en dashes in a plain prose segment (no inline code/math/URLs)."""
    hits = len(DASH_PUNCTUATION_RE.findall(text))
    if not hits:
        return text, 0

    out = _NUMERIC_RANGE_DASH_RE.sub(
        lambda m: (
            f"{m.group(1) or m.group(3) or m.group(5)}-{m.group(2) or m.group(4) or m.group(6)}"
        ),
        text,
    )

    # Paired parenthetical dashes -> (aside)
    prev = None
    while prev != out:
        prev = out
        out = _PAIRED_DASH_RE.sub(r"\1 (\2) \3", out)

    # Remaining single dashes -> comma or clean join without double punctuation
    def _replace_single(m: re.Match[str]) -> str:
        before = out[: m.start()]
        after = out[m.end() :]
        b_ch = before[-1] if before else ""
        a_ch = after[0] if after else ""
        if not before.strip():
            return ""
        if not after.strip():
            return ""
        if a_ch in ",.;:!?)]}":
            return ""
        if b_ch in ",;:([{":
            return " "
        if b_ch in ".!?":
            return " "
        return ", "

    out = _SPACED_OR_BARE_DASH_RE.sub(_replace_single, out)
    # Collapse any accidental double spaces introduced around replacements
    out = re.sub(r" {2,}", " ", out)
    return out, hits


def clean_dashes_in_line(line: str) -> tuple[str, int]:
    """Clean em/en dashes in a single non-fence line, preserving protected spans."""
    if not DASH_PUNCTUATION_RE.search(line):
        return line, 0

    total = 0
    # Bullet bold lead-in: "- **Term** — explanation" -> "- **Term**: explanation"
    m_bullet = _BULLET_BOLD_DASH_RE.match(line)
    prefix = ""
    rest = line
    if m_bullet:
        prefix = f"{m_bullet.group(1)}: "
        rest = line[m_bullet.end() :]
        total += 1

    # Preserve inline code, math, URLs, and wikilinks
    pieces: list[str] = []
    pos = 0
    for m in _PROTECTED_SPAN_RE.finditer(rest):
        if m.start() > pos:
            cleaned, n = _clean_dashes_plain(rest[pos : m.start()])
            pieces.append(cleaned)
            total += n
        pieces.append(m.group(0))
        pos = m.end()
    if pos < len(rest):
        cleaned, n = _clean_dashes_plain(rest[pos:])
        pieces.append(cleaned)
        total += n

    return prefix + "".join(pieces), total


def _strip_plain_number_backticks(segment: str) -> tuple[str, int]:
    """Strip backticks around plain prose numbers/units outside code fences."""
    count = 0

    def _unquote(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return m.group(0)[1:-1]

    return PLAIN_NUM_BACKTICK_RE.sub(_unquote, segment), count


def _remove_filler_widget_leadins(segment: str) -> tuple[str, int]:
    """Remove standalone filler lead-in lines right before ::widget[...] markers."""
    lines = segment.splitlines()
    keep = [True] * len(lines)
    removed = 0
    prev_idx: int | None = None
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx, raw in enumerate(lines):
        sline = raw.strip()
        fm = re.match(r"^([`~]{3,})", sline)
        if fm:
            ch, flen = fm.group(1)[0], len(fm.group(1))
            if not in_fence:
                in_fence, fence_char, fence_len = True, ch, flen
                prev_idx = None
                continue
            if ch == fence_char and flen >= fence_len and sline == ch * flen:
                in_fence = False
                prev_idx = None
                continue
        if in_fence or not sline:
            continue
        if WIDGET_MARKER_RE.fullmatch(sline) and prev_idx is not None:
            prev_text = lines[prev_idx].strip()
            if WIDGET_FILLER_LEADIN_RE.match(prev_text):
                keep[prev_idx] = False
                removed += 1
        prev_idx = idx

    if not removed:
        return segment, 0
    out = "\n".join(ln for ln, k in zip(lines, keep) if k)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out, removed


def _split_sentences(paragraph: str) -> list[str]:
    """Split a Markdown prose paragraph at safe sentence boundaries."""
    protected: list[tuple[int, int]] = []
    for m in _PROTECTED_SPAN_RE.finditer(paragraph):
        protected.append((m.start(), m.end()))
    # Also protect Markdown links [label](url)
    for m in re.finditer(r"\[[^\]\n]+\]\([^)\n]+\)", paragraph):
        protected.append((m.start(), m.end()))

    def _in_protected(idx: int) -> bool:
        return any(s <= idx < e for s, e in protected)

    sentences: list[str] = []
    start = 0
    n = len(paragraph)
    i = 0
    paren_depth = 0

    while i < n:
        ch = paragraph[i]
        if _in_protected(i):
            i += 1
            continue
        if ch == "(":
            paren_depth += 1
            i += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            i += 1
            continue

        if ch in ".!?" and paren_depth == 0:
            # Skip ellipsis ("...") or decimals ("3.14")
            if ch == "." and (
                (i + 1 < n and paragraph[i + 1] == ".")
                or (i > 0 and paragraph[i - 1] == ".")
                or (
                    i > 0
                    and i + 1 < n
                    and paragraph[i - 1].isdigit()
                    and paragraph[i + 1].isdigit()
                )
            ):
                i += 1
                continue

            # Consume closing quote/bold right after punctuation
            end_punct = i + 1
            while end_punct < n and paragraph[end_punct] in "\"'”’*)":
                end_punct += 1

            # Check whitespace followed by a plausible sentence start
            if end_punct < n and paragraph[end_punct].isspace():
                nxt = end_punct
                while nxt < n and paragraph[nxt].isspace():
                    nxt += 1
                if nxt < n:
                    prefix = paragraph[start : i + 1]
                    if ch == "." and _ABBREV_RE.search(prefix):
                        i += 1
                        continue
                    nxt_ch = paragraph[nxt]
                    if (
                        nxt_ch.isupper()
                        or nxt_ch in "`$[*(\"'"
                        or (nxt_ch.isdigit() and nxt + 1 < n)
                    ):
                        sent = paragraph[start:end_punct].strip()
                        if sent:
                            sentences.append(sent)
                        start = nxt
                        i = nxt
                        continue
        i += 1

    tail = paragraph[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def _pack_sentences_balanced(sentences: list[str], max_words: int) -> list[str]:
    """Pack sentences into balanced paragraphs targeting <= max_words each."""
    lengths = [len(s.split()) for s in sentences]
    total = sum(lengths)
    if total <= max_words or len(sentences) < 2:
        return [" ".join(sentences)]

    # Choose balanced chunk target so paragraphs look natural (avoid 74w + 8w tails)
    k = max(2, math.ceil(total / max(20, int(max_words * 0.85))))
    ideal = total / k

    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_words = 0

    for idx, (sent, w) in enumerate(zip(sentences, lengths)):
        remaining_after = sum(lengths[idx + 1 :])
        if cur and (
            cur_words + w > max_words
            or (
                cur_words >= max(18, int(ideal * 0.75))
                and abs((cur_words + w) - ideal) > abs(cur_words - ideal)
                and remaining_after + w >= 15
            )
        ):
            chunks.append(cur)
            cur = [sent]
            cur_words = w
        else:
            cur.append(sent)
            cur_words += w

    if cur:
        chunks.append(cur)

    # Avoid an ultra-short orphan trailing sentence if merging keeps <= max_words
    if len(chunks) >= 2:
        last_w = sum(len(s.split()) for s in chunks[-1])
        prev_w = sum(len(s.split()) for s in chunks[-2])
        if last_w < 12 and prev_w + last_w <= max_words:
            chunks[-2].extend(chunks[-1])
            chunks.pop()

    return [" ".join(c) for c in chunks]


def _split_long_paragraphs_in_segment(
    segment: str, max_paragraph_words: int
) -> tuple[str, int]:
    """Split prose paragraphs exceeding max_paragraph_words at sentence boundaries."""
    blocks = re.split(r"(\n[ \t]*\n)", segment)
    splits = 0
    out_parts: list[str] = []

    for part in blocks:
        if not part or re.fullmatch(r"\n[ \t]*\n", part):
            out_parts.append(part)
            continue

        lines = [ln for ln in part.splitlines()]
        nonempty = [ln.strip() for ln in lines if ln.strip()]
        if not nonempty:
            out_parts.append(part)
            continue

        first = nonempty[0]
        if (
            first.startswith(("#", ">", "::widget[", "|", "$$", "---", "```", "~~~"))
            or BOLD_LINE_RE.match(first)
            or re.match(r"^(?:[-*+]|\d+\.)\s+", first)
        ):
            out_parts.append(part)
            continue

        prose_lines: list[str] = []
        tail_lines: list[str] = []
        hit_list = False
        for ln in lines:
            if not hit_list and re.match(r"^\s*(?:[-*+]|\d+\.)\s+", ln):
                hit_list = True
            if hit_list:
                tail_lines.append(ln)
            else:
                if ln.strip():
                    prose_lines.append(ln.strip())

        joined = " ".join(prose_lines)
        if len(joined.split()) <= max_paragraph_words:
            out_parts.append(part)
            continue

        sentences = _split_sentences(joined)
        if len(sentences) < 2:
            out_parts.append(part)
            continue

        packed = _pack_sentences_balanced(sentences, max_paragraph_words)
        if len(packed) <= 1:
            out_parts.append(part)
            continue

        splits += 1
        rebuilt = "\n\n".join(packed)
        if tail_lines:
            rebuilt = rebuilt + "\n" + "\n".join(tail_lines)
        out_parts.append(rebuilt)

    return "".join(out_parts), splits


def _clean_markdown_body(
    body: str, max_paragraph_words: int, report: CleanReport
) -> str:
    """Apply deterministic cleaners across non-fenced regions of lesson body."""
    chunks: list[str] = []
    pos = 0
    for m in FENCE_RE.finditer(body):
        if m.start() > pos:
            chunks.append(
                _clean_non_fence_chunk(
                    body[pos : m.start()], max_paragraph_words, report
                )
            )
        chunks.append(m.group(0))
        pos = m.end()
    if pos < len(body):
        chunks.append(_clean_non_fence_chunk(body[pos:], max_paragraph_words, report))

    result = "".join(chunks)
    # Remove filler lead-ins that may sit right before ::widget[...]
    result, n_filler = _remove_filler_widget_leadins(result)
    report.filler_leadins_removed += n_filler
    return result


def _clean_non_fence_chunk(
    chunk: str, max_paragraph_words: int, report: CleanReport
) -> str:
    # 1. Clean em/en dashes line by line
    cleaned_lines: list[str] = []
    for ln in chunk.splitlines(keepends=True):
        nl = "\n" if ln.endswith("\n") else ""
        core = ln[:-1] if nl else ln
        fixed, n_dash = clean_dashes_in_line(core)
        report.dashes_fixed += n_dash
        cleaned_lines.append(fixed.rstrip() + nl)
    text = "".join(cleaned_lines)

    # 2. Strip backticks around plain prose numbers/units
    text, n_bt = _strip_plain_number_backticks(text)
    report.backticks_stripped += n_bt

    # 3. Split overlong prose paragraphs at balanced sentence boundaries
    text, n_split = _split_long_paragraphs_in_segment(text, max_paragraph_words)
    report.paragraphs_split += n_split
    return text


def clean_widgets(widgets: Any) -> tuple[Any, int]:
    """Return a deep-copied widgets object with em/en dashes cleaned in strings."""
    if isinstance(widgets, str):
        return clean_dashes_in_line(widgets)
    if isinstance(widgets, list):
        out_list: list[Any] = []
        total = 0
        for item in widgets:
            cleaned, n = clean_widgets(item)
            out_list.append(cleaned)
            total += n
        return out_list, total
    if isinstance(widgets, dict):
        out_dict: dict[str, Any] = {}
        total = 0
        for k, v in widgets.items():
            cleaned, n = clean_widgets(v)
            out_dict[k] = cleaned
            total += n
        return out_dict, total
    return widgets, 0


_MATH_SPAN_RE = re.compile(r"(\$\$[\s\S]*?\$\$|\$(?!\s)[^$\n]+?(?<!\s)\$)")
_DOUBLE_BS_CMD_RE = re.compile(r"\\\\([A-Za-z]+)")
_CTRL_LATEX_MAP = (
    ("\x07", r"\a"),  # \alpha accidentally decoded as BEL
    ("\x08", r"\b"),  # \beta accidentally decoded as BS
    ("\x0c", r"\f"),  # \frac accidentally decoded as FF
)
_TAB_LATEX_RE = re.compile(r"\t(heta|imes|ext|au|o\b|op\b|riangle)")


def _clean_latex_in_text(text: str, report: CleanReport) -> str:
    """Repair double-escaped LaTeX commands and control-char escapes inside math."""
    out_lines: list[str] = []
    in_fence = False
    for line in text.splitlines(keepends=True):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue

        def _fix_math(m: re.Match[str]) -> str:
            span = m.group(0)
            fixed = span
            for ctrl, rep in _CTRL_LATEX_MAP:
                if ctrl in fixed:
                    report.latex_escapes_fixed += fixed.count(ctrl)
                    fixed = fixed.replace(ctrl, rep)
            fixed, n_tab = _TAB_LATEX_RE.subn(r"\\t\1", fixed)
            report.latex_escapes_fixed += n_tab
            fixed, n_bs = _DOUBLE_BS_CMD_RE.subn(r"\\\1", fixed)
            report.latex_escapes_fixed += n_bs
            return fixed

        out_lines.append(_MATH_SPAN_RE.sub(_fix_math, line))
    return "".join(out_lines)


def clean_lesson(
    lesson: str,
    widgets: dict[str, Any] | None = None,
    *,
    max_paragraph_words: int = 75,
) -> tuple[str, dict[str, Any] | None, CleanReport]:
    """Deterministically clean lesson Markdown and optional widgets JSON.

    Returns (cleaned_lesson, cleaned_widgets, CleanReport). Preserves fenced
    code blocks, inline code, math, URLs, wikilinks, tables, and ## References.
    """
    report = CleanReport()
    lesson = _clean_latex_in_text(lesson, report)

    # Keep ## References untouched except trailing whitespace/em-dash hygiene
    parts = _REFS_SPLIT_RE.split(lesson, maxsplit=1)
    if len(parts) == 3:
        body, ref_hdr, ref_tail = parts
        cleaned_body = _clean_markdown_body(body, max_paragraph_words, report)
        cleaned_lesson = cleaned_body.rstrip() + "\n\n" + ref_hdr + ref_tail
    else:
        cleaned_lesson = _clean_markdown_body(lesson, max_paragraph_words, report)

    cleaned_lesson = re.sub(r"\n{3,}", "\n\n", cleaned_lesson).strip()

    cleaned_widgets = widgets
    if widgets is not None:
        cleaned_widgets, n_wd = clean_widgets(widgets)
        report.widget_dashes_fixed += n_wd

    return cleaned_lesson, cleaned_widgets, report
