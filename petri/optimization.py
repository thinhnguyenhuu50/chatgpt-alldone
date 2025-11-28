"""Optimisation over reachable markings in 1‑safe Petri nets.

This module implements a simple linear optimisation over the set of
reachable markings.  Given integer weights ``c_p`` for each place
``p``, the objective is to maximise the dot product ``sum(c_p * M[p])``
subject to ``M`` belonging to the reachable set.  Two variants are
provided:

* :func:`maximise_explicit` enumerates the reachable set explicitly.
* :func:`maximise_bdd` enumerates satisfying assignments of a BDD
  representing the reachable set.

Both functions return the optimal marking (if any), the optimal
objective value, elapsed time and approximate memory usage.  In the
absence of a generic ILP solver in the environment, this exhaustive
search suffices for small nets.
"""

from __future__ import annotations

import time
from typing import Dict, Iterable, Optional, Tuple, List

import psutil

from .petri_net import PetriNet
from .bdd import BDD
from .deadlock import _sat_iter


def maximise_explicit(net: PetriNet, reachable: Iterable[frozenset[str]], weights: Dict[str, int]) -> Tuple[Optional[frozenset[str]], int, float, int]:
    """Return a reachable marking maximising a linear objective.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The net under consideration.
    reachable : iterable of frozenset[str]
        An iterable of reachable markings.
    weights : dict[str, int]
        A mapping from place identifiers to integer weights.

    Returns
    -------
    best_marking : frozenset[str] or ``None``
        The reachable marking that maximises the objective, or
        ``None`` if no reachable marking exists.
    best_value : int
        The value of the objective function at the optimum.
    elapsed : float
        Elapsed wall‑clock time in seconds.
    memory : int
        Approximate resident set size (RSS) in bytes upon completion.
    """
    start = time.perf_counter()
    best_value = None
    best_marking = None
    # Iterate through reachable markings and compute objective
    for m in reachable:
        value = 0
        for p in m:
            value += int(weights.get(p, 0))
        if best_value is None or value > best_value:
            best_value = value
            best_marking = m
    elapsed = time.perf_counter() - start
    mem = psutil.Process().memory_info().rss
    if best_value is None:
        return None, 0, elapsed, mem
    return best_marking, best_value, elapsed, mem


def maximise_bdd(net: PetriNet, bdd: BDD, state_set: int, weights: Dict[str, int]) -> Tuple[Optional[frozenset[str]], int, float, int]:
    """Optimise a linear objective over a BDD representing reachable markings.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The Petri net under consideration.
    bdd : :class:`petri.bdd.BDD`
        The BDD instance encoding the reachable set.
    state_set : int
        The root node id of the BDD representing the reachable set over
        current state variables.
    weights : dict[str, int]
        A mapping from place identifiers to integer weights.

    Returns
    -------
    best_marking : frozenset[str] or ``None``
        A reachable marking that maximises the objective, or ``None``
        if the reachable set is empty.
    best_value : int
        The maximum objective value.
    elapsed : float
        Elapsed wall‑clock time in seconds.
    memory : int
        Approximate resident set size (RSS) in bytes upon completion.

    Notes
    -----
    This function enumerates satisfying assignments of the reachable
    set BDD in the same manner as
    :func:`petri.deadlock.find_deadlock_bdd`.  In a full ILP
    implementation the objective and the reachability set would be
    encoded directly in the ILP model.
    """
    start = time.perf_counter()
    # Enumerate assignments
    assignments: List[List[int]] = []
    _sat_iter(bdd, state_set, 0, [], assignments)
    best_value: Optional[int] = None
    best_marking: Optional[frozenset[str]] = None
    for bits in assignments:
        marking = frozenset({net.place_ids[i] for i, bit in enumerate(bits[: len(net.place_ids)]) if bit == 1})
        value = sum(int(weights.get(p, 0)) for p in marking)
        if best_value is None or value > best_value:
            best_value = value
            best_marking = marking
    elapsed = time.perf_counter() - start
    mem = psutil.Process().memory_info().rss
    if best_value is None:
        return None, 0, elapsed, mem
    return best_marking, best_value, elapsed, mem
