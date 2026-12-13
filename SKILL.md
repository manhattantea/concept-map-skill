---
name: concept-map
description: Generate a scoped concept map of JSON terminology cards and a flat terms list for any topic, or recursively populate full Markdown lessons and missing prerequisite cards for an existing map. Use when mapping a subject's foundational terms, direct prerequisites, and composite concepts for study or GUI ingestion, or when expanding cards into full tutorials.
---

Generate and expand self-contained concept maps of language-agnostic JSON cards for real-time GUI study and LLM lesson generation.

Read [references/schema.json](references/schema.json) before executing either mode; follow its exact 15-key order, types, enums, and `lesson_contract`.

Choose the mode matching the user's request:
- **Mode A (Generate Concept Map Skeleton):** Default when asked to map a new topic or sub-area.
- **Mode B (Populate Lesson & Recurse Prerequisites):** When asked to write/fill a lesson for an existing card or recursively expand its prerequisite chain.

---

## Mode A: Generate Concept Map Skeleton

Every emitted skeleton card carries fixed, GUI-ready JSON keys with a concise disambiguating `description`, topic `tags`, pedagogy `lesson_tags`, and populated graph links while keeping `lesson: ""` empty for deferred or real-time GUI generation.

### Step 1: Scope and Depth Questionnaire

Ask only what the user has not already specified, in a single compact round:

1. **Depth tier:** Offer `primer`, `working`, or `comprehensive` (see [references/schema.json](references/schema.json)), with `primer` as the recommended default if the user is unsure.
2. **Sub-areas (for broad or multi-branch topics):** Present 3 to 6 high-level, plain-English branches with a brief 3-to-6-word gloss for each (avoid obscure sub-jargon). Always include a predefined fallback option: **"Not sure — cover the core fundamentals for me."** When the user picks this option, automatically select the canonical foundational branches for the topic without further scoping questions.
3. Lock one kebab-case `domain` slug naming the explored topic (for example, `linear-algebra` or `rocket-propulsion`). Keep all initially generated cards strictly inside this domain.

Done when `depth_tier`, scope (explicit branches or auto-selected core fundamentals), and `domain` are settled. Once settled, proceed straight through Steps 2 and 3 in one shot with no further pauses.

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
- `lesson_tags`: 1 or more directives from the 7-value enum (`mental-model`, `worked-example`, `visual-diagram`, `math-formula`, `code-snippet`, `comparison`, `invariants`) telling the downstream lesson generator what instructional elements to include.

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

Before finishing, verify every condition across the emitted folder:

- Every file in `concepts/` is valid JSON with all 15 schema keys in exact order and matching types.
- Every card has a concise disambiguating `description` (≤20 words), `in_scope: true`, `status: "skeleton"`, and `lesson: ""`.
- `foundational` is `true` if and only if `prerequisites` is `[]`.
- Every `tags` list has 2–5 kebab-case strings, and every `lesson_tags` entry belongs to the schema enum.
- Every item in `composed_of` appears in `prerequisites` on the same card.
- Every `id` in `terms.txt` matches a `concepts/<id>.json` file 1:1 sorted A–Z with no duplicates or missing files.
- No out-of-scope domain cards, historical trivia, pitfalls, or lesson prose appear anywhere in the output.

Reply with a brief completion notice only: the output folder path, the total number of generated cards, and a link to `terms.txt`. Omit long term tables or full skeleton summaries.

---

## Mode B: Populate Card Lesson & Recurse Prerequisites

Use this mode when asked to generate or fill out the full lesson for an existing card (for example, `concepts/b-tree-index.json`) and recursively build out its prerequisite chain down to bare foundational cards.

### Step 1: Load Card & Prior Map Context

Read the target card JSON, [references/schema.json](references/schema.json), `terms.txt`, and any already-existing neighbor cards listed in `prerequisites`, `composed_of`, and `related` so terminology, scope boundaries, and cross-links match the existing map.

### Step 2: Populate Target Lesson & Recurse Backward

Maintain a `visited` set of card IDs to guarantee termination and prevent cycles. Default to full backward recursion until `foundational: true` (`prerequisites: []`); if the caller passes an explicit hop limit (such as `depth: 1`), stop creating/populating beyond that hop count.

For the current card:

1. **Protect user edits:** If `status` is `"edited"`, do not overwrite `lesson` unless the user explicitly asks to regenerate it. If `status` is `"generated"`, skip regenerating `lesson` and continue inspecting its `prerequisites`.
2. **Generate `lesson` (when `status` is `"skeleton"`):**
   - Anchor strictly to `title`, `domain`, and `description` so the lesson never drifts into homonyms or unrelated domains.
   - Deliver every element requested in `lesson_tags` (`mental-model`, `worked-example`, `visual-diagram`, `math-formula`, `code-snippet`, `comparison`, `invariants`).
   - Write clean GitHub-Flavored Markdown directly into `lesson`:
     - Inline LaTeX `$...$` and display LaTeX `$$...$$` for math.
     - Fenced ```` ```mermaid ```` blocks for diagrams and flowcharts.
     - `[[concept-id]]` wikilinks whenever referencing a prerequisite, component, or related card so the GUI can navigate backward or sideways directly to `concepts/<concept-id>.json`.
   - Rely on `[[concept-id]]` links rather than re-teaching prerequisites from scratch inside this card.
   - Set `status: "generated"` and preserve the exact 15-key JSON order.
3. **Create missing prerequisite cards & recurse:**
   - For each `prereq_id` in `prerequisites`:
     - If `concepts/<prereq_id>.json` does not exist, create it in the **same flat `concepts/` directory** with `in_scope: false`, `status: "skeleton"`, its natural kebab-case `domain`, a concise disambiguating `description` (≤20 words), `role`, `depth_tier`, `tags`, `lesson_tags`, its own direct `prerequisites` (applying the same By-Hand Trace Test and Abstraction-Layer Ceiling), `composed_of`, `related`, `foundational` (`true` iff `prerequisites` is `[]`), and `lesson: ""`.
     - If `prereq_id` is not in `visited` and within the requested `depth` limit, recurse into `concepts/<prereq_id>.json` until hitting `foundational: true`.

### Step 3: Sync Index & Verify

1. Rewrite `<domain>-concept-map/terms.txt` so it contains every `id` present in `concepts/<id>.json` (both `in_scope: true` and newly created `in_scope: false` cards), sorted alphabetically with zero duplicates.
2. Verify every created or modified card is valid JSON with all 15 keys in exact order, consistent `foundational` flags, valid enums, and non-empty `lesson` on every `status: "generated"` card.

Reply with a concise completion summary: cards populated, new `in_scope: false` prerequisite cards created, foundational stop-cards reached, and a link to `terms.txt`.
