---
name: concept-map
description: Generate a scoped concept map of JSON terminology cards and a flat terms list for any topic, or recursively populate full Markdown lessons and missing prerequisite cards for an existing map. Use when mapping a subject's foundational terms, direct prerequisites, and composite concepts for study or GUI ingestion, or when expanding cards into full tutorials.
---

Generate and expand self-contained concept maps of language-agnostic JSON cards for real-time GUI study and LLM lesson generation.

Read [references/schema.json](references/schema.json) before executing any mode; follow its exact 15-key order, types, enums, `synthesis_contract`, and `lesson_contract`.

Use the bundled zero-dependency CLI [scripts/cmap.py](scripts/cmap.py) (`python3 <skill-dir>/scripts/cmap.py <cmd>`) for batch map scaffolding (`scaffold-batch`), `terms.txt`/`syntheses.txt` syncing (`sync`), compact Mode B context packs (`context`, `brief`), milestone-grouped study spines (`spine`), opt-in synthesis recommendations (`suggest-syntheses`), topological/layout queues (`queue`), pre-write layout linting (`lint`), deterministic prose/widget cleaning (`clean`), outline inspection (`outline`), lesson extraction (`extract`), safe auto-cleaning validated writes (`write`, `batch-write`), explicit lesson/card deletion (`delete`), bounded pedagogical sampling (`audit`), and map validation (`validate`)—never hand-write dozens of raw 15-key JSON files, ad-hoc repair scripts, or `terms.txt` manually.

For maintenance requests against an existing folder or named files, first treat the user's paths as the scope and inspect those cards; distinguish lesson content from card metadata before acting. Rewrite lessons with `extract` → edit → `write` (use `--force` only when intentionally replacing a card marked `edited`). For permanent removal, `delete --lessons` clears only lesson/widgets and returns selected cards to `skeleton`; `delete --cards` removes selected card JSON files. Both accept card IDs or paths relative to the map, or `--all` for all regular and synthesis cards in the selected map, and preview by default (or explicitly with `--dry-run`); make changes only after repeating with `--yes`. Card deletion refuses inbound links unless `--prune-references` is explicitly selected. `reset` is not deletion: it archives lesson data and returns cards to skeleton only for failing/selected reset targets.

Choose the mode matching the user's request:
- **Mode A (Generate Concept Map Skeleton):** Default when asked to map a new topic, sub-area, or coding framework (such as `dear-imgui` or `tensorflow-1`).
- **Mode B (Populate Lesson & Recurse Prerequisites):** When asked to write/fill a lesson for an existing card or recursively expand its prerequisite chain.
- **Mode C (Create Standalone Synthesis Card — Opt-In):** When explicitly asked to synthesize two or more existing concepts (e.g., `multiplication + addition`) into a standalone root card isolated in `syntheses/`.

---

## Mode A: Generate Concept Map Skeleton

Every emitted skeleton card carries fixed, GUI-ready JSON keys with a concise disambiguating `description`, topic `tags`, pedagogy `lesson_tags`, and populated graph links while keeping `lesson: ""` empty for deferred or real-time GUI generation.

### Step 1: Scope and Depth Questionnaire

Ask only what the user has not already specified, in a single compact round:

1. **Depth tier:** Offer `primer`, `working`, or `comprehensive` (see [references/schema.json](references/schema.json)), with `primer` as the recommended default if the user is unsure.
2. **Sub-areas (for broad or multi-branch topics):** Present 3 to 6 high-level, plain-English branches with a brief 3-to-6-word gloss for each (avoid obscure sub-jargon). Always include a predefined fallback option: **"Not sure — cover the core fundamentals for me."** When the user picks this option, automatically select the canonical foundational branches for the topic without further scoping questions.
3. **Interactive questions / quizzes & in-lesson problem style:** Ask whether the user wants interactive questions/quizzes (`quiz` widgets and `> [!SOLUTION]` hand-check prompts: `yes` or `no`) and optionally which **in-lesson numbered problem style** to use (default `none`, `auto`, or 1–2 from `drill-set`, `faded-steps`, `debug-trace`, `trade-study`, `counterexample`; record map-wide defaults as `"problem_style"` in `conventions.json` or pass `--problem-style` to `cmap.py brief`). When quizzes are `yes`, include `"interactive-quiz"` in `lesson_tags` on emitted cards; when `no`, omit `"interactive-quiz"`.
4. **Optional build-from-scratch floor & capstone:** If the user wants vertical engineering traceability (e.g., building a system from physical or logical primitives rather than stopping at a library boundary), note an explicit primitive floor (`gates`, `bytes`, `axioms`) and 1–2 concrete **capstone builds/operations**; otherwise default to the topic's natural domain boundary and auto-select 1 canonical capstone.
5. Lock one kebab-case `domain` slug naming the explored topic or coding framework (for example, `linear-algebra`, `rocket-propulsion`, or `dear-imgui`). Keep all initially generated cards strictly inside this domain. When exploring a coding framework or library, include `"code-snippet"` in `lesson_tags` on cards that teach APIs, lifecycles, or idioms.

Done when `depth_tier`, scope (explicit branches or auto-selected core fundamentals), interactive questions/quizzes preference, and `domain` are settled. Once settled, proceed straight through Steps 2 and 3 in one shot with no further pauses.

### Step 2: Internal Skeleton Audit

Perform this audit silently in your working plan. Do not print the skeleton or pause for user approval.

Start from the 1–2 capstone builds/operations and decompose backward into the full candidate concept list covering every applicable conceptual bucket from [references/schema.json](references/schema.json) (`primitive`, `operation`, `composite`, `property`, `representation`, `constraint`) plus all four lifecycle angles where applicable: **Construct** (build/write), **Inspect/Query** (read/verify), **Maintain/Mutate** (update/scale), and **Break/Bound** (what constraint or property fails first).

Audit every candidate concept against all six checks before writing files:

1. **By-Hand Trace Test:** Trace performing, computing, or verifying the concept on paper. Put every object and operation actively touched during that trace into `prerequisites` (including direct base operations such as `addition` and `multiplication` for `matrix-multiplication`, or `string`, `function`, and `syntax` for `printing`).
2. **Composition Closure:** Copy every slug listed in `composed_of` into `prerequisites` on the same card so no reasoning gap remains.
3. **Abstraction-Layer Ceiling (with Opt-In Floor Override):** By default, stop prerequisites at the conceptual layer of the scoped topic and exclude hidden execution or foundational machinery (such as `compiler` and `linker` for `printing`, or Peano axioms for linear algebra). When the user explicitly opted into a build-from-scratch primitive floor in Step 1, continue tracing down to that floor instead.
4. **Conceptual-Only Filter:** Retain only functional concepts inside the scoped topic. Keep eponymous technical names strictly as terms; exclude biographies, dates, history, etymology, pitfalls, common mistakes, exercises, and cross-field analogies (such as physics links inside a linear algebra map).
5. **Prior-Term Closure (define before use):** Every technical term used in a card's `description` (and later lesson) must already be defined in that card's transitive prerequisite closure, be the card's own title, or carry a plain-language gloss at first use. Never use another in-map concept—related, sibling, descendant, or out-of-scope jargon—bare in a description or as an example if the reader starting at that card would not know it (for example, a foundational math card must not say "such as a reward" without defining reward; use neutral examples or add/gloss the term).
6. **Bridge / Glue Concept Check:** Inspect every multi-layer prerequisite jump (`layer(v) - layer(u) >= 2`). If a learner who knows only `u` cannot perform `v` on paper without an unnamed intermediate step, representation, or adapter, emit that bridge concept.

For each surviving candidate, prepare:
- `description`: One concise disambiguating sentence (≤20 words) anchoring the exact meaning inside `domain` so ambiguous terms (e.g., `tag`, `offset`, `fill`) never drift during downstream LLM generation. Keep it self-contained under Prior-Term Closure: no undefined out-of-scope terms, even in "such as ..." examples.
- `tags`: 2–5 kebab-case topic/cluster tags for GUI filtering.
- `lesson_tags`: 1 or more directives from the 9-value enum (`mental-model`, `worked-example`, `visual-diagram`, `math-formula`, `code-snippet`, `comparison`, `invariants`, `failure-driven`, `interactive-quiz`) telling the downstream lesson generator what instructional elements to include. Include `"failure-driven"` on design/mechanism roles (`composite`, `representation`, `constraint`, complex `operation`, and Mode C `syntheses/`) when a genuine naive-attempt → failure → patch progression exists; omit it on atomic `primitive`/`property` or pure code-location cards. Include `"interactive-quiz"` if and only if the user opted into interactive questions/quizzes in Step 1.

Done when every candidate passes all six checks.

### Step 3: Emit Concept Map (One-Shot via `scaffold-batch`)

Immediately generate `<domain>-concept-map/` using `cmap.py scaffold-batch` from a compact TSV or JSONL spec (1 line per card) rather than hand-formatting individual 15-key JSON files:

```bash
python3 <skill-dir>/scripts/cmap.py scaffold-batch <domain>-concept-map \
  --domain <domain> --tier <depth_tier> [--interactive-quiz] --stdin <<'EOF'
# id	title	role	description	tags	lesson_tags	prerequisites	composed_of	related
...
EOF
```

`scaffold-batch` automatically writes `<domain>-concept-map/concepts/<id>.json` in exact 15-key schema order with `in_scope: true`, `foundational` (`true` iff `prerequisites` is `[]`), `status: "skeleton"`, and `lesson: ""`, enforces Composition Closure (`composed_of` merged into `prerequisites`), syncs `<domain>-concept-map/terms.txt` sorted A–Z, and runs map validation. Keep direct out-of-scope base prerequisites (such as `addition` inside `linear-algebra`) listed in `prerequisites` on the relevant cards without adding separate rows for them during Mode A (Mode B creates them on demand). For multi-card maps that benefit from uniform notation, indexing base, units, or a shared fixture, you may also write an optional `<domain>-concept-map/conventions.json` (`<=400` tokens), which `cmap.py brief` automatically injects into parallel Wave-1 drafts.

### Mode A Verification

Confirm `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map` exits cleanly (`errors=0`) and inspect any graph-health advisories (`orphan-card`, `prerequisite-depth-spike`, `prereq-fan-in`, role balance, unmaterialized hotspots):

- Every file in `concepts/` is valid JSON with all 15 schema keys in exact order and matching types, and zero duplicate card `title`s within the map.
- Every card has a concise disambiguating `description` (≤20 words), `in_scope: true`, `status: "skeleton"`, and `lesson: ""`.
- `foundational` is `true` if and only if `prerequisites` is `[]`.
- Every `tags` list has 2–5 kebab-case strings, and every `lesson_tags` entry belongs to the schema enum.
- Every item in `composed_of` appears in `prerequisites` on the same card.
- Every `id` in `terms.txt` matches a `concepts/<id>.json` file 1:1 sorted A–Z with no duplicates or missing files.
- No out-of-scope domain cards, synthesis cards, historical trivia, pitfalls, or lesson prose appear anywhere in the Mode A output.
- No `undefined-term` warnings: every description is self-contained and uses no bare out-of-scope map term.

Reply with a brief completion notice: the output folder path, the total number of generated cards, a link to `terms.txt`, and (optionally) the milestone reading spine from `cmap.py spine <domain>-concept-map`. Omit long term tables or full skeleton summaries.

When the user asked about a **specific problem, design goal, or use case** within the topic, still generate all related concepts in `<domain>-concept-map/` as usual, and append a short **Recommended Focus** section to your reply: list the **5–8 highest-relevance concept `id`s** in practical study or design order, each with a concise 1-line reason explaining how it directly serves their goal.

---

## Mode B: Populate Card Lesson & Recurse Prerequisites

Use this mode when asked to generate or fill out the full lesson for an existing card (for example, `concepts/b-tree-index.json`) and recursively build out its prerequisite chain down to bare foundational cards.

### Step 1: Load Card & Prior Map Context

Run `python3 <skill-dir>/scripts/cmap.py context <domain>-concept-map <card-id>` to fetch the target card metadata, exact word budget, allowed content `##` section range, maximum visual title budget, `DEFINED PRIOR TERMS` (transitive prerequisite closure definitions that are safe to use), neighbor `defined_prior` flags, any current `undefined-term` hits, unmaterialized prerequisites, compact neighbor descriptions, and any `PRIOR ATTEMPT` rule hints from `.archive/`. For multi-card runs or layout upgrades, run `python3 <skill-dir>/scripts/cmap.py queue <domain>-concept-map --target <card-id>` (or `--mode layout --by-rule` for a failure histogram, `--mode review` for length-only warnings). `reset` is only for archiving failing/selected lesson content before rewriting; it is not permanent deletion. For a requested rewrite, use `extract` → edit → `write`; for deletion, use the explicit `delete --lessons` or `delete --cards` operation, preview with `--dry-run`, and require `--yes` to apply.

**Fast Two-Wave Batch Delegation (default for 3+ cards in Mode B):** `cmap.py brief` reads only prerequisite `id`, `title`, and `description` (never prerequisite lesson prose). Once missing prerequisite skeletons are scaffolded and description warnings are cleared, all target cards are independent—do **not** serialize them behind prerequisite-layer wave barriers or trap every writer in an unbounded strict lint loop:
1. **Canary first (optional on new maps/runners):** test 1 card end-to-end before fanning out `N` cards.
2. **Wave 1 — Flat parallel single-shot drafting (with multiline in-JSON `"plan"`):** generate prompts with `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id> --mode draft [--problem-style <style>]` (where `<style>` is `none`, `auto`, or 1–2 comma-separated styles from `drill-set`, `faded-steps`, `debug-trace`, `trade-study`, `counterexample`; defaults to `conventions.json` `"problem_style"` or `none`) and fan out all independent cards in one flat parallel batch. Each writer writes TWO compact text files per card once (`write_file`): (a) `<drafts-dir>/<slug>.plan.txt` following [references/lesson-plan-format.md](references/lesson-plan-format.md) (`terms:`, `prereqs_reused:` with 4–8 word plain-English refreshers, `step2_new_symbols:` capped at `<=3`, and 4 numbered lines naming the actual `##` headings — auto-parsed into a multiline JSON `"plan"` object inside `<slug>.json`, zero Python files, no hand-written `avoid:` list since `brief` injects `HIGH-RISK TERMS` and `defers_to`), and (b) `<drafts-dir>/<slug>.md` containing the clean reader-facing lesson (respecting the human working-memory budget of `<=3–4` active concepts and zero variables in Section 1 and `<=3` new symbols in Section 2, with brief plain-English prerequisite refreshers and zero meta-jargon leaks).
3. **Deterministic clean, validate & commit (`batch-write`):** run `python3 <skill-dir>/scripts/cmap.py batch-write <domain>-concept-map --dir <drafts-dir> --strict --json` (or `--manifest <json>`). In one process, `batch-write` automatically strips em/en dashes, unquotes plain prose number backticks, removes filler widget lead-ins, splits >75-word paragraphs at sentence boundaries, commits every passing card (storing `<slug>.plan.txt` directly inside `<slug>.json` as `"plan"` for instant review), and outputs a JSON triage list of only the failing cards.
4. **Wave 2 — Targeted `edit_file` repair (failures only):** for each failing card, build a surgical repair prompt with `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id> --mode repair --errors-file <err.txt>` and instruct the repair worker to apply 1–2 targeted `edit_file` patches (never full `write_file` rewrites), then re-run `batch-write --strict`.

`cmap.py reset` and `cmap.py delete --lessons` clear `lesson`, `plan`, and `widgets` inside `<slug>.json` (archiving `plan` alongside `lesson` on `reset`).

**Single-card delegation (1–2 cards):** run `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id>` and pass its output as the prompt to a fresh writer subagent. Read [references/lesson-pedagogy.md](references/lesson-pedagogy.md) only when authoring inline without `brief`.

### Step 2: Populate Target Lesson & Recurse Backward

Maintain a `visited` set of card IDs to guarantee termination and prevent cycles. Default to full backward recursion until `foundational: true` (`prerequisites: []`); if the caller passes an explicit hop limit (such as `depth: 1`), stop creating/populating beyond that hop count.

For the current card:

1. **Protect user edits:** If `status` is `"edited"`, do not overwrite `lesson` unless the user explicitly asks to regenerate it. If `status` is `"generated"`, skip regenerating `lesson` and continue inspecting its `prerequisites`.
2. **Generate `lesson` (when `status` is `"skeleton"`, or explicitly upgrading):**
   - **Pre-flight plan & working-memory budget:** Anchor to `title`, `domain`, and `description`, and draft the compact multiline `"plan"` ([references/lesson-plan-format.md](references/lesson-plan-format.md)) listing `terms`, `prereqs_reused` (4–8 word plain-English refreshers), `step2_new_symbols` (`<=3`), and the 4 concrete `##` headings (relying on `brief`'s auto-computed `HIGH-RISK TERMS` and `defers_to` instead of a manual `avoid:` list).
   - **Term grounding (define before use):** Use only `DEFINED PRIOR TERMS` (plus this card's title) bare. Higher-layer map terms are HARD-BANNED; same/lower-layer non-prerequisite terms need an inline plain-language gloss (`term (meaning)`) or plain replacement. Add genuinely required concepts to `prerequisites`.
   - **Gradual 4-stage flow (*Overview -> Walkthrough -> Rule & Boundary -> Application & Check*):** Follow [references/lesson-pedagogy.md](references/lesson-pedagogy.md) and [references/lesson-plan-format.md](references/lesson-plan-format.md). Keep Section 1 a calm high-level overview (`<=3–4` moving parts in plain English, zero symbol soup); introduce `<=2–3` new symbols per later section with 4–8 word refreshers when reusing prerequisites; run one shared concrete example across sections (with `attempt -> failure -> patch` on `"failure-driven"` cards, two-way comparison + crossover rule on `"comparison"` cards, and zero orphan terms); end with 2 unspoiled Transfer checks (plus an optional numbered in-lesson problem set when `--problem-style` or `conventions.json` `"problem_style"` is set, keeping answers in `> [!SOLUTION]` only when `"interactive-quiz"` is ON and verifying numeric answers cleanly), 1 look-alike `[[related]]` non-case, a short plain-English recap, 3 self-check bullets, and `## References`.
   - **Layout & ergonomics:** Zero raw HTML, zero em/en dashes, zero meta-jargon (`running cast`, `<~>`), short paragraphs (`<=75` words), `2–5` content `##` sections (`<=8`-word headings, `>=140` words and `>=2` paragraphs each), backticks only for code/identifiers, `0–2` sparse callouts (`>=40` words), and `::widget[<id>]` synced with `"widgets"` when used.
   - **Auto-cleaning safe write:** Commit single lessons via `python3 <skill-dir>/scripts/cmap.py write <domain>-concept-map <card-id> --lesson-file <md> [--plan-file <slug>.plan.txt] [--widgets-file <json>] --strict` (`write` and `batch-write` auto-clean dashes, plain-number backticks, filler widget lead-ins, and >75w paragraphs; pass `--no-clean` to disable). Patch remaining errors surgically via `edit_file`.
3. **Create missing prerequisite cards & recurse:**
   - For each `prereq_id` in `prerequisites`:
     - If `concepts/<prereq_id>.json` does not exist, scaffold it cleanly via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <prereq_id> --out-of-scope ...` in the **same flat `concepts/` directory** with `in_scope: false`, `status: "skeleton"`, its natural kebab-case `domain`, a concise disambiguating `description` (≤20 words), `role`, `depth_tier`, `tags`, `lesson_tags` (inheriting `"interactive-quiz"` iff the current card/map uses it), its own direct `prerequisites`, `composed_of`, `related`, `foundational` (`true` iff `prerequisites` is `[]`), and `lesson: ""`.
     - If `prereq_id` is not in `visited` and within the requested `depth` limit, recurse into `concepts/<prereq_id>.json` until hitting `foundational: true`.

### Step 3: Sync Index & Verify

1. Run `python3 <skill-dir>/scripts/cmap.py sync <domain>-concept-map` to keep `terms.txt` (and `syntheses.txt` if present) sorted A–Z and every card in exact 15(+1)-key order.
2. Run `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map --strict` (or `--card <id>` for single-card updates) and resolve all errors and warnings before finishing: schema keys, enums, `::widget[<id>]` sync, opt-in quiz compliance, banned boilerplate headings, title density/length/overlap limits, section word & paragraph floors, word budgets, define-before-use `undefined-term` violations, and mandatory `## References`.

Reply with a concise completion summary: cards populated, new `in_scope: false` prerequisite cards created, foundational stop-cards reached, and a link to `terms.txt`.

---

## Mode C: Create Standalone Synthesis Card (Opt-In Only)

Use this mode **only** when the user explicitly asks to synthesize two or more concepts (for example, `multiplication + addition`, or `action-masking + categorical-distribution`) or to build an end-to-end working system/artifact from existing concepts (for example, `four-bit-calculator` or `lsm-read-write-path`). Never auto-generate synthesis cards during Mode A, and never merge or force unrelated concepts. You may run `python3 <skill-dir>/scripts/cmap.py suggest-syntheses <domain>-concept-map` for read-only opt-in candidates.

1. **Verify interaction or build merit:** Choose the fitting archetype: *(a) Interaction Synthesis* (2–3 concepts with a concrete precedence, composition law, or joint workflow) or *(b) System / Artifact Build Synthesis* (3–8 concepts traced end-to-end on one real input from primitive to final output). If no genuine interaction or assembly exists, decline to merge them and explain why.
2. **Isolate at the root (`syntheses/`):** Scaffold via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <synthesis-id> --synthesis --composed-of <id1,id2,...> ...`, which writes `<domain>-concept-map/syntheses/<synthesis-id>.json`, enforces `"synthesis"` in `tags`, sets `role: "composite"` and `foundational: false`, copies all `composed_of` entries into `prerequisites`, and updates `<domain>-concept-map/syntheses.txt`.
3. **Preserve root-only isolation:** Never add a synthesis `id` to `concepts/`, `terms.txt`, or any regular concept card's `prerequisites` or `composed_of`. All constituent concepts trail behind the synthesis card inside `concepts/`.
4. **Optional lesson population:** If the user also asks to populate the synthesis lesson, follow Mode B (including on-paper grounding of every constituent concept) and write via `cmap.py write <domain>-concept-map <synthesis-id> --synthesis ...`, then verify with `cmap.py validate <domain>-concept-map`.
