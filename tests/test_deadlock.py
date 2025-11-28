"""Deadlock detection demonstration on a simple Petri net."""

from petri.pnml_parser import parse_pnml
from petri.petri_net import PetriNet
from petri.explicit_reachability import compute_reachable
from petri.bdd_reachability import compute_symbolic_reachable
from petri.deadlock import find_deadlock_explicit, find_deadlock_bdd


def main() -> None:
    places, transitions, arcs = parse_pnml("tests/test_models/sample_deadlock.pnml")
    net = PetriNet(places, transitions, arcs)
    reachable, _, _ = compute_reachable(net)
    dead_mark_exp, t_exp, mem_exp = find_deadlock_explicit(net, reachable)
    # Build symbolic reachable set
    sym_count, state_root, _, _, bdd = compute_symbolic_reachable(net)
    dead_mark_bdd, t_sym, mem_sym = find_deadlock_bdd(net, bdd, state_root)
    print("=== Deadlock detection on sample_deadlock.pnml ===")
    print(f"Explicit deadlock: {dead_mark_exp}")
    print(f"  Time: {t_exp:.6f}s, Memory: {mem_exp // 1024}KB")
    print(f"Symbolic deadlock: {dead_mark_bdd}")
    print(f"  Time: {t_sym:.6f}s, Memory: {mem_sym // 1024}KB")


if __name__ == "__main__":
    main()