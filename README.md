# concept-map

An [Agent Skill](https://skills.sh/) that generates language-agnostic JSON concept maps for any subject and recursively expands individual cards into full Markdown lessons with LaTeX math, Mermaid diagrams, and clickable prerequisite links.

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
   - Kebab-case `domain` slug (for example, `linear-algebra`).
2. **Audit and emit:** The agent silently audits every candidate term against the By-Hand Trace Test, Composition Closure, Abstraction-Layer Ceiling, and Conceptual-Only Filter, then writes and verifies `<domain>-concept-map/` in one shot.

### Mode B: Populate Lesson & Recurse Prerequisites

Ask the agent (or a GUI LLM prompt reading `references/schema.json`) to populate a card such as `concepts/b-tree-index.json`:

- Populates `lesson` with full GitHub-Flavored Markdown (`$...$` / `$$...$$` LaTeX, fenced `mermaid` blocks, and `[[concept-id]]` wikilinks) anchored to `description` and steered by `lesson_tags`.
- Transitions `status` from `"skeleton"` to `"generated"` while protecting user `"edited"` cards.
- Creates missing prerequisite cards on the fly in the same flat `concepts/<id>.json` directory (`in_scope: false`) and recurses backward until hitting bare foundational cards (`foundational: true`, `prerequisites: []`), keeping `terms.txt` sorted A–Z.

## Output Layout

Running the skill produces `<domain>-concept-map/`:

```text
<domain>-concept-map/
├── terms.txt                  # Alphabetically sorted concept IDs, one per line
└── concepts/
    └── <id>.json              # One pure JSON card per concept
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
├── SKILL.md                   # Skill definition and two-mode execution workflow
├── references/
│   └── schema.json            # Canonical 15-key JSON schema, enums, lesson contract, and examples
├── README.md
└── LICENSE
```

## License

[Apache-2.0](LICENSE)
