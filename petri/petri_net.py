"""Internal representation of 1‑safe Petri nets.

This module defines a small wrapper class around the basic data
structures returned by :func:`petri.pnml_parser.parse_pnml`.  The
resulting :class:`PetriNet` exposes convenience methods for checking
transition enabling and firing transitions, as well as storing the
initial marking.

Only 1‑safe nets are supported: each place can hold at most one
token.  An explicit marking is represented as a :class:`frozenset`
containing the identifiers of places with a token.

Example::

    from petri.pnml_parser import parse_pnml
    from petri.petri_net import PetriNet
    places, transitions, arcs = parse_pnml("model.pnml")
    net = PetriNet(places, transitions, arcs)
    m0 = net.initial_marking
    for t in net.transitions:
        if net.is_enabled(m0, t):
            m1 = net.fire(m0, t)
            ...

"""

from __future__ import annotations

from typing import Dict, Iterable, List, Set, Tuple


class PetriNet:
    """A minimal 1‑safe Petri net model.

    Parameters
    ----------
    places : dict
        Mapping from place identifiers to dictionaries describing the
        place.  The ``initial`` key is expected to hold the number of
        tokens (either ``0`` or ``1`` for 1‑safe nets).
    transitions : list
        A list of transition dictionaries returned by
        :func:`petri.pnml_parser.parse_pnml`.
    arcs : list
        A list of arc dictionaries.  Each arc connects either a place
        to a transition (input arc) or a transition to a place (output
        arc).  Multiplicity greater than one is supported but has no
        effect for 1‑safe nets.
    """

    def __init__(self, places: Dict[str, Dict[str, object]], transitions: List[Dict[str, object]], arcs: List[Dict[str, object]]):
        self.place_ids: List[str] = list(places.keys())
        # Maintain a deterministic order on places to simplify mapping to
        # variable indices in the BDD.  The order is given by the order
        # encountered in the PNML file.
        self.place_index: Dict[str, int] = {pid: i for i, pid in enumerate(self.place_ids)}
        # Build transition structures with explicit pre/post sets
        self.transitions: List[Dict[str, object]] = []
        # Precompute arcs by source and target for efficient lookup
        inputs: Dict[str, List[Tuple[str, int]]] = {}
        outputs: Dict[str, List[Tuple[str, int]]] = {}
        for arc in arcs:
            src = arc["source"]
            tgt = arc["target"]
            w = int(arc.get("weight", 1)) or 1
            if src in places:  # place -> transition
                inputs.setdefault(tgt, []).append((src, w))
            elif tgt in places:  # transition -> place
                outputs.setdefault(src, []).append((tgt, w))
        # Build transitions list
        for t in transitions:
            tid = t["id"]
            pre = []
            post = []
            for src, w in inputs.get(tid, []):
                # multiplicity is ignored in 1‑safe nets; store the place once
                for _ in range(w):
                    pre.append(src)
            for tgt, w in outputs.get(tid, []):
                for _ in range(w):
                    post.append(tgt)
            # Deduplicate pre and post lists for consistency
            # although multiplicities >1 are allowed in PNML, they have no
            # effect when a place can have at most one token
            self.transitions.append({
                "id": tid,
                "name": t.get("name", tid),
                "pre": list(pre),
                "post": list(post),
            })
        # Initial marking: the set of places with a token
        initial = [pid for pid, data in places.items() if int(data.get("initial", 0)) > 0]
        self.initial_marking: frozenset[str] = frozenset(initial)

    # ------------------------------------------------------------------
    # Basic operations
    # ------------------------------------------------------------------
    def is_enabled(self, marking: frozenset[str], transition: Dict[str, object]) -> bool:
        """Check whether a transition is enabled under a given marking.

        A transition is enabled if all its pre‑places contain a token in
        the marking and all its post‑places are free (no token).  For
        1‑safe nets this corresponds to having all pre places in the
        marking and all post places not in the marking.

        Parameters
        ----------
        marking : frozenset[str]
            The current marking represented as a set of place ids.
        transition : dict
            A transition dictionary containing ``pre`` and ``post``
            lists.

        Returns
        -------
        bool
            ``True`` if the transition is enabled, ``False`` otherwise.
        """
        for p in transition["pre"]:
            if p not in marking:
                return False
        for p in transition["post"]:
            if p in marking:
                return False
        return True

    def fire(self, marking: frozenset[str], transition: Dict[str, object]) -> frozenset[str]:
        """Fire a transition and return the new marking.

        Firing removes tokens from all pre‑places of the transition and
        adds tokens to all post‑places.  For 1‑safe nets it is
        guaranteed that post places are free when enabled; the method
        does not check for safety violations.

        Parameters
        ----------
        marking : frozenset[str]
            The current marking.
        transition : dict
            A transition dictionary.

        Returns
        -------
        frozenset[str]
            The marking obtained after firing the transition.
        """
        new_marking: Set[str] = set(marking)
        for p in transition["pre"]:
            new_marking.discard(p)
        for p in transition["post"]:
            new_marking.add(p)
        return frozenset(new_marking)
