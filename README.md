# concept-map

An [Agent Skill](https://skills.sh/) that generates a scoped concept map of UI-ready YAML terminology cards and a sorted `terms.txt` list for any subject.

Each generated card populates structural graph links (`prerequisites`, `composed_of`, `related`) while leaving prose slots (`definition`, `mechanics`, `rules`, `notes`) empty for deferred study, querying, or live UI editing.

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

Or ask in natural language to build a concept map for a topic.

1. **Scope and depth:** The agent asks a single compact round of questions for any unspecified parameters:
   - `depth_tier`: `primer` (12–25 cards), `working` (25–60 cards), or `comprehensive` (60+ cards).
   - Sub-areas to include or exclude for broad topics (with a default "cover core fundamentals" option).
   - Kebab-case `domain` slug (for example, `linear-algebra`).
2. **Audit and emit:** The agent silently audits every candidate term against the By-Hand Trace Test, Composition Closure, Abstraction-Layer Ceiling, and Conceptual-Only Filter, then writes and verifies the complete folder in one shot.

## Output Layout

Running the skill produces `<domain>-concept-map/`:

```text
<domain>-concept-map/
├── terms.txt                  # Alphabetically sorted concept IDs, one per line
└── concepts/
    └── <id>.yaml              # One YAML card per scoped concept
```

Every card in `concepts/<id>.yaml` follows the exact 12-key schema defined in [references/schema.yaml](references/schema.yaml):

```yaml
id: matrix-multiplication
title: Matrix Multiplication
domain: linear-algebra
role: composite                # primitive | operation | composite | property | representation | constraint
depth_tier: primer             # primer | working | comprehensive
prerequisites:
  - addition
  - multiplication
  - scalar
  - vector
  - matrix
  - dot-product
composed_of:
  - matrix
  - multiplication
  - dot-product
related:
  - linear-transformation
  - identity-matrix
  - transpose
definition: ""
mechanics: ""
rules: []
notes: ""
```

## Repository Structure

```text
.
├── SKILL.md                   # Skill definition and execution workflow
├── references/
│   └── schema.yaml            # Canonical card schema, role enum, and examples
├── README.md
└── LICENSE
```

## License

[Apache-2.0](LICENSE)
