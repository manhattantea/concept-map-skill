"""DAG utilities: prerequisite closure, topological layers, cycle detection, ordering."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def prerequisite_closure(
    card_id: str, cards_by_id: dict[str, dict[str, Any]]
) -> set[str]:
    """All transitive prerequisites of card_id (excluding card_id itself)."""
    seen: set[str] = set()
    stack = list(cards_by_id.get(card_id, {}).get("prerequisites", []))
    while stack:
        pid = stack.pop()
        if pid == card_id or pid in seen:
            continue
        seen.add(pid)
        parent = cards_by_id.get(pid)
        if parent:
            stack.extend(parent.get("prerequisites", []))
    return seen


def dependent_closure(card_id: str, cards_by_id: dict[str, dict[str, Any]]) -> set[str]:
    """All cards that transitively depend on card_id."""
    rev: dict[str, list[str]] = defaultdict(list)
    for cid, card in cards_by_id.items():
        for p in card.get("prerequisites", []):
            rev[p].append(cid)
    seen: set[str] = set()
    stack = list(rev.get(card_id, []))
    while stack:
        dep = stack.pop()
        if dep == card_id or dep in seen:
            continue
        seen.add(dep)
        stack.extend(rev.get(dep, []))
    return seen


def compute_layers(cards_by_id: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Topological depth per card: 0 when no in-map prerequisites, else 1 + max(prereq layers)."""
    memo: dict[str, int] = {}

    def _depth(cid: str, visiting: set[str]) -> int:
        if cid in memo:
            return memo[cid]
        if cid in visiting:
            return 0
        visiting.add(cid)
        prereqs = [
            p
            for p in cards_by_id.get(cid, {}).get("prerequisites", [])
            if p in cards_by_id
        ]
        val = 0 if not prereqs else 1 + max(_depth(p, visiting) for p in prereqs)
        visiting.remove(cid)
        memo[cid] = val
        return val

    for cid in cards_by_id:
        _depth(cid, set())
    return memo


def find_cycles(cards_by_id: dict[str, dict[str, Any]]) -> list[list[str]]:
    """Return elementary prerequisite cycles (empty when the graph is a DAG)."""
    color: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def _dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for p in cards_by_id.get(node, {}).get("prerequisites", []):
            if p not in cards_by_id:
                continue
            st = color.get(p, 0)
            if st == 1:
                idx = stack.index(p)
                cyc = stack[idx:] + [p]
                canon = tuple(sorted(stack[idx:]))
                if canon not in seen_sigs:
                    seen_sigs.add(canon)
                    cycles.append(cyc)
            elif st == 0:
                _dfs(p)
        stack.pop()
        color[node] = 2

    for cid in sorted(cards_by_id):
        if color.get(cid, 0) == 0:
            _dfs(cid)
    return cycles


def topo_order(
    cards: dict[str, dict[str, Any]], subset: set[str] | None = None
) -> list[str]:
    """Bottom-up topological order (prerequisites before dependents)."""
    nodes = set(cards.keys()) if subset is None else (subset & set(cards.keys()))
    indeg: dict[str, int] = {n: 0 for n in nodes}
    dependents: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        for p in cards[n].get("prerequisites", []):
            if p in nodes:
                indeg[n] += 1
                dependents[p].append(n)

    q = deque(sorted(n for n, d in indeg.items() if d == 0))
    out: list[str] = []
    while q:
        cur = q.popleft()
        out.append(cur)
        for dep in sorted(dependents[cur]):
            indeg[dep] -= 1
            if indeg[dep] == 0:
                q.append(dep)

    if len(out) < len(nodes):
        out.extend(sorted(nodes - set(out)))
    return out
