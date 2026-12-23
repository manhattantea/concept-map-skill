"""Regression tests for scripts/cmap.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CMAP_PATH = REPO_ROOT / "scripts" / "cmap.py"
EXEMPLARS_DIR = REPO_ROOT / "references" / "exemplars"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import cmap  # noqa: E402


def run_cmap(
    *args: str, stdin_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CMAP_PATH), *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
    )


def make_card(
    card_id: str = "demo-card",
    *,
    title: str = "Demo Concept",
    domain: str = "programming",
    description: str = "Concrete test card for CLI regression tests.",
    role: str = "primitive",
    depth_tier: str = "primer",
    foundational: bool = True,
    status: str = "skeleton",
    lesson: str = "",
    prerequisites: list[str] | None = None,
    composed_of: list[str] | None = None,
    related: list[str] | None = None,
    lesson_tags: list[str] | None = None,
    widgets: dict | None = None,
) -> dict:
    prereqs = list(prerequisites or [])
    card: dict = {
        "id": card_id,
        "title": title,
        "domain": domain,
        "description": description,
        "role": role,
        "depth_tier": depth_tier,
        "in_scope": True,
        "foundational": foundational if not prereqs else False,
        "status": status,
        "tags": ["core-test", "unit-case"],
        "lesson_tags": list(lesson_tags or ["mental-model", "worked-example"]),
        "prerequisites": prereqs,
        "composed_of": list(composed_of or []),
        "related": list(related or []),
        "lesson": lesson,
    }
    if widgets:
        card["widgets"] = widgets
    return card


def write_map(tmp: Path, cards: list[dict]) -> Path:
    map_dir = tmp / "demo-concept-map"
    concepts_dir = map_dir / "concepts"
    concepts_dir.mkdir(parents=True, exist_ok=True)
    ids: list[str] = []
    for c in cards:
        cid = c["id"]
        ids.append(cid)
        (concepts_dir / f"{cid}.json").write_text(
            json.dumps(c, indent=2) + "\n", encoding="utf-8"
        )
    (map_dir / "terms.txt").write_text("\n".join(sorted(ids)) + "\n", encoding="utf-8")
    return map_dir


def make_section(heading: str, word_count: int = 220, extra: str = "") -> str:
    chunk = max(12, min(55, word_count // 4))
    n_paras = max(2, (word_count + chunk - 1) // chunk)
    paras = [" ".join(["value"] * chunk) + "." for _ in range(n_paras)]
    body = f"## {heading}\n\n" + "\n\n".join(paras)
    if extra:
        body += f"\n\n{extra}"
    return body


def make_clean_lesson(words_per_section: int = 180, extra: str = "") -> str:
    s1 = make_section("How Values Combine", words_per_section)
    s2 = make_section("Tracing Edge Cases", words_per_section, extra=extra)
    s3 = make_section("Applying Across Workloads", words_per_section)
    refs = (
        "## References\n\n"
        "- Primary Source (2024). *Reference Text.* https://example.org/ref\n"
    )
    return "\n\n".join([s1, s2, s3, refs])


class TestExemplarsAndLint(unittest.TestCase):
    def test_exemplars_pass_strict_lint(self) -> None:
        cases = [
            (
                "math-addition.md",
                make_card(
                    "addition",
                    title="Addition",
                    domain="arithmetic",
                    role="operation",
                    depth_tier="primer",
                    prerequisites=["scalar"],
                    related=["multiplication", "expectation", "dot-product"],
                ),
            ),
            (
                "framework-placeholder.md",
                make_card(
                    "placeholder",
                    title="Placeholder",
                    domain="tensorflow-1",
                    role="primitive",
                    depth_tier="comprehensive",
                    prerequisites=["tensor", "tensor-shape", "tensor-dtype"],
                    related=[
                        "feed-dict",
                        "placeholder-batch-dimension",
                        "session-run",
                        "action-placeholder",
                    ],
                ),
            ),
            (
                "systems-key.md",
                make_card(
                    "key",
                    title="Key",
                    domain="data-indexing",
                    role="primitive",
                    depth_tier="working",
                    prerequisites=["byte", "equality"],
                    related=[
                        "tag",
                        "index-entry",
                        "key-extraction",
                        "key-uniqueness",
                        "total-order",
                    ],
                ),
            ),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for fname, card in cases:
                map_dir = write_map(tmp / card["id"], [card])
                res = run_cmap(
                    "lint",
                    str(map_dir),
                    "--card",
                    card["id"],
                    "--lesson-file",
                    str(EXEMPLARS_DIR / fname),
                    "--strict",
                    "--json",
                )
                self.assertEqual(
                    res.returncode, 0, f"{fname} failed: {res.stdout}\n{res.stderr}"
                )
                data = json.loads(res.stdout)
                self.assertEqual(data["errors"], [], fname)
                self.assertEqual(data["warnings"], [], fname)

    def test_boilerplate_headings_fail_lint(self) -> None:
        lesson = "\n\n".join(
            [
                make_section("Motivation & Core Mental Model"),
                make_section("Structure, Parts & Formal Model"),
                make_section("Step-by-Step Mechanism & Worked Derivation"),
                make_section("Invariants, Failure Modes & Trade-Offs"),
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        with tempfile.TemporaryDirectory() as td:
            map_dir = write_map(Path(td), [make_card("a3c", title="A3C")])
            res = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "a3c",
                "--stdin",
                "--json",
                stdin_text=lesson,
            )
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            rules = cmap.rule_counts(data["errors"])
            self.assertEqual(rules.get("boilerplate-heading"), 4)

    def test_prose_slop_and_visible_state_warnings(self) -> None:
        long_wall = " ".join(["token"] * 90) + "."
        bad_extra = (
            "In this section we delve into lists — it's not just a list, it's a container.\n\n"
            "Values like `1`, `2`, `3`, and `40x` should not use inline code pills.\n\n"
            f"{long_wall}\n\n"
            "```python\n"
            "a = [1, 2]\n"
            "b = [3]\n"
            "a.append(b)\n"
            "```"
        )
        good_extra = (
            "```python\na = [1, 2]\nb = [3]\na.append(b)  # a == [1, 2, [3]]\n```"
        )
        with tempfile.TemporaryDirectory() as td:
            map_dir = write_map(Path(td), [make_card("lists", title="Lists")])
            res_bad = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "lists",
                "--stdin",
                "--json",
                stdin_text=make_clean_lesson(extra=bad_extra),
            )
            data_bad = json.loads(res_bad.stdout)
            rc_bad = cmap.rule_counts(data_bad["warnings"])
            self.assertGreaterEqual(rc_bad.get("prose-slop", 0), 3)
            self.assertEqual(rc_bad.get("dash-punctuation"), 1)
            self.assertEqual(rc_bad.get("long-paragraph"), 1)
            self.assertEqual(rc_bad.get("backtick-noise"), 1)
            self.assertEqual(rc_bad.get("code-state"), 1)

            res_good = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "lists",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=make_clean_lesson(extra=good_extra),
            )
            self.assertEqual(res_good.returncode, 0, res_good.stdout)
            data_good = json.loads(res_good.stdout)
            self.assertEqual(data_good["errors"], [])
            self.assertEqual(data_good["warnings"], [])

    def test_under_budget_only_does_not_fail_strict(self) -> None:
        # primitive/comprehensive budget is 1250-1750; 2 sections * 240w = ~490w (under budget only)
        short_lesson = "\n\n".join(
            [
                make_section("How Keys Work", 240),
                make_section("Comparing Key Layouts", 240),
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        with tempfile.TemporaryDirectory() as td:
            card = make_card(
                "short-card",
                title="Short Card",
                role="primitive",
                depth_tier="comprehensive",
                foundational=False,
                prerequisites=["base"],
            )
            map_dir = write_map(Path(td), [card, make_card("base", title="Base")])
            res = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "short-card",
                "--stdin",
                "--strict",
                stdin_text=short_lesson,
            )
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertIn("REVIEW:", res.stdout)
            self.assertIn("body prose under budget", res.stdout)


class TestResetArchivePlanAndBrief(unittest.TestCase):
    def test_banned_higher_layer_and_undefined_sibling_terms(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            scalar = make_card(
                "scalar",
                title="Scalar",
                domain="mathematics",
                description="Single numeric value such as a reward.",
                role="primitive",
                depth_tier="primer",
            )
            agent = make_card(
                "agent",
                title="Agent",
                domain="reinforcement-learning",
                description="Decision maker acting over time.",
                role="primitive",
                depth_tier="primer",
            )
            reward = make_card(
                "reward",
                title="Reward",
                domain="reinforcement-learning",
                description="Scalar feedback signal received after an action.",
                role="primitive",
                depth_tier="primer",
                prerequisites=["scalar"],
                related=["scalar"],
            )
            map_dir = write_map(Path(td), [scalar, agent, reward])

            # 1. Higher-layer dependent term ('reward' L1 on 'scalar' L0) is HARD-BANNED even with a gloss.
            desc_lint = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "scalar",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=make_clean_lesson(),
            )
            self.assertEqual(desc_lint.returncode, 1)
            desc_rules = cmap.rule_counts(json.loads(desc_lint.stdout)["errors"])
            self.assertEqual(desc_rules.get("banned-term"), 1)

            glossed_higher = make_clean_lesson(
                extra="Even reward (a scalar feedback signal) is banned on a lower-layer card."
            )
            safe_scalar = dict(
                scalar,
                description="Single numeric value for one quantity.",
                related=["reward", "agent"],
            )
            safe_map = write_map(Path(td) / "safe", [safe_scalar, agent, reward])
            banned_res = run_cmap(
                "lint",
                str(safe_map),
                "--card",
                "scalar",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=glossed_higher,
            )
            self.assertEqual(banned_res.returncode, 1)
            self.assertEqual(
                cmap.rule_counts(json.loads(banned_res.stdout)["errors"]).get(
                    "banned-term"
                ),
                1,
            )

            # 2. Same-layer sibling ('agent' L0 on 'scalar' L0): bare or loose 'is' fails; strict gloss passes.
            loose_sibling = make_clean_lesson(
                extra="The agent is fast when updating totals."
            )
            loose_res = run_cmap(
                "lint",
                str(safe_map),
                "--card",
                "scalar",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=loose_sibling,
            )
            self.assertEqual(loose_res.returncode, 1)
            self.assertEqual(
                cmap.rule_counts(json.loads(loose_res.stdout)["errors"]).get(
                    "undefined-term"
                ),
                1,
            )

            glossed_sibling = make_clean_lesson(
                extra="An agent (decision maker choosing steps) tracks one scalar total."
            )
            ok_res = run_cmap(
                "lint",
                str(safe_map),
                "--card",
                "scalar",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=glossed_sibling,
            )
            self.assertEqual(ok_res.returncode, 0, ok_res.stdout)

            # 3. Context and brief reflect layer-aware rules.
            ctx_scalar = run_cmap("context", str(safe_map), "scalar")
            self.assertEqual(ctx_scalar.returncode, 0, ctx_scalar.stderr)
            self.assertIn("DEFINED PRIOR TERMS: (none", ctx_scalar.stdout)
            self.assertIn("BANNED (L1 > L0)", ctx_scalar.stdout)
            ctx_reward = run_cmap("context", str(safe_map), "reward")
            self.assertEqual(ctx_reward.returncode, 0, ctx_reward.stderr)
            self.assertIn("- scalar: Scalar —", ctx_reward.stdout)
            self.assertIn("PRIOR — safe to use", ctx_reward.stdout)
            brief = run_cmap("brief", str(safe_map), "reward")
            self.assertEqual(brief.returncode, 0, brief.stderr)
            self.assertIn("Term grounding", brief.stdout)
            self.assertIn("HARD-BANNED", brief.stdout)

    def test_term_scanner_avoids_shadowing_code_and_common_verbs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fn = make_card(
                "function", title="Function", description="Maps inputs to outputs."
            )
            ret = make_card(
                "return", title="Return", description="Sum of future signals."
            )
            prob = make_card(
                "probability", title="Probability", description="Chance in zero to one."
            )
            pdist = make_card(
                "probability-distribution",
                title="Probability Distribution",
                description="Assigns chances across outcomes.",
                prerequisites=["probability"],
            )
            act_fn = make_card(
                "activation-function",
                title="Activation Function",
                description="An activation function transforms a pre-activation value.",
                prerequisites=["probability-distribution"],
            )
            map_dir = write_map(Path(td), [fn, ret, prob, pdist, act_fn])
            lesson = make_clean_lesson(
                extra=(
                    "An activation function uses a probability distribution without shadowing. "
                    "For x = 2, ReLU returns 2; inline `return` and $return$ stay ignored."
                )
            )
            res = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "activation-function",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=lesson,
            )
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertEqual(data["errors"], [])

    def test_validate_detects_prerequisite_cycle_and_sync_cleans_syntheses_txt(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = make_card("alpha", title="Alpha", prerequisites=["beta"])
            b = make_card("beta", title="Beta", prerequisites=["alpha"])
            map_dir = write_map(Path(td), [a, b])
            (map_dir / "syntheses.txt").write_text("stale-synth\n", encoding="utf-8")

            val = run_cmap("validate", str(map_dir), "--json")
            self.assertEqual(val.returncode, 1)
            data = json.loads(val.stdout)
            self.assertEqual(cmap.rule_counts(data["errors"]).get("cycle"), 1)

            sync = run_cmap("sync", str(map_dir))
            self.assertEqual(sync.returncode, 0, sync.stderr)
            self.assertFalse((map_dir / "syntheses.txt").exists())

    def test_write_respects_synthesis_flag_and_preserves_edited_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            card = make_card(
                "demo", title="Demo", status="edited", lesson=make_clean_lesson()
            )
            map_dir = write_map(Path(td), [card])

            # --synthesis must not silently fall back to concepts/demo.json
            wrong = run_cmap(
                "write",
                str(map_dir),
                "demo",
                "--synthesis",
                "--stdin",
                stdin_text=make_clean_lesson(),
            )
            self.assertEqual(wrong.returncode, 2)

            # --force on status=edited preserves status=edited
            ok = run_cmap(
                "write",
                str(map_dir),
                "demo",
                "--force",
                "--stdin",
                "--strict",
                stdin_text=make_clean_lesson(),
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            updated = json.loads(
                (map_dir / "concepts" / "demo.json").read_text(encoding="utf-8")
            )
            self.assertEqual(updated["status"], "edited")

    def test_lint_plan_requires_terms_list(self) -> None:
        plan_missing = (
            "Targets:\n- Explain keys\n\n"
            "Sections:\n- ## Keys Identify Records (~300w)\n- ## Canonical Key Bytes (~300w)\n\n"
            "Roadblocks:\n- Leading whitespace breaks bytes\n- Case differences split keys\n\n"
            "Contrast: Little-endian breaks order.\n"
            "Non-case: Mutable payloads are weak keys.\n"
        )
        plan_bad_term = plan_missing + "\nTerms:\n- reward\n"
        with tempfile.TemporaryDirectory() as td:
            map_dir = write_map(Path(td), [make_card("key", title="Key")])
            res_missing = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=plan_missing,
            )
            self.assertEqual(res_missing.returncode, 1)
            rules_missing = cmap.rule_counts(json.loads(res_missing.stdout)["errors"])
            self.assertEqual(rules_missing.get("plan-terms"), 1)

            res_bad = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=plan_bad_term,
            )
            self.assertEqual(res_bad.returncode, 1)
            rules_bad = cmap.rule_counts(json.loads(res_bad.stdout)["errors"])
            self.assertEqual(rules_bad.get("plan-terms"), 1)

            plan_ok = (
                "Definition: A key is a value that locates a record by content.\n\n"
                + plan_missing
                + "\nTerms:\n- reward: a scalar feedback signal\n"
            )
            res_ok = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=plan_ok,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout)

    def test_reset_failing_archives_skips_edited_and_reports_length_only(self) -> None:
        bad_lesson = "\n\n".join(
            [
                make_section("Motivation & Core Mental Model"),
                make_section("Structure, Parts & Formal Model"),
                make_section("Step-by-Step Mechanism & Worked Derivation"),
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        short_lesson = "\n\n".join(
            [
                make_section("How Keys Work", 240),
                make_section("Comparing Key Layouts", 240),
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        with tempfile.TemporaryDirectory() as td:
            bad_card = make_card(
                "bad-card", title="Bad Card", status="generated", lesson=bad_lesson
            )
            edited_card = make_card(
                "edited-card", title="Edited Card", status="edited", lesson=bad_lesson
            )
            short_card = make_card(
                "short-card",
                title="Short Card",
                role="primitive",
                depth_tier="comprehensive",
                foundational=False,
                prerequisites=["bad-card"],
                status="generated",
                lesson=short_lesson,
            )
            map_dir = write_map(Path(td), [bad_card, edited_card, short_card])

            # Dry run leaves disk untouched
            dry = run_cmap("reset", str(map_dir), "--failing", "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("reset=1 skipped_edited=1 review_only=1", dry.stdout)
            self.assertIn("REVIEW REPORT", dry.stdout)
            self.assertFalse((map_dir / ".archive").exists())

            # Real run resets bad-card, skips edited-card, keeps short-card
            real = run_cmap("reset", str(map_dir), "--failing")
            self.assertEqual(real.returncode, 0, real.stderr)
            self.assertIn("reset=1 skipped_edited=1 review_only=1", real.stdout)
            self.assertIn("short-card:", real.stdout)

            bad_after = json.loads((map_dir / "concepts" / "bad-card.json").read_text())
            self.assertEqual(bad_after["status"], "skeleton")
            self.assertEqual(bad_after["lesson"], "")
            self.assertNotIn("widgets", bad_after)

            edited_after = json.loads(
                (map_dir / "concepts" / "edited-card.json").read_text()
            )
            self.assertEqual(edited_after["status"], "edited")

            short_after = json.loads(
                (map_dir / "concepts" / "short-card.json").read_text()
            )
            self.assertEqual(short_after["status"], "generated")

            arch_files = list((map_dir / ".archive" / "bad-card").glob("*.json"))
            self.assertEqual(len(arch_files), 1)
            arch_data = json.loads(arch_files[0].read_text())
            self.assertEqual(arch_data["rule_counts"].get("boilerplate-heading"), 3)
            self.assertIn("Motivation & Core Mental Model", arch_data["lesson"])

            # context shows PRIOR ATTEMPT with rule hints, never verbatim bad headings
            ctx = run_cmap("context", str(map_dir), "bad-card")
            self.assertEqual(ctx.returncode, 0, ctx.stderr)
            self.assertIn("PRIOR ATTEMPT", ctx.stdout)
            self.assertIn("boilerplate-heading (x3)", ctx.stdout)
            self.assertNotIn("Motivation & Core Mental Model", ctx.stdout)

            # queue --mode review lists short-card; --by-rule lists edited-card's rules
            q_rev = run_cmap("queue", str(map_dir), "--mode", "review")
            self.assertEqual(q_rev.returncode, 0)
            self.assertIn("short-card", q_rev.stdout)
            self.assertNotIn("edited-card", q_rev.stdout)

            q_rule = run_cmap("queue", str(map_dir), "--mode", "layout", "--by-rule")
            self.assertEqual(q_rule.returncode, 0)
            self.assertIn("boilerplate-heading", q_rule.stdout)

            # brief includes PRIOR ATTEMPT, exemplar, zero-unshown-leaps rule, and CLI workflow
            br = run_cmap("brief", str(map_dir), "bad-card")
            self.assertEqual(br.returncode, 0, br.stderr)
            self.assertIn("PRIOR ATTEMPT", br.stdout)
            self.assertIn("references/exemplars/framework-placeholder.md", br.stdout)
            self.assertIn("a.append(b)", br.stdout)
            self.assertIn("big-endian, increasing addresses [0x01, 0x02]", br.stdout)
            self.assertIn("product rule for nonnegative factors", br.stdout)
            self.assertIn("lint", br.stdout)
            self.assertIn("--plan", br.stdout)

            # --force resets edited-card too
            forced = run_cmap("reset", str(map_dir), "edited-card", "--force")
            self.assertEqual(forced.returncode, 0, forced.stderr)
            edited_forced = json.loads(
                (map_dir / "concepts" / "edited-card.json").read_text()
            )
            self.assertEqual(edited_forced["status"], "skeleton")

    def test_lint_plan_accepts_good_plan_and_rejects_bad_plan(self) -> None:
        good_plan = (
            "Definition: A key is the value used to locate a record by content.\n\n"
            "Targets:\n"
            "- Explain how keys map records to byte offsets\n"
            "- Compare hash lookup with range scan keys\n\n"
            "Sections:\n"
            "- ## Locating Records by Key (~300w)\n"
            "- ## Normalizing Messy Lookup Keys (~350w)\n"
            "- ## Ordering Laws and Byte Traps (~300w)\n"
            "- ## Applying Keys Across Index Types (~300w)\n\n"
            "Terms: none\n\n"
            "Roadblocks:\n"
            "- Leading whitespace breaks byte equality\n"
            "- Case differences split identical logical keys\n\n"
            "Contrast: Little-endian integers break lexicographic range order.\n"
            "Non-case: Mutable payload columns should not serve as primary keys.\n"
        )
        bad_plan = (
            "Targets:\n"
            "- Explain keys\n\n"
            "Sections:\n"
            "- ## Motivation & Core Mental Model (~300w)\n"
            "- ## Turning Raw Input Into Bytes: Deriving Canonical Keys (~300w)\n\n"
            "Roadblocks:\n"
            "- Only one roadblock\n"
        )
        with tempfile.TemporaryDirectory() as td:
            card = make_card(
                "key",
                title="Key",
                domain="data-indexing",
                role="primitive",
                depth_tier="working",
            )
            map_dir = write_map(Path(td), [card])

            ok = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                stdin_text=good_plan,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            bad = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=bad_plan,
            )
            self.assertEqual(bad.returncode, 1)
            data = json.loads(bad.stdout)
            rc = cmap.rule_counts(data["errors"])
            self.assertEqual(rc.get("boilerplate-heading"), 1)
            self.assertEqual(rc.get("stacked-title"), 1)
            self.assertEqual(rc.get("plan-roadblocks"), 1)
            self.assertEqual(rc.get("plan-contrast"), 2)

    def test_failure_driven_tag_stage_ban_plan_cast_and_scaffold_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. scaffold-batch auto-assigns failure-driven to design roles when lesson_tags omitted
            tsv = (
                "id\ttitle\trole\tdescription\ttags\tlesson_tags\tprerequisites\tcomposed_of\trelated\n"
                "bloom-filter\tBloom Filter\tcomposite\tProbabilistic bit-array membership test.\tprobabilistic,hashing\t\tbitmap\tbitmap\t\n"
                "bitmap\tBitmap\trepresentation\tCompact array of single on-off bits.\tbits,storage\t\t\t\t\n"
                "offset\tOffset\tprimitive\tByte distance from a base address.\tmemory,addressing\t\t\t\t\n"
            )
            map_dir = tmp / "fd-concept-map"
            sc = run_cmap(
                "scaffold-batch",
                str(map_dir),
                "--domain",
                "data-indexing",
                "--tier",
                "working",
                "--stdin",
                stdin_text=tsv,
            )
            self.assertEqual(sc.returncode, 0, sc.stdout + sc.stderr)
            bf = json.loads((map_dir / "concepts" / "bloom-filter.json").read_text())
            bm = json.loads((map_dir / "concepts" / "bitmap.json").read_text())
            off = json.loads((map_dir / "concepts" / "offset.json").read_text())
            self.assertIn("failure-driven", bf["lesson_tags"])
            self.assertIn("failure-driven", bm["lesson_tags"])
            self.assertNotIn("failure-driven", off["lesson_tags"])

            # 2. brief surfaces failure-driven, minimal shared example, teaching variant, and no-arrow-chain rules
            br = run_cmap("brief", str(map_dir), "bloom-filter")
            self.assertEqual(br.returncode, 0, br.stderr)
            self.assertIn("failure_driven=True", br.stdout)
            self.assertIn("MINIMAL SHARED EXAMPLE", br.stdout)
            self.assertIn("FAILURE_DRIVEN_DESIGN", br.stdout)
            self.assertIn("FAILURE-DRIVEN Work", br.stdout)
            self.assertIn("NO condensed A -> B -> C arrow chains", br.stdout)

            # 3. lint --plan requires Cast: on failure-driven cards and bans Stage N headings
            plan_missing_cast = (
                "Definition: A Bloom filter tests key membership in constant memory inside a storage engine.\n\n"
                "Targets:\n- Explain why multiple hashes reduce false hits\n\n"
                "Sections:\n"
                "- ## Stage 1 Naive Hashing (~450w)\n"
                "- ## Reducing Collisions With Two Hashes (~450w)\n"
                "- ## Sizing Bits and Deletion Limits (~450w)\n"
                "- ## Choosing Filters Across Workloads (~450w)\n\n"
                "Terms: none\n\n"
                "Roadblocks:\n- Single hash collides early\n- Clearing bits corrupts other keys\n\n"
                "Contrast: Saturated bit array gives 100 percent false positives.\n"
                "Non-case: Exact set supporting deletions needs a hash table.\n"
            )
            bad_plan = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "bloom-filter",
                "--plan",
                "--stdin",
                "--strict",
                "--json",
                stdin_text=plan_missing_cast,
            )
            self.assertEqual(bad_plan.returncode, 1)
            rc = cmap.rule_counts(json.loads(bad_plan.stdout)["errors"])
            self.assertEqual(rc.get("plan-cast"), 1)
            self.assertEqual(rc.get("boilerplate-heading"), 1)

            good_plan = plan_missing_cast.replace(
                "## Stage 1 Naive Hashing", "## Checking Missing Keys in Memory"
            ).replace(
                "Targets:",
                "Cast: 8-bit array storing bad1, bad2, bad3 while querying safe.\n\nTargets:",
            )
            ok_plan = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "bloom-filter",
                "--plan",
                "--stdin",
                "--strict",
                stdin_text=good_plan,
            )
            self.assertEqual(ok_plan.returncode, 0, ok_plan.stdout + ok_plan.stderr)

    def test_stepper_ergonomics_and_filler_leadin_warnings(self) -> None:
        lesson = (
            make_section("Locating Bytes From Origin", 180)
            + "\n\n"
            + make_section("Computing Exact Byte Positions", 180)
            + "\n\nStep through the direct jump and mistakes below.\n\n"
            + "::widget[demo_stepper]\n\n"
            + "## References\n\n- Test Source (2025). https://example.com/spec\n"
        )
        bad_widgets = {
            "demo_stepper": {
                "type": "stepper",
                "mode": "cells",
                "title": "Reading a Byte",
                "steps": [
                    {
                        "label": "Unit bug: raw slot 1 as byte offset",
                        "kind": "failure",
                        "items": ["00", "0A"],
                        "note": " ".join(["word"] * 40) + ".",
                    }
                ],
            }
        }
        from cmap_lib import core as cmap_core, layout as cmap_layout

        card = make_card("offset-demo", status="generated", lesson=lesson)
        card["widgets"] = bad_widgets
        info = cmap_layout.inspect_lesson_layout(
            card,
            lesson,
            bad_widgets,
            "concepts/offset-demo.json",
            cmap_core.load_schema(),
        )
        rc = cmap.rule_counts(info["warnings"])
        self.assertEqual(rc.get("widget-filler-leadin"), 1, info["warnings"])
        self.assertEqual(rc.get("stepper-label-length"), 1, info["warnings"])
        self.assertEqual(rc.get("stepper-note-length"), 1, info["warnings"])


class TestDelete(unittest.TestCase):
    def test_delete_lessons_by_map_relative_path_keeps_card_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            card = make_card(
                "lesson-card",
                status="edited",
                lesson="Old lesson",
                widgets={"diagram": {"type": "diagram", "nodes": []}},
            )
            map_dir = write_map(Path(td), [card])
            card_path = map_dir / "concepts" / "lesson-card.json"
            original = json.loads(card_path.read_text(encoding="utf-8"))

            dry = run_cmap(
                "delete",
                str(map_dir),
                "concepts/lesson-card.json",
                "--lessons",
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("cleared=1", dry.stdout)
            self.assertEqual(
                json.loads(card_path.read_text(encoding="utf-8")), original
            )

            deleted = run_cmap(
                "delete",
                str(map_dir),
                "concepts/lesson-card.json",
                "--lessons",
                "--yes",
            )
            self.assertEqual(deleted.returncode, 0, deleted.stderr)
            updated = json.loads(card_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["lesson"], "")
            self.assertEqual(updated["status"], "skeleton")
            self.assertNotIn("widgets", updated)
            self.assertEqual(updated["title"], original["title"])
            self.assertEqual(updated["prerequisites"], original["prerequisites"])
            self.assertFalse((map_dir / ".archive").exists())

    def test_delete_card_prunes_references_and_syncs_terms(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = make_card("target-card", title="Target Card")
            dependent = make_card(
                "dependent-card",
                title="Dependent Card",
                foundational=False,
                prerequisites=["target-card"],
                related=["target-card"],
                status="generated",
                lesson="See [[target-card|Target label]].",
            )
            map_dir = write_map(Path(td), [target, dependent])

            blocked = run_cmap(
                "delete", str(map_dir), "target-card", "--cards", "--yes"
            )
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("--prune-references", blocked.stderr)
            self.assertIn("-> target-card", blocked.stderr)
            self.assertTrue((map_dir / "concepts" / "target-card.json").exists())

            dry = run_cmap(
                "delete",
                str(map_dir),
                "target-card",
                "--cards",
                "--prune-references",
                "--dry-run",
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertTrue((map_dir / "concepts" / "target-card.json").exists())

            deleted = run_cmap(
                "delete",
                str(map_dir),
                "concepts/target-card.json",
                "--cards",
                "--prune-references",
                "--yes",
            )
            self.assertEqual(deleted.returncode, 0, deleted.stderr)
            self.assertFalse((map_dir / "concepts" / "target-card.json").exists())
            updated = json.loads(
                (map_dir / "concepts" / "dependent-card.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(updated["prerequisites"], [])
            self.assertEqual(updated["composed_of"], [])
            self.assertEqual(updated["related"], [])
            self.assertTrue(updated["foundational"])
            self.assertEqual(updated["lesson"], "See Target label.")
            self.assertEqual(
                (map_dir / "terms.txt").read_text(encoding="utf-8"),
                "dependent-card\n",
            )

    def test_delete_rejects_paths_outside_selected_map(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            map_dir = write_map(Path(td), [make_card("safe-card")])
            result = run_cmap(
                "delete",
                str(map_dir),
                "../outside.json",
                "--lessons",
                "--yes",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("not a card id or card JSON path", result.stderr)


class TestCleanAndBatchWrite(unittest.TestCase):
    def _dirty_lesson_and_widgets(self) -> tuple[str, dict]:
        long_para = (
            "Storage engines read fixed blocks (e.g. 4096 bytes at version 3.14) "
            "from disk when scanning sequential keys across large partitions. "
            "Each page caches hot records in memory so repeated lookups avoid extra seeks. "
            "When writes arrive out of order, the engine buffers updates into an in-memory table first. "
            "A background flush then writes sorted segments sequentially to keep throughput steady. "
            "This separation lets readers inspect stable snapshots without blocking incoming writes. "
            "Compaction merges overlapping segments later so stale records disappear and disk space stays bounded over long workloads. "
            "Checksums protect every block header against silent media corruption during reads."
        )
        extra = (
            "A key — the lookup token — maps directly to a slot across ranges 1–3 and A–Z.\n\n"
            "- **Offset** — byte distance from the base address `0x0100` using `f.seek(0)`.\n\n"
            "Typical limits like `8`, `50 GB`, `40x`, and `1%` stay readable without pills.\n\n"
            f"{long_para}\n\n"
            "```python\n"
            "# Keep code untouched — even with `8` and em-dash\n"
            "a = [1, 2]\n"
            "b = [3]\n"
            "a.append(b)  # a == [1, 2, [3]]\n"
            "```\n\n"
            "Step through the lookup trace below.\n\n"
            "::widget[trace_step]"
        )
        widgets = {
            "trace_step": {
                "type": "stepper",
                "mode": "cells",
                "title": "Trace Lookup — Steps",
                "steps": [
                    {
                        "label": "Scan first block",
                        "items": ["00", "0A"],
                        "note": "Reads slot 0 — compares `0x0A` directly.",
                    }
                ],
            }
        }
        return make_clean_lesson(words_per_section=120, extra=extra), widgets

    def test_clean_lesson_fixes_mechanical_issues_and_preserves_code(self) -> None:
        lesson, widgets = self._dirty_lesson_and_widgets()
        cleaned, cleaned_w, report = cmap.clean_lesson(lesson, widgets)
        self.assertGreater(report.dashes_fixed, 0)
        self.assertGreater(report.widget_dashes_fixed, 0)
        self.assertEqual(report.backticks_stripped, 4)
        self.assertEqual(report.filler_leadins_removed, 1)
        self.assertEqual(report.paragraphs_split, 1)

        # Protected code fence, hex address, and identifier remain intact
        self.assertIn("# Keep code untouched — even with `8` and em-dash", cleaned)
        self.assertIn("`0x0100`", cleaned)
        self.assertIn("`f.seek(0)`", cleaned)
        self.assertIn("1-3 and A-Z", cleaned)
        self.assertIn("- **Offset**: byte distance", cleaned)
        self.assertIn("(the lookup token)", cleaned)
        self.assertNotIn("Step through the lookup trace below.", cleaned)
        # Idempotent on second pass
        cleaned2, cleaned_w2, report2 = cmap.clean_lesson(cleaned, cleaned_w)
        self.assertEqual(report2.total_fixes, 0)
        self.assertEqual(cleaned2, cleaned)
        self.assertEqual(cleaned_w2, cleaned_w)

        # Cleaned output passes strict lint with 0 errors and 0 warnings
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(tmp, [make_card("clean-demo", title="Clean Demo")])
            lfile = tmp / "clean-demo.md"
            wfile = tmp / "clean-demo.widgets.json"
            lfile.write_text(cleaned, encoding="utf-8")
            wfile.write_text(json.dumps(cleaned_w), encoding="utf-8")
            res = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "clean-demo",
                "--lesson-file",
                str(lfile),
                "--widgets-file",
                str(wfile),
                "--strict",
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["errors"], [])
            self.assertEqual(data["warnings"], [])

    def test_write_auto_cleans_by_default_and_respects_no_clean(self) -> None:
        lesson, widgets = self._dirty_lesson_and_widgets()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(tmp, [make_card("auto-card", title="Auto Card")])
            lfile = tmp / "auto.md"
            wfile = tmp / "auto.widgets.json"
            lfile.write_text(lesson, encoding="utf-8")
            wfile.write_text(json.dumps(widgets), encoding="utf-8")

            # With --no-clean, strict write rejects mechanical issues
            blocked = run_cmap(
                "write",
                str(map_dir),
                "auto-card",
                "--lesson-file",
                str(lfile),
                "--widgets-file",
                str(wfile),
                "--strict",
                "--no-clean",
            )
            self.assertEqual(blocked.returncode, 1)

            # Default write auto-cleans and succeeds cleanly
            ok = run_cmap(
                "write",
                str(map_dir),
                "auto-card",
                "--lesson-file",
                str(lfile),
                "--widgets-file",
                str(wfile),
                "--strict",
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("cleaned=(", ok.stdout)

            val = run_cmap("validate", str(map_dir), "--card", "auto-card", "--strict")
            self.assertEqual(val.returncode, 0, val.stdout + val.stderr)

    def test_clean_cli_and_batch_write_triage(self) -> None:
        dirty_lesson, dirty_widgets = self._dirty_lesson_and_widgets()
        bad_struct = "\n\n".join(
            [
                make_section("Motivation & Core Mental Model"),
                make_section("Structure, Parts & Formal Model"),
                make_section("Step-by-Step Mechanism & Worked Derivation"),
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cards = [
                make_card("ok-dirty", title="Ok Dirty"),
                make_card("fail-struct", title="Fail Struct"),
                make_card(
                    "edited-card",
                    title="Edited Card",
                    status="edited",
                    lesson="\n\n".join(
                        [
                            make_section("Defining Edited Invariants", 160),
                            make_section("Checking Edited Boundaries", 160),
                            make_section("Using Edited Records", 160),
                            "## References\n\n- Source. https://example.org\n",
                        ]
                    ),
                ),
            ]
            map_dir = write_map(Path(tmp), cards)
            drafts = tmp / "drafts"
            drafts.mkdir()
            (drafts / "ok-dirty.md").write_text(dirty_lesson, encoding="utf-8")
            (drafts / "ok-dirty.widgets.json").write_text(
                json.dumps(dirty_widgets), encoding="utf-8"
            )
            (drafts / "fail-struct.md").write_text(bad_struct, encoding="utf-8")
            (drafts / "edited-card.md").write_text(dirty_lesson, encoding="utf-8")

            # batch-write commits ok-dirty, skips edited-card, triages fail-struct
            bw = run_cmap(
                "batch-write",
                str(map_dir),
                "--dir",
                str(drafts),
                "--strict",
                "--json",
            )
            self.assertEqual(bw.returncode, 1)
            payload = json.loads(bw.stdout)
            self.assertEqual(payload["passed_count"], 1)
            self.assertEqual(payload["failed_count"], 1)
            self.assertEqual(payload["skipped_edited"], ["edited-card"])
            self.assertEqual(payload["passed"][0]["card_id"], "ok-dirty")
            self.assertEqual(payload["failed"][0]["card_id"], "fail-struct")
            self.assertEqual(
                payload["failed"][0]["rule_counts"].get("boilerplate-heading"), 3
            )

            # ok-dirty written on disk; fail-struct remains skeleton
            ok_card = json.loads((map_dir / "concepts" / "ok-dirty.json").read_text())
            fail_card = json.loads(
                (map_dir / "concepts" / "fail-struct.json").read_text()
            )
            self.assertEqual(ok_card["status"], "generated")
            self.assertEqual(fail_card["status"], "skeleton")

            # Standalone file clean CLI works in place
            solo = tmp / "solo.md"
            solo.write_text(dirty_lesson, encoding="utf-8")
            cl = run_cmap(
                "clean",
                str(map_dir),
                "--lesson-file",
                str(solo),
                "--in-place",
                "--json",
            )
            self.assertEqual(cl.returncode, 0, cl.stderr)
            cdata = json.loads(cl.stdout)
            self.assertGreater(cdata["total_fixes"], 0)

            # Manifest mode commits repaired fail-struct with unique headings
            repaired_path = drafts / "fail-struct.md"
            repaired_path.write_text(
                "\n\n".join(
                    [
                        make_section("Structuring Repaired Concepts", 180),
                        make_section("Walking Through Repaired Cases", 180),
                        make_section("Deploying Repaired Patterns", 180),
                        "## References\n\n- Source. https://example.org\n",
                    ]
                ),
                encoding="utf-8",
            )
            manifest = tmp / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "results": [
                            {
                                "card_id": "fail-struct",
                                "ok": True,
                                "lesson_path": str(repaired_path),
                                "widgets_path": "",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            bw2 = run_cmap(
                "batch-write",
                str(map_dir),
                "--manifest",
                str(manifest),
                "--strict",
                "--json",
            )
            self.assertEqual(bw2.returncode, 0, bw2.stdout + bw2.stderr)
            self.assertEqual(json.loads(bw2.stdout)["passed_count"], 1)

    def test_brief_modes_and_tolerant_plan_sections(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(
                tmp, [make_card("key", title="Key", domain="data-indexing")]
            )

            # Wave-1 draft mode drops --plan and exemplar read loop, includes inline shape example
            br_draft = run_cmap("brief", str(map_dir), "key", "--mode", "draft")
            self.assertEqual(br_draft.returncode, 0, br_draft.stderr)
            self.assertIn("SINGLE-SHOT", br_draft.stdout)
            self.assertIn("SHAPE EXAMPLE", br_draft.stdout)
            self.assertNotIn("--plan", br_draft.stdout)
            self.assertNotIn("EXEMPLAR", br_draft.stdout)

            # Wave-2 repair mode surfaces failures + rule hints + edit_file rule
            err_file = tmp / "err.txt"
            err_file.write_text(
                "concepts/key.json: banned boilerplate H2 heading '## Overview'\n",
                encoding="utf-8",
            )
            br_rep = run_cmap(
                "brief",
                str(map_dir),
                "key",
                "--mode",
                "repair",
                "--errors-file",
                str(err_file),
            )
            self.assertEqual(br_rep.returncode, 0, br_rep.stderr)
            self.assertIn("FAILURES TO FIX:", br_rep.stdout)
            self.assertIn("boilerplate-heading:", br_rep.stdout)
            self.assertIn("edit_file", br_rep.stdout)

            # Relaxed plan lint accepts bulleted sections without '##' under Sections:
            tolerant_plan = (
                "Definition: A key identifies a record for direct lookup in a storage file.\n\n"
                "Targets:\n- Compare direct lookup keys with scan filters\n\n"
                "Sections:\n"
                "- Locating Records by Key (~200w)\n"
                "- Normalizing Messy Lookup Keys (~200w)\n"
                "- Applying Keys Across Workloads (~200w)\n\n"
                "Terms: none\n\n"
                "Roadblocks:\n- Trailing whitespace breaks byte equality\n- Mixed case splits keys\n\n"
                "Contrast: Mutable fields drift after indexing.\n"
                "Non-case: Free-text notes are not stable lookup keys.\n"
            )
            res_plan = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "key",
                "--plan",
                "--stdin",
                "--strict",
                stdin_text=tolerant_plan,
            )
            self.assertEqual(res_plan.returncode, 0, res_plan.stdout + res_plan.stderr)

    def test_batch_write_catches_cross_card_duplicate_h2(self) -> None:
        shared_lesson = make_clean_lesson()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(
                tmp,
                [
                    make_card("card-a", title="Card A"),
                    make_card("card-b", title="Card B"),
                ],
            )
            drafts = tmp / "drafts"
            drafts.mkdir()
            (drafts / "card-a.md").write_text(shared_lesson, encoding="utf-8")
            (drafts / "card-b.md").write_text(shared_lesson, encoding="utf-8")

            res = run_cmap(
                "batch-write",
                str(map_dir),
                "--dir",
                str(drafts),
                "--strict",
                "--json",
            )
            self.assertEqual(res.returncode, 1)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["passed_count"], 1)
            self.assertEqual(payload["failed_count"], 1)
            self.assertEqual(payload["passed"][0]["card_id"], "card-a")
            self.assertEqual(payload["failed"][0]["card_id"], "card-b")
            self.assertGreaterEqual(
                payload["failed"][0]["rule_counts"].get("repeated-h2-across-cards", 0),
                1,
            )


class TestPedagogyCohesionAndVerification(unittest.TestCase):
    def test_conventions_ownership_and_risk_terms_in_brief(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(
                tmp,
                [
                    make_card(
                        "base-bit",
                        title="Base Bit",
                        role="primitive",
                        foundational=True,
                        prerequisites=[],
                    ),
                    make_card(
                        "sibling-byte",
                        title="Sibling Byte",
                        role="primitive",
                        foundational=True,
                        prerequisites=[],
                    ),
                    make_card(
                        "mid-op",
                        title="Mid Op",
                        role="operation",
                        depth_tier="working",
                        foundational=False,
                        prerequisites=["base-bit"],
                        related=["sibling-byte"],
                    ),
                    make_card(
                        "top-comp",
                        title="Top Comp",
                        role="composite",
                        depth_tier="working",
                        foundational=False,
                        prerequisites=["mid-op", "base-bit"],
                        composed_of=["mid-op", "base-bit"],
                    ),
                ],
            )
            (map_dir / "conventions.json").write_text(
                json.dumps({"indexing": "0-based", "unit": "1 byte = 8 bits"}),
                encoding="utf-8",
            )
            res = run_cmap("brief", str(map_dir), "mid-op", "--mode", "draft")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("MAP CONVENTIONS", res.stdout)
            self.assertIn("0-based", res.stdout)
            self.assertIn("OWNERSHIP BOUNDARIES", res.stdout)
            self.assertIn("Already covered by prerequisites", res.stdout)
            self.assertIn("Deferred to related/dependents", res.stdout)
            self.assertIn("HIGH-RISK TERMS", res.stdout)
            self.assertIn("ROLE PATTERN (operation)", res.stdout)
            self.assertIn("DYNAMIC APPLICABILITY & SCAFFOLDING", res.stdout)
            self.assertIn(
                "widgets.json MUST be a JSON object keyed by widget id", res.stdout
            )
            self.assertIn("non-BANNED [[related]]", res.stdout)

    def test_compound_ancestor_covers_non_banned_single_word_sibling(self) -> None:
        from cmap_lib.terms import find_term_violations

        cards = {
            "prob-dist": make_card(
                "prob-dist",
                title="Probability Distribution",
                role="representation",
                foundational=True,
                prerequisites=[],
            ),
            "probability": make_card(
                "probability",
                title="Probability",
                role="property",
                foundational=True,
                prerequisites=[],
            ),
            "baseline": make_card(
                "baseline",
                title="Baseline",
                role="representation",
                foundational=False,
                prerequisites=["softmax-op"],
            ),
            "softmax-op": make_card(
                "softmax-op",
                title="Softmax Op",
                role="operation",
                foundational=False,
                prerequisites=["prob-dist"],
                lesson="## Softmax\n\nEach output is a valid probability summing to one.\n",
            ),
        }
        hits = find_term_violations(cards["softmax-op"], cards)
        self.assertEqual(hits, [])
        cards["softmax-op"]["lesson"] = (
            "## Softmax\n\nUse a baseline offset for stability.\n"
        )
        banned_hits = find_term_violations(cards["softmax-op"], cards)
        self.assertEqual([h["card_id"] for h in banned_hits], ["baseline"])
        self.assertEqual(banned_hits[0]["kind"], "banned")

    def test_stepper_noop_step_and_arrow_chain_recap_warnings(self) -> None:
        lesson = "\n\n".join(
            [
                make_section("Locating Records in Memory", 180),
                make_section("Tracing Pointer Arithmetic", 180)
                + "\n\n::widget[step-demo]",
                make_section("Checking Alignment Rules", 180),
                make_section("Applying Offsets Elsewhere", 160)
                + "\n\nRecap chain: raw bytes -> offset -> pointer -> value.\n",
                "## References\n\n- Source. https://example.org\n",
            ]
        )
        widgets = {
            "step-demo": {
                "type": "stepper",
                "mode": "cells",
                "title": "Trace Pointer Moves",
                "steps": [
                    {
                        "label": "Start base",
                        "items": ["A", "B"],
                        "states": {"0": "active"},
                        "note": "Start at index 0.",
                    },
                    {
                        "label": "Repeat same",
                        "items": ["A", "B"],
                        "states": {"0": "active"},
                        "note": "Nothing visibly changed here.",
                    },
                ],
            }
        }
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(tmp, [make_card("demo-card", title="Demo Card")])
            lf = tmp / "demo.md"
            wf = tmp / "demo.widgets.json"
            lf.write_text(lesson, encoding="utf-8")
            wf.write_text(json.dumps(widgets), encoding="utf-8")
            res = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "demo-card",
                "--lesson-file",
                str(lf),
                "--widgets-file",
                str(wf),
                "--strict",
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("identical visual state to previous step", res.stdout)
            self.assertIn("condensed arrow chain in closing section", res.stdout)

    def test_spine_suggest_syntheses_audit_and_graph_health(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cards = [
                make_card(
                    "p-a",
                    title="Prim A",
                    role="primitive",
                    depth_tier="working",
                    foundational=True,
                    prerequisites=[],
                ),
                make_card(
                    "p-b",
                    title="Prim B",
                    role="primitive",
                    depth_tier="working",
                    foundational=True,
                    prerequisites=[],
                ),
                make_card(
                    "orphan-x",
                    title="Orphan X",
                    role="primitive",
                    depth_tier="working",
                    foundational=True,
                    prerequisites=[],
                ),
                make_card(
                    "op-1",
                    title="Op One",
                    role="operation",
                    depth_tier="working",
                    foundational=False,
                    prerequisites=["p-a", "p-b"],
                    status="generated",
                    lesson=make_clean_lesson(),
                ),
                make_card(
                    "comp-1",
                    title="Comp One",
                    role="composite",
                    depth_tier="working",
                    foundational=False,
                    prerequisites=["p-a", "p-b", "op-1"],
                    composed_of=["p-a", "p-b", "op-1"],
                    lesson_tags=["mental-model", "worked-example", "failure-driven"],
                ),
            ]
            map_dir = write_map(Path(tmp), cards)

            # validate --strict still exits 0 because graph-health advisories are non-blocking
            val = run_cmap("validate", str(map_dir), "--strict")
            self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
            self.assertIn("orphan in-scope card", val.stdout)
            self.assertIn("missing role coverage", val.stdout)

            # spine with --goal slices the cone
            sp = run_cmap("spine", str(map_dir), "--goal", "comp-1", "--json")
            self.assertEqual(sp.returncode, 0, sp.stderr)
            sp_data = json.loads(sp.stdout)
            self.assertEqual(sp_data["total_cards"], 4)

            # suggest-syntheses recommends candidates without modifying disk
            ss = run_cmap("suggest-syntheses", str(map_dir), "--json")
            self.assertEqual(ss.returncode, 0, ss.stderr)
            ss_data = json.loads(ss.stdout)
            self.assertGreaterEqual(len(ss_data["candidates"]), 1)
            self.assertFalse((map_dir / "syntheses").exists())

            # audit samples populated cards
            au = run_cmap("audit", str(map_dir), "--sample", "3", "--json")
            self.assertEqual(au.returncode, 0, au.stderr)
            au_data = json.loads(au.stdout)
            self.assertEqual(au_data["populated_total"], 1)
            self.assertEqual(au_data["sampled"][0]["id"], "op-1")

    def test_in_json_plan_lifecycle_and_meta_jargon_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cards = [
                make_card(
                    "addition",
                    title="Addition",
                    role="operation",
                    depth_tier="primer",
                    foundational=True,
                    prerequisites=[],
                    related=["dot-product", "expectation", "multiplication", "scalar"],
                ),
            ]
            map_dir = write_map(Path(tmp), cards)
            lesson_ok = (EXEMPLARS_DIR / "math-addition.md").read_text(encoding="utf-8")

            # 1. meta-jargon-leak catches 'running cast' and '<~>' in reader-facing body prose
            leaked_md = Path(tmp) / "leaked.md"
            leaked_md.write_text(
                lesson_ok.replace(
                    "## References",
                    "Our running cast uses <~> tags.\n\n## References",
                ),
                encoding="utf-8",
            )
            bad = run_cmap(
                "lint",
                str(map_dir),
                "--card",
                "addition",
                "--lesson-file",
                str(leaked_md),
                "--strict",
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("internal authoring jargon", bad.stdout + bad.stderr)

            # 2. write --plan-file stores compact plain-text 'plan' directly in card JSON (no Python files)
            ok_md = Path(tmp) / "ok.md"
            ok_md.write_text(lesson_ok, encoding="utf-8")
            ok_plan = Path(tmp) / "addition.plan.txt"
            ok_plan.write_text(
                "terms: addition, addend, sum\nprereqs_reused: none\navoid: multiplication -> scaling\n\n1. Combine Two Counts -> plain overview\n2. Add Three and Five -> step-by-step trace\n",
                encoding="utf-8",
            )
            w_ok = run_cmap(
                "write",
                str(map_dir),
                "addition",
                "--lesson-file",
                str(ok_md),
                "--plan-file",
                str(ok_plan),
                "--strict",
            )
            self.assertEqual(w_ok.returncode, 0, w_ok.stdout + w_ok.stderr)
            card_data = json.loads(
                (map_dir / "concepts" / "addition.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                card_data.get("plan", {}).get("terms"), ["addition", "addend", "sum"]
            )
            self.assertEqual(
                card_data.get("plan", {}).get("avoid"), ["multiplication -> scaling"]
            )
            self.assertEqual(len(card_data.get("plan", {}).get("steps", [])), 2)
            self.assertFalse((map_dir / "concepts" / "addition.teach.py").exists())

            # 3. reset --all archives 'plan' and clears it from the card JSON
            rs = run_cmap("reset", str(map_dir), "--all")
            self.assertEqual(rs.returncode, 0, rs.stdout + rs.stderr)
            reset_data = json.loads(
                (map_dir / "concepts" / "addition.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("plan", reset_data)
            arch_files = list((map_dir / ".archive" / "addition").glob("*.json"))
            self.assertEqual(len(arch_files), 1)
            arch_data = json.loads(arch_files[0].read_text(encoding="utf-8"))
            self.assertEqual(
                arch_data.get("plan", {}).get("terms"), ["addition", "addend", "sum"]
            )

            # 4. batch-write auto-loads <cid>.plan.txt into multiline JSON object and delete --lessons clears 'plan'
            drafts = Path(tmp) / "drafts"
            drafts.mkdir()
            (drafts / "addition.md").write_text(lesson_ok, encoding="utf-8")
            (drafts / "addition.plan.txt").write_text(
                "terms: addition, sum\nprereqs_reused: none\navoid: scalar -> number\n\n1. Overview -> combining counts\n",
                encoding="utf-8",
            )
            bw = run_cmap(
                "batch-write", str(map_dir), "--dir", str(drafts), "--strict", "--json"
            )
            self.assertEqual(bw.returncode, 0, bw.stdout + bw.stderr)
            bw_card = json.loads(
                (map_dir / "concepts" / "addition.json").read_text(encoding="utf-8")
            )
            self.assertEqual(bw_card.get("plan", {}).get("terms"), ["addition", "sum"])
            self.assertEqual(bw_card.get("plan", {}).get("avoid"), ["scalar -> number"])

            dl = run_cmap("delete", str(map_dir), "--lessons", "--all", "--yes")
            self.assertEqual(dl.returncode, 0, dl.stdout + dl.stderr)
            dl_card = json.loads(
                (map_dir / "concepts" / "addition.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("plan", dl_card)

            # 5. v2 plan format: step2_new_symbols (<=3 enforced), prereqs_reused map, formula warning
            v2_plan = Path(tmp) / "addition_v2.plan.txt"
            v2_plan.write_text(
                "terms: addition, addend, sum\nprereqs_reused: none\nstep2_new_symbols: a, b\n\n1. Combine Two Counts -> plain overview\n2. Add Three and Five -> trace 3 + 5 = 8\n",
                encoding="utf-8",
            )
            w_v2 = run_cmap(
                "write",
                str(map_dir),
                "addition",
                "--lesson-file",
                str(ok_md),
                "--plan-file",
                str(v2_plan),
                "--strict",
            )
            self.assertEqual(w_v2.returncode, 0, w_v2.stdout + w_v2.stderr)
            v2_card = json.loads(
                (map_dir / "concepts" / "addition.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                v2_card.get("plan", {}).get("step2_new_symbols"), ["a", "b"]
            )

            # Exceeding 3 symbols in step2_new_symbols fails validation
            bad_v2_plan = Path(tmp) / "addition_bad_v2.plan.txt"
            bad_v2_plan.write_text(
                "terms: addition, sum\nprereqs_reused: none\nstep2_new_symbols: a, b, c, d\n\n1. Combine Two Counts -> plain overview\n",
                encoding="utf-8",
            )
            w_bad_v2 = run_cmap(
                "write",
                str(map_dir),
                "addition",
                "--lesson-file",
                str(ok_md),
                "--plan-file",
                str(bad_v2_plan),
                "--strict",
            )
            self.assertNotEqual(w_bad_v2.returncode, 0)
            self.assertIn("step2_new_symbols", w_bad_v2.stdout + w_bad_v2.stderr)

            # prereqs_reused map with formula triggers warning under --strict
            formula_plan = Path(tmp) / "addition_formula.plan.txt"
            formula_plan.write_text(
                "terms: addition, sum\nprereqs_reused: counting (L = a + b formula)\nstep2_new_symbols: a, b\n\n1. Combine Two Counts -> plain overview\n",
                encoding="utf-8",
            )
            w_formula = run_cmap(
                "write",
                str(map_dir),
                "addition",
                "--lesson-file",
                str(ok_md),
                "--plan-file",
                str(formula_plan),
                "--strict",
            )
            self.assertNotEqual(w_formula.returncode, 0)
            self.assertIn(
                "contains formula/symbol", w_formula.stdout + w_formula.stderr
            )

    def test_brief_selectable_problem_styles_and_conventions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            map_dir = write_map(
                tmp,
                [
                    make_card(
                        "addition",
                        title="Addition",
                        domain="arithmetic",
                        role="operation",
                        foundational=True,
                        prerequisites=[],
                        lesson_tags=["mental-model", "worked-example", "math-formula"],
                    ),
                    make_card(
                        "staging",
                        title="Staging",
                        domain="rocket-propulsion",
                        role="composite",
                        foundational=False,
                        prerequisites=["addition"],
                        composed_of=["addition"],
                        lesson_tags=[
                            "mental-model",
                            "worked-example",
                            "failure-driven",
                            "interactive-quiz",
                        ],
                    ),
                ],
            )
            # Default (none): no IN-LESSON PROBLEM SET injected
            res_default = run_cmap("brief", str(map_dir), "addition", "--mode", "draft")
            self.assertEqual(res_default.returncode, 0, res_default.stderr)
            self.assertNotIn("IN-LESSON PROBLEM SET", res_default.stdout)

            # Explicit CLI --problem-style drill-set with interactive-quiz OFF
            res_drill = run_cmap(
                "brief",
                str(map_dir),
                "addition",
                "--mode",
                "draft",
                "--problem-style",
                "drill-set",
            )
            self.assertEqual(res_drill.returncode, 0, res_drill.stderr)
            self.assertIn("IN-LESSON PROBLEM SET (drill-set)", res_drill.stdout)
            self.assertIn("do NOT emit `> [!SOLUTION]`", res_drill.stdout)

            # Explicit multi-style with interactive-quiz ON
            res_multi = run_cmap(
                "brief",
                str(map_dir),
                "staging",
                "--problem-style",
                "trade-study,debug-trace",
            )
            self.assertEqual(res_multi.returncode, 0, res_multi.stderr)
            self.assertIn(
                "IN-LESSON PROBLEM SET (trade-study, debug-trace)", res_multi.stdout
            )
            self.assertIn("include a single `> [!SOLUTION]`", res_multi.stdout)

            # Auto selects drill-set for math operation and trade-study for rocket composite
            res_auto_math = run_cmap(
                "brief", str(map_dir), "addition", "--problem-style", "auto"
            )
            self.assertEqual(res_auto_math.returncode, 0, res_auto_math.stderr)
            self.assertIn("IN-LESSON PROBLEM SET (drill-set)", res_auto_math.stdout)

            res_auto_rocket = run_cmap(
                "brief", str(map_dir), "staging", "--problem-style", "auto"
            )
            self.assertEqual(res_auto_rocket.returncode, 0, res_auto_rocket.stderr)
            self.assertIn("IN-LESSON PROBLEM SET (trade-study)", res_auto_rocket.stdout)

            # conventions.json default + CLI override to none
            (map_dir / "conventions.json").write_text(
                json.dumps({"problem_style": "faded-steps"}), encoding="utf-8"
            )
            res_conv = run_cmap("brief", str(map_dir), "addition", "--mode", "draft")
            self.assertEqual(res_conv.returncode, 0, res_conv.stderr)
            self.assertIn("IN-LESSON PROBLEM SET (faded-steps)", res_conv.stdout)

            res_override = run_cmap(
                "brief",
                str(map_dir),
                "addition",
                "--mode",
                "draft",
                "--problem-style",
                "none",
            )
            self.assertEqual(res_override.returncode, 0, res_override.stderr)
            self.assertNotIn("IN-LESSON PROBLEM SET", res_override.stdout)

            # Invalid problem style fails cleanly with exit code 2
            res_bad = run_cmap(
                "brief", str(map_dir), "addition", "--problem-style", "bogus-style"
            )
            self.assertEqual(res_bad.returncode, 2)
            self.assertIn("unknown problem style", res_bad.stderr)


if __name__ == "__main__":
    unittest.main()
