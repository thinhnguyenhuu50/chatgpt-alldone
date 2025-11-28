"""Comparison of explicit and BDD‑based reachability on a simple model."""

from petri.pnml_parser import parse_pnml
from petri.petri_net import PetriNet
from petri.explicit_reachability import compute_reachable
from petri.bdd_reachability import compute_symbolic_reachable


def main() -> None:
    # Load test model
    places, transitions, arcs = parse_pnml("tests/test_models/traffic_light.pnml")
    net = PetriNet(places, transitions, arcs)
    # Compute reachable set explicitly
    explicit_states, explicit_time, explicit_mem = compute_reachable(net)
    # Compute reachable set symbolically
    sym_count, _root, sym_time, sym_mem, _BDD = compute_symbolic_reachable(net)
    # Report results
    print("=== Reachability comparison on sample1.pnml ===")
    print(f"Explicit enumeration: {len(explicit_states)} states")
    print(f"  Time: {explicit_time:.6f}s, Memory: {explicit_mem // 1024}KB")
    print(f"Symbolic BDD:      {sym_count} states")
    print(f"  Time: {sym_time:.6f}s, Memory: {sym_mem // 1024}KB")
    _BDD.print_formula(_root)

if __name__ == "__main__":
    main()
