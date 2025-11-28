"""A very small Binary Decision Diagram (BDD) implementation.

This module implements a reduced ordered BDD (ROBDD) suitable for
representing sets of Boolean assignments over a fixed set of
variables.  Although not as efficient as industrial strength
libraries such as CUDD or PyEDA, it is sufficient for the small
examples encountered in this assignment.

The implementation follows a classical construction: each node is
described by the index of the variable it tests and pointers to its
``low`` (false) and ``high`` (true) children.  Terminal nodes 0 and 1
represent the constant functions false and true.  A unique table
ensures a canonical form: no two nodes with the same variable and
children are distinct, and a node whose low and high children are
identical is reduced to the child itself.

Common Boolean operations (AND, OR, XOR) are implemented via a
generic ``apply`` procedure with memoisation.  Negation is computed
recursively.  Existential quantification and composition (variable
replacement) are provided for symbolic image computation.

The interface intentionally exposes only integer node identifiers.  A
node id of ``0`` denotes the constant false BDD, and ``1`` denotes
true.  See :class:`BDD` for details.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple


class BDD:
    """Reduced ordered binary decision diagram.

    Parameters
    ----------
    var_order : list[str]
        A list of variable names defining the order in which variables
        are tested.  The index of each variable in this list is used
        internally as the variable index.  All BDD operations must
        respect this ordering.
    """

    def __init__(self, var_order: List[str]):
        # Variable ordering and mapping name -> index
        self.var_order: List[str] = list(var_order)
        self.var_index: Dict[str, int] = {name: i for i, name in enumerate(self.var_order)}
        # Arrays storing node attributes: variable tested, low child and high child
        # Index 0 represents the constant false function; index 1 represents true
        # For terminals we set var_of to -1
        self.var_of: List[int] = [-1, -1]
        self.low: List[int] = [0, 0]
        self.high: List[int] = [1, 1]
        # Unique table mapping (var_idx, low_id, high_id) to node id
        self._unique: Dict[Tuple[int, int, int], int] = {}
        # Cache for apply operation keyed by (op_name, u, v)
        self._apply_cache: Dict[Tuple[str, int, int], int] = {}
        # Cache for negation to avoid recomputing negation of the same node
        self._neg_cache: Dict[int, int] = {}
        # Cache for restrict operation keyed by (u, var_idx, value)
        self._restrict_cache: Dict[Tuple[int, int, int], int] = {}
        # Cache for composition keyed by (u, frozenset(mapping items))
        self._compose_cache: Dict[Tuple[int, Tuple[Tuple[int, int], ...]], int] = {}
        # Cache for sat_count keyed by (u, start_idx)
        self._sat_count_cache: Dict[Tuple[int, int], int] = {}
        # Cache for variable BDDs: mapping var_idx -> node id for x_i = true
        self._var_nodes: Dict[int, int] = {}

    # ------------------------------------------------------------------
    # Node construction
    # ------------------------------------------------------------------
    def mk(self, var_idx: int, low: int, high: int) -> int:
        """Create or reuse a non‑terminal BDD node.

        If ``low == high`` the node is reduced to its child.  Otherwise
        the unique table is consulted to ensure that no two nodes with
        identical parameters are created.

        Parameters
        ----------
        var_idx : int
            The index of the variable tested by the node.
        low : int
            The node id reached when the variable is false.
        high : int
            The node id reached when the variable is true.

        Returns
        -------
        int
            The id of the resulting BDD node.
        """
        # Reduction rule: if children are identical use the child
        if low == high:
            return low
        key = (var_idx, low, high)
        # Look up in unique table
        uid = self._unique.get(key)
        if uid is not None:
            return uid
        # Otherwise allocate a new node
        uid = len(self.var_of)
        self.var_of.append(var_idx)
        self.low.append(low)
        self.high.append(high)
        self._unique[key] = uid
        return uid

    # ------------------------------------------------------------------
    # Terminal nodes
    # ------------------------------------------------------------------
    @property
    def false(self) -> int:
        return 0

    @property
    def true(self) -> int:
        return 1

    # ------------------------------------------------------------------
    # Variable BDDs
    # ------------------------------------------------------------------
    def var(self, var_name: str) -> int:
        """Return the BDD representing the variable being true.

        This method creates a unique node for the variable if it does
        not already exist.  For a variable ``x_i`` the returned BDD
        is equivalent to the function mapping assignments to the value
        of ``x_i``.

        Parameters
        ----------
        var_name : str
            The name of the variable.

        Returns
        -------
        int
            A node id representing the variable.
        """
        idx = self.var_index[var_name]
        if idx in self._var_nodes:
            return self._var_nodes[idx]
        # Create node var = true -> high child true and low child false
        node_id = self.mk(idx, self.false, self.true)
        self._var_nodes[idx] = node_id
        return node_id

    # ------------------------------------------------------------------
    # Boolean operations
    # ------------------------------------------------------------------
    def _apply(self, op_name: str, u: int, v: int) -> int:
        """Generic apply operation for binary Boolean functions.

        The ``op_name`` must be one of ``'and'``, ``'or'`` or ``'xor'``.
        To compute the negation of a single BDD use :meth:`neg` which
        is implemented separately.

        Parameters
        ----------
        op_name : str
            The name of the Boolean operator.
        u : int
            The first operand BDD node id.
        v : int
            The second operand BDD node id.

        Returns
        -------
        int
            The node id representing the result of applying ``op_name``
            to the two functions.
        """
        # Use cached result if available
        key = (op_name, u, v)
        res = self._apply_cache.get(key)
        if res is not None:
            return res
        # If both operands are terminals evaluate directly
        if u <= 1 and v <= 1:
            # Interpret node ids 0/1 as False/True
            a = bool(u)
            b = bool(v)
            if op_name == 'and':
                value = a and b
            elif op_name == 'or':
                value = a or b
            elif op_name == 'xor':
                value = (a != b)
            else:
                raise ValueError(f"Unsupported op_name {op_name}")
            res = self.true if value else self.false
            self._apply_cache[key] = res
            return res
        # Determine the top variable amongst the operands
        var_u = self.var_of[u]
        var_v = self.var_of[v]
        # Variables with index -1 correspond to terminals and can be skipped
        if var_u == -1 and var_v == -1:
            # This branch should have been handled above
            raise AssertionError("Unreachable: both operands are terminals but not caught")
        if var_u == -1:
            top = var_v
        elif var_v == -1:
            top = var_u
        else:
            top = var_u if var_u < var_v else var_v
        # Project operands onto the subtrees matching the top variable
        def split(node: int, var_idx: int) -> Tuple[int, int]:
            """Return the low and high children when restricting node to var_idx.

            If the node tests a variable later than var_idx the node
            itself is reused as both branches.
            """
            node_var = self.var_of[node]
            if node_var == -1 or node_var > var_idx:
                # The variable does not appear in this node; both
                # assignments lead to the same node
                return node, node
            if node_var == var_idx:
                return self.low[node], self.high[node]
            # node_var < var_idx: The node tests an earlier variable;
            # this cannot happen if ordering is respected because the
            # children will be evaluated before var_idx is reached
            # However, we handle it by delegating to children
            # Note: This case should not happen as apply always splits
            # on the minimum variable across u and v.
            return node, node

        u_low, u_high = split(u, top)
        v_low, v_high = split(v, top)
        low_res = self._apply(op_name, u_low, v_low)
        high_res = self._apply(op_name, u_high, v_high)
        # Combine the results using the top variable
        res = self.mk(top, low_res, high_res)
        # Cache the result
        self._apply_cache[key] = res
        return res

    def _neg(self, u: int) -> int:
        """Recursively compute the negation of a BDD node.

        The negation is computed by swapping the terminal nodes and
        recursively negating the low and high children.  Results are
        cached to avoid recomputation.
        """
        cached = self._neg_cache.get(u)
        if cached is not None:
            return cached
        if u <= 1:
            # Terminal nodes: swap 0 and 1
            res = self.true if u == self.false else self.false
            self._neg_cache[u] = res
            return res
        var_u = self.var_of[u]
        low_neg = self._neg(self.low[u])
        high_neg = self._neg(self.high[u])
        res = self.mk(var_u, low_neg, high_neg)
        self._neg_cache[u] = res
        return res

    # Public wrappers for Boolean operations
    def and_(self, u: int, v: int) -> int:
        return self._apply('and', u, v)

    def or_(self, u: int, v: int) -> int:
        return self._apply('or', u, v)

    def xor(self, u: int, v: int) -> int:
        return self._apply('xor', u, v)

    def neg(self, u: int) -> int:
        return self._neg(u)

    # ------------------------------------------------------------------
    # Ternary operation: if‑then‑else
    # ------------------------------------------------------------------
    def ite(self, f: int, g: int, h: int) -> int:
        """Return the BDD representing the conditional ``f ? g : h``.

        Implementation based on the Shannon expansion identity:
        ``ITE(f, g, h) = (f ∧ g) ∨ (¬f ∧ h)``.
        """
        return self.or_(self.and_(f, g), self.and_(self.neg(f), h))

    # ------------------------------------------------------------------
    # Restriction and existential quantification
    # ------------------------------------------------------------------
    def restrict(self, u: int, var_idx: int, value: int) -> int:
        """Restrict a BDD by assigning a Boolean value to a variable.

        Parameters
        ----------
        u : int
            The node id of the BDD to restrict.
        var_idx : int
            The index of the variable being assigned.
        value : int
            Either ``0`` or ``1`` indicating the value of the variable.

        Returns
        -------
        int
            The node id of the restricted BDD.
        """
        key = (u, var_idx, value)
        cached = self._restrict_cache.get(key)
        if cached is not None:
            return cached
        # Terminal node: nothing to restrict
        if u <= 1:
            self._restrict_cache[key] = u
            return u
        node_var = self.var_of[u]
        if node_var > var_idx:
            # Variable to restrict does not appear in this subtree
            self._restrict_cache[key] = u
            return u
        if node_var == var_idx:
            # Replace this node by the chosen branch
            child = self.high[u] if value else self.low[u]
            res = self.restrict(child, var_idx, value)
            self._restrict_cache[key] = res
            return res
        # node_var < var_idx: the current node tests an earlier variable,
        # restrict its children
        low_res = self.restrict(self.low[u], var_idx, value)
        high_res = self.restrict(self.high[u], var_idx, value)
        res = self.mk(node_var, low_res, high_res)
        self._restrict_cache[key] = res
        return res

    def exist(self, u: int, var_idx: int) -> int:
        """Perform existential quantification of a variable in a BDD.

        The result corresponds to ``∃x. u`` and is computed as
        ``restrict(u, x=0) ∨ restrict(u, x=1)``.
        """
        low = self.restrict(u, var_idx, 0)
        high = self.restrict(u, var_idx, 1)
        return self.or_(low, high)

    # ------------------------------------------------------------------
    # Composition
    # ------------------------------------------------------------------
    def compose(self, u: int, mapping: Dict[int, int]) -> int:
        """Substitute variables in a BDD according to a mapping.

        The ``mapping`` argument maps variable indices to replacement
        BDDs.  When a variable tested in ``u`` is found in the mapping,
        it is replaced by the corresponding BDD via the ITE operator.

        Parameters
        ----------
        u : int
            The root node id of the BDD to transform.
        mapping : dict
            A dictionary mapping variable indices to BDD node ids that
            should replace them.  Variables not appearing in the
            mapping are left unchanged.

        Returns
        -------
        int
            The node id of the composed BDD.
        """
        # Use a cache keyed by the current node and a frozenset of the mapping items
        # to avoid recomputing subtrees under identical conditions.  We sort
        # mapping items to ensure determinism.
        mapping_items = tuple(sorted(mapping.items()))
        key = (u, mapping_items)
        cached = self._compose_cache.get(key)
        if cached is not None:
            return cached
        # Terminal nodes are unaffected by composition
        if u <= 1:
            self._compose_cache[key] = u
            return u
        var_idx = self.var_of[u]
        # If the current variable is in the mapping, replace it by the mapped BDD
        if var_idx in mapping:
            f = mapping[var_idx]
            # Compose subtrees
            g = self.compose(self.high[u], mapping)
            h = self.compose(self.low[u], mapping)
            res = self.ite(f, g, h)
            self._compose_cache[key] = res
            return res
        # Otherwise recursively compose children
        low_res = self.compose(self.low[u], mapping)
        high_res = self.compose(self.high[u], mapping)
        res = self.mk(var_idx, low_res, high_res)
        self._compose_cache[key] = res
        return res

    # ------------------------------------------------------------------
    # Satisfying assignment counting
    # ------------------------------------------------------------------
    def sat_count(self, u: int, start_idx: int) -> int:
        """Count the number of satisfying assignments over a suffix of variables.

        This method returns the number of assignments to variables
        ``var_order[start_idx:]`` that make the function represented by
        ``u`` evaluate to true.  Variables appearing before
        ``start_idx`` are assumed to be fixed by the caller.

        Parameters
        ----------
        u : int
            The root of the BDD to count satisfying assignments for.
        start_idx : int
            The first variable index to consider.  Variables with a
            smaller index are treated as having already been assigned.

        Returns
        -------
        int
            The number of satisfying assignments for the variables
            starting at ``start_idx``.
        """
        key = (u, start_idx)
        cached = self._sat_count_cache.get(key)
        if cached is not None:
            return cached
        # Terminal nodes: either zero or all combinations
        if u == self.false:
            self._sat_count_cache[key] = 0
            return 0
        if u == self.true:
            # All remaining variables can be set arbitrarily
            num = 1 << (len(self.var_order) - start_idx)
            self._sat_count_cache[key] = num
            return num
        var_idx = self.var_of[u]
        # Skip variables that do not appear before var_idx
        skip = var_idx - start_idx
        # Count assignments in low and high branches
        low_count = self.sat_count(self.low[u], var_idx + 1)
        high_count = self.sat_count(self.high[u], var_idx + 1)
        # Each skipped variable doubles the number of assignments
        total = (low_count + high_count) << skip
        self._sat_count_cache[key] = total
        return total

    # ------------------------------------------------------------------
    # Boolean formula printing
    # ------------------------------------------------------------------
    def formula(self, u: int) -> str:
        """Return a human-readable Boolean formula for the BDD rooted at ``u``.

        The formula is built using the Shannon expansion:
            f = (x & f_high) | (!x & f_low)
        with a few simplifications for readability.
        """
        cache: Dict[int, str] = {}

        def _rec(node: int) -> str:
            # Memoised recursion on the DAG
            if node in cache:
                return cache[node]

            # Terminal nodes
            if node == self.false:
                s = "0"
            elif node == self.true:
                s = "1"
            else:
                var_name = self.var_order[self.var_of[node]]
                low = self.low[node]
                high = self.high[node]

                low_str = _rec(low)
                high_str = _rec(high)

                # Simple patterns: variable and its negation
                if low == self.false and high == self.true:
                    # node represents var_name
                    s = var_name
                elif low == self.true and high == self.false:
                    # node represents !var_name
                    s = f"!{var_name}"
                else:
                    terms = []
                    if high != self.false:
                        terms.append(f"({var_name} & {high_str})")
                    if low != self.false:
                        terms.append(f"(!{var_name} & {low_str})")

                    if not terms:
                        s = "0"
                    elif len(terms) == 1:
                        s = terms[0]
                    else:
                        s = "(" + " | ".join(terms) + ")"

            cache[node] = s
            return s

        return _rec(u)

    def print_formula(self, u: int) -> None:
        """Print the Boolean formula corresponding to the BDD rooted at ``u``."""
        print(self.formula(u))
