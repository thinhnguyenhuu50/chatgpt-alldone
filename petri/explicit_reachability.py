"""Explicit reachability analysis for 1‑safe Petri nets.

This module provides a breadth‑first search (BFS) implementation for
enumerating all reachable markings of a 1‑safe Petri net.  It
leverages the :class:`petri.petri_net.PetriNet` class for the basic
operations and records simple performance metrics such as elapsed time
and memory consumption.

Example::

    from petri.pnml_parser import parse_pnml
    from petri.petri_net import PetriNet
    from petri.explicit_reachability import compute_reachable

    places, transitions, arcs = parse_pnml("model.pnml")
    net = PetriNet(places, transitions, arcs)
    states, elapsed, memory = compute_reachable(net)
    print(f"Reachable markings: {len(states)}")
    print(f"Elapsed: {elapsed:.6f}s, Memory: {memory // 1024}KB")

The returned ``states`` is a set of immutable markings, each
represented as a :class:`frozenset` of place identifiers.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Set, Tuple, Iterable

import psutil

from .petri_net import PetriNet


def compute_reachable(net: PetriNet) -> Tuple[Set[frozenset[str]], float, int]:
    """Enumerate all reachable markings of a 1‑safe Petri net via BFS.

    Parameters
    ----------
    net : :class:`petri.petri_net.PetriNet`
        The Petri net under analysis.

    Returns
    -------
    reachable : set
        The set of all reachable markings, each encoded as a
        :class:`frozenset` of place identifiers.
    elapsed : float
        The elapsed wall‑clock time in seconds required to compute the
        reachable set.
    memory : int
        The approximate resident set size (RSS) of the process in
        bytes at the end of the computation.  This is a coarse
        measure of memory usage that is useful when comparing the
        explicit algorithm with the symbolic one.
    """
    # Initialise BFS structures
    visited: Set[frozenset[str]] = set()
    queue: deque[frozenset[str]] = deque()
    m0 = net.initial_marking
    queue.append(m0)
    visited.add(m0)
    start = time.perf_counter()
    # BFS loop
    while queue:
        m = queue.popleft()
        for t in net.transitions:
            if net.is_enabled(m, t):
                m2 = net.fire(m, t)
                if m2 not in visited:
                    visited.add(m2)
                    queue.append(m2)
    elapsed = time.perf_counter() - start
    # Approximate memory usage at the end of the computation
    memory = psutil.Process().memory_info().rss
    return visited, elapsed, memory
