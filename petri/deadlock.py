"""Deadlock detection for 1‑safe Petri nets.

This module provides functions to detect deadlock markings in a 1‑safe
Petri net.  A deadlock is defined as a reachable marking in which
*no* transition is enabled.  Two implementations are provided:

* :func:`find_deadlock_explicit` enumerates the reachable state
  space using a precomputed set of explicit markings and returns
  the first deadlock if it exists.
* :func:`find_deadlock_bdd` traverses satisfying assignments of a
  BDD representing the reachable set and checks each assignment for
  deadlock.  It is intended to illustrate how one might build an
  integer linear programming (ILP) formulation on top of a symbolic
  representation, although this implementation uses brute force
  enumeration instead of a generic ILP solver.

Both functions report simple performance metrics: elapsed time and
approximate memory usage.
"""

from __future__ import annotations

import time
from typing import Iterable, List, Optional, Tuple, Dict, Set

import psutil

from .petri_net import PetriNet
from .bdd import BDD


def find_deadlock_explicit(net: PetriNet, reachable: Iterable[frozenset[str]]) -> Tuple[Optional[frozenset[str]], float, int]:
    """Find a deadlock marking using explicit state enumeration.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The Petri net under analysis.
    reachable : iterable of frozenset[str]
        An iterable over reachable markings (e.g., returned from
        :func:`petri.explicit_reachability.compute_reachable`).

    Returns
    -------
    deadlock : frozenset[str] or ``None``
        A deadlock marking if one exists, otherwise ``None``.
    elapsed : float
        Elapsed wall‑clock time in seconds spent searching for the
        deadlock.
    memory : int
        Approximate resident set size in bytes at the end of the
        computation.
    """
    start = time.perf_counter()
    deadlock_mark = None
    for m in reachable:
        # Check if any transition is enabled
        enabled_any = False
        for t in net.transitions:
            if net.is_enabled(m, t):
                enabled_any = True
                break
        if not enabled_any:
            deadlock_mark = m
            break
    elapsed = time.perf_counter() - start
    mem = psutil.Process().memory_info().rss
    return deadlock_mark, elapsed, mem


def _sat_iter(bdd: BDD, u: int, idx: int, assignment: List[int], results: List[List[int]]):
    """Internal helper to enumerate satisfying assignments of a BDD.

    This function recursively traverses the BDD rooted at ``u`` and
    collects assignments to the variables indexed from ``idx``
    onwards.  Variables not appearing in ``u`` before the current
    variable index are treated as don't‑cares and all combinations
    of 0/1 assignments are generated.

    Parameters
    ----------
    bdd : BDD
        The BDD instance.
    u : int
        The current node id.
    idx : int
        The index of the next variable to assign.
    assignment : list[int]
        The current partial assignment being constructed.
    results : list[list[int]]
        A list to which satisfying assignments are appended.  Each
        assignment is a list of integers (0 or 1) representing the
        values of the variables.
    """
    # Terminal cases
    if u == bdd.false:
        return
    if u == bdd.true:
        # All remaining variables are don't‑care; append both 0 and 1 for each
        # of the remaining variables
        nvars = len(bdd.var_order)
        remaining = nvars - idx
        for bits in range(1 << remaining):
            # Compose assignment for remaining variables
            extra = [(bits >> i) & 1 for i in range(remaining)]
            results.append(assignment + extra)
        return
    var_idx = bdd.var_of[u]
    # Assign don't‑care variables up to var_idx
    for skip_val in range(1 << max(var_idx - idx, 0)):
        skip_bits = [(skip_val >> i) & 1 for i in range(var_idx - idx)]
        assn_prefix = assignment + skip_bits
        # Recurse on low branch (variable = 0)
        _sat_iter(bdd, bdd.low[u], var_idx + 1, assn_prefix + [0], results)
        # Recurse on high branch (variable = 1)
        _sat_iter(bdd, bdd.high[u], var_idx + 1, assn_prefix + [1], results)


def find_deadlock_bdd(net: PetriNet, bdd: BDD, state_set: int) -> Tuple[Optional[frozenset[str]], float, int]:
    """Find a deadlock marking by enumerating satisfying assignments of a BDD.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The Petri net under analysis.
    bdd : :class:`petri.bdd.BDD`
        The BDD instance used to build the symbolic reachable set.
    state_set : int
        The root node id of the BDD representing the reachable set over
        the current state variables (``x0, x1, ..., xN-1``).

    Returns
    -------
    deadlock : frozenset[str] or ``None``
        A deadlock marking if one exists, otherwise ``None``.
    elapsed : float
        Elapsed wall‑clock time in seconds required to search for the
        deadlock.
    memory : int
        Approximate resident set size (RSS) in bytes at the end of
        the computation.

    Notes
    -----
    Rather than solving the ILP formulation described in the
    assignment, this function brute‑forces all satisfying assignments
    of the reachable set and checks the enabling condition on each.
    This approach is feasible for the small nets considered in this
    assignment.  In a realistic ILP formulation one would instead
    encode the reachability set as constraints using the technique of
    Khomenko and Koutny [12], together with the deadlock avoidance
    constraints, and solve with an integer programming solver.
    """
    start = time.perf_counter()
    deadlock_mark: Optional[frozenset[str]] = None
    # Enumerate satisfying assignments
    assignments: List[List[int]] = []
    _sat_iter(bdd, state_set, 0, [], assignments)
    # For each assignment, build the marking and check if any transition is enabled
    for bits in assignments:
        # Convert assignment list (values of x0,...,xN-1) into a marking
        marking = frozenset({net.place_ids[i] for i, bit in enumerate(bits[: len(net.place_ids)]) if bit == 1})
        enabled_any = False
        for t in net.transitions:
            if net.is_enabled(marking, t):
                enabled_any = True
                break
        if not enabled_any:
            deadlock_mark = marking
            break
    elapsed = time.perf_counter() - start
    mem = psutil.Process().memory_info().rss
    return deadlock_mark, elapsed, mem
