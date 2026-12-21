## What Addition Combines

**Addition** is the basic arithmetic operation used across everyday counting, accounting, and numerical software to combine two compatible amounts into a single total called their **sum**.

Put one apple in your left hand and one apple in your right hand, then bring your hands together. You now hold two apples in one hand. Neither amount was replaced or averaged; both were accumulated into one combined count, written as $1 + 1 = 2$ (where the inputs are addends).

Addition works on **one kind of quantity** at a time, and its output keeps that exact same kind. A [[scalar]] is one numeric amount such as 4 items or 7 steps, so combining 4 items and 7 items yields 11 items. Trying to add 3 meters and 2 seconds produces no valid sum because the units do not match.

Because a valid output keeps the same type as its inputs, any sum can feed straight into the next addition. One two-input rule therefore scales to three, ten, or ten thousand terms. Signed amounts work the same way: a loss or debt is written as a negative scalar so gains and losses combine under one rule.

To trace every step cleanly without extra domain clutter, carry one **minimal running cast** of whole-number ledger changes across this card: start at 12 tokens, then combine +7, -5, and +4.

## Working Through a Sum by Hand

Track a plain integer ledger starting with 12 tokens, followed by three consecutive changes: gaining 7, losing 5, and gaining 4. The goal is to compute one final token count using addition alone without dropping sign or place-value rules.

**First common mistake (dropping the negative sign):** Treating a loss of 5 as a positive count produces `12 + 7 + 5 + 4 = 28`. A loss moves the total downward, so addition represents it as the negative scalar -5 (subtracting 5 is simply adding its opposite):

$$\text{total} = 12 + 7 + (-5) + 4$$

Adding left to right gives exact intermediate totals at every step:
- Start with `12 + 7 = 19`.
- Fold in the loss: `19 + (-5) = 14`.
- Fold in the final gain: `14 + 4 = 18`.

**Second common mistake (misaligned place values):** When adding multi-digit integers such as 18 and 205 by hand, lining up the left edges (1 over 2, 8 over 0) corrupts the result. Place-value addition matches powers of ten: ones with ones (`8 + 5 = 13`, write 3 and carry 1 ten), tens with tens (`1 + 0 + 1 = 2`), and hundreds with hundreds (`0 + 2 = 2`), yielding 223.

Regrouping our running cast verifies the answer independently: combine the net change first (`7 + (-5) = 2`, then `2 + 4 = 6`), and add it to the opening count (`12 + 6 = 18`).

Two quick boundary checks confirm how zero behaves: adding 0 leaves 18 untouched (`18 + 0 = 18`), and adding -18 cancels the entire balance back to zero (`18 + (-18) = 0`).

## Laws That Govern Rearranging a Sum

In exact real arithmetic, four structural invariants hold for every compatible scalar triple $a, b, c \in \mathbb{R}$:

- **Commutativity ($a + b = b + a$):** Swapping input order leaves the sum unchanged, so independent ledger updates can arrive in any order without altering the balance.
- **Associativity ($(a + b) + c = a + (b + c)$):** Regrouping parentheses leaves the exact sum unchanged, letting parallel programs split a million-term sum across CPU cores.
- **Additive identity ($a + 0 = a$):** Zero represents no change, providing the safe starting accumulator (`total = 0`) before any terms arrive.
- **Additive inverse ($a + (-a) = 0$):** Every scalar $a$ has an exact opposite $-a$ that returns the total to zero so deposits and reversals cancel cleanly.

For a longer sequence $x_1, x_2, \dots, x_n$, compact summation notation packages repeated addition without changing the underlying operation:

$$\sum_{i=1}^{n} x_i = x_1 + x_2 + \dots + x_n$$

A critical boundary appears inside finite-precision IEEE 754 floating-point memory: **floating-point addition stays commutative, but it stops being associative**.

Suppose a 32-bit `float32` counter (retaining roughly 7 significant decimal digits) starts at $a = 10^8$ (`100,000,000.0`) and receives small +1.0 increments. At magnitude $10^8$, adjacent representable `float32` numbers sit 8.0 apart, so `(100,000,000.0 + 1.0)` rounds straight back to `100,000,000.0`.

Adding +1.0 eight separate times left-to-right leaves the counter frozen at `100,000,000.0`, losing every increment. Regrouping the eight small terms first (`1.0 + 1.0 + ... + 1.0 = 8.0`) clears the spacing gap and produces `100,000,008.0`.

## Applying Addition Across New Problems

Whenever independent contributions of the same kind combine into one net total, addition supplies the accumulation step.

**Weighted linear scoring:** Consider a program evaluating three features `[10, 4, -2]` scaled by weights `[2, 5, 3]`. Here [[multiplication]] scales each feature individually (20, 20, and -6), and addition combines those scaled parts into one score: `20 + 20 + (-6) = 34`.

That same pattern drives a [[dot-product]] (multiplying aligned entries of two ordered lists and adding the products) and a discrete [[expectation]] (weighting each outcome by its chance and summing the weighted slices). Because addition is associative, a streaming system can accumulate `20 + 20 = 40` first and fold in -6 later.

**Split ledger balances:** Consider tracking two separate branches: branch A (`12 + 7 = 19`) and branch B (`-5 + 4 = -1`). Commutativity and associativity guarantee that summing each branch locally and adding the subtotals (`19 + (-1) = 18`) matches merging every transaction chronologically.

**Look-alike non-case (sequential percentage changes):** If a price rises by +20% (1.20x) in month 1 and drops by -20% (0.80x) in month 2, adding `+20% + (-20%) = 0%` wrongly predicts the original price. Sequential scale factors compose by [[multiplication]] (`1.20 * 0.80 = 0.96`, a 4% net drop), not addition.

Every rule of addition serves one constraint: matching kinds keep sums valid, negative scalars unify gains and losses, associativity enables safe regrouping in exact math, and finite-precision rounding explains why grouping tiny floating-point updates matters. Without looking back, state what addition combines, compute `12 + 7 + (-5) + 4` in two groupings, explain why `3 meters + 2 seconds` is invalid, and explain why +20% followed by -20% does not sum to zero.

## References

- Goldberg, D. (1991). *What Every Computer Scientist Should Know About Floating-Point Arithmetic.* ACM Computing Surveys, 23(1), 5-48. https://doi.org/10.1145/103162.103163
- IEEE Computer Society (2019). *IEEE Standard for Floating-Point Arithmetic (IEEE Std 754-2019).* https://doi.org/10.1109/IEEESTD.2019.8766229
- Knuth, D. E. (1997). *The Art of Computer Programming, Volume 2: Seminumerical Algorithms* (3rd ed.), Section 4.2.2 (Accuracy of Floating Point Arithmetic). Addison-Wesley. (Keywords to look up: `Knuth TAOCP Volume 2 Section 4.2.2 floating point associativity`)
