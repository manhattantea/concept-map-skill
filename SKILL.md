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
3. **Interactive questions / quizzes:** Ask whether the user wants interactive questions and quizzes (`quiz` widgets and `> [!SOLUTION]` hand-check prompts) included when lessons are generated (`yes` or `no`). When `yes`, include `"interactive-quiz"` in `lesson_tags` on emitted cards; when `no`, omit `"interactive-quiz"`.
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
2. **Wave 1 — Flat parallel single-shot drafting:** generate prompts with `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id> --mode draft` and fan out all independent cards in one flat parallel batch using a fast or medium-effort writer model (reserve high-reasoning models for complex Wave-2 repairs). Each writer writes once (`write_file`) with zero `lint --plan` ceremony, zero exemplar `read_file` turns, and zero per-card shell lint loops.
3. **Deterministic clean, validate & commit (`batch-write`):** run `python3 <skill-dir>/scripts/cmap.py batch-write <domain>-concept-map --dir <drafts-dir> --strict --json` (or `--manifest <json>`). In one process, `batch-write` automatically strips em/en dashes, unquotes plain prose number backticks, removes filler widget lead-ins, splits >75-word paragraphs at sentence boundaries, commits every passing card, and outputs a JSON triage list of only the failing cards.
4. **Wave 2 — Targeted `edit_file` repair (failures only):** for each failing card, build a surgical repair prompt with `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id> --mode repair --errors-file <err.txt>` and instruct the repair worker to apply 1–2 targeted `edit_file` patches (never full `write_file` rewrites), then re-run `batch-write --strict`.

**Single-card delegation (1–2 cards):** run `python3 <skill-dir>/scripts/cmap.py brief <domain>-concept-map <card-id>` and pass its output as the prompt to a fresh writer subagent. Read [references/lesson-pedagogy.md](references/lesson-pedagogy.md) only when authoring inline without `brief`.

### Step 2: Populate Target Lesson & Recurse Backward

Maintain a `visited` set of card IDs to guarantee termination and prevent cycles. Default to full backward recursion until `foundational: true` (`prerequisites: []`); if the caller passes an explicit hop limit (such as `depth: 1`), stop creating/populating beyond that hop count.

For the current card:

1. **Protect user edits:** If `status` is `"edited"`, do not overwrite `lesson` unless the user explicitly asks to regenerate it. If `status` is `"generated"`, skip regenerating `lesson` and continue inspecting its `prerequisites`.
2. **Generate `lesson` (when `status` is `"skeleton"`, or explicitly upgrading):**
   - **Pre-flight targets:** Anchor strictly to `title`, `domain`, and `description`, define 1–3 internal checkable **can-do targets**, and pitch out-of-scope prerequisites to the parent map's abstraction layer ([references/lesson-pedagogy.md](references/lesson-pedagogy.md) §1).
   - **Term ledger (define before use):** Before drafting, list only the terms already defined in `DEFINED PRIOR TERMS` (plus this card's own title) as safe bare vocabulary. Every other technical term—especially another in-map card that is related, sibling, or out-of-scope—must be given a plain-language gloss in the same sentence as its first use (`X is ...`, `X (gloss)`, `X—gloss`, `X: gloss`, or `call ... X`) or avoided entirely. A `[[wikilink]]` is navigation, not a definition. Add any genuinely required concept to `prerequisites` rather than assuming it.
   - **Situated definition-first 4-stage expository arc (*Orient → Work → Generalize → Transfer & Retention*, with dynamic selection and opt-in `"failure-driven"` progression):** Follow [references/lesson-pedagogy.md](references/lesson-pedagogy.md) §2 (apply only techniques that naturally fit the card's `role`, `depth_tier`, `foundational` status, and `lesson_tags`—never force reverse-engineering, construction, or convention-vs-necessity splits onto low-effort atomic primitives where they do not apply):
     1. *Orient — Situate, Define & Cast:* Open sentence 1 with a plain-language definition naming what the concept is, where it lives in the real world, and what it answers. Ground any scale or resource constraint with real numbers (never unexplained arbitrary caps), show the concept on its **native practitioner surface** (hex/address view, bit array, minimal code/command, or numeric table) with explicit step granularity (e.g., byte-addressed `+1` = `8` bits) and a replicable operation without invented side props or substitute analogies, name the local ingredients (and the component **seam/interface** on `composite` / Mode C cards), and declare one **minimal running cast** stripped of unrelated cross-domain baggage. Stop there—do not start half a worked example inside Orient.
     2. *Work:* Open independently as a self-contained section (never a mid-thought continuation like *"Now insert the remaining..."*). Reuse the running cast in single-delta flowing prose with exact intermediate values, refuting any named intuitive misconception and repairing **2–3 high-yield edge cases** (prioritizing silent wrong-but-plausible traps) immediately. On `"failure-driven"` cards, own the complete `reasonable attempt → real-scale failure → minimal patch` arc across 1–2 standalone Work sections, stating naturally in prose why each piece exists and what breaks without it (no `Stage N — ...` headings, no repeated `*Why needed:*` or `**Term** — ...` bullet dumps). On `"comparison"`-tagged `operation`/`composite`/Mode C cards, solve the same running-cast input two ways with a 2-line crossover rule.
     3. *Generalize:* General rules, `$...$` / `$$...$$` notation, or runnable framework API contracts (direct framework idioms/code on coding-framework maps; domain-canonical theory first on conceptual maps). Earn every display formula or bound via a 2–4 step bridge from the running cast plus a compact `Symbol | Meaning | Value in running cast` table for multi-variable formulas, distinguish arbitrary **conventions** from **forced necessities** where applicable, include a *Bianshi* minimal variation pair (surface change holding invariant + single-condition boundary failure), and note the observable diagnostic failure symptom where applicable.
     4. *Transfer & Retention:* Two varied fresh contexts dynamically chosen from **Forward**, **Debug**, **Invert**, and **Construct-from-spec** (at least one applicable non-forward archetype on `working`/`comprehensive` non-primitives, interleaving 1 prerequisite when `len(prerequisites) >= 2`) + one sharpened look-alike non-case pointing to `[[related]]` + a short full-sentence causal takeaway paragraph (no condensed `A → B → C` arrow chains) and a 3-part checkable self-verification rubric in plain bullets.
     - **Plain, direct prose:** each paragraph must state a definition, advance a worked step or failure repair, give a rule/boundary, or exercise application; no grab-bag survey sections or paragraphs that could belong unchanged to another card.
   - **Reading ergonomics, scannability & zero-HTML GFM layout ([references/lesson-pedagogy.md](references/lesson-pedagogy.md) §3-§5):**
     - Emit zero raw HTML/CSS/SVG/JS; start directly with Section 1's `##` heading.
     - **Zero em dashes or en dashes** anywhere in lesson prose or widgets; use periods (starting a fresh sentence), commas, colons, or parentheses instead.
     - **Inline backtick restraint:** Reserve inline backticks strictly for code identifiers, expressions, commands, literals, and hex addresses (`0x0100`, `"safe1"`, `f.seek(...)`); write plain prose numbers and units (8, 50 GB, 1%, 40x) as normal text.
     - **Short, scannable paragraphs (`<= 75` words hard lint cap; target `1-3` sentences, one idea per paragraph):** Break cleanly onto a new paragraph after `.` when shifting to the next fact, step, or consequence. Front-load each paragraph's verdict (inverted pyramid), highlight 1-2 load-bearing phrases in bold, and use bulleted lists with bold lead-ins for 3+ parallel items instead of dense prose bricks.
     - Scale content `##` count (`2-5`) to body word count per `cmap.py context` (`>= 140` words and `>= 2` prose paragraphs per section; compress stages cleanly on 2- or 3-section short cards).
     - Keep every heading `<= 8` words with one concrete, information-bearing idea (no `: ` or ` -- ` double titles, no bare card-title echo, `< 60%` stem overlap across titles, no standalone bold-only pseudo-headings, and `<= 6` visual titles per 1,000 words, floor `4`).
     - Keep callouts optional and sparse (`0-2`, max `3` on comprehensive composites/operations, `>= 40` words each). Deliver every requested `lesson_tags` element (`diagram`, `stepper`, and strictly opt-in `quiz` / `> [!SOLUTION]` via `::widget[<id>]` + `"widgets"`). For `stepper` widgets, use a plain 3-5 word task title, short 2-4 word action step `label`s (for named Next/Prev buttons), an optional 1-line `expr` operation strip, `<= 35`-word causal `note`s, and zero filler `"Step through ... below."` lead-in sentences.
     - End with mandatory `## References` showing verified primary sources with full visible URLs, canonical textbook chapters (e.g., *Author (Year). Title, Chapter X, Section Y*, reinterpreting the teaching without copying verbatim), or neutral **keywords to look up** without naming any search engine, with inline `#references` anchors.
   - **Auto-cleaning safe write & optional plan check:** Mechanical ergonomics rules (`dash-punctuation`, `backtick-noise`, `widget-filler-leadin`, and `long-paragraph` splitting) are auto-cleaned deterministically in code by `cmap.py clean`, `cmap.py write`, and `cmap.py batch-write` (pass `--no-clean` to disable). For single-card or retry authoring, you may optionally pre-check a plan (`- ## <Heading> (~<words>w)` lines) via `python3 <skill-dir>/scripts/cmap.py lint <domain>-concept-map --card <card-id> --plan --stdin --strict`. Commit single lessons via `python3 <skill-dir>/scripts/cmap.py write <domain>-concept-map <card-id> --lesson-file <md> [--widgets-file <json>] --strict` (`write` auto-cleans, validates before touching disk, treats length-only warnings as `REVIEW:` without blocking `--strict`, sets `status: "generated"` only on pass, protects `status: "edited"`, and preserves exact 15(+1)-key order). When `write` flags a remaining structural or term error, patch ONLY the failing lines via `edit_file` rather than rewriting the full file. Inspect layout with `cmap.py outline <domain>-concept-map <card-id>`.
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
