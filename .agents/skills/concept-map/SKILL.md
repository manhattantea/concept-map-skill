---
name: concept-map
description: Generate a scoped concept map of YAML terminology cards and a flat terms list for any topic. Use when mapping a subject's foundational terms, direct prerequisites, and composite concepts for later study or UI ingestion.
---

Generate a self-contained terminology and conceptual-link folder for any topic. Every output card carries fixed, UI-ready YAML keys with populated structural links and empty prose slots so explanations stay deferred to later queries or live manual editing.

Read [references/schema.yaml](references/schema.yaml) before auditing the skeleton and emitting files; follow its exact keys, types, role enum, and depth tiers.

## Step 1: Scope and Depth Questionnaire

Ask only what the user has not already specified, in a single compact round:

1. **Depth tier:** Offer `primer`, `working`, or `comprehensive` (see [references/schema.yaml](references/schema.yaml)), with `primer` as the recommended default if the user is unsure.
2. **Sub-areas (for broad or multi-branch topics):** Present 3 to 6 high-level, plain-English branches with a brief 3-to-6-word gloss for each (avoid obscure sub-jargon such as "imposter cards"). Always include a predefined fallback option: **"Not sure — cover the core fundamentals for me."** When the user picks this option, automatically select the canonical foundational branches for the topic without further scoping questions.
3. Lock one kebab-case `domain` slug naming the explored topic (for example, `linear-algebra` or `rocket-propulsion`). Keep all generated cards strictly inside this domain.

Done when `depth_tier`, scope (explicit branches or auto-selected core fundamentals), and `domain` are settled. Once settled, proceed straight through Steps 2 and 3 in one shot with no further pauses.

## Step 2: Internal Skeleton Audit

Perform this audit silently in your working plan. Do not print the skeleton or pause for user approval.

Draft the full candidate concept list covering every applicable conceptual bucket from [references/schema.yaml](references/schema.yaml): `primitive`, `operation`, `composite`, `property`, `representation`, and `constraint`.

Audit every candidate concept against all four checks before writing files:

1. **By-Hand Trace Test:** Trace performing, computing, or verifying the concept on paper. Put every object and operation actively touched during that trace into `prerequisites` (including direct base operations such as `addition` and `multiplication` for `matrix-multiplication`, or `string`, `function`, and `syntax` for `printing`).
2. **Composition Closure:** Copy every slug listed in `composed_of` into `prerequisites` on the same card so no reasoning gap remains.
3. **Abstraction-Layer Ceiling:** Stop prerequisites at the conceptual layer of the scoped topic. Exclude hidden execution or foundational machinery (such as `compiler` and `linker` for `printing`, or Peano axioms for linear algebra) unless explicitly scoped in.
4. **Conceptual-Only Filter:** Retain only functional concepts inside the scoped topic. Keep eponymous technical names strictly as terms; exclude biographies, dates, history, etymology, pitfalls, common mistakes, exercises, and cross-field analogies (such as physics links inside a linear algebra map).

Done when every candidate passes all four checks.

## Step 3: Emit Concept Map (One-Shot)

Immediately write `<domain>-concept-map/` with two outputs:

1. `<domain>-concept-map/terms.txt`: Plain list of every generated concept `id`, one per line, sorted alphabetically, with zero metadata, headings, or links.
2. `<domain>-concept-map/concepts/<id>.yaml`: One pure YAML file per concept inside the scoped topic. Keep direct out-of-scope base prerequisites (such as `addition` inside `linear-algebra`) listed in `prerequisites` on the relevant cards without generating extra card files or `terms.txt` entries for them.

On every `.yaml` card:
- Populate only `id`, `title`, `domain`, `role`, `depth_tier`, `prerequisites`, `composed_of`, and `related`.
- Emit all four content slots strictly empty: `definition: ""`, `mechanics: ""`, `rules: []`, `notes: ""`.
- Include each card's complete direct prerequisites and immediate conceptual neighbors so opening a single card supports direct tree/graph navigation without hidden jumps.

## Verification

Before finishing, verify every condition across the emitted folder:

- Every file in `concepts/` is valid YAML with all 12 schema keys in exact order and matching types.
- All four content slots (`definition`, `mechanics`, `rules`, `notes`) are empty on every card.
- Every item in `composed_of` appears in `prerequisites` on the same card.
- Every `id` in `terms.txt` matches a `concepts/<id>.yaml` file 1:1 with no duplicates or missing files.
- No out-of-scope domain cards, historical trivia, pitfalls, or prose explanations appear anywhere in the output.

Reply with a brief completion notice only: the output folder path, the total number of generated cards, and a link to `terms.txt`. Omit long term tables or full skeleton summaries.
