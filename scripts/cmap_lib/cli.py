"""Argument parser and entrypoint for cmap."""

from __future__ import annotations

import argparse

from .commands import (
    cmd_audit,
    cmd_batch_write,
    cmd_brief,
    cmd_clean,
    cmd_context,
    cmd_delete,
    cmd_extract,
    cmd_lint,
    cmd_outline,
    cmd_queue,
    cmd_reset,
    cmd_scaffold,
    cmd_scaffold_batch,
    cmd_spine,
    cmd_suggest_syntheses,
    cmd_sync,
    cmd_write,
)
from .core import load_schema
from .validate import cmd_validate


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cmap",
        description="Zero-dependency CLI for validating, linting, syncing, and authoring concept maps.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def _add(name: str, help_text: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("map_dir", help="Path to <domain>-concept-map directory")
        return sp

    p_val = _add(
        "validate", "Validate schema, DAG invariants, title economy, and term rules"
    )
    p_val.add_argument("--card", help="Validate a single card id")
    p_val.add_argument(
        "--strict",
        action="store_true",
        help="Treat pedagogy/layout/term warnings as errors",
    )
    p_val.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )
    p_val.add_argument(
        "--max-issues", type=int, default=30, help="Max issues printed per category"
    )

    p_lint = _add(
        "lint", "Pre-flight lint a candidate or stored lesson for layout and term rules"
    )
    p_lint.add_argument("--card", required=True, help="Target card id")
    p_lint.add_argument("--lesson-file", help="Candidate Markdown lesson file to lint")
    p_lint.add_argument(
        "--stdin", action="store_true", help="Read candidate lesson or plan from stdin"
    )
    p_lint.add_argument(
        "--widgets-file", help="Optional candidate JSON file defining widgets object"
    )
    p_lint.add_argument(
        "--plan",
        action="store_true",
        help="Lint a pre-writing lesson plan instead of full prose",
    )
    p_lint.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero on layout/pedagogy/term warnings",
    )
    p_lint.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_out = _add(
        "outline", "Inspect heading/callout/widget outline and section word counts"
    )
    p_out.add_argument("card_id", nargs="?", help="Optional single card id to inspect")
    p_out.add_argument(
        "--limit", type=int, default=40, help="Max rows printed in map-wide mode"
    )
    p_out.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_sync = _add(
        "sync",
        "Canonicalize JSON key order and rewrite sorted terms.txt / syntheses.txt",
    )
    p_sync.add_argument(
        "--dry-run", action="store_true", help="Report changes without modifying files"
    )

    p_ctx = _add(
        "context", "Emit a token-efficient Mode B context pack for a target card"
    )
    p_ctx.add_argument("card_id", help="Target card id")
    p_ctx.add_argument(
        "--depth", type=int, default=1, help="Neighbor hop depth (default: 1)"
    )
    p_ctx.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format"
    )

    p_q = _add(
        "queue", "Show map stats and topological generation or layout-repair queue"
    )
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
        help="Queue filter mode",
    )
    p_q.add_argument(
        "--by-rule",
        action="store_true",
        help="Print a failure frequency table grouped by rule id",
    )
    p_q.add_argument("--limit", type=int, default=25, help="Max items printed")

    p_sc = _add(
        "scaffold", "Create a schema-valid skeleton card in concepts/ or syntheses/"
    )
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

    p_sb = _add(
        "scaffold-batch",
        "Batch-create skeleton cards from compact TSV or JSONL/JSON and sync/validate",
    )
    p_sb.add_argument("--from", dest="from_file", help="Path to TSV or JSONL/JSON spec")
    p_sb.add_argument(
        "--stdin", action="store_true", help="Read TSV or JSONL/JSON spec from stdin"
    )
    p_sb.add_argument(
        "--format",
        choices=("auto", "tsv", "jsonl"),
        default="auto",
        help="Input spec format",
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
        help="Append 'interactive-quiz' to lesson_tags",
    )
    p_sb.add_argument(
        "--out-of-scope",
        action="store_true",
        help="Default in_scope: false unless overridden",
    )
    p_sb.add_argument("--force", action="store_true", help="Overwrite existing cards")

    p_ex = _add(
        "extract",
        "Export a card's Markdown lesson (and optional widgets JSON) for editing",
    )
    p_ex.add_argument("card_id", help="Target card id")
    p_ex.add_argument(
        "-o", "--output", help="Output Markdown file path (default: stdout)"
    )
    p_ex.add_argument(
        "--widgets-out", help="Optional path to write the card's widgets JSON"
    )

    p_wr = _add(
        "write", "Validate first, then safely write lesson + widgets into a card"
    )
    p_wr.add_argument("card_id", help="Target card id")
    p_wr.add_argument("--lesson-file", help="Path to Markdown lesson file")
    p_wr.add_argument(
        "--plan-file",
        help="Optional path to plain-text teaching plan stored directly in the card JSON 'plan' field",
    )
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
        help="Abort write if layout/pedagogy/term warnings occur",
    )
    p_wr.add_argument(
        "--no-clean",
        action="store_true",
        help="Skip automatic deterministic prose/widget cleaning before validation",
    )
    p_wr.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate candidate write without modifying disk",
    )

    p_cl = _add(
        "clean",
        "Deterministically strip em/en dashes, plain-number backticks, filler widget lead-ins, and split >75w paragraphs",
    )
    p_cl.add_argument("card_ids", nargs="*", help="Optional card ids to clean in map")
    p_cl.add_argument(
        "--all", action="store_true", help="Clean all populated cards in the map"
    )
    p_cl.add_argument(
        "--lesson-file",
        help="Clean a standalone draft Markdown file instead of map cards",
    )
    p_cl.add_argument(
        "--widgets-file",
        help="Optional standalone widgets JSON file to clean alongside --lesson-file",
    )
    p_cl.add_argument(
        "--in-place",
        action="store_true",
        help="Overwrite --lesson-file (and --widgets-file) in place",
    )
    p_cl.add_argument("-o", "--output", help="Output path for cleaned --lesson-file")
    p_cl.add_argument("--widgets-out", help="Output path for cleaned --widgets-file")
    p_cl.add_argument(
        "--force", action="store_true", help="Also clean cards with status=edited"
    )
    p_cl.add_argument(
        "--dry-run", action="store_true", help="Report fixes without modifying files"
    )
    p_cl.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_bw = _add(
        "batch-write",
        "Auto-clean, validate, and commit a batch of draft lessons in one pass (emits triage report for failures)",
    )
    bw_src = p_bw.add_mutually_exclusive_group(required=True)
    bw_src.add_argument(
        "--dir",
        help="Directory containing <card_id>.md (and optional <card_id>.widgets.json)",
    )
    bw_src.add_argument(
        "--manifest",
        help="JSON file listing {card_id, lesson_path, widgets_path?} entries or {card_id: lesson_path}",
    )
    p_bw.add_argument(
        "--no-clean",
        action="store_true",
        help="Skip automatic deterministic cleaning before validation",
    )
    p_bw.add_argument(
        "--strict",
        action="store_true",
        help="Treat layout/pedagogy/term warnings as failures",
    )
    p_bw.add_argument(
        "--force",
        action="store_true",
        help="Allow overwriting cards with status=edited",
    )
    p_bw.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report triage without modifying disk",
    )
    p_bw.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON triage payload (passed/failed lists)",
    )

    p_rst = _add(
        "reset",
        "Archive failing or selected lessons into .archive/ and revert cards to skeletons",
    )
    p_rst.add_argument("card_ids", nargs="*", help="Specific card ids to reset")
    p_rst.add_argument(
        "--failing",
        action="store_true",
        help="Reset cards failing layout/schema/term rules",
    )
    p_rst.add_argument(
        "--all", action="store_true", help="Reset all populated cards in the map"
    )
    p_rst.add_argument(
        "--force", action="store_true", help="Also reset cards with status=edited"
    )
    p_rst.add_argument(
        "--dry-run", action="store_true", help="Report changes without modifying files"
    )
    p_rst.add_argument("--limit", type=int, default=40, help="Max rows printed")

    p_del = _add(
        "delete", "Permanently clear selected lessons or delete selected card files"
    )
    p_del.add_argument("targets", nargs="*", help="Card ids or map-relative JSON paths")
    delete_kind = p_del.add_mutually_exclusive_group(required=True)
    delete_kind.add_argument(
        "--lessons",
        action="store_true",
        help="Clear lesson/widgets and return cards to skeleton status",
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
        help="Remove inbound graph links and lesson wikilinks",
    )
    p_del.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview exact changes without modifying files",
    )
    p_del.add_argument("--yes", action="store_true", help="Confirm permanent changes")

    p_br = _add(
        "brief", "Emit a self-contained single-card writer prompt for a fresh subagent"
    )
    p_br.add_argument("card_id", help="Target card id")
    p_br.add_argument(
        "--depth", type=int, default=1, help="Neighbor hop depth (default: 1)"
    )
    p_br.add_argument(
        "--mode",
        choices=("standard", "draft", "repair"),
        default="standard",
        help="Prompt mode: standard (single card), draft (Wave-1 single-shot), or repair (Wave-2 surgical patch)",
    )
    p_br.add_argument(
        "--errors-file",
        help="Path to text file of lint errors (for --mode repair)",
    )
    p_br.add_argument(
        "--errors",
        help="Inline lint error text (for --mode repair)",
    )
    p_br.add_argument(
        "--problem-style",
        help=(
            "In-lesson problem style(s): none (default), auto, or comma-separated from "
            "drill-set, faded-steps, debug-trace, trade-study, counterexample "
            "(overrides conventions.json problem_style)"
        ),
    )

    p_sp = _add(
        "spine",
        "Group the prerequisite DAG into 3-5 ordered learning milestones (or a targeted --goal cone)",
    )
    p_sp.add_argument(
        "--goal", help="Optional capstone card id to slice its prerequisite cone"
    )
    p_sp.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_ss = _add(
        "suggest-syntheses",
        "Recommend high-value opt-in Mode C synthesis candidates (read-only)",
    )
    p_ss.add_argument(
        "--limit", type=int, default=5, help="Max candidates printed (default: 5)"
    )
    p_ss.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )

    p_au = _add(
        "audit",
        "Deterministically sample highest-risk populated cards for a single batched pedagogical review",
    )
    p_au.add_argument(
        "--sample", type=int, default=5, help="Max cards to sample (default: 5)"
    )
    p_au.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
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
        "clean": cmd_clean,
        "batch-write": cmd_batch_write,
        "delete": cmd_delete,
        "reset": cmd_reset,
        "brief": cmd_brief,
        "spine": cmd_spine,
        "suggest-syntheses": cmd_suggest_syntheses,
        "audit": cmd_audit,
    }
    return dispatch[args.cmd](args, schema)
