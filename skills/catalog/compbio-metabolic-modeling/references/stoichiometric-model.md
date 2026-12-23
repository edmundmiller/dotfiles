# Stoichiometric model

## When this matters

Building or reviewing a network from KEGG, MetaCyc, BioCyc or SBML. Porting FBA code between libraries. Debugging growth with no nutrients, zero growth with rich medium, or a nullspace of the wrong size.

## Rules

| Situation                                             | Choice                                                   | Reason                                                                                                            |
| ----------------------------------------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Reaction `A + 2B -> 3C`                               | Column `(-1, -2, +3)`                                    | Sign gives direction, magnitude gives stoichiometry, so C forms three times as fast as A is used.                 |
| Steady state                                          | `S v = 0` as equality rows                               | `S v <= 0` lets internal metabolites appear from nothing.                                                         |
| Flux limits                                           | Put them in bounds on `v`                                | The slides write `Ax <= b` generically. Stoichiometry is not an inequality and `b` is not a limit per metabolite. |
| Reversible reaction, course formulation               | Two nonnegative columns that are negatives of each other | Extreme pathway analysis needs `v >= 0`.                                                                          |
| Reversible reaction, modern libraries (beyond course) | One column with a negative lower bound                   | Avoids the two-column futile loop.                                                                                |
| Exchange reaction                                     | Column with one nonzero entry, direction from its sign   | It connects the system to an infinite source or sink.                                                             |
| Importing from another tool                           | Check each exchange sign and bound                       | Some libraries write exchange as `A -> nothing`, so uptake is a negative flux (beyond course).                    |
| Finding all steady-state directions                   | Nullspace of `S`                                         | Basis vectors can have negative entries that are not thermodynamically possible.                                  |
| Describing feasible fluxes                            | Nonnegative combinations of extreme pathways             | The nullspace plus `v >= 0` is a cone, and upper bounds cap it.                                                   |
| Kinetic parameters missing                            | Keep the steady-state model                              | Stoichiometry transfers across species, rate constants and substrate affinities do not.                           |

## Pitfalls

- **Nullspace from SVD.** For `m < n`, `S` has only `min(m, n)` singular values. Selecting right singular vectors by `sigma < tol` misses the other `n - m`. Detect: the basis must have `n - rank(S)` columns.
- **Duplicate versus reverse columns.** The book says columns with `c = d` represent a reversible reaction. That is wrong. `c = -d` is a reverse pair, `c = d` is a duplicate. Detect: compare every column pair both ways.
- **Flipped sign in one coefficient.** Produces a free source or a dead pathway. Detect: run the closed-system check, and check element and charge balance per internal reaction (beyond course).
- **Internal loops.** A reverse pair or cycle can carry flux up to its bound with no uptake, and `S v = 0` still holds. Detect: set uptake to 0 and maximize each internal flux. Do not interpret flux on reactions that stay nonzero.
- **Arbitrary large bounds.** A reported flux of 1000 usually is the default cap. Detect: rescale the default bound and see whether the value moves with it.
- **Gaps.** A missing enzyme annotation blocks a pathway. Detect: list reactions whose maximum and minimum flux are both 0.

## Verify on a toy case

The network from the lecture slides. Columns are `v1 v2 v3 v4 v5 vin vout`: `v1` A to B, `v2` B to C, `v3` A to D, `v4` C to D, `v5` D to C, `vin` into A, `vout` out of C.

```python
# uv run --with scipy --with numpy python toy.py   (beyond course)
import numpy as np
from scipy.optimize import linprog

S = np.array([[-1, 0,-1, 0, 0, 1, 0],   # A
              [ 1,-1, 0, 0, 0, 0, 0],   # B
              [ 0, 1, 0,-1, 1, 0,-1],   # C
              [ 0, 0, 1, 1,-1, 0, 0]])  # D
names = "v1 v2 v3 v4 v5 vin vout".split()

def bounds(caps):
    return [(0, caps.get(n, 1000)) for n in names]

def vout_max(caps):
    c = [0]*6 + [-1]
    return -linprog(c, A_eq=S, b_eq=[0]*4, bounds=bounds(caps)).fun
```

Expected:

- `rank(S) = 4`, so the nullspace has `7 - 4 = 3` dimensions. All four singular values are nonzero.
- Three extreme pathways: `{vin, v1, v2, vout}`, `{vin, v3, v5, vout}` and the loop `{v4, v5}`.
- `vout_max({"vin": 0}) == 0`. With uptake at 0, `v4` can still reach 1000 through the loop.
- Replace `A_eq, b_eq` with `A_ub=S, b_ub=[0]*4` and set `vin` to 0. `vout` reaches 1000 from nothing.

Slide basis for the four-reaction version (`v1 v2 v3 v4 vin vout`, where `v4` is D to C): `b1 = (1,1,0,0,1,1)` and `b2 = (1,1,-1,-1,0,0)` both give `S b = 0`. `b2` has negative fluxes, so the nullspace alone is not the feasible set.

## Source

Slides: stoichiometry vectors, stoichiometric matrix, very simple system, nullspace, extreme pathways, flux cone, constraining the solution space, linear programming. Book chapter 23: steady state p365, databases p366, vectors and `S` p366 to 367 (the `c = d` sentence is p367), SVD p367, nonnegativity, split reversible reactions and caps p368, LP forms p368 to 369. Same material in `Lecture_20_Metabolic_Pathways` sections 2 and 3.
