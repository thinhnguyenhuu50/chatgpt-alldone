"""Symbolic reachability analysis using a binary decision diagram (BDD).

This module implements a fixpoint computation for the reachable set
of a 1‑safe Petri net using the BDD class defined in
:mod:`petri.bdd`.  The approach closely follows the relational
product described in the assignment: for each transition we build a
relation BDD over current and next state variables; we repeatedly
apply this relation to the current state set until no new markings
are discovered.  The final BDD only references the current state
variables.

The algorithm additionally measures the time elapsed and memory
consumed.  Since Python does not allow precise measurement of memory
usage for individual data structures, we rely on
``psutil.Process().memory_info().rss`` to approximate the memory
footprint of the process.

Example::

    from petri.pnml_parser import parse_pnml
    from petri.petri_net import PetriNet
    from petri.bdd_reachability import compute_symbolic_reachable

    places, transitions, arcs = parse_pnml("model.pnml")
    net = PetriNet(places, transitions, arcs)
    count, bdd_set, elapsed, memory = compute_symbolic_reachable(net)
    print(f"Symbolic reachable states: {count}")

Note
----
The number of variables doubles when creating the relation BDDs:
for each place ``p`` we create a current state variable ``x_i`` and
a next state variable ``xp_i``.  The variable ordering chosen in
this implementation is ``[x0, x1, ..., x(N-1), xp0, xp1, ..., xp(N-1)]``.
This ordering must remain fixed for the duration of the BDD operations.
"""

from __future__ import annotations

import time
from typing import List, Tuple, Dict

import psutil

from .petri_net import PetriNet
from .bdd import BDD


def compute_symbolic_reachable(net: PetriNet) -> Tuple[int, int, float, int, BDD]:
    """Compute the set of reachable markings symbolically via BDDs.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The 1‑safe Petri net to analyse.

    Returns
    -------
    num_states : int
        The total number of reachable markings as counted via the
        symbolic set.  Equivalent to the number of satisfying
        assignments of the BDD over current state variables.
    root_node : int
        The node id of the BDD representing the reachable state set
        (over current variables only).
    elapsed : float
        Elapsed wall‑clock time in seconds for the computation.
    memory : int
        Approximate resident set size (RSS) of the process in bytes
        upon completion.  Useful for comparing with explicit
        enumeration.
    bdd : BDD
        The BDD instance in which the reachable set is represented.
    """
    # Build variable ordering: current and next state variables
    current_vars: List[str] = [f"x{i}" for i in range(len(net.place_ids))]
    next_vars: List[str] = [f"xp{i}" for i in range(len(net.place_ids))]
    var_order = current_vars + next_vars
    bdd = BDD(var_order)
    # Build BDD for the initial marking
    init_bdd = bdd.true
    for i, pid in enumerate(net.place_ids):
        var_name = current_vars[i]
        var_node = bdd.var(var_name)
        # If the place initially holds a token, require x_i = 1; else x_i = 0
        if pid in net.initial_marking:
            init_bdd = bdd.and_(init_bdd, var_node)
        else:
            init_bdd = bdd.and_(init_bdd, bdd.neg(var_node))
    # Precompute relation BDDs for each transition
    relations: List[int] = []
    for t in net.transitions:
        # Start with true
        rel = bdd.true
        pre = t["pre"]
        post = t["post"]
        # Compute enabling and update constraints
        affected = set(pre) | set(post)
        for p in pre:
            i = net.place_index[p]
            x_i = bdd.var(current_vars[i])
            xp_i = bdd.var(next_vars[i])
            # Pre place must have a token in current marking
            rel = bdd.and_(rel, x_i)
            # And must be empty in next marking
            rel = bdd.and_(rel, bdd.neg(xp_i))
        for p in post:
            i = net.place_index[p]
            x_i = bdd.var(current_vars[i])
            xp_i = bdd.var(next_vars[i])
            # Post place must be empty in current marking
            rel = bdd.and_(rel, bdd.neg(x_i))
            # And will contain a token in next marking
            rel = bdd.and_(rel, xp_i)
        # Places not affected by the transition remain unchanged
        unaffected = [pid for pid in net.place_ids if pid not in affected]
        for pid in unaffected:
            i = net.place_index[pid]
            x_i = bdd.var(current_vars[i])
            xp_i = bdd.var(next_vars[i])
            # x_i ↔ xp_i implemented as (x_i ∧ xp_i) ∨ (¬x_i ∧ ¬xp_i)
            conj1 = bdd.and_(x_i, xp_i)
            conj2 = bdd.and_(bdd.neg(x_i), bdd.neg(xp_i))
            eq = bdd.or_(conj1, conj2)
            rel = bdd.and_(rel, eq)
        relations.append(rel)
    # Fixpoint iteration
    start = time.perf_counter()
    current = init_bdd
    while True:
        # Compute one‑step successors for all transitions
        post_union = bdd.false
        for rel in relations:
            # Compute S(x) ∧ R_t(x,x')
            sp = bdd.and_(current, rel)
            # Existentially quantify current variables
            tmp = sp
            for i in range(len(current_vars)):
                tmp = bdd.exist(tmp, i)
            # Rename next variables to current ones via composition
            mapping: Dict[int, int] = {}
            for i in range(len(current_vars)):
                xp_idx = bdd.var_index[next_vars[i]]
                x_node = bdd.var(current_vars[i])
                mapping[xp_idx] = x_node
            renamed = bdd.compose(tmp, mapping)
            post_union = bdd.or_(post_union, renamed)
        # Union with current states
        new_current = bdd.or_(current, post_union)
        # Check fixpoint
        if new_current == current:
            break
        current = new_current
    elapsed = time.perf_counter() - start
    # Count satisfying assignments for current variables only
    # Count satisfying assignments for the reachable set.  The BDD is
    # defined over both the current and next state variables, but
    # ``current`` only references the current variables.  Variables
    # corresponding to the next state are unconstrained and thus
    # contribute a factor of 2 per next variable when using
    # ``sat_count``.  Divide by 2^{|next_vars|} to obtain the actual
    # number of reachable markings.
    raw_count = bdd.sat_count(current, 0)
    num_states = raw_count // (1 << len(next_vars))
    # Memory usage
    memory = psutil.Process().memory_info().rss
    return num_states, current, elapsed, memory, bdd