# Lesson Pedagogy, Teaching Arc & Title Economy (Mode B Reference)

Read this file alongside [references/schema.json](schema.json) whenever populating a card's `lesson` in Mode B. Every rule below governs **how a reader's understanding progresses from orientation to independent transfer, how titles are budgeted, and how depth scales across domains**. See [references/exemplars/](exemplars/) for complete gold-standard lessons.

---

## 1. Pre-Flight Authoring Targets (Backward Design)

Before drafting prose, establish three internal anchors in your working plan (do not emit them as extra JSON keys or boilerplate headers):

1. **1–3 Checkable Can-Do Targets:** State concretely what the reader must be able to *write, compute, diagnose, or decide* in a fresh situation after finishing the card (for example, on `addition`: *(a)* combine signed scalar quantities sharing a unit, *(b)* regroup multi-term sums safely under associativity while spotting floating-point drift, *(c)* recognize when a recursive update like $G_t = R_{t+1} + \gamma G_{t+1}$ relies on addition vs. scaling). Every can-do target must be demonstrated in **Work** and exercised in **Transfer**.
2. **Abstraction-Layer Pitch for Out-of-Scope Prerequisites:** Match the reader's entry layer for the parent map. When an `in_scope: false` foundational card (such as `addition` inside `reinforcement-learning` or `byte` inside `data-indexing`) is pulled in, still introduce the concept cleanly from scratch, but choose examples, edge cases, and transfer tasks that serve the map's working maturity (for example, summing signed rewards and floating-point accumulation drift rather than elementary finger-counting).
3. **Define-Before-Use Term Ledger:** Run `cmap.py context` or `brief` first and read `DEFINED PRIOR TERMS` (the transitive prerequisite closure) plus the card's own title. Those are the only terms you may use bare. Every other technical term—including a related, sibling, descendant, or out-of-scope card title—must be glossed in plain language in the same sentence as its first use, or avoided. Record each new term with its gloss in the plan's `Terms:` block (or write `Terms: none`). A `[[wikilink]]` is navigation, not a definition: `[[reward]]` without a gloss still leaves the term undefined.
4. **Situated Definition, Native Surface & Local Ingredients Anchor:** Open sentence 1 by stating plainly what the concept is, where it lives in real systems or domains (e.g., inside a binary file, a database storage engine, a web browser cache, or a matrix algebra step), and what question or job it answers. Ground any scale or resource constraint with real numbers that make sense to an unfamiliar reader (for example, 1 billion 50-byte URLs require ~50 GB of RAM, exceeding a 16 GB laptop—never drop an unexplained arbitrary limit such as "a 16 MB cap"), name the local ingredients on the table, and show the concept on its **native practitioner surface** (hex/address dump, bit array, minimal code/command, or numeric table) without invented side props (like an unnecessary file header or timestamp) or substitute outside-world analogies. Explicitly state the **unit of one step** and how current position or state is observed (e.g., `0x0000 → 0x0001` steps by `1` full byte = `8` bits, not `1` bit) plus a concrete replicable action (`target = base + offset`). Outside-world analogies are optional 1-sentence side glosses *after* the native view, never replacements; fictional characters, plots, and extended allegories are banned.
5. **Minimal Running Cast (Single-Axis Complexity):** Declare one small, stripped-down concrete cast of values, keys, bytes, or objects in Section 1 and reuse that exact cast across `Work`, `Generalize`, and `Transfer`. Strip unrelated cross-domain baggage (for example, use plain whole numbers on `addition` rather than mixing Watt-hours, milliwatt-hour unit conversions, decimals, and signed losses into one worked example). Introduce harder edge cases (such as negative values or floating-point rounding) only *after* the clean core works and only when they directly test a core law of this concept.

### Define-Before-Use Gloss Forms
Write the definition before or on first use, not in a later paragraph. Accepted patterns (enforced by `cmap.py lint`/`validate` for in-map titles):
- `X is ...` / `X are ...` / `X means ...` / `X refers to ...` — direct definition.
- `X (plain-language gloss)` or `X—gloss` or `X: gloss` — parenthetical or dash apposition.
- `call ... X` / `known as X` / `referred to as X` — naming introduction.

A gloss must explain the term in everyday words rather than restating it with a synonym. On foundational cards, prefer neutral examples and reserve domain jargon for genuinely relevant transfer tasks, where each term still gets a gloss. For example, a mathematics `scalar` card may illustrate with temperature (a scalar with units) instead of bare `reward`; if it later uses `reward`, write `reward (a scalar feedback signal)`. The `undefined-term` warning is promoted to an error under `--strict`, so `lint --strict` and `write --strict` block unglossed terms before the card is saved.

---

## 2. Situated Definition-First Arc: Orient → Work → Generalize → Transfer (with Opt-In Failure-Driven Progression)

Teach every concept as a **plain, situated explanation**: state what it is and where it lives first, ground the real-world constraint and local ingredients, walk through one minimal running cast, formalize rules and boundaries, and close with fresh transfer and a full-sentence causal recap. This is concrete, example-based exposition—not fictional storytelling.

The lesson follows one coherent question chain: **what is it, where does it live, and what pieces are on the table → how does it work (or earn each piece through real failures) on our running cast → what general rules and boundaries govern it → how do I apply, verify, and explain it myself?** Every section must answer the question left by the previous one.

| Stage | Reader Question | Pedagogical Job | Example Headings (`bloom-filter` / `addition`) |
|---|---|---|---|
| **1. Orient — Situate, Define & Cast** | *"What is this, where does it live, and what pieces are on the table?"* | Open sentence 1 with a plain-language definition naming what the concept is, where it lives in real systems/domains, and what it answers. Ground the practical constraint with real numbers (never arbitrary unexplained limits), show the **native practitioner surface** with explicit step/unit granularity and a concrete replicable operation (no invented side props or substitute analogies), name the local ingredients, and declare one **minimal running cast**. Stop there—do not start half a worked example or end with a cliffhanger. | `## Checking Missing Keys Without Reading Disk` / `## What Addition Combines` |
| **2. Work — Trace or Failure-Driven Repair** | *"How does it work—and what breaks without each piece?"* | Open independently on the shared running cast (never as a mid-thought continuation like *"Now insert the remaining..."*). On direct cards, trace the full procedure step by step with exact intermediate values and repair **2–3 realistic mistakes or edge cases** immediately. On `"failure-driven"` cards, own the complete arc inside Work: start with a reasonable first attempt working on a small case from the cast, push it under real scale or edge pressure until it breaks causally, apply the smallest repair, and explain naturally in prose *why* that piece exists and *what breaks without it* (splitting cleanly into two standalone Work sections on 5-section cards when appropriate). Embed `::widget[<stepper-id>]` or `::widget[<diagram-id>]` when visual state transitions or failure/repair steps clarify prose. | `## Cutting False Alarms With Multiple Hashes` / `## Working Through a Sum by Hand` |
| **3. Generalize — Rules & Boundaries** | *"What rules, formulas, and limits govern it?"* | Crystallize the worked exploration into general rules, mathematical notation (`$...$` / `$$...$$`), or an API contract, connecting each component back to the constraint or failure it handles. Prove boundaries with a **concrete contrasting case** showing an exact input or state where an invariant, precondition, or assumption fails. | `## Bit-Array Sizing and Deletion Limits` / `## Laws That Govern Rearranging a Sum` |
| **4. Transfer & Retention** | *"Can I apply it myself and reconstruct why it works?"* | Apply the concept in **two fresh contexts with different surface features** (one near, one further afield), pointing out the structural cue that signals *"this concept applies here."* Add **one look-alike non-case** pointing to `[[related]]`. Close with one short **full-sentence causal takeaway paragraph** reconnecting each component to the bottleneck it fixes (never condensed `A → B → C` arrow chains) plus a brief explain-it-back self-check. | `## Sizing Bloom Filters Across Real Workloads` / `## Applying Addition Across New Problems` |

### Failure-Driven Progression (`"failure-driven"` in `lesson_tags`)

Use `"failure-driven"` for design and mechanism cards (`composite`, `representation`, `constraint`, complex `operation`, and Mode C `syntheses/`) where a genuine naive-attempt → failure → minimal-patch chain exists; omit it on atomic `primitive`/`property` cards or reference/code-location cards so lessons never invent fake failures.

1. **Reasonable first attempt, never a strawman:** Start with a method that genuinely works on a small case from the minimal running cast before pushing it under real scale or edge pressure.
2. **Causal failure, then minimal patch in prose:** Show the exact failing value on the running cast and explain causally *why* it fails, then keep what worked and add the smallest repair. End each repair naturally in prose by stating what would break without that piece—never emit stamped `Stage 1 — ...` headings, repeated `*Why needed:*` labels, or bulleted `**Term** — ...` definition dumps.
3. **Respect layer-based term grounding:** Every repair must stay within this card's own components and `DEFINED PRIOR TERMS` (never name higher-layer map concepts as future patches).
4. **Plain-prose closing recap, zero arrow chains:** Reconnect the bottlenecks and patches in 3–4 full plain-English sentences at the end of `Transfer & Retention`; do not emit condensed `A → B → C` arrow chains.

### Situated Definition-First Exposition Rules

1. **Situate and define first.** Sentence 1 states what the concept is, where it lives in the real world, and what it answers. Immediately ground any scale or hardware constraint in everyday or physical terms so an unfamiliar reader never wonders why a cap exists.
2. **One minimal running cast, zero extraneous baggage.** Pick the simplest concrete values that expose this concept's own behavior and carry that exact cast across every section. Do not pile unrelated domain concepts (like unit conversions or secondary encodings) onto a foundational example.
3. **One idea per section, stated plainly.** Each heading names the question that section answers. Each paragraph develops the definition, example, failure/repair, rule, or application it introduces; cut associative filler and survey prose.
4. **Explore by doing, not by surveying.** Walk through concrete instances step by step with exact values: what goes in, what happens, what breaks, what fixes it, and what comes out.
5. **Concrete before symbolic.** Show real numbers, bits, labels, and intermediate states before compact notation or formulas. Never rely on the reader to supply an unshown step.
6. **Formalize, then test the boundary.** Compress the worked exploration into rules, notation, or an API contract, and immediately test a concrete boundary case where a rule or precondition fails.
7. **Make the reader self-sufficient.** Close with a full-sentence causal takeaway paragraph (no arrow chains) and a brief explain-it-back self-check so the reader can define the concept in one sentence, trace a fresh input, and spot non-cases without clicking away.
8. **Anti-word-salad checks.** For every paragraph ask: *What claim, failure, or procedure does this state clearly?* *What actual step or example does this advance?* *Could this paragraph appear unchanged in another card?* If a paragraph only name-drops terms or lists associations, rewrite it or cut it.

### Flagged Roadblock Discipline (Worked-Trace Rule)
- Write the Stage 2 worked trace **directly in connected body paragraphs** (like tracing raw search input `" bk-207 "` → hitting leading/trailing whitespace → trimming to `"bk-207"` → hitting case mismatch against `"BK-207"` → uppercasing → encoding to UTF-8 bytes `[66, 75, 45, 50, 48, 55]` and comparing byte-for-byte against `"BK-104"` at index 3 where `49 != 50`).
- **Flag and repair roadblocks immediately:** Unflagged erroneous examples help only high-prior-knowledge readers and confuse novices. Always state *why* the naive step fails at the exact value where it breaks, then show the corrected step right away inside the same trace. Use only genuine domain misconceptions or real design limits.

### Role Adaptations (Same 4 Stages, Role-Specific *Work* & *Generalize*)
- **`primitive`:** *Orient* situates the single object with a minimal cast (omit `"failure-driven"`). *Work* inspects concrete instances and exercises representation or boundary cases; *Generalize* locks canonical notation and type invariants; *Transfer* uses the primitive inside two distinct operations or structures and closes with a plain explain-back check.
- **`operation`:** *Orient* situates what the operation transforms, its inputs/outputs, and a minimal cast (add `"failure-driven"` only for complex multi-step algorithms). *Work* executes step by step through 2–3 concrete mistakes or bottlenecks; *Generalize* formalizes the transformation contract, laws, and cost; *Transfer* applies it in two fresh problems plus a non-case.
- **`representation`:** *Orient* situates what raw data needs structure and the minimal cast (usually `"failure-driven"`). *Work* starts with a naive encoding, hits framing/alignment/ordering failures on concrete bytes, and repairs minimally; *Generalize* states layout invariants and space/access trade-offs; *Transfer* chooses or adapts the representation across two workloads.
- **`property`:** *Orient* defines the property as a checkable condition on a minimal cast (usually omit `"failure-driven"`). *Work* tests it step-by-step on a holding case and a near-miss failing case; *Generalize* states the formal predicate and preservation laws; *Transfer* uses the property as a diagnostic shortcut in two new contexts.
- **`constraint`:** *Orient* situates the rule and the real state it protects (often `"failure-driven"`). *Work* traces a concrete input that violates it, shows exactly what corrupts or fails, and applies enforcement; *Generalize* states the exact precondition and checking cost; *Transfer* spots and enforces the constraint in two different designs.
- **`composite`:** *Orient* situates the composite, shows its native surface, names its local `[[composed_of]]` ingredients, grounds the scale constraint, and declares the minimal cast (usually `"failure-driven"`). *Work* owns the complete naive-attempt → causal failure → minimal repair arc across 1–2 standalone sections (splitting into two complete *Work* sections on 5-section lessons when design paths differ); *Generalize* unifies component invariants, limits, and trade-offs; *Transfer* deploys the composite across two real workloads plus a simpler non-case and closes with a full-sentence causal takeaway.

### Domain Adapter (Keeping the Arc Context-Agnostic)

| Domain Family | 1. Orient (Situate, Define & Minimal Cast) | 2. Work (Trace or Failure-Driven Repair) | 3. Generalize | 4. Transfer & Retention |
|---|---|---|---|---|
| **Mathematics** | Plain definition + where it operates + stripped-down numeric cast (no extraneous unit conversions) | Compute by hand with exact values; edge cases = order/sign/scale trap, degenerate input | Formal notation, algebraic laws, concise derivation, failing counterexample | One fresh applied problem + one symbolic transformation + look-alike non-case + causal recap & explain-back |
| **Programming Concepts** | Plain definition + runtime setting + minimal concrete values | Write minimal code with literal values and inline state comments after each mutating line; hit concrete bug/hazard and repair | Language-agnostic execution model, invariants, complexity | Predict output on new input, adapt to a second data shape + non-case + causal recap & explain-back |
| **Coding Frameworks & Libraries** | Plain definition + where API lives in framework lifecycle + minimal snippet inputs | Build minimal runnable snippet with visible outputs/comments; edge cases = real framework error, lifecycle misuse, or shape/type mismatch | API contract, lifecycle rules, idiomatic ownership, contrast vs. sibling APIs (`[[related]]`) | Wire API into two different app/model workflows + when a sibling primitive wins + explain-back |
| **Web Development** | Plain definition + browser/HTTP/DOM location + minimal concrete state | Build component/request; edge cases = layout collapse, state race, caching/CORS/DOM quirk | Underlying DOM, CSS, HTTP, or state specification rule | Adapt to a second viewport/interaction pattern + look-alike non-case + causal recap & explain-back |
| **Systems & Data Theory** | Plain definition + where it sits (RAM/disk/network) + grounded scale constraint + local ingredients + tiny running cast | Trace exact bytes, bits, offsets, or pointers through causal failure → minimal patch (or 2–3 edge cases) | Structural invariants, asymptotic I/O or CPU bounds, comparison vs. `[[related]]` | Two distinct workload regimes + simpler non-case + full-sentence causal recap & explain-back |

---

## 3. Reading Ergonomics, Scannability & Title Economy

Screen readers scan in horizontal layer-cake stripes rather than reading dense walls of text word by word (NN/g eyetracking evidence). Every numeric bound below is machine-checked from `lesson_contract.layout_limits` in [references/schema.json](schema.json) by `scripts/cmap.py lint` and `validate`:

1. **Zero Em/En Dashes & Short Focused Paragraphs (`<= 75` Words Hard Cap):**
   - **Never use em dashes or en dashes** in lesson prose or widgets. Split chained clauses with a period (`.`) and start a fresh sentence, or use plain commas, colons, or parentheses.
   - **One idea per paragraph (`1–3` short sentences, target `25–65` words, hard lint cap `75` words):** Break cleanly onto a new paragraph right after a period `.` whenever shifting to the next fact, step, example, or consequence. Never build 100-word prose bricks.
   - **Inverted pyramid & scan anchors:** Front-load the conclusion, definition, or verdict in sentence 1 of each paragraph. Bold `1–2` load-bearing phrases per block (never decorative bold spam) so scanning eyes catch the structure immediately.
   - **Lists for parallel items:** Whenever presenting `3+` parallel rules, failure modes, trace steps, or trade-offs, use a bulleted or numbered list with **bold lead-in phrases** instead of burying them inside a dense paragraph.
   - **Inline backtick restraint (`backtick-noise`):** Reserve inline backticks strictly for real code identifiers, commands, string/array literals, expressions, and hex addresses (such as `0x0100`, `"safe1"`, `f.seek(base + offset)`, `pos += 2 + length`). Write plain prose numbers, counts, percentages, and hardware sizes (such as 0, 1, 8, 50 GB, 1%, 40x) as normal text so code pills do not break horizontal eye flow.
   - **Concise, objective tone:** State facts plainly without hype, filler transitions, or redundant restatements.
2. **Section Count Follows Prose Length (`2` to `5` Content `##` Sections):**
   - Start directly with Section 1's `##` heading (no `#` H1, no unheaded intro paragraph above Section 1, and no isolated 1-sentence thesis stub underneath any heading).
   - Valid content `##` count (excluding `## References` and opt-in `## Check Your Understanding`) must lie within `[clamp(ceil(body_words / 650), 2, 5), clamp(body_words // 170, 2, 5)]`.
   - Every content `##` section must contain **at least 2 prose paragraphs** and **>= 140 words** (`>= 110` words on short foundational cards whose budget floor is under `600` words; target **160–450 words** per section).
   - **Stage Compression by Section Count:**
     - **2 content `##` sections (`< 510` words):** Section 1 = *Orient + Work*; Section 2 = *Generalize + Transfer*.
     - **3 content `##` sections (`510–680` words):** Section 1 = *Orient*; Section 2 = *Work + Generalize*; Section 3 = *Transfer*.
     - **4 content `##` sections (`680–1,700` words):** Full 1-to-1 *Orient -> Work -> Generalize -> Transfer*.
     - **5 content `##` sections (`1,400–2,350` words):** *Orient -> Work (Path A) -> Work (Path B) -> Generalize -> Transfer*.
3. **Total Visual Title Budget (`<= 6` Titles per 1,000 Body Words, Minimum Allowance `4`):**
   - **Every titled block counts** toward the card's title budget: content `##` headings, `###` subheadings, callout boxes (`> [!...]`), standalone bold-only lines (`**...**`), and widgets in `"widgets"` carrying a non-empty `"title"`.
   - Never use `####` or deeper headings, and never use standalone bold-only lines as fake subheadings.
   - Use `###` subheadings **only** inside content `##` sections of **>= 500 words**, and give every `###` block **>= 120 words** of prose.
4. **Sparse, Optional Callouts (`0–2` per Lesson; Max `3` on `comprehensive` `operation`/`composite`):**
   - Short scannable paragraphs and bullet lists are the default for definitions, worked traces, and failure analyses. Never emit mandatory `> [!NOTE]`, `> [!WALKTHROUGH]`, and `> [!WARNING]` boxes on the same short card just to check boxes.
   - Reserve GFM callouts (`> [!NOTE]`, `> [!TIP]`, `> [!WARNING]`, `> [!WALKTHROUGH]`, `> [!SOURCE]`) for genuinely high-leverage isolation. Every callout must be **>= 40 words**; custom callout header titles are optional, and when used must add concrete context rather than restating the heading.
5. **One Idea per Heading & Zero Title Echo:**
   - Keep every content heading (`##` and `###`) to **<= 8 words**, front-loaded with concrete, information-bearing words (never vague or "clever").
   - **No colon- or dash-stacked double titles:** Never glue two titles together with `: ` or ` -- `. Code scope tokens without spaces (such as `ImGui::Begin`) are allowed.
   - **No bare card-title or intra-card echoes:** Never emit the bare card `title` (or filler like `## What Is <Title>`) as a heading, and keep pairwise content-word stem overlap below **60%** across all titles in the card (after treating the card's own concept noun phrase as a single shared anchor).
   - **No stamped boilerplate headings:** Never reuse generic labels (`Motivation & Core Mental Model`, `Structure, Parts & Formal Model`, `Step-by-Step Mechanism & Worked Derivation`, `Invariants, Failure Modes & Trade-Offs`, `Orient`, `Work`, `Generalize`, `Transfer`, `Overview`, `Introduction`, `Summary`, `Stage 1`, etc.).
6. **Self-Contained Sections & Concrete-Before-Symbol Flow:**
   - Every `##` section owns one complete unit of understanding and opens on its own feet—never split one worked example across two headings, never end a section on a cliffhanger hand-off, and never start a section as a continuation (such as *"Now insert the remaining two..."* or *"Continuing from above..."*). The shared running cast provides continuity across sections without mid-example spillover.
   - Show concrete native-surface values, explicit step granularity (e.g., byte-addressed `+1` = `8` bits, how current position is read), and plain-English labels on paper *before* introducing symbolic notation or compact formulas.
   - **Zero unshown leaps (anti-curse-of-knowledge):** When introducing an unfamiliar term, object, operation, representation, or derivation, unpack it at the point of use. Never assume the reader can supply a missing mental picture, hidden state, or intermediate reasoning step. This applies equally to every out-of-scope vocabulary item and in-map term not already covered by the prerequisite closure: gloss it at first use rather than relying on the reader to follow a wikilink or infer it from the domain:
     - *Code:* Use literal values, show the resulting state after each mutating line (inline comment like `# a == [1, 2, [3]]` or an immediately following output block), and name the surprising interaction in prose.
     - *Representations & systems:* Decompose concrete objects on the page (e.g., a `byte` as `01000010 = 66 = 'B'`, or `258` as big-endian `[0x01, 0x02]` vs little-endian `[0x02, 0x01]`).
     - *Math & derivations:* Show every intermediate transformation and name the exact rule or identity applied at that step (e.g., naming the square-root property, trig identity, or substitution rather than jumping to the simplified result).
     - Do not layer `/personal-prose` onto concept-map lessons; sentence-level clarity lives here and in `cmap.py brief`.

---

## 4. Effort & Length Calibration Matrix (`role` × `depth_tier` × `foundational`)

Word budgets measure **lesson body prose** (excluding `widgets` JSON and bottom `## References`). Multiply word budgets by **`0.75×`** when `foundational: true`. Stay within `[floor, 1.35 × ceiling]` so simple cards stay crisp and complex composites receive full depth. Emit `quiz` widgets and `> [!SOLUTION]` prompts **only** when `"interactive-quiz"` is in `lesson_tags` (or explicitly requested).

| `role` | `primer` | `working` | `comprehensive` |
|---|---|---|---|
| **`primitive`** | 450-700w · 2-3 sections · 0-1 widget (`foundational`: 337-525w · 2 sections) | 650-1,000w · 3-4 sections · 0-1 widget | 900-1,300w · 4 sections · 1-2 widgets |
| **`property`** | 550-800w · 2-3 sections · 0-1 widget | 800-1,150w · 3-4 sections · 1-2 widgets | 1,050-1,500w · 4 sections · 1-2 widgets |
| **`constraint`** | 550-800w · 2-3 sections · 0-1 widget | 800-1,150w · 3-4 sections · 1-2 widgets | 1,050-1,500w · 4 sections · 1-2 widgets |
| **`representation`** | 600-900w · 3-4 sections · 1 widget (`diagram`) | 850-1,300w · 4 sections · 1-2 widgets | 1,200-1,750w · 4-5 sections · 2 widgets |
| **`operation`** | 700-1,050w · 3-4 sections · 1 widget (`stepper`) | 1,000-1,500w · 4 sections · 1-2 widgets | 1,400-2,050w · 4-5 sections · 2-3 widgets |
| **`composite`** | 800-1,200w · 4 sections · 1-2 widgets | 1,150-1,700w · 4-5 sections · 2 widgets | 1,600-2,350w · 4-5 sections · 2-3 widgets |

---

## 5. Interactive Widget Authoring & References Rules

Emit a widget via standalone `::widget[<id>]` only when spatial topology or multi-step dynamics add clarity beyond prose. Remember that a widget's `"title"` counts toward the visual title budget (omit `"title"` when the surrounding prose already introduces the figure cleanly).

- **`diagram`:** Static topology, memory layout, or `composed_of` architecture (`3–8` nodes, `2–4` word node titles, `≤ 2` accent tones). Skip for atomic primitives.
- **`stepper` (`cells` | `hex-grid` | `trace` | `graph`):** Multi-step execution of the working mechanism plus one concrete edge/failure case on the card's running cast in a clear causal arc (`Setup -> Action -> Break -> Fix -> Edge`; `4-7` steps; skip if `<= 2` trivial steps).
  - **Task title:** Use `3-5` plain words (`<Verb> <concrete object>`, e.g., `"Reading a 2-Byte Integer"`), never jargon-stacked titles.
  - **No filler lead-in:** Never write `"Step through ... below."` immediately before `::widget[...]`. Either end the preceding paragraph cleanly or use a 1-sentence prediction hook.
  - **Short action `label` (`2-4` words, max `5` words):** Labels populate the GUI's named `Next: <label>` / `<- <label>` footer buttons (e.g., `"Start at base"`, `"Forget the width"`, `"Multiply by 2"`). Never use `"Step 2"`, `"Stage 1"`, or bug-ticket prefixes.
  - **Operation strip (`expr`) & quiet `kind`:** Include an optional 1-line `"expr"` per step showing the exact input and result right above the stage (e.g., `"buf[1 : 3] -> 0A 00 (2560)"`), plus optional `"kind": "attempt" | "failure" | "patch" | "normal"` for subtle status cues.
  - **Tight causal `note` (`1-2` short sentences, `<= 35` words):** State the operation and visible result; the GUI renders `note` directly above the visual stage. Keep `1-2` focal highlights per step (`4-8` cells with `<= 2` pointers; `8-32` bytes in `hex-grid`; `3-6` trace fields; `4-8` graph nodes).
- **`quiz` (opt-in only via `"interactive-quiz"` in `lesson_tags`):** Place under `## Check Your Understanding` after Transfer (`2` questions on `primer`/low-interactivity cards; `3–4` on `working`/`comprehensive` `operation`/`composite`). Probe concrete causal failure modes (*"what breaks if we drop X on this input?"*) rather than rote definition recall; keep all 4 option `label`s within `±25%` word count, target real misconceptions (no `"All/None of the above"`), populate `1–2` sentence `explain` on every option, and vary `answer` indices (`0–3`).
- **`## References` (Mandatory Bottom Section):** Always close with `## References` listing verified primary sources with **full URLs displayed visibly** (never hidden behind masked link text). Point inline body citations to `#references`, and use neutral **keywords to look up** (never naming a search engine) when no stable URL can be verified.
