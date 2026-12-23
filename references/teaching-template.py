# references/teaching-template.py
# <~>
# Non-executed Python pseudocode specification of the concept-map teaching process.
# Defines the core components, 4 dynamic pedagogical variants across domains and
# effort levels, the fillable lesson template structure, and the success invariants
# that must hold for a generated lesson to teach without leaps or prompt leaks.
# <~>

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TeachingVariant(Enum):
    # low-effort atomic concept (e.g., addition, pH scale, byte): clean trace, no fake failures
    ATOMIC_PRIMER = "atomic_primer"
    # step-by-step procedure (e.g., limiting reagent, drug half-life, Hohmann transfer): state trace + edge traps
    PROCEDURAL_TRACE = "procedural_trace"
    # mechanism or design (e.g., hash table collisions, gradient descent): attempt -> causal break -> minimal patch
    FAILURE_DRIVEN_DESIGN = "failure_driven_design"
    # constraint, boundary, or trade-off (e.g., Little's Law bottleneck, soil CEC): holding vs failing + crossover rule
    BOUNDARY_TRADEOFF_SYNTHESIS = "boundary_tradeoff_synthesis"


class EffortLevel(Enum):
    # explicit intermediate states, single-axis example, Forward + Debug transfer
    PRIMER = "primer"
    # full trace of novel mechanism, compress elementary steps, >=1 non-forward transfer
    WORKING = "working"
    # lead with constraints and invariants, emphasize inversion, boundary analysis, and build-from-spec
    COMPREHENSIVE = "comprehensive"


@dataclass
class TermEntry:
    term: str
    plain_gloss: str
    introduced_in_section: str
    processed_in_steps: list[str] = field(default_factory=list)


@dataclass
class SharedExample:
    # internal authoring handle only; NEVER write "running cast" in reader-facing prose
    domain_setting: str
    native_surface: str
    step_unit: str
    initial_values: dict[str, str]
    replicable_operation: str


@dataclass
class PreFlightPlan:
    concept: str
    domain: str
    variant: TeachingVariant
    effort: EffortLevel
    allowed_prior_terms: set[str]
    can_do_targets: list[str]
    shared_example: SharedExample
    term_ledger: list[TermEntry] = field(default_factory=list)
    named_wrong_model: Optional[str] = None


@dataclass
class LessonSection:
    heading: str
    paragraphs: list[str]
    worked_artifacts: list[str] = field(default_factory=list)


@dataclass
class LessonDocument:
    plan: PreFlightPlan
    sections: list[LessonSection]
    closing_recap: str
    self_check_rubric: list[str]
    references: list[str]


# <~>
# Entry point for generating one complete lesson. Routes dynamically into one of
# the 4 variants based on concept complexity and domain, builds each section from
# the shared example, and audits all teaching invariants before returning.
# <~>
def teach_concept(plan: PreFlightPlan) -> LessonDocument:
    # validate pre-flight anchors before writing any reader-facing prose
    # require 1 to 3 testable can_do_targets using action verbs (compute, trace, diagnose, choose, construct)
    # require shared_example to declare a concrete domain_setting, native_surface, step_unit, and initial_values
    # strip unrelated cross-domain baggage from shared_example (e.g., no unit conversions inside basic addition)
    # forbid meta-jargon tokens in all output strings ("running cast", "native practitioner surface", "Bianshi", "pudian", "Orient", "Work", "Generalize", "Transfer")

    # dispatch to the variant matching the concept's pedagogical shape
    # if plan.variant is ATOMIC_PRIMER
    # call build_atomic_primer(plan) to produce 2 self-contained sections without artificial failures
    # if plan.variant is PROCEDURAL_TRACE
    # call build_procedural_trace(plan) to produce 3 to 4 sections with explicit state trace and edge traps
    # if plan.variant is FAILURE_DRIVEN_DESIGN
    # call build_failure_driven_design(plan) to produce 4 to 5 sections with attempt -> break -> minimal patch
    # if plan.variant is BOUNDARY_TRADEOFF_SYNTHESIS
    # call build_boundary_tradeoff_synthesis(plan) to produce 4 sections with boundary flips and crossover rule

    # audit the assembled document against every hard invariant before accepting
    # call verify_teaching_invariants(doc)
    # if any invariant fails
    # repair the specific failing section or reasoning link without expanding scope
    # return doc
    pass


# <~>
# Variant 1: Atomic Primer (2 sections). Designed for low-effort foundational
# concepts across any domain where inventing a failure-driven crisis would feel fake.
# <~>
def build_atomic_primer(plan: PreFlightPlan) -> LessonDocument:
    # section 1: Orient + Work (merged cleanly into one concept-specific heading <= 8 words)
    # open sentence 1 with plain-language definition, real-world home, and question answered
    # show the native_surface directly with concrete values from shared_example and explicit step_unit
    # gloss every non-prior technical term in everyday words on its first occurrence and log in term_ledger
    # execute the replicable_operation step by step with exact intermediate values
    # test 1 degenerate or boundary input (e.g., zero, empty, negative sign) and show exact result

    # section 2: Generalize + Transfer (merged cleanly into one concept-specific heading <= 8 words)
    # derive 1 to 2 core laws or invariants directly from the worked numbers (concrete before symbol)
    # flip one precondition to show a single-condition counterexample where the law fails
    # apply the concept to 2 fresh contexts (Forward + Debug or two varied Forward tasks) requiring learner action
    # add 1 sharpened look-alike non-case that matches surface cues but breaks one defining condition
    # close with 3-sentence full-prose causal recap (no A -> B -> C arrow chains) and 3-part self-check rubric
    pass


# <~>
# Variant 2: Procedural Trace (3 to 4 sections). Designed for multi-step operations
# and calculations where ordering, state updates, and silent traps cause errors.
# <~>
def build_procedural_trace(plan: PreFlightPlan) -> LessonDocument:
    # section 1: Orient (situate, define, ground constraint, declare concrete example; stop before tracing)
    # state what the procedure transforms, where practitioners run it, and what decision it answers
    # ground scale or accuracy constraint with real numbers (never unexplained arbitrary caps)
    # display initial_values on the native_surface with explicit step_unit and ingredients on the table
    # stop cleanly before starting the worked trace (zero cliffhanger hand-offs)

    # section 2: Work (open independently; single-delta state trace + 3-tier edge traps)
    # restate the concrete input from shared_example on its own feet
    # walk through every step changing one variable at a time and printing exact intermediate state
    # if plan.named_wrong_model is present
    # ask 1-sentence predict-before-reveal question, trigger the wrong prediction, and refute it causally
    # expose and repair 2 to 3 edge traps: degenerate input, off-by-one/scale cliff, and 1 silent wrong-but-plausible trap

    # section 3: Generalize (earn the formula or contract from the trace)
    # bridge from the concrete trace to the general formula or 5-10 line language-agnostic algorithm in 2 to 4 steps
    # for any multi-variable formula, include a 3-column table: Symbol | Meaning | Value in example
    # separate arbitrary conventions (with 1-sentence alternative) from forced necessities where applicable
    # show 1 surface variation where the invariant holds and 1 single-condition boundary flip where it breaks

    # section 4: Transfer & Retention
    # pose 2 fresh tasks (at least 1 non-forward: Debug a broken trace or Invert from a target constraint)
    # add 1 sharpened look-alike non-case pointing to the distinct neighboring concept
    # close with full-sentence causal recap paragraph and 3-part checkable self-verification rubric
    pass


# <~>
# Variant 3: Failure-Driven Design (4 to 5 sections). Designed for mechanisms,
# data structures, and algorithms where each design piece exists to fix a real break.
# <~>
def build_failure_driven_design(plan: PreFlightPlan) -> LessonDocument:
    # section 1: Orient (situate, define, ground real-scale bottleneck, name component seam, declare example)
    # define the mechanism in sentence 1, name where it runs, and ground the real-scale resource constraint
    # show the native_surface, step_unit, local components, and the seam where component A feeds component B
    # introduce the concrete example values without starting the naive attempt yet

    # section 2 (and optional 2b on comprehensive cards): Work (reasonable attempt -> real-scale break -> minimal patch)
    # start with a reasonable first attempt that genuinely succeeds on a small subset of the example (never a strawman)
    # push the first attempt under real scale or edge pressure until it breaks with an exact failing value
    # explain causally why it broke, keep what worked, and apply the smallest patch
    # state naturally in prose why each added piece exists and what breaks if it is removed (no "Stage N" headings or "*Why needed:*" dumps)
    # verify the patched mechanism on the exact failing case and on 1 silent wrong-but-plausible edge trap

    # section 3: Generalize (formalize bounds, invariants, conventions, and diagnostic symptoms)
    # derive complexity, error, or capacity bounds via a 2 to 4 step bridge from the example + symbol table
    # distinguish arbitrary conventions from forced necessities
    # pair 1 surface change preserving the invariant with 1 single-condition boundary failure
    # state the observable diagnostic symptom that signals this failure in a live system

    # section 4: Transfer & Retention
    # pose 2 fresh tasks selected from Debug, Invert, and Construct-from-spec (at least 1 non-forward)
    # add 1 sharpened look-alike non-case where a simpler mechanism wins
    # close with full-sentence causal recap tying each bottleneck to its patch and 3-part self-check rubric
    pass


# <~>
# Variant 4: Boundary & Trade-Off Synthesis (4 sections). Designed for constraints,
# engineering limits, and strategy choices where crossing a threshold flips behavior.
# <~>
def build_boundary_tradeoff_synthesis(plan: PreFlightPlan) -> LessonDocument:
    # section 1: Orient (define the governing constraint or trade-off on a concrete system state)
    # open sentence 1 with what boundary or balance the concept governs and where practitioners hit it
    # ground the physical, economic, or computational cost of violating it with real numbers
    # present the native_surface, step_unit, and baseline concrete system values

    # section 2: Work (holding case vs boundary violation + two-way strategy comparison)
    # trace the baseline system inside the safe regime with exact intermediate numbers
    # mutate one axis past the threshold to trigger the concrete violation or failure mode
    # solve the same example input with 2 competing strategies and derive a 2-line crossover rule stating when each wins

    # section 3: Generalize (formal predicate, operating envelope, and wild symptom)
    # bridge concrete numbers to the formal inequality, conservation law, or operating-envelope equation + symbol table
    # show 1 surface rescaling where the boundary law still holds and 1 single-condition violation
    # state the observable diagnostic signature engineers or clinicians see when the boundary is crossed

    # section 4: Transfer & Retention
    # pose 2 fresh diagnostic tasks (e.g., Invert to find max safe load/rate + Debug a violated system log)
    # add 1 sharpened look-alike non-case governed by a different bottleneck
    # close with full-sentence causal recap paragraph and 3-part checkable self-verification rubric
    pass


# <~>
# Post-generation verification contract. Every generated lesson must pass all
# 7 checks below; any failure is a concrete reasoning-chain or template defect.
# <~>
def verify_teaching_invariants(doc: LessonDocument) -> list[str]:
    failures = []

    # 1. Define-before-use and zero orphan terms
    for entry in doc.plan.term_ledger:
        # check entry.term is glossed in plain words on its first appearance in doc.sections
        # check entry.processed_in_steps is non-empty (no term defined and then abandoned)
        pass
    # scan all sections for technical terms outside allowed_prior_terms that lack a term_ledger gloss

    # 2. Zero meta-jargon leaks in reader-facing prose
    banned_meta_tokens = [
        "running cast",
        "native practitioner surface",
        "Bianshi",
        "pudian",
        "yiti duojie",
        "Orient",
        "Generalize",
        "Stage 1",
        "Why needed:",
    ]
    for section in doc.sections:
        # flag any occurrence of banned_meta_tokens in section.heading or section.paragraphs
        pass

    # 3. Concrete-before-symbol and earned formulas
    for section in doc.sections:
        # verify every display equation is preceded by a concrete worked bridge from shared_example
        # verify every multi-variable formula has a Symbol | Meaning | Value table
        pass

    # 4. Single-axis progression and zero unshown leaps
    # verify consecutive worked steps mutate one variable at a time with exact intermediate values
    # verify arithmetic, unit conversions, and state transitions are factually correct

    # 5. Self-contained sections and screen-reading ergonomics
    for section in doc.sections:
        # verify heading is <= 8 words with no colon or dash double titles
        # verify first paragraph opens independently (no "Now continue..." or mid-example hand-off)
        # verify every paragraph is <= 75 words and contains zero em dashes or en dashes
        pass

    # 6. Can-do closure and retention hook
    for target in doc.plan.can_do_targets:
        # verify target is demonstrated in Work and exercised in Transfer
        pass
    # verify closing_recap is full-sentence prose without A -> B -> C arrow chains
    # verify self_check_rubric has 3 checkable parts (definition+disqualifier, unseen trace, ablation/check)

    # 7. Variant fidelity
    # if variant is ATOMIC_PRIMER -> reject artificial failure-driven crises
    # if variant is FAILURE_DRIVEN_DESIGN -> require genuine small-case success -> real break -> minimal patch
    # if variant is BOUNDARY_TRADEOFF_SYNTHESIS -> require explicit 2-strategy crossover rule
    # if variant is PROCEDURAL_TRACE -> require step-by-step state trace + silent wrong-but-plausible trap

    return failures
