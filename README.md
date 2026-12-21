# concept-map

An [Agent Skill](https://skills.sh/) that generates language-agnostic JSON concept maps for any subject and recursively expands individual cards into editorial Markdown lessons with callouts, LaTeX math, declarative diagrams, interactive step-by-step walkthroughs, quizzes, and clickable prerequisite links.

Each generated skeleton card carries a concise disambiguating `description`, topic `tags`, pedagogy `lesson_tags`, lifecycle metadata (`in_scope`, `foundational`, `status`), and complete structural links (`prerequisites`, `composed_of`, `related`), while leaving `lesson: ""` empty for deferred study or real-time GUI generation.

## Installation

Because `SKILL.md` sits at the repository root, this repo installs directly as a standalone skill.

### Using the Skills CLI (recommended)

Install into the current project:

```bash
npx skills add manhattantea/concept-map-skill
```

Install globally across all projects:

```bash
npx skills add manhattantea/concept-map-skill -g
```

### Manual installation

Clone the repository into your agent's skills directory (for example `~/.agents/skills/concept-map` for global use or `.agents/skills/concept-map` for a single project):

```bash
git clone https://github.com/manhattantea/concept-map-skill.git ~/.agents/skills/concept-map
```

## Usage

Invoke the skill in any compatible agent:

```text
/concept-map linear algebra
```

### Mode A: Generate Concept Map Skeleton

1. **Scope and depth:** The agent asks a single compact round of questions for any unspecified parameters:
   - `depth_tier`: `primer` (12–25 cards), `working` (25–60 cards), or `comprehensive` (60+ cards).
   - Sub-areas to include or exclude for broad topics (with a default "cover core fundamentals" option).
   - Whether to include interactive questions and quizzes (`quiz` widgets and `> [!SOLUTION]` hand-checks) when generating lessons (`yes` or `no`, persisted via `"interactive-quiz"` in `lesson_tags`).
   - Kebab-case `domain` slug (for example, `linear-algebra`).
2. **Audit and emit (`scaffold-batch`):** The agent silently audits every candidate term against the By-Hand Trace Test, Composition Closure, Abstraction-Layer Ceiling, and Conceptual-Only Filter, then emits and validates `<domain>-concept-map/` in one shot via `cmap.py scaffold-batch` from a compact TSV/JSONL spec. When the user asked about a specific problem or design goal, the completion reply also highlights a **Recommended Focus** shortlist of 5–8 highest-relevance concepts to study first.

### Mode B: Populate Lesson & Recurse Prerequisites

Ask the agent (or a GUI LLM prompt reading `references/schema.json`) to populate a card such as `concepts/b-tree-index.json`:

- Writes each card independently and self-contained (with on-paper concrete grounding of prerequisite structures, concept-specific `##` headings, and direct runnable code examples on coding-framework maps such as `dear-imgui` or `tensorflow-1`).
- Populates `lesson` with zero-HTML GitHub-Flavored Markdown following a context-agnostic definition-first 4-stage expository arc (**Orient (Define) → Work → Generalize → Transfer & Retention**, plus mandatory `## References`): states plainly what the concept is (with at most a brief literal analogy, never a story or allegory), works through concrete examples with exact intermediate steps and repaired edge cases, extracts governing rules with a contrasting boundary case, and ends with fresh application, a look-alike non-case, and a brief self-check so the reader can use and explain the concept independently.
- Enforces strict **title economy** (`2–5` content `##` sections scaled to word count, `≥ 220` words/section, `≤ 8` words/heading, no `: ` stacked double titles, `< 60%` stem overlap across titles, sparse optional callouts, and `≤ 5` visual titles per 1,000 words) plus `$...$` / `$$...$$` LaTeX, `[[concept-id]]` wikilinks, and `::widget[<id>]` markers (`diagram`, `stepper`, and opt-in `quiz`).
- Validates before writing to disk (`status: "generated"` only on pass) while protecting user `"edited"` cards.
- Creates missing prerequisite cards on the fly in the same flat `concepts/<id>.json` directory (`in_scope: false`) and recurses backward until hitting bare foundational cards (`foundational: true`, `prerequisites: []`), keeping `terms.txt` sorted A–Z.

### Mode C: Standalone Synthesis Cards (Opt-In)

Explicitly combine two or more concepts with a genuine interaction (such as `multiplication + addition`) into an isolated root card under `<domain>-concept-map/syntheses/<id>.json` (indexed in `syntheses.txt`, tagged `"synthesis"`). Regular cards in `concepts/` never depend on synthesis cards, keeping standard maps uncluttered while trailing prerequisites remain navigable.

### Bundled Zero-Dependency CLI (`scripts/cmap.py`)

Because `scripts/cmap.py` uses only the Python 3 standard library and sits inside the skill folder, it installs and travels automatically with `npx skills add` or `git clone`:

```bash
python3 scripts/cmap.py validate <domain>-concept-map [--card <id>] [--strict]
python3 scripts/cmap.py lint <domain>-concept-map --card <id> [--lesson-file lesson.md] [--strict]
python3 scripts/cmap.py outline <domain>-concept-map [<id>]
python3 scripts/cmap.py sync <domain>-concept-map
python3 scripts/cmap.py context <domain>-concept-map <card-id>
python3 scripts/cmap.py queue <domain>-concept-map [--mode skeleton|under-budget|layout|unmaterialized|all]
python3 scripts/cmap.py scaffold <domain>-concept-map <id> [--synthesis] ...
python3 scripts/cmap.py scaffold-batch <domain>-concept-map --from cards.tsv --domain <domain> --tier <tier>
python3 scripts/cmap.py extract <domain>-concept-map <id> -o lesson.md
python3 scripts/cmap.py write <domain>-concept-map <id> --lesson-file lesson.md [--strict] [--dry-run]
python3 scripts/cmap.py delete <domain>-concept-map concepts/<id>.json --lessons --dry-run
python3 scripts/cmap.py delete <domain>-concept-map <id> --cards --dry-run
```

For a rewrite, extract and edit the lesson, then use `write` to validate and replace it (`--force` is required for cards marked `edited`). `delete --lessons` removes lesson/widgets while retaining card metadata; `delete --cards` removes the card file and updates the index. Deletions preview exact targets by default and require `--yes` to apply. Card deletion blocks inbound references unless `--prune-references` is explicitly requested. Unlike `reset`, deletion is permanent and does not archive content.

## Output Layout

Running the skill produces `<domain>-concept-map/`:

```text
<domain>-concept-map/
├── terms.txt                  # Alphabetically sorted concept IDs, one per line
├── concepts/
│   └── <id>.json              # One pure JSON card per concept
├── syntheses.txt              # Optional; present only when standalone syntheses exist
└── syntheses/
    └── <id>.json              # Optional; root-only synthesis cards tagged "synthesis"
```

Every card in `concepts/<id>.json` follows the exact 15-key schema defined in [references/schema.json](references/schema.json):

```json
{
  "id": "matrix-multiplication",
  "title": "Matrix Multiplication",
  "domain": "linear-algebra",
  "description": "Binary operation combining two compatible matrices by taking dot products of rows and columns.",
  "role": "composite",
  "depth_tier": "primer",
  "in_scope": true,
  "foundational": false,
  "status": "skeleton",
  "tags": [
    "matrix-operations",
    "linear-maps",
    "bilinear-products"
  ],
  "lesson_tags": [
    "mental-model",
    "worked-example",
    "math-formula",
    "visual-diagram",
    "invariants"
  ],
  "prerequisites": [
    "addition",
    "multiplication",
    "scalar",
    "vector",
    "matrix",
    "dot-product"
  ],
  "composed_of": [
    "matrix",
    "multiplication",
    "dot-product"
  ],
  "related": [
    "linear-transformation",
    "identity-matrix",
    "transpose",
    "scalar-multiplication",
    "hadamard-product"
  ],
  "lesson": ""
}
```

## Repository Structure

```text
.
├── SKILL.md                   # Skill definition and three-mode execution workflow
├── scripts/
│   └── cmap.py                # Zero-dependency Python CLI (validate, lint, outline, sync, context, queue, scaffold, scaffold-batch, extract, write, delete, reset)
├── references/
│   ├── schema.json            # Canonical 15-key JSON schema, synthesis contract, enums, layout_limits, and examples
│   ├── lesson-pedagogy.md     # Mode B definition-first Orient->Work->Generalize->Transfer arc, title economy, domain adapter, and widgets
│   └── exemplars/             # Strict-lint-verified exemplar lessons (math, coding framework, data indexing)
├── README.md
└── LICENSE
```

## License

[Apache-2.0](LICENSE)
