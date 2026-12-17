---
name: concept-map
description: Generate a scoped concept map of JSON terminology cards and a flat terms list for any topic, or recursively populate full Markdown lessons and missing prerequisite cards for an existing map. Use when mapping a subject's foundational terms, direct prerequisites, and composite concepts for study or GUI ingestion, or when expanding cards into full tutorials.
---

Generate and expand self-contained concept maps of language-agnostic JSON cards for real-time GUI study and LLM lesson generation.

Read [references/schema.json](references/schema.json) before executing any mode; follow its exact 15-key order, types, enums, `synthesis_contract`, and `lesson_contract`.

Use the bundled zero-dependency CLI [scripts/cmap.py](scripts/cmap.py) (`python3 <skill-dir>/scripts/cmap.py <cmd>`) for deterministic scaffolding, `terms.txt`/`syntheses.txt` syncing, compact Mode B context packs, safe lesson writes, and validation—never hand-write ad-hoc repair scripts or spend tokens rewriting `terms.txt` manually.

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

### Step 3: Emit Concept Map (One-Shot)

Immediately write `<domain>-concept-map/` with two outputs:

1. `<domain>-concept-map/terms.txt`: Plain list of every generated concept `id`, one per line, sorted alphabetically, with zero metadata, headings, or links.
2. `<domain>-concept-map/concepts/<id>.json`: One valid JSON file per concept inside the scoped topic. Keep direct out-of-scope base prerequisites (such as `addition` inside `linear-algebra`) listed in `prerequisites` on the relevant cards without generating extra card files or `terms.txt` entries during Mode A (Mode B creates them on demand).

On every `.json` card (in exact schema key order):
- Populate `id`, `title`, `domain`, `description`, `role`, `depth_tier`, `in_scope: true`, `foundational` (`true` iff `prerequisites` is `[]`), `status: "skeleton"`, `tags`, `lesson_tags`, `prerequisites`, `composed_of`, and `related`.
- Emit `lesson: ""` strictly empty.
- Include each card's complete direct prerequisites and immediate conceptual neighbors so opening a single card supports direct tree/graph navigation without hidden jumps.

### Mode A Verification

Run `python3 <skill-dir>/scripts/cmap.py sync <domain>-concept-map` and `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map`, and confirm every condition passes:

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

Run `python3 <skill-dir>/scripts/cmap.py context <domain>-concept-map <card-id>` to fetch the target card metadata, exact word budget, unmaterialized prerequisites, and compact neighbor descriptions without reading full multi-kilobyte neighbor `lesson` files. Read [references/lesson-pedagogy.md](references/lesson-pedagogy.md) for prose depth, heading progression, and widget rules. Use `python3 <skill-dir>/scripts/cmap.py queue <domain>-concept-map --target <card-id>` when planning multi-card prerequisite expansion.

### Step 2: Populate Target Lesson & Recurse Backward

Maintain a `visited` set of card IDs to guarantee termination and prevent cycles. Default to full backward recursion until `foundational: true` (`prerequisites: []`); if the caller passes an explicit hop limit (such as `depth: 1`), stop creating/populating beyond that hop count.

For the current card:

1. **Protect user edits:** If `status` is `"edited"`, do not overwrite `lesson` unless the user explicitly asks to regenerate it. If `status` is `"generated"`, skip regenerating `lesson` and continue inspecting its `prerequisites`.
2. **Generate `lesson` (when `status` is `"skeleton"`):**
   - Anchor strictly to `title`, `domain`, and `description` so the lesson never drifts into homonyms or unrelated domains.
   - Calibrate body-prose length, section count, and widget budget to the card's `role`, `depth_tier`, and `foundational` flag using the matrix and progressive 4-section narrative-arc template in [references/lesson-pedagogy.md](references/lesson-pedagogy.md).
   - Deliver every element requested in `lesson_tags` (`mental-model`, `worked-example`, `visual-diagram`, `math-formula`, `code-snippet`, `comparison`, `invariants`, and opt-in `interactive-quiz`).
   - Write deep, textbook-grade GitHub-Flavored Markdown directly into `lesson` with **zero raw HTML/CSS/SVG/JS**:
     - **Narrative heading flow & concept-specific headings:** Start directly with Section 1's `##` heading—never emit an unheaded intro repeating `description`, an H1 `#` heading, or a standalone 1-sentence stub under a `##` heading. Organize each lesson into **4 progressive `##` content sections** (3 on short `foundational`/`primer` `primitive` cards; up to 5 on `comprehensive` `operation`/`composite` cards, plus mandatory bottom `## References`). Author unique, concept-specific `##` headings for every content section—never stamp verbatim boilerplate labels (`## Motivation & Core Mental Model`, `## Structure, Parts & Formal Model`, `## Step-by-Step Mechanism & Worked Derivation`, `## Invariants, Failure Modes & Trade-Offs`) across cards. Write **2–4 full paragraphs (~70–130 words each, ~300–650 words/section)** per major section, integrate each section's opening claim into paragraph 1, use `###` subheadings only inside ≥350-word sections, and treat lists, tables, and widgets as supplements to prose.
     - **Independent scope (theory vs. coding-framework maps):** Write each card independently and self-contained with minimal or optional cross-references to user-specific project requirements. On theory maps, teach the general, domain-canonical concept completely first and isolate any user-project specifics into an optional subsection or `> [!SOURCE]` / `> [!NOTE]` callout. On coding-framework or library maps (such as `dear-imgui` or `tensorflow-1`), teach the framework's own API, execution lifecycle, idioms, and runnable code examples directly.
     - **Second-half depth rigor:** Never trail off into vague bullet summaries or bare tables. Include concrete by-hand derivations inside `> [!WALKTHROUGH] <Title>` callouts showing exact inputs, explicit intermediate values, and at least one concrete failure or near-miss trace in Section 4 proving an invariant violation with exact numbers/states, plus prose-first trade-offs. Include `> [!SOLUTION]` hand-checks or `quiz` widgets **only** when `"interactive-quiz"` is in `lesson_tags` (or explicitly requested).
     - Use GFM alert callouts (`> [!WALKTHROUGH]`, `> [!NOTE]`, `> [!TIP]`, `> [!WARNING]`, `> [!SOURCE]`, and opt-in `> [!SOLUTION]`) with descriptive header titles. Never indent walkthrough prose by 4 spaces.
     - Use inline LaTeX `$...$` and display LaTeX `$$...$$` for math.
     - Embed declarative visual or interactive blocks on their own line via `::widget[<id>]` backed by an optional 16th JSON key `"widgets": { "<id>": { ... } }` (following `lesson_contract.widget_types` in [references/schema.json](references/schema.json) and Section 5 of [references/lesson-pedagogy.md](references/lesson-pedagogy.md)):
       - `diagram`: static topology/layout (`3–8` nodes, `2–4` word titles, `≤2` accent tones) or inline ```` ```mermaid ```` flowchart blocks. Skip for atomic primitives.
       - `stepper`: `4–7` steps (`mode: "cells"`, `"trace"`, or `"graph"`) with short descriptive milestone `label`s (never generic `"Step 2"`), 1–2 sentence causal delta `note`s referencing exact values, and `1–2` focal highlights per step.
       - `quiz` (opt-in only — emit **only** when `"interactive-quiz"` is in `lesson_tags` or explicitly requested): `2` questions (`primer`/low-interactivity) or `3–4` questions (`working`/`comprehensive` `operation`/`composite`), with 4 options within `±25%` word length, misconception-based distractors, per-option `explain`, and varied `answer` indices.
     - **On-paper concrete grounding & `[[wikilinks]]`:** Reference prerequisite, component, and related cards inline using `[[concept-id]]` or `[[concept-id|Label]]` for deeper background rather than digressing into full prerequisite tutorials, **but** never force the reader to infer prerequisite objects abstractly or click away mid-explanation. Explicitly put every prerequisite object, slice, index, or API handle on paper with concrete values and plain labels before operating on it (for example, show an actual $2\times 2$ matrix and point out its horizontal rows and vertical columns by exact numbers before multiplying).
     - **Bottom References (`## References` — Mandatory):** End every lesson with a `## References` section listing researched, verified primary sources with full URLs displayed visibly (never hidden behind masked anchor text). Link inline body citations to `#references` instead of opening external URLs mid-sentence. When a stable URL cannot be verified, provide neutral **keywords to look up** without naming any search engine.
   - Write the updated lesson/widgets safely using `python3 <skill-dir>/scripts/cmap.py write <domain>-concept-map <card-id> --lesson-file <md> [--widgets-file <json>]` (which sets `status: "generated"`, protects `status: "edited"`, enforces exact 15(+1)-key order, and validates immediately).
3. **Create missing prerequisite cards & recurse:**
   - For each `prereq_id` in `prerequisites`:
     - If `concepts/<prereq_id>.json` does not exist, scaffold it cleanly via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <prereq_id> --out-of-scope ...` in the **same flat `concepts/` directory** with `in_scope: false`, `status: "skeleton"`, its natural kebab-case `domain`, a concise disambiguating `description` (≤20 words), `role`, `depth_tier`, `tags`, `lesson_tags` (inheriting `"interactive-quiz"` iff the current card/map uses it), its own direct `prerequisites`, `composed_of`, `related`, `foundational` (`true` iff `prerequisites` is `[]`), and `lesson: ""`.
     - If `prereq_id` is not in `visited` and within the requested `depth` limit, recurse into `concepts/<prereq_id>.json` until hitting `foundational: true`.

### Step 3: Sync Index & Verify

1. Run `python3 <skill-dir>/scripts/cmap.py sync <domain>-concept-map` to keep `terms.txt` (and `syntheses.txt` if present) sorted A–Z and every card in exact 15(+1)-key order.
2. Run `python3 <skill-dir>/scripts/cmap.py validate <domain>-concept-map --strict` (or `--card <id>` for single-card updates) and resolve all errors and warnings before finishing: schema keys, enums, `::widget[<id>]` sync, opt-in quiz compliance, banned boilerplate `##` headings, word budgets, required callouts (`> [!WALKTHROUGH]`, `> [!WARNING]`), paragraph density, and mandatory `## References`.

Reply with a concise completion summary: cards populated, new `in_scope: false` prerequisite cards created, foundational stop-cards reached, and a link to `terms.txt`.

---

## Mode C: Create Standalone Synthesis Card (Opt-In Only)

Use this mode **only** when the user explicitly asks to synthesize two or more concepts (for example, `multiplication + addition`, or `action-masking + categorical-distribution`) to study their direct interaction, precedence/composition laws, or combined workflow. Never auto-generate synthesis cards during Mode A, and never merge or force unrelated concepts.

1. **Verify interaction merit:** Confirm the combined concepts produce a concrete interaction, algebraic/operational rule, or joint workflow that neither card teaches alone. If no genuine interaction exists, decline to merge them and explain why.
2. **Isolate at the root (`syntheses/`):** Scaffold via `python3 <skill-dir>/scripts/cmap.py scaffold <domain>-concept-map <synthesis-id> --synthesis --composed-of <id1,id2,...> ...`, which writes `<domain>-concept-map/syntheses/<synthesis-id>.json`, enforces `"synthesis"` in `tags`, sets `role: "composite"` and `foundational: false`, copies all `composed_of` entries into `prerequisites`, and updates `<domain>-concept-map/syntheses.txt`.
3. **Preserve root-only isolation:** Never add a synthesis `id` to `concepts/`, `terms.txt`, or any regular concept card's `prerequisites` or `composed_of`. All constituent concepts trail behind the synthesis card inside `concepts/`.
4. **Optional lesson population:** If the user also asks to populate the synthesis lesson, follow Mode B (including on-paper grounding of every constituent concept) and write via `cmap.py write <domain>-concept-map <synthesis-id> --synthesis ...`, then verify with `cmap.py validate <domain>-concept-map`.
