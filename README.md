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
2. **Audit and emit:** The agent silently audits every candidate term against the By-Hand Trace Test, Composition Closure, Abstraction-Layer Ceiling, and Conceptual-Only Filter, then writes and verifies `<domain>-concept-map/` in one shot. When the user asked about a specific problem or design goal, the completion reply also highlights a **Recommended Focus** shortlist of 5–8 highest-relevance concepts to study first.

### Mode B: Populate Lesson & Recurse Prerequisites

Ask the agent (or a GUI LLM prompt reading `references/schema.json`) to populate a card such as `concepts/b-tree-index.json`:

- Writes each card independently and self-contained (with on-paper concrete grounding of prerequisite structures, concept-specific `##` headings, and direct runnable code examples on coding-framework maps such as `dear-imgui`).
- Populates `lesson` with textbook-grade, zero-HTML GitHub-Flavored Markdown organized into a progressive 4-section narrative arc (1–2+ pages of body prose scaling with concept complexity, plus mandatory `## References`) with callouts (`> [!WALKTHROUGH]` / `> [!TIP]` / `> [!WARNING]` / opt-in `> [!SOLUTION]`), `$...$` / `$$...$$` LaTeX, `[[concept-id]]` wikilinks, and `::widget[<id>]` markers backed by an optional top-level `"widgets"` JSON map (`diagram`, `stepper`, and opt-in `quiz` blocks).
- Transitions `status` from `"skeleton"` to `"generated"` while protecting user `"edited"` cards.
- Creates missing prerequisite cards on the fly in the same flat `concepts/<id>.json` directory (`in_scope: false`) and recurses backward until hitting bare foundational cards (`foundational: true`, `prerequisites: []`), keeping `terms.txt` sorted A–Z.

### Mode C: Standalone Synthesis Cards (Opt-In)

Explicitly combine two or more concepts with a genuine interaction (such as `multiplication + addition`) into an isolated root card under `<domain>-concept-map/syntheses/<id>.json` (indexed in `syntheses.txt`, tagged `"synthesis"`). Regular cards in `concepts/` never depend on synthesis cards, keeping standard maps uncluttered while trailing prerequisites remain navigable.

### Bundled Zero-Dependency CLI (`scripts/cmap.py`)

Because `scripts/cmap.py` uses only the Python 3 standard library and sits inside the skill folder, it installs and travels automatically with `npx skills add` or `git clone`:

```bash
python3 scripts/cmap.py validate <domain>-concept-map [--strict]
python3 scripts/cmap.py sync <domain>-concept-map
python3 scripts/cmap.py context <domain>-concept-map <card-id>
python3 scripts/cmap.py queue <domain>-concept-map [--mode skeleton|under-budget|unmaterialized]
python3 scripts/cmap.py scaffold <domain>-concept-map <id> [--synthesis] ...
python3 scripts/cmap.py write <domain>-concept-map <id> --lesson-file lesson.md
```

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
│   └── cmap.py                # Zero-dependency Python CLI (validate, sync, context, queue, scaffold, write)
├── references/
│   ├── schema.json            # Canonical 15-key JSON schema, synthesis contract, enums, lesson contract, and examples
│   └── lesson-pedagogy.md     # Mode B prose depth, on-paper grounding, heading progression, and widget rules
├── README.md
└── LICENSE
```

## License

[Apache-2.0](LICENSE)
