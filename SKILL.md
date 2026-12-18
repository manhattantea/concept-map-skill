---
name: concept-map
description: Generate a scoped concept map of JSON terminology cards and a flat terms list for any topic, or recursively populate full Markdown lessons and missing prerequisite cards for an existing map. Use when mapping a subject's foundational terms, direct prerequisites, and composite concepts for study or GUI ingestion, or when expanding cards into full tutorials.
---

Generate and expand self-contained concept maps of language-agnostic JSON cards for real-time GUI study and LLM lesson generation.

Read [references/schema.json](references/schema.json) before executing any mode; follow its exact 15-key order, types, enums, `synthesis_contract`, and `lesson_contract`.

Use the bundled zero-dependency CLI [scripts/cmap.py](scripts/cmap.py) (`python3 <skill-dir>/scripts/cmap.py <cmd>`) for batch map scaffolding (`scaffold-batch`), `terms.txt`/`syntheses.txt` syncing (`sync`), compact Mode B context packs (`context`), topological/layout queues (`queue`), pre-write layout linting (`lint`), outline inspection (`outline`), lesson extraction (`extract`), safe validated lesson writes (`write`), and map validation (`validate`)—never hand-write dozens of raw 15-key JSON files, ad-hoc repair scripts, or `terms.txt` manually.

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
3. **Interactive questions / quizzes:** Ask whether the user wants interactive questions and quizzes (`quiz` widgets and `> [!SOLUTION]` hand-check prompts) included when lessons are generated (`yes` or `no`). When `yes`, include `"interactive-quiz"` in `lesson_tags` on emitted cards; when `no`, omit `"interactive-quiz"`.
4. Lock one kebab-case `domain` slug naming the explored topic or coding framework (for example, `linear-algebra`, `rocket-propulsion`, or `dear-imgui`). Keep all initially generated cards strictly inside this domain. When exploring a coding framework or library, include `"code-snippet"` in `lesson_tags` on cards that teach APIs, lifecycles, or idioms.

Done when `depth_tier`, scope (explicit branches or auto-selected core fundamentals), interactive questions/quizzes preference, and `domain` are settled. Once settled, proceed straight through Steps 2 and 3 in one shot with no further pauses.

### Step 2: Internal Skeleton Audit

Perform this audit silently in your working plan. Do not print the skeleton or pause for user approval.

Draft the full candidate concept list covering every applicable conceptual bucket from [references/schema.json](references/schema.json): `primitive`, `operation`, `composite`, `property`, `representation`, and `constraint`.

Audit every candidate concept against all four checks before writing files:

1. **By-Hand Trace Test:** Trace performing, computing, or verifying the concept on paper. Put every object and operation actively touched during that trace into `prerequisites` (including direct base operations such as `addition` and `multiplication` for `matrix-multiplication`, or `string`, `function`, and `syntax` for `printing`).
2. **Composition Closure:** Copy every slug listed in `composed_of` into `prerequisites` on the same card so no reasoning gap remains.
3. **Abstraction-Layer Ceiling:** Stop prerequisites at the conceptual layer of the scoped topic. Exclude hidden execution or foundational machinery (such as `compiler` and `linker` for `printing`, or Peano axioms for linear algebra) unless explicitly scoped in.
4. **Conceptual-Only Filter:** Retain only functional concepts inside the scoped topic. Keep eponymous technical names strictly as terms; exclude biographies, dates, history, etymology, pitfalls, common mistakes, exercises, and cross-field analogies (such as physics links inside a linear algebra map).

For each surviving candidate, prepare:
- `description`: One concise disambiguating sentence (≤20 words) anchoring the exact meaning inside `domain` so ambiguous terms (e.g., `tag`, `offset`, `fill`) never drift during downstream LLM generation.
- `tags`: 2–5 kebab-case topic/cluster tags for GUI filtering.
- `lesson_tags`: 1 or more directives from the 8-value enum (`mental-model`, `worked-example`, `visual-diagram`, `math-formula`, `code-snippet`, `comparison`, `invariants`, `interactive-quiz`) telling the downstream lesson generator what instructional elements to include. Include `"interactive-quiz"` if and only if the user opted into interactive questions/quizzes in Step 1.

Done when every candidate passes all four checks.

### Step 3: Emit Concept Map (One-Shot via `scaffold-batch`)

Immediately generate `<domain>-concept-map/` using `cmap.py scaffold-batch` from a compact TSV or JSONL spec (1 line per card) rather than hand-formatting individual 15-key JSON files:

```bash
python3 <skill-dir>/scripts/cmap.py scaffold-batch <domain>-concept-map \
  --domain <domain> --tier <depth_tier> [--interactive-quiz] --stdin <<'EOF'
# id	title	role	description	tags	lesson_tags	prerequisites	composed_of	related
...
EOF
```

`scaffold-batch` automatically writes `<domain>-concept-map/concepts/<id>.json` in exact 15-key schema order with `in_scope: true`, `foundational` (`true` iff `prerequisites` is `[]`), `status: "skeleton"`, and `lesson: ""`, enforces Composition Closure (`composed_of` merged into `prerequisites`), syncs `<domain>-concept-map/terms.txt` sorted A–Z, and runs map validation. Keep direct out-of-scope base prerequisites (such as `addition` inside `linear-algebra`) listed in `prerequisites` on the relevant cards without adding separate rows for them during Mode A (Mode B creates them on demand).

### Mode A Verification

Confirm `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map` exits cleanly (`errors=0`):

- Every file in `concepts/` is valid JSON with all 15 schema keys in exact order and matching types, and zero duplicate card `title`s within the map.
- Every card has a concise disambiguating `description` (≤20 words), `in_scope: true`, `status: "skeleton"`, and `lesson: ""`.
- `foundational` is `true` if and only if `prerequisites` is `[]`.
- Every `tags` list has 2–5 kebab-case strings, and every `lesson_tags` entry belongs to the schema enum.
- Every item in `composed_of` appears in `prerequisites` on the same card.
- Every `id` in `terms.txt` matches a `concepts/<id>.json` file 1:1 sorted A–Z with no duplicates or missing files.
- No out-of-scope domain cards, synthesis cards, historical trivia, pitfalls, or lesson prose appear anywhere in the Mode A output.

Reply with a brief completion notice: the output folder path, the total number of generated cards, and a link to `terms.txt`. Omit long term tables or full skeleton summaries.

When the user asked about a **specific problem, design goal, or use case** within the topic, still generate all related concepts in `<domain>-concept-map/` as usual, and append a short **Recommended Focus** section to your reply: list the **5–8 highest-relevance concept `id`s** in practical study or design order, each with a concise 1-line reason explaining how it directly serves their goal.

---

## Mode B: Populate Card Lesson & Recurse Prerequisites

Use this mode when asked to generate or fill out the full lesson for an existing card (for example, `concepts/b-tree-index.json`) and recursively build out its prerequisite chain down to bare foundational cards.

### Step 1: Load Card & Prior Map Context

Run `python3 <skill-dir>/scripts/cmap.py context <domain>-concept-map <card-id>` to fetch the target card metadata, exact word budget, allowed content `##` section range, maximum visual title budget, unmaterialized prerequisites, compact neighbor descriptions, and any `PRIOR ATTEMPT` rule hints from `.archive/`. For multi-card runs or layout upgrades, run `python3 <skill-dir>/scripts/cmap.py queue <domain>-concept-map --target <card-id>` (or `--mode layout --by-rule` for a failure histogram, `--mode review` for length-only warnings). To archive failing lessons and revert them to skeletons before a clean rewrite, run `python3 <skill-dir>/scripts/cmap.py reset <domain>-concept-map --failing` (which protects `status: "edited"` without `--force` and prints a `REVIEW REPORT` for length-only cards instead of resetting them).

**Fresh-subagent delegation (recommended for Mode B):** Instead of loading full `SKILL.md` or `/personal-prose` into a writer's context, run `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id>` and pass its output as the entire prompt to a fresh single-card writer subagent. The brief includes card metadata, budgets, `PRIOR ATTEMPT` rule hints (without verbatim bad headings), one domain-matched exemplar path, conflict-resolved writing rules (including visible-state code snippets), and the exact plan-then-write CLI commands. Read [references/lesson-pedagogy.md](references/lesson-pedagogy.md) only when authoring inline without `brief`.

### Step 2: Populate Target Lesson & Recurse Backward

Maintain a `visited` set of card IDs to guarantee termination and prevent cycles. Default to full backward recursion until `foundational: true` (`prerequisites: []`); if the caller passes an explicit hop limit (such as `depth: 1`), stop creating/populating beyond that hop count.

For the current card:

1. **Protect user edits:** If `status` is `"edited"`, do not overwrite `lesson` unless the user explicitly asks to regenerate it. If `status` is `"generated"`, skip regenerating `lesson` and continue inspecting its `prerequisites`.
2. **Generate `lesson` (when `status` is `"skeleton"`, or explicitly upgrading):**
   - **Pre-flight targets:** Anchor strictly to `title`, `domain`, and `description`, define 1–3 internal checkable **can-do targets**, and pitch out-of-scope prerequisites to the parent map's abstraction layer ([references/lesson-pedagogy.md](references/lesson-pedagogy.md) §1).
   - **Progressive 4-stage teaching arc (*Orient → Work → Generalize → Transfer*):** Follow [references/lesson-pedagogy.md](references/lesson-pedagogy.md) §2 (and its Domain Adapter table) so context settles before problem-solving:
     1. *Orient:* Plain meaning in concrete context + prerequisite objects shown concretely on paper with real values before formal symbols (`[[concept-id]]` wikilinks provide optional deeper background, never mandatory mid-sentence jumps).
     2. *Work:* One concrete problem traced in flowing prose through **2–3 realistic roadblocks**, flagging why each roadblock happens and repairing it immediately with exact intermediate values.
     3. *Generalize:* General rules, `$...$` / `$$...$$` notation, or runnable framework API contracts (direct framework idioms/code on coding-framework maps; domain-canonical theory first on conceptual maps) + a concrete contrasting boundary/failure case.
     4. *Transfer:* Two varied fresh contexts (near + far) exercising the can-do targets + one look-alike non-case pointing to `[[related]]`.
   - **Title economy & zero-HTML GFM layout ([references/lesson-pedagogy.md](references/lesson-pedagogy.md) §3–§5):**
     - Emit zero raw HTML/CSS/SVG/JS; start directly with Section 1's `##` heading.
     - Scale content `##` count (`2–5`) to body word count per `cmap.py context` (`≥ 220` words and `≥ 2` full prose paragraphs per section; compress stages cleanly on 2- or 3-section short cards).
     - Keep every heading `≤ 8` words with one idea—no `: ` or ` — ` stacked double titles, no bare card-title echo, `< 60%` stem overlap across titles, no standalone bold-only pseudo-headings, and `≤ 5` visual titles (`##`, `###`, callouts, titled widgets) per 1,000 words (floor `3`).
     - Keep callouts optional and sparse (`0–2`, max `3` on comprehensive composites/operations, `≥ 40` words each). Deliver every requested `lesson_tags` element (`diagram`, `stepper`, and strictly opt-in `quiz` / `> [!SOLUTION]` via `::widget[<id>]` + `"widgets"`).
     - End with mandatory `## References` showing verified primary sources with full visible URLs (or neutral **keywords to look up** without naming any search engine) and inline `#references` anchors.
   - **Plan-first gate & safe write:** Before drafting prose, emit a short plan (1–3 can-do targets, `##` headings with `~word` targets, 2–3 roadblocks, contrast/boundary case, look-alike non-case) and verify it via `python3 <skill-dir>/scripts/cmap.py lint <domain>-concept-map --card <card-id> --plan --stdin --strict`. After drafting, optionally pre-check via `python3 <skill-dir>/scripts/cmap.py lint <domain>-concept-map --card <card-id> --lesson-file <md> [--widgets-file <json>] --strict`, then commit via `python3 <skill-dir>/scripts/cmap.py write <domain>-concept-map <card-id> --lesson-file <md> [--widgets-file <json>] --strict` (`write` validates before touching disk, treats length-only warnings as `REVIEW:` without blocking `--strict`, sets `status: "generated"` only on pass, protects `status: "edited"`, and preserves exact 15(+1)-key order). Inspect layout with `cmap.py outline <domain>-concept-map <card-id>`.
3. **Create missing prerequisite cards & recurse:**
   - For each `prereq_id` in `prerequisites`:
     - If `concepts/<prereq_id>.json` does not exist, scaffold it cleanly via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <prereq_id> --out-of-scope ...` in the **same flat `concepts/` directory** with `in_scope: false`, `status: "skeleton"`, its natural kebab-case `domain`, a concise disambiguating `description` (≤20 words), `role`, `depth_tier`, `tags`, `lesson_tags` (inheriting `"interactive-quiz"` iff the current card/map uses it), its own direct `prerequisites`, `composed_of`, `related`, `foundational` (`true` iff `prerequisites` is `[]`), and `lesson: ""`.
     - If `prereq_id` is not in `visited` and within the requested `depth` limit, recurse into `concepts/<prereq_id>.json` until hitting `foundational: true`.

### Step 3: Sync Index & Verify

1. Run `python3 <skill-dir>/scripts/cmap.py sync <domain>-concept-map` to keep `terms.txt` (and `syntheses.txt` if present) sorted A–Z and every card in exact 15(+1)-key order.
2. Run `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map --strict` (or `--card <id>` for single-card updates) and resolve all errors and warnings before finishing: schema keys, enums, `::widget[<id>]` sync, opt-in quiz compliance, banned boilerplate headings, title density/length/overlap limits, section word & paragraph floors, word budgets, and mandatory `## References`.

Reply with a concise completion summary: cards populated, new `in_scope: false` prerequisite cards created, foundational stop-cards reached, and a link to `terms.txt`.

---

## Mode C: Create Standalone Synthesis Card (Opt-In Only)

Use this mode **only** when the user explicitly asks to synthesize two or more concepts (for example, `multiplication + addition`, or `action-masking + categorical-distribution`) to study their direct interaction, precedence/composition laws, or combined workflow. Never auto-generate synthesis cards during Mode A, and never merge or force unrelated concepts.

1. **Verify interaction merit:** Confirm the combined concepts produce a concrete interaction, algebraic/operational rule, or joint workflow that neither card teaches alone. If no genuine interaction exists, decline to merge them and explain why.
2. **Isolate at the root (`syntheses/`):** Scaffold via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <synthesis-id> --synthesis --composed-of <id1,id2,...> ...`, which writes `<domain>-concept-map/syntheses/<synthesis-id>.json`, enforces `"synthesis"` in `tags`, sets `role: "composite"` and `foundational: false`, copies all `composed_of` entries into `prerequisites`, and updates `<domain>-concept-map/syntheses.txt`.
3. **Preserve root-only isolation:** Never add a synthesis `id` to `concepts/`, `terms.txt`, or any regular concept card's `prerequisites` or `composed_of`. All constituent concepts trail behind the synthesis card inside `concepts/`.
4. **Optional lesson population:** If the user also asks to populate the synthesis lesson, follow Mode B (including on-paper grounding of every constituent concept) and write via `cmap.py write <domain>-concept-map <synthesis-id> --synthesis ...`, then verify with `cmap.py validate <domain>-concept-map`.
