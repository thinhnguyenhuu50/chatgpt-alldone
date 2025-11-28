"""Optimisation demonstration on a simple Petri net."""

from petri.pnml_parser import parse_pnml
from petri.petri_net import PetriNet
from petri.explicit_reachability import compute_reachable
from petri.bdd_reachability import compute_symbolic_reachable
from petri.optimization import maximise_explicit, maximise_bdd


def main() -> None:
    # Load the sample net without deadlock for optimisation
    places, transitions, arcs = parse_pnml("tests/test_models/sample1.pnml")
    net = PetriNet(places, transitions, arcs)
    # Define weights for each place
    weights = {"p0": 1, "p1": 2}
    # Explicit enumeration
    reachable, _, _ = compute_reachable(net)
    best_m_exp, best_val_exp, t_exp, mem_exp = maximise_explicit(net, reachable, weights)
    # Symbolic enumeration
    sym_count, state_root, _, _, bdd = compute_symbolic_reachable(net)
    best_m_sym, best_val_sym, t_sym, mem_sym = maximise_bdd(net, bdd, state_root, weights)
    # Report
    print("=== Optimisation on sample1.pnml ===")
    print(f"Explicit: best marking = {best_m_exp}, value = {best_val_exp}")
    print(f"  Time: {t_exp:.6f}s, Memory: {mem_exp // 1024}KB")
    print(f"Symbolic: best marking = {best_m_sym}, value = {best_val_sym}")
    print(f"  Time: {t_sym:.6f}s, Memory: {mem_sym // 1024}KB")


if __name__ == "__main__":
    main()
