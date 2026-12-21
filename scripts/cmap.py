#!/usr/bin/env python3
"""cmap.py — Bundled zero-dependency CLI for the `concept-map` skill."""

from __future__ import annotations

from pathlib import Path
import sys

# Ensure sibling package `cmap_lib` is importable regardless of cwd.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from cmap_lib.clean import CleanReport, clean_lesson  # noqa: E402, F401
from cmap_lib.cli import build_parser, main  # noqa: E402
from cmap_lib.core import (  # noqa: E402, F401
    ISSUE_RULES,
    RULE_HINTS,
    SKILL_ROOT,
    MapData,
    issue_label,
    issue_rule,
    load_map,
    load_schema,
    needs_rewrite,
    rule_counts,
    split_strict,
)
from cmap_lib.graph import (  # noqa: E402, F401
    compute_layers,
    dependent_closure,
    find_cycles,
    prerequisite_closure,
    topo_order,
)
from cmap_lib.terms import (  # noqa: E402, F401
    find_term_violations,
    sanitize_for_term_scan,
    strict_gloss,
    term_match_pattern,
    term_title_variants,
)

__all__ = [
    "ISSUE_RULES",
    "RULE_HINTS",
    "SKILL_ROOT",
    "MapData",
    "build_parser",
    "compute_layers",
    "dependent_closure",
    "find_cycles",
    "find_term_violations",
    "issue_label",
    "issue_rule",
    "load_map",
    "load_schema",
    "main",
    "needs_rewrite",
    "prerequisite_closure",
    "rule_counts",
    "sanitize_for_term_scan",
    "split_strict",
    "strict_gloss",
    "term_match_pattern",
    "term_title_variants",
    "topo_order",
]

if __name__ == "__main__":
    raise SystemExit(main())
