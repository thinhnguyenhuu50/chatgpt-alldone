"""Utilities for reading Petri nets stored in PNML files.

This module implements a very lightweight PNML reader capable of
parsing 1‑safe nets.  Only a small subset of the PNML specification
is supported: places, transitions and arcs (with optional weights),
and the initial marking attached to each place.  In particular,
annotations such as labels and names are preserved when present but
are not strictly required for the algorithms used in this assignment.

The parser produces simple Python dictionaries which can then be
consumed by :mod:`petri.petri_net.PetriNet` to build an internal
representation of the net.

Example::

    from petri.pnml_parser import parse_pnml
    places, transitions, arcs = parse_pnml("model.pnml")
    print(places)
    # {"p0": {"name": "P0", "initial": 1}, "p1": {...}}

Note
----
This parser uses the standard ``xml.etree.ElementTree`` module and
performs minimal validation.  It assumes the input PNML file is
syntactically correct and describes a 1‑safe Petri net.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple


def _strip_namespace(tag: str) -> str:
    """Return the local part of an XML tag by stripping any namespace."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def parse_pnml(path: str) -> Tuple[Dict[str, Dict[str, object]], List[Dict[str, object]], List[Dict[str, object]]]:
    """Parse a PNML file and return basic Petri net components.

    Parameters
    ----------
    path : str
        The path to a PNML file.

    Returns
    -------
    places : dict
        A mapping from place identifiers to dictionaries with keys
        ``name`` and ``initial`` (an integer number of tokens, typically
        ``0`` or ``1`` for 1‑safe nets).  If a place has no explicit
        name the identifier itself is used as the name.
    transitions : list
        A list of transition dictionaries.  Each transition dictionary
        contains the keys ``id`` (the transition identifier) and
        ``name``.  Labels are optional; if absent the identifier is
        reused as the name.
    arcs : list
        A list of arc dictionaries.  Each entry has keys ``source``,
        ``target`` and ``weight``.  The weight defaults to ``1`` if
        not specified in the PNML.

    Notes
    -----
    The PNML specification is quite flexible.  This parser supports
    only the elements commonly found in academic examples: places,
    transitions and arcs.  The initial marking for a place is
    extracted from either the ``initialMarking`` or ``marking``
    subelements; if neither is present the place is assumed to have
    zero tokens.
    """
    tree = ET.parse(path)
    root = tree.getroot()

    # Search for the first <net> element, disregarding namespace
    net = None
    for elem in root.iter():
        if _strip_namespace(elem.tag) == "net":
            net = elem
            break
    if net is None:
        raise ValueError(f"No <net> element found in PNML file {path}")

    places: Dict[str, Dict[str, object]] = {}
    transitions: List[Dict[str, object]] = []
    arcs: List[Dict[str, object]] = []

    # Parse places
    for place in net.iter():
        if _strip_namespace(place.tag) != "place":
            continue
        pid = place.get("id")
        if pid is None:
            continue
        # Extract the human readable name if present
        name = pid
        for name_elem in place.iter():
            if _strip_namespace(name_elem.tag) == "name":
                text_elem = None
                for child in name_elem.iter():
                    if _strip_namespace(child.tag) == "text":
                        text_elem = child
                        break
                if text_elem is not None and text_elem.text is not None:
                    name = text_elem.text.strip()
                break
        # Extract initial marking; PNML may use <initialMarking> or <marking>
        initial_tokens = 0
        for marking_elem in place.iter():
            tag = _strip_namespace(marking_elem.tag)
            if tag in {"initialMarking", "marking"}:
                text_elem = None
                for child in marking_elem.iter():
                    if _strip_namespace(child.tag) == "text":
                        text_elem = child
                        break
                if text_elem is not None and text_elem.text is not None:
                    try:
                        initial_tokens = int(text_elem.text.strip())
                    except ValueError:
                        initial_tokens = 0
                break
        places[pid] = {"name": name, "initial": initial_tokens}

    # Parse transitions
    for trans in net.iter():
        if _strip_namespace(trans.tag) != "transition":
            continue
        tid = trans.get("id")
        if tid is None:
            continue
        name = tid
        for name_elem in trans.iter():
            if _strip_namespace(name_elem.tag) == "name":
                text_elem = None
                for child in name_elem.iter():
                    if _strip_namespace(child.tag) == "text":
                        text_elem = child
                        break
                if text_elem is not None and text_elem.text is not None:
                    name = text_elem.text.strip()
                break
        transitions.append({"id": tid, "name": name})

    # Parse arcs
    for arc in net.iter():
        if _strip_namespace(arc.tag) != "arc":
            continue
        src = arc.get("source")
        tgt = arc.get("target")
        if src is None or tgt is None:
            continue
        weight = 1
        # A weight can be specified via an <inscription> element
        for insc in arc.iter():
            if _strip_namespace(insc.tag) == "inscription":
                text_elem = None
                for child in insc.iter():
                    if _strip_namespace(child.tag) == "text":
                        text_elem = child
                        break
                if text_elem is not None and text_elem.text is not None:
                    try:
                        weight = int(text_elem.text.strip())
                    except ValueError:
                        weight = 1
                break
        arcs.append({"source": src, "target": tgt, "weight": weight})

    return places, transitions, arcs
