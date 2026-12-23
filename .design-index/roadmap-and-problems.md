Aliases: teaching roadmap, ROADMAP.md, information volume, problem solving, problem styles, card classes, archetypes, textbook problem synthesis, non-MCQ drills, codebase workflow bridge

Map:
- scripts/cmap_lib/commands.py :: PROBLEM_STYLES, VALID_PROBLEM_STYLES, auto_problem_style_for, resolve_problem_styles, cmd_brief
- scripts/cmap_lib/cli.py :: build_parser (--problem-style)
- references/lesson-pedagogy.md :: Optional Selectable In-Lesson Problem Styles
- SKILL.md :: Mode A Step 1, Mode B Wave 1 (`brief --problem-style`)
- tests/test_cmap.py :: test_brief_selectable_problem_styles_and_conventions

Active:
- Focus on in-lesson Markdown problem sets first, using a small selectable set of 5 styles (`drill-set`, `faded-steps`, `debug-trace`, `trade-study`, `counterexample`) plus `auto` and `none` (default) [USER].
- Select styles via `cmap.py brief --problem-style <style>` (1-2 comma-separated, `auto`, or `none`) or map-wide `"problem_style"` in `conventions.json` (CLI overrides `conventions.json`; zero new card JSON keys) [USER].
- Place numbered problem sets (`1. ...`, `2. ...`, `3. ...`) inside the final Transfer `##` section (zero extra `##` headings), reinterpret textbook/open-source skeletons with fresh numbers/wording/setting (citing `## References`), verify quantitative answers exactly, and emit `> [!SOLUTION]` only when `"interactive-quiz"` is ON (otherwise add 1-2 plain-prose verification hints) [USER].

Tentative:
- Single-plan teaching roadmap (`ROADMAP.md` from `cmap.py spine` + Milestone Problem Packets) and card-class archetypes extending later to codebase-workflow maps (`init-sequence`, `call-trace`, `prereq-contract`) [USER].

Ruled Out:
- Heavy new GUI widget types (branching cases, sliders, Parsons drag-and-drop) and new top-level card JSON keys (`problems[]`, `can_do`, `recall_prompts`) for Phase 1 — premature complexity and schema bloat before proving Markdown in-lesson problem quality [USER]; re-open only after in-lesson styles prove out.
