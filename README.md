# Petri net analysis toolkit

This repository contains a small Python toolkit for analysing
1‑safe Petri nets.  It was developed for the Mathematical
Modeling assignment at HCMC University of Technology (CO2011
– CSE251) and implements all programming tasks except the
report itself.  The code is organised into a `petri` package
containing modules for reading PNML files, performing explicit and
symbolic reachability analysis, detecting deadlocks and optimising
linear objectives over the set of reachable markings.  A set of
minimal test models and demonstration scripts can be found under
`tests/`.

The assignment requires the use of BDDs and ILP to analyse Petri
nets.  Because no third‑party BDD or ILP libraries are available in
the environment, the toolkit implements a very small *reduced
ordered binary decision diagram* (ROBDD) in pure Python and uses
simple enumeration instead of a general ILP solver.  For the small
examples considered in the course this approach is sufficient and
illustrates the underlying concepts clearly.

## 1. Background and tasks

The assignment specifies several tasks related to 1‑safe Petri
nets.  A *dead marking* is defined as a marking in which no
transition is enabled; a *deadlock* is a dead marking reachable
from the initial marking【232856283036056†L112-L115】.  The
optimisation task asks to maximise a linear function over the set of
reachable markings【232856283036056†L116-L124】.  The toolkit
implements the following:

1. **PNML parsing.**  Read a PNML file and construct a Petri net
   representation.  Only the elements relevant for 1‑safe nets
   (places, transitions, arcs and initial markings) are supported.
2. **Explicit reachability.**  Use breadth‑first search (BFS) to
   enumerate all reachable markings.  Report the total number of
   reachable markings and record time and memory usage for
   comparison.
3. **BDD‑based reachability.**  Implement a symbolic algorithm
   using a simple BDD.  Construct a relation BDD for each
   transition and iteratively compute the reachable set until a
   fixpoint is reached.  Count the number of reachable markings by
   dividing the number of satisfying assignments by a factor of
   \(2^{|P|}\) to ignore unused next‑state variables.
4. **Deadlock detection via ILP and BDD.**  Combine the reachable
   set obtained in Task 3 with an integer linear programme to find a
   deadlock marking if one exists.  Since no ILP solver is
   available, the toolkit enumerates satisfying assignments of the
   BDD and checks the enabling conditions directly.  The ILP
   constraints used in theory are described below.
5. **Reachable optimisation.**  Given integer weights \(c_p\) on
   places, maximise the objective function
   \(\sum_p c_p\,M[p]\) subject to the marking \(M\) being
   reachable.  When an ILP solver is unavailable, the reachable set
   is enumerated explicitly or symbolically and the objective is
   evaluated on each marking.

## 2. Implementation overview

The code is split into modules according to their responsibilities.

### 2.1 PNML parsing (`petri/pnml_parser.py`)

This module reads a PNML file using the standard
`xml.etree.ElementTree` library.  Only the basic constructs of
the PNML grammar are supported: places, transitions and arcs.
Initial markings are extracted from the `<initialMarking>` or
`<marking>` elements.  Multiplicities on arcs are stored but have no
effect on 1‑safe nets.  The parser returns dictionaries describing
places (`"initial"` token count and optional `"name"`),
transitions (`"id"` and `"name"`) and arcs (`"source"`,
`"target"` and `"weight"`).

### 2.2 Petri net representation (`petri/petri_net.py`)

The `PetriNet` class wraps the parsed
structures and builds explicit pre/post lists for each transition.
A marking is represented as a `frozenset` of place identifiers.
Convenience methods `is_enabled` and `fire` check whether a
transition can fire under a given marking and compute the next
marking, respectively.  The initial marking is taken as the set
of places with a non‑zero initial token count.

### 2.3 Explicit reachability (`petri/explicit_reachability.py`)

Reachability is computed via a standard BFS.  A queue holds
pending markings and a set of visited markings ensures no state is
processed twice.  For each marking and each transition the
`is_enabled` predicate is evaluated; if enabled, the resulting
marking is added to the queue.  Upon completion the module returns
the set of reachable markings together with the elapsed time and
the resident set size (RSS) of the process measured with
`psutil`.

### 2.4 BDD implementation (`petri/bdd.py`)

To represent sets of markings symbolically the toolkit implements a
reduced ordered binary decision diagram (ROBDD).  A BDD is a rooted
directed acyclic graph in which each non‑terminal node tests a
variable and branches to its low (false) or high (true) child.  By
maintaining a *unique table* keyed by `(var, low, high)` no two
nodes with the same structure are created, yielding a canonical
representation.  Basic Boolean operations are implemented via a
generic `apply` procedure with memoisation, and negation is computed
recursively.  The BDD class also implements existential
quantification (`exist`) and variable substitution (`compose`).

For the symbolic algorithm each place \(p_i\) gives rise to two
Boolean variables: a current state variable `x_i` and a next
state variable `xp_i`.  The variables are ordered as `[x0, x1, …,
x(N-1), xp0, xp1, …, xp(N-1)]`.  An initial marking \(M_0\) is
encoded as a conjunction of literals `x_i` (if \(p_i \in M_0\)) or
`¬x_i` (if \(p_i \notin M_0\)).

### 2.5 Symbolic reachability (`petri/bdd_reachability.py`)

Symbolic reachability is computed as a least fixpoint of the
operation

\[\mathrm{Post}(S) = \bigcup_{t \in T} \exists X.\,S(X) \land R_t(X, X'),\]

where \(S\) is a BDD representing a set of markings, \(X\) and
\(X'\) are vectors of current and next state variables and \(R_t\)
encodes the effect of a transition \(t\).  The relation BDD for a
transition \(t\) with pre‑set \(\mathrm{pre}(t)\) and post‑set
\(\mathrm{post}(t)\) uses the following constraints:

* For each pre place \(p \in \mathrm{pre}(t)\) the current
  variable must be true and the corresponding next variable false:
  \(x_i \land \neg x_i'\).
* For each post place \(p \in \mathrm{post}(t)\) the current
  variable must be false and the next variable true: \(\neg x_i \land x_i'\).
* For every other place the marking does not change, encoded by
  \(x_i \leftrightarrow x_i'\), i.e. `(x_i ∧ x_i') ∨ (¬x_i ∧ ¬x_i')`.

The algorithm repeatedly applies all relation BDDs to the current
set, existentially quantifies away the current variables, renames
next variables to current ones and unions the results.  When no new
states are added the fixpoint has been reached.  The number of
reachable markings is obtained by counting satisfying assignments of
the BDD and dividing by \(2^{|P|}\) to account for the next state
variables, which are unconstrained in the final result.

### 2.6 Deadlock detection and ILP formulation (`petri/deadlock.py`)

In theory, deadlocks can be detected by solving an integer linear
programme over the reachable set.  Introduce binary variables
\(x_p \in \{0,1\}\) for each place \(p\) indicating whether a token
resides in \(p\).  To restrict \(x\) to reachable markings one
encodes the reachable set BDD as a set of linear constraints; for
bounded nets this can be done using the technique of Khomenko and
Koutny [12].  Deadlock avoidance is enforced by requiring that
every transition is disabled.  A transition \(t\) with pre‑set
\(\mathrm{pre}(t)\) and post‑set \(\mathrm{post}(t)\) is enabled
exactly when all pre places contain a token and all post places are
empty.  To forbid this situation we add the constraint

\[\sum_{p\in\mathrm{pre}(t)} \bigl(1 - x_p\bigr) + \sum_{q\in\mathrm{post}(t)} x_q \ge 1.\]

This inequality ensures that for each transition at least one
pre place is empty or one post place already contains a token.  The
ILP therefore looks for an assignment \(x\) satisfying the BDD
constraints and the disabling constraints above.  The toolkit does
not include a generic ILP solver; instead it enumerates satisfying
assignments of the reachable set BDD and checks the enabling
predicate directly, which is equivalent for small nets.

### 2.7 Reachable optimisation (`petri/optimization.py`)

The optimisation task asks to maximise a linear objective
\(\sum_p c_p\,x_p\) over all reachable markings \(x\).  In a full
ILP formulation one would add an objective function
\(\max \sum_p c_p\,x_p\) and solve subject to the reachability
constraints (from the BDD) and the integrality constraints
\(x_p \in \{0,1\}\).  Without an ILP solver the toolkit enumerates
reachable markings either explicitly or symbolically and selects the
marking with the maximum objective value.

## 3. Usage

All source files live in the `petri` package.  The demonstration
scripts in `tests/` can be executed directly to verify the
implementation.  For example, to compare explicit and symbolic
reachability on a small model, run

```sh
PYTHONPATH=. python tests/test_explicit_vs_bdd.py
```

Output (times and memory may vary)::

    === Reachability comparison on sample1.pnml ===
    Explicit enumeration: 2 states
      Time: 0.000007s, Memory: 13,872KB
    Symbolic BDD:      2 states
      Time: 0.000093s, Memory: 14,000KB

To check deadlock detection using explicit and symbolic methods:

```sh
PYTHONPATH=. python tests/test_deadlock.py
```

To maximise an objective over the reachable set:

```sh
PYTHONPATH=. python tests/test_optimization.py
```

These scripts load simple PNML models from `tests/test_models/` and
print the resulting markings, objective values and performance
metrics.  More complex PNML files can be analysed by modifying the
paths accordingly.

## 4. Limitations and remarks

* The BDD implementation is intentionally minimal.  It suffices for
  small nets but is not optimised for large or complex models.
* ILP solving is emulated via enumeration because the environment
  lacks dedicated ILP libraries such as PuLP or Gurobi.  The
  conceptual ILP constraints are nevertheless documented above.
* Time and memory measurements are coarse: they measure the total
  process RSS after each task rather than the peak usage.  For a
  fairer comparison one could integrate more precise profilers.

## 5. References

The implementation and formulas draw upon the assignment description
and relevant literature.  BDDs were popularised for Boolean
function manipulation by Bryant【232856283036056†L269-L276】.  The definition of deadlocks and the
optimisation problem follow the assignment specification【232856283036056†L112-L124】.
