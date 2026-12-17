# Lesson Pedagogy, Calibration, and Interactive Eye-Navigation Design for `concept-map`

This report diagnoses structural, visual, and interactive gaps in `concept-map` lessons (`SKILL.md`, `references/schema.json`) and `concept-map-gui` widgets, grounded in primary empirical research on cognitive load, multimedia learning, visual design, accessibility, and interactive instruction.

---

## 1. Why `personal-prose` Cannot Solve Structural or Interactive Issues

Layering `/personal-prose` (`/home/linux/.agents/skills/personal-prose/SKILL.md`) onto `concept-map` improves sentence clarity and removes AI prose tells, but it cannot fix lesson architecture, length calibration, or interactive widget UX because its **Composition Contract** explicitly defers those responsibilities to the primary skill:

- **Schema & layout deference (`personal-prose/SKILL.md:20-21`):**
  > *"Keep the primary skill's workflow, deliverables, file structure, and required output schema intact. Never invent extra files, numbered layouts, quizzes, or curriculum scaffolding that the user or primary skill did not request."*
- **Prose-level scope (`personal-prose/SKILL.md:22-24, 38`):** `personal-prose` governs sentence-level mechanics (old-to-new flow, actor subjects, concrete-before-abstract, 2–4 line paragraphs) and anti-slop guardrails. It specifies zero word-count budgets, zero section templates per concept `role` or `depth_tier`, and zero widget-authoring or layout geometry rules.
- **Interactive teaching boundary (`personal-prose/SKILL.md:59`):** Active reasoning rules apply only as inline prose prompts *"when the user asks for interactive lessons or checks."* They do not define declarative JSON specs (`diagram`, `stepper`, `quiz`) or visual contrast/layout contracts.

Meanwhile, `concept-map/SKILL.md:93-106` and `references/schema.json:153-188` specify *syntax* (GFM headings, callouts, LaTeX, `::widget[<id>]`, `[[concept-id]]` wikilinks) but omit:
1. **Length and effort budgets** calibrated to `role` (`primitive`, `operation`, `composite`, `property`, `representation`, `constraint`), `depth_tier` (`primer`, `working`, `comprehensive`), and `foundational`.
2. **Canonical section order** and transitions from problem framing to mechanism, trade-offs, interactive exploration, retrieval practice, and primary-source references (the latter tracked separately in `.design-index/lesson-references.md`).
3. **Interactive widget authoring standards** (step count bounds, delta-highlighted annotations, balanced quiz distractors) and **GUI visual ergonomics** (contrast ratios, spatial contiguity, and non-linear step navigation).

**Conclusion:** Lesson structure, depth calibration, widget selection, and visual/interactive UX belong directly in `concept-map` (`SKILL.md` + `references/schema.json`) and `concept-map-gui`, while `personal-prose` remains strictly a prose-clarity overlay.

---

## 2. Primary-Source Diagnosis: Visual & Interactive Navigation Failure Modes

Comparing the reference Tufte-style light-theme HTML workbench against the current `concept-map-gui` dark-mode `stepper` exposes five distinct failure modes, each predicted by primary cognitive and human-factors research.

| Dimension | Reference Tufte Light Workbench | Current `concept-map-gui` Dark `stepper` | Primary-Source Failure Mode |
|---|---|---|---|
| **Surface polarity & contrast** | High-contrast dark ink on warm off-white surface; crisp borders and color-coded row highlights. | Near-black background; muted gray labels, captions, and thin low-contrast borders. | **Positive polarity deficit** (Piepenbrock, Mayr & Buchner, 2013, 2014); **WCAG 2.2 1.4.3 & 1.4.11** contrast failures. |
| **Focal geometry & eye travel** | Linked panels (Primary Store + Sorted Index) side-by-side; controls directly above; left-accented causal log directly below. | Action (`seek(16)`) top-left; `Prev \| Step 2 of 5 \| Next` isolated far top-right; 4 small boxes left-clustered with dead right void; pill below; caption at bottom. | **Split-attention effect** (Chandler & Sweller, 1992); **Spatial contiguity violation** (Mayer, 2020); low **data-ink density** (Tufte, 2001). |
| **Interaction model** | Direct-manipulation controls (query selector + Run Full Scan / Run Index Lookup / Insert Record); immediate linked state change. | Linear-only `Prev`/`Next` buttons; no step overview, timeline, or direct jump. | **Passive linear stepping vs. direct manipulation & visible time** (Victor, 2011, 2012). |
| **Causal signaling** | Color-coded row highlights synchronized across both panels + immediate causal log entry explaining *why* the row matched. | Isolated cell highlight + distant bottom caption disconnected from the action header and pointer pill. | **Weak signaling** (Mayer & Moreno, 2003); **missing proximity of annotation** (Tufte, 1990). |
| **Retention check** | 4-question quiz with balanced option lengths and per-option explanations directly after the workbench. | Optional `quiz` schema exists, but no length/distractor balance or placement rules are enforced. | **Underutilized testing effect** (Roediger & Karpicke, 2006); **item-writing cue bias** (Haladyna, Downing & Rodriguez, 2002). |

### 2.1 Split-Attention & Spatial Contiguity
- **Chandler & Sweller (1992)** demonstrated that when learners must visually search between spatially separated elements (such as a diagram and detached text or controls) to integrate them in working memory, extraneous cognitive load rises and transfer performance drops (*split-attention effect*).
- **Mayer (2020)** and **Mayer & Moreno (2003)** formalize the **Spatial Contiguity Principle** (place corresponding words, controls, and graphics near each other) and **Signaling Principle** (highlight the exact element changing on each step).
- **Application to `concept-map-gui`:** Placing `seek(16)` at top-left, `Prev | Step 2 of 5 | Next` at far top-right, 4 boxes on the left with an empty right half, and the explanatory caption at the bottom forces a wide Z-pattern saccade on every click. Co-locating the step controls, active operation label, visual stage, and causal note within a single compact focal column removes this extraneous search cost.

### 2.2 Visual Density, Layering & Annotation Proximity
- **Tufte (2001)** defines the **data-ink ratio** (maximizing ink devoted to non-redundant information while erasing non-data-ink clutter and dead structural voids) and **Tufte (1990)** emphasizes **small multiples** (side-by-side aligned frames enabling instant visual comparison without relying on working memory), **layering and separation**, and **direct proximity of annotation**.
- **Application:** Side-by-side linked views (e.g., Primary Store beside Sorted Index) let the eye compare two representations in parallel instead of holding state A in memory while stepping to state B.

### 2.3 Display Polarity & Contrast Thresholds
- **WCAG 2.2 (W3C, 2023/2024)** sets non-negotiable minimum contrast thresholds at Level AA:
  - **1.4.3 Contrast (Minimum):** **≥ 4.5:1** for normal text and **≥ 3:1** for large text (≥ 18 pt regular or ≥ 14 pt bold).
  - **1.4.11 Non-text Contrast:** **≥ 3:1** against adjacent colors for UI component boundaries (buttons, pills, active states) and meaningful graphical objects (cell borders, diagram edges, pointer arrows).
- **Piepenbrock, Mayr & Buchner (2013, 2014)** empirically established the **positive polarity advantage**: dark text on a light background produces higher visual acuity, faster proofreading, and lower error rates than light text on a dark background (negative polarity), with the advantage growing significantly larger for **small character sizes** (captions, axis/index labels, pointer annotations, and compact table cells).
- **Application:** Dark mode is viable only when muted grays are replaced by WCAG-compliant foregrounds (≥ 4.5:1 for captions/labels, ≥ 3:1 for cell borders and arrows). Offering a high-contrast warm light theme (positive polarity) directly improves legibility for dense technical lessons and small widget annotations.

### 2.4 Direct Manipulation vs. Passive Linear Stepping
- **Bret Victor (*Explorable Explanations*, 2011; *Learnable Programming*, 2012)** argues that passive stepping hides the causal link between input, state, and output. Learners build accurate mental models when they can:
  1. **See the whole timeline or state space** at a glance (scrubbing or jumping directly to any step rather than clicking `Next` blindly).
  2. **Compare linked representations** simultaneously (code/query ↔ data structure ↔ causal log).
  3. **Manipulate parameters or choose scenarios** (e.g., toggling between Full Scan and Index Lookup, or picking a target key) and observe the state delta immediately.

### 2.5 Retrieval Practice & Item-Writing Rigor
- **Roediger & Karpicke (2006)** proved that active retrieval practice (answering questions after reading) produces substantially stronger long-term retention than repeated restudying (*testing effect*).
- **Haladyna, Downing & Rodriguez (2002)** synthesized empirical multiple-choice guidelines: keep all options **roughly equal in length and grammatical specificity** (avoiding the "longest option is correct" cue), write **plausible distractors** targeting real misconceptions, avoid "all/none of the above," and provide **per-option explanatory feedback** so both correct and incorrect selections reinforce the underlying mechanism.

### 2.6 Web Scannability & Second-Half Depth Decay
- **Nielsen & Morkes (1997)** measured web reading usability across controlled rewrites of the same content: **concise text** (halving word count) improved usability by **58%**, **scannable layout** (bulleted lists and visual structure) by **47%**, **objective language** (neutral, non-promotional prose) by **27%**, and the **combined version** (concise + scannable + objective) by **124%**.
- **Second-half depth decay:** Concept cards often open with a crisp mental model and simple example, then weaken in the second half into generic bullet summaries. Counteracting this requires concrete by-hand derivations (`> [!WALKTHROUGH]`, e.g., tracing dirty input → canonical form → exact byte array → near-miss mismatch index) plus contrastive failure cases and collapsible `> [!SOLUTION]` hand-checks.

---

## 3. Pedagogical Calibration: Length, Effort Depth & Section Rhythm

Lesson depth should scale with **element interactivity**—the number of interacting concepts a learner must hold in working memory simultaneously (**Sweller, 2010**)—and avoid the **expertise reversal effect** (**Kalyuga, Ayres, Chandler & Sweller, 2003**), where verbose beginner scaffolding slows down and degrades learning for experienced readers or simple atomic concepts.

### 3.1 Mapping `concept-map` to Diátaxis & Merrill's First Principles
- **Diátaxis (Procida, `https://diataxis.fr/`):** `concept-map` cards sit primarily in the **Explanation** (understanding-oriented) and **Tutorial** (learning-oriented worked trace) quadrants, with compact **Reference** anchors (formal definition, invariants, complexity bounds). Keeping these roles distinct inside clearly labeled sections prevents bloated prose walls.
- **Merrill's First Principles of Instruction (Merrill, 2002):** Effective instruction follows five phases: (1) **Problem-centered** framing, (2) **Activation** of prior knowledge (via `[[prerequisite]]` links rather than re-teaching), (3) **Demonstration** (worked example / visual trace), (4) **Application** (interactive exploration / prediction / quiz), and (5) **Integration** (trade-offs, invariants, and primary-source follow-up).

### 3.2 Effort & Length Calibration Matrix (`role` × `depth_tier` × `foundational`)

Use the following budgets as authoring targets in `SKILL.md` Mode B. Multiply base word counts by `0.75×` for `foundational: true` cards (low element interactivity; keep crisp and atomic so recursive prerequisite chains stay lightweight).

| Card `role` | Element Interactivity | `primer` (Word / Section / Widget Budget) | `working` (Word / Section / Widget Budget) | `comprehensive` (Word / Section / Widget Budget) | Primary Instructional Focus |
|---|---|---|---|---|---|
| **`primitive`** | Low (1–2 elements) | **250–450 words** · 3–4 sections · 0–1 widget (`diagram` or `quiz`) | **400–650 words** · 4–5 sections · 1 widget | **550–850 words** · 5 sections · 1–2 widgets | Crisp definition, concrete instances, canonical notation, boundary cases. |
| **`property`** | Low–Medium | **300–500 words** · 4 sections · 0–1 widget (`quiz` or `diagram`) | **450–750 words** · 5 sections · 1–2 widgets | **650–1,000 words** · 5–6 sections · 2 widgets | Formal predicate/invariant, minimal contrastive pair (holds vs. fails), diagnostic test. |
| **`constraint`** | Low–Medium | **300–500 words** · 4 sections · 0–1 widget (`quiz`) | **450–750 words** · 5 sections · 1–2 widgets | **650–1,000 words** · 5–6 sections · 2 widgets | What breaks when violated, exact precondition, enforcement mechanism, edge cases. |
| **`representation`** | Medium | **350–600 words** · 4–5 sections · 1 widget (`diagram`) | **550–900 words** · 5–6 sections · 1–2 widgets (`diagram` + `quiz`) | **800–1,200 words** · 6 sections · 2 widgets | Structural layout, encoding/decoding worked example, trade-offs vs. alternative representations. |
| **`operation`** | Medium–High | **450–750 words** · 5 sections · 1–2 widgets (`stepper` + `quiz`) | **700–1,100 words** · 6 sections · 2 widgets (`stepper` + `quiz`) | **1,000–1,500 words** · 6–7 sections · 2–3 widgets | Input/output contract, step-by-step state transition, complexity/cost, failure modes. |
| **`composite`** | High (≥3 interacting parts) | **550–900 words** · 5–6 sections · 2 widgets (`diagram` + `stepper` or `quiz`) | **850–1,350 words** · 6–7 sections · 2–3 widgets (`diagram` + `stepper` + `quiz`) | **1,200–1,800 words** · 7 sections · 3 widgets | Parts-first architecture (`composed_of`), end-to-end mechanism, trade-off table, interactive trace + 3–4Q quiz. |

**Hard Guardrails:**
- **Never re-teach prerequisites:** Link `[[prereq-id]]` inline and assume the reader can click through (`references/schema.json:181`). This caps extraneous length and preserves modularity.
- **Worked-example ceiling (Sweller & Cooper, 1985):** Every `operation`, `representation`, and `composite` card needs **one** concrete, end-to-end worked example with explicit intermediate values—never two redundant toy examples.
- **Expertise reversal skip-lane (Kalyuga et al., 2003):** Open each section with a 1-sentence core claim and place detailed novice hand-traces inside `> [!WALKTHROUGH]` callouts so experienced readers can scan straight to invariants and trade-offs.

### 3.3 Canonical Section Rhythm (Aligned with Merrill 2002 & Reference Workbench)

Scale down by omitting optional sections (`*`) for `primitive`/`foundational` cards:

1. **Hook & Core Idea Callout** *(Merrill: Problem-Centered)* — 2–4 lines stating the concrete problem or friction, followed by a concise `> [!NOTE]` core-idea callout anchoring the exact definition in `domain`.
2. **Definition & Prerequisites** *(Merrill: Activation; Mayer: Pre-Training)* — Formal definition, notation/formula (`math-formula`), and parts-first overview linking `[[prerequisites]]` and `[[composed_of]]`.
3. **How It Works (Mechanism & Worked Example)** *(Merrill: Demonstration)* — Concrete by-hand trace (`> [!WALKTHROUGH]` or `::widget[stepper]`) + structural `::widget[diagram]` when `role` is `composite`, `representation`, or `operation`.
4. **Trade-Offs, Invariants & Comparisons*** *(Merrill: Integration)* — Compact Markdown table contrasting against `[[related]]` cards (`comparison`) + explicit edge cases and bounds (`invariants`).
5. **Interactive Exploration / Retention Check*** *(Merrill: Application; Roediger & Karpicke, 2006)* — Interactive `stepper` (if not already embedded in §3) and/or `quiz` (2 questions for `primer`/`primitive`; 3–4 questions for `working`/`comprehensive` `operation`/`composite`).
6. **References & Additional Reading** *(per `.design-index/lesson-references.md`)* — Bottom section listing verified primary sources with **full visible URLs** (never masked anchor text) or neutral **"keywords to look up"** when stable URLs are unavailable. Inline body citations jump to this section rather than opening external URLs mid-sentence.

---

## 4. Interactive Widget Guidelines & Schema/GUI Improvement Recommendations

### 4.1 Widget Selection Decision Matrix (Enforcing Mayer's Coherence Principle)

Mayer's **Coherence Principle** (**Mayer, 2020**) warns that adding decorative or redundant visuals/interactivity *hurts* learning by consuming working memory. Emit a widget only when it carries structural or dynamic information prose cannot convey cleanly:

| Widget Type | Use When | Skip When | Authoring Budget |
|---|---|---|---|
| **`diagram`** (`nodes` + `edges`) | Showing static topology, data flow, memory layout, or `composed_of` part relationships (`composite`, `representation`). | The concept is a single scalar/atomic value or a linear 2-node relation prose states in one sentence. | 3–8 nodes max; short 2–4 word titles; semantic `tone` reserved for focal contrast (≤2 highlight tones). |
| **`stepper` (`cells`)** | Indexed sequences, arrays, pointers, sorting, buffers, or binary search (`operation`, `composite`). | State has no positional index (use `trace`) or only 1–2 trivial steps (use prose/callout). | **4–7 steps** (Mayer's Segmenting Principle); 4–8 cells wide; ≤2 active pointers. |
| **`stepper` (`trace`)** | State machines, protocol handshakes, register/variable transitions, or multi-step algorithms with named fields. | Purely spatial/graph traversal (use `graph`). | **4–7 steps**; 3–6 state fields; always populate `changed` array to signal deltas. |
| **`stepper` (`graph`)** | Traversals (BFS/DFS, B-tree descent, DAG topological sort, routing). | Static architecture with no traversal order (use `diagram`). | **4–7 steps**; 4–8 nodes; highlight `active_nodes`, `visited_nodes`, and `active_edges` per step. |
| **`quiz`** | Verifying mechanism understanding, edge cases, or trade-off selection after §3–§4. | Purely trivial `foundational: true` glossary cards where a quiz would test tautological recall. | **2 questions** (`primer`/low-interactivity) or **3–4 questions** (`working`/`comprehensive`); 4 options each. |

### 4.2 Authoring Clear Widgets Within the Current `references/schema.json`

Without waiting for GUI changes, `SKILL.md` Mode B should enforce these widget authoring rules immediately:

1. **Stepper Step Budget & Delta Discipline:**
   - Keep `steps` between **4 and 7 steps** (enough to show setup → transition → edge/decision → completion without click fatigue).
   - Give every step a short, scannable `label` naming the milestone (e.g., `"Root split check"`, `"Seek key 16"`, `"Leaf match"`), not generic `"Step 2"`.
   - Write `note` as a **1–2 sentence causal explanation** stating *what changed and why* (matching the Tufte workbench's causal log), referencing exact values visible in the step.
   - Use `states` (`active`, `compare`, `found`, `warning`, `muted`) sparingly so only the 1–2 focal elements draw the eye (**Signaling Principle**, Mayer & Moreno, 2003).
2. **Quiz Quality Rules (Haladyna, Downing & Rodriguez, 2002):**
   - Keep all 4 option `label` strings within **±25% word length** of one another so length never telegraphs the answer.
   - Write concrete, domain-plausible distractors targeting specific misconceptions (e.g., off-by-one, confusing average vs. worst case, ignoring write amplification).
   - Populate `explain` on **every** option (correct and incorrect) in 1–2 sentences explaining *why* that option holds or fails.
   - Vary `answer` indices across questions (never default to `0` or `1`).

### 4.3 Prioritized Schema & `concept-map-gui` Improvement Recommendations

| Priority | Target | Concrete Change | Research Justification |
|---|---|---|---|
| **P0** | `concept-map-gui` Theme & Styling | **Contrast audit + Positive-Polarity Light Theme:** Enforce WCAG 2.2 **≥ 4.5:1** contrast on all widget captions, index labels, and muted text (1.4.3) and **≥ 3:1** on cell borders, active states, and control outlines (1.4.11). Add a Tufte-style warm off-white light theme toggle (or default for reading mode). | WCAG 2.2 (W3C, 2023/2024); Positive Polarity Advantage for small text (Piepenbrock, Mayr & Buchner, 2013, 2014). |
| **P0** | `concept-map-gui` `stepper` Layout | **Compact Focal Stack (Eliminate Split Attention):** Group header (`title` + `action`), step controls, visual stage, and causal `note` into one tight vertical container. Left-align or center-fit the stage without leaving a dead right-hand void; place a left-accented causal `note` box immediately beneath the active cells/pointers. | Split-Attention Effect (Chandler & Sweller, 1992); Spatial Contiguity (Mayer, 2020); Data-Ink Ratio (Tufte, 2001). |
| **P1** | `concept-map-gui` `stepper` Controls | **Direct Non-Linear Step Navigation:** Replace isolated top-right `Prev \| Step k of N \| Next` with a horizontal clickable **step pill bar / scrubber** displaying each step's short `label` (or numbered pills with hover tooltips), plus `←`/`→` keyboard navigation and a `Reset` button. | Visible time & direct manipulation (Victor, 2011, 2012); Segmenting with learner control (Mayer, 2020). |
| **P1** | `schema.json` + `concept-map-gui` | **Side-by-Side Linked Panels (`mode: "split"` or optional `panels` array):** Extend `stepper` to allow 2 synchronized side-by-side panels (e.g., `Primary Store` + `Sorted Index`, or `Code` + `Memory`) sharing per-step highlights and an optional `scenarios` selector (e.g., `"Full Scan"` vs. `"Index Lookup"`). | Small multiples (Tufte, 1990); Linked representations & explorable parameters (Victor, 2011, 2012). |
| **P2** | `concept-map-gui` `lesson_reader.py` / `main.py` | **In-Card Reference Anchor Jump:** Intercept `#references` (and `#<heading-slug>`) in `handle_open_link` and scroll to the target heading inside `lesson_reader.py` instead of forwarding to `imgui_md.on_open_link_default(url)`. | Preserves reading flow without external context switching (`.design-index/lesson-references.md`). |

---

## 5. Primary Sources & Verified References

1. **Chandler, P., & Sweller, J. (1992).** *The Split-Attention Effect as a Factor in the Design of Instruction.* British Journal of Educational Psychology, 62(2), 233–246. https://doi.org/10.1111/j.2044-8279.1992.tb01017.x
2. **Haladyna, T. M., Downing, S. M., & Rodriguez, M. C. (2002).** *A Review of Multiple-Choice Item-Writing Guidelines for Classroom Assessment.* Applied Measurement in Education, 15(3), 309–333. https://doi.org/10.1207/s15324818ame1503_5
3. **Kalyuga, S., Ayres, P., Chandler, P., & Sweller, J. (2003).** *The Expertise Reversal Effect.* Educational Psychologist, 38(1), 23–31. https://doi.org/10.1207/S15326985EP3801_4
4. **Mayer, R. E. (2020).** *Multimedia Learning* (3rd ed.). Cambridge University Press. https://doi.org/10.1017/9781316941355
5. **Mayer, R. E., & Moreno, R. (2003).** *Nine Ways to Reduce Cognitive Load in Multimedia Learning.* Educational Psychologist, 38(1), 43–52. https://doi.org/10.1207/S15326985EP3801_6
6. **Merrill, M. D. (2002).** *First Principles of Instruction.* Educational Technology Research and Development, 50(3), 43–59. https://doi.org/10.1007/BF02505024
7. **Morkes, J., & Nielsen, J. (1997).** *Concise, SCANNABLE, and Objective: How to Write for the Web.* Nielsen Norman Group. https://www.nngroup.com/articles/concise-scannable-and-objective-how-to-write-for-the-web/
7. **Piepenbrock, C., Mayr, S., Mund, I., & Buchner, A. (2013).** *Positive display polarity is advantageous for both younger and older adults.* Ergonomics, 56(7), 1116–1124. https://doi.org/10.1080/00140139.2013.790485
8. **Piepenbrock, C., Mayr, S., & Buchner, A. (2014).** *Positive Display Polarity Is Particularly Advantageous for Small Character Sizes: Implications for Display Design.* Human Factors, 56(5), 942–951. https://doi.org/10.1177/0018720813515509
9. **Procida, D.** *Diátaxis: A systematic approach to technical documentation authoring.* https://diataxis.fr/
10. **Roediger, H. L., & Karpicke, J. D. (2006).** *Test-Enhanced Learning: Taking Memory Tests Improves Long-Term Retention.* Psychological Science, 17(3), 249–255. https://doi.org/10.1111/j.1467-9280.2006.01693.x
11. **Sweller, J. (2010).** *Element Interactivity and Intrinsic, Extraneous, and Germane Cognitive Load.* Educational Psychology Review, 22(2), 123–138. https://doi.org/10.1007/s10648-010-9128-5
12. **Sweller, J., & Cooper, G. A. (1985).** *The Use of Worked Examples as a Substitute for Problem Solving in Learning Algebra.* Cognition and Instruction, 2(1), 59–89. https://doi.org/10.1207/s1532690xci0201_3
13. **Tufte, E. R. (1990).** *Envisioning Information.* Graphics Press. (Keywords to look up: `Tufte Envisioning Information small multiples layering separation`)
14. **Tufte, E. R. (2001).** *The Visual Display of Quantitative Information* (2nd ed.). Graphics Press. (Keywords to look up: `Tufte Visual Display of Quantitative Information data-ink ratio`)
15. **Victor, B. (2011).** *Explorable Explanations.* https://worrydream.com/ExplorableExplanations/
16. **Victor, B. (2012).** *Learnable Programming: Designing a programming system for understanding programmers.* https://worrydream.com/LearnableProgramming/
17. **W3C (2023; updated 2024).** *Web Content Accessibility Guidelines (WCAG) 2.2* — Success Criteria 1.4.3 Contrast (Minimum) and 1.4.11 Non-text Contrast. https://www.w3.org/TR/WCAG22/
