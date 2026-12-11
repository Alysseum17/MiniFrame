"""Bounded reach diagnostic for the contextual generator of test_contextual_oracles.py.

It samples contextual_cases, the strategy that the property draws, with fixed local seeds
and reports structural frequencies. It also runs the plain Python model, never MiniFrame
or Polars, to count windows that slide and failing values. The normal dev and ci profiles
stay random. Run from the repository root:

    uv run --locked python tests/contextual_reach.py --samples 2000 --seed 20261209
"""

import argparse
from collections import Counter
from collections.abc import Iterable

from contextual import (
    ARITHMETIC,
    COMPARISONS,
    COMPUTED_KEY,
    Case,
    Context,
    Domain,
    Node,
    contextual_cases,
    depth,
    family,
    walk,
)
from contextual_reference import (
    Int64Overflow,
    Probe,
    agg_values,
    groups,
    rows_of,
    select_values,
)
from hypothesis import HealthCheck, Phase, given, seed, settings

ROW_KINDS = {
    **dict.fromkeys(ARITHMETIC, "arithmetic"),
    **dict.fromkeys(COMPARISONS, "comparison"),
    **dict.fromkeys(("and", "or", "not"), "Kleene logic"),
    **dict.fromkeys(("is_null", "is_not_null"), "null predicate"),
    "fill": "fill_null",
    "cast": "cast",
    "neg": "negation",
}
COMBINATIONS: tuple[tuple[Context, Domain], ...] = (
    ("select", "shared"),
    ("select", "exceptional"),
    ("agg", "shared"),
    ("agg", "exceptional"),
)


def sample(context: Context, domain: Domain, count: int, seed_value: int) -> list[Case]:
    cases: list[Case] = []

    @seed(seed_value)
    @settings(
        max_examples=count,
        phases=[Phase.generate],
        database=None,
        deadline=None,
        suppress_health_check=list(HealthCheck),
    )
    @given(contextual_cases(context, domain))
    def collect(case: Case) -> None:
        cases.append(case)

    collect()
    return cases


def percent(part: int, whole: int) -> str:
    return f"{part} ({100 * part / whole:.1f}%)" if whole else "0"


def show(title: str, counts: Counter[object] | Counter[str], whole: int) -> None:
    print(f"\n{title}")
    for key, value in sorted(counts.items(), key=lambda item: (-item[1], str(item[0]))):
        print(f"  {key}: {percent(value, whole)}")


def contextual_paths(node: Node, above: tuple[str, ...] = ()) -> Iterable[tuple[str, ...]]:
    here = family(node.op)
    chain = (*above, here) if here in ("aggregate", "window", "over") else above
    if not node.children:
        yield chain
    for child in node.children:
        yield from contextual_paths(child, chain)


def key_sets(case: Case) -> list[tuple[str, ...]]:
    found = [node.keys for node in walk(case.tree) if node.op == "over"]
    return [case.keys, *found] if case.context == "agg" else found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261209)
    options = parser.parse_args()
    per = options.samples // len(COMBINATIONS)

    cases: list[Case] = []
    for offset, (context, domain) in enumerate(COMBINATIONS):
        drawn = sample(context, domain, per, options.seed + offset)
        print(f"{context}/{domain}: seed {options.seed + offset}, {len(drawn)} samples")
        cases += drawn
    total = len(cases)
    print(f"\nsampled trees: {total}")

    depths: Counter[object] = Counter(depth(case.tree) for case in cases)
    sizes: Counter[object] = Counter(min(len(walk(case.tree)), 16) for case in cases)
    roots: Counter[str] = Counter(case.tree.op for case in cases)
    anywhere: Counter[str] = Counter(
        op for case in cases for op in {node.op for node in walk(case.tree)}
    )
    kinds: Counter[str] = Counter(
        kind
        for case in cases
        for kind in {ROW_KINDS[node.op] for node in walk(case.tree) if node.op in ROW_KINDS}
    )
    root_families: Counter[str] = Counter(family(case.tree.op) for case in cases)
    families: Counter[str] = Counter(
        name for case in cases for name in {family(node.op) for node in walk(case.tree)}
    )
    dtypes: Counter[str] = Counter(
        f"{family(node.op)} {node.op}: {node.children[0].dtype.value} -> {node.dtype.value}"
        for case in cases
        for node in walk(case.tree)
        if family(node.op) in ("aggregate", "window")
    )
    shapes: Counter[str] = Counter(
        f"{'scalar' if node.scalar else 'column'} {family(node.op)}"
        for case in cases
        for node in walk(case.tree)
    )
    scalar_operands: Counter[str] = Counter(
        f"scalar operand of {family(node.op)}"
        for case in cases
        for node in walk(case.tree)
        if family(node.op) in ("aggregate", "window") and node.children[0].scalar
    )
    nesting: Counter[str] = Counter()
    for case in cases:
        chains = {" > ".join(chain) for chain in contextual_paths(case.tree) if len(chain) > 1}
        nesting.update(chains)
        deepest = max((len(chain) for chain in contextual_paths(case.tree)), default=0)
        nesting[f"trees with {min(deepest, 4)} nested contextual levels"] += 1
    over_roots: Counter[str] = Counter(
        f"over of {family(node.children[0].op)} {node.children[0].op}; keys {node.keys}"
        for case in cases
        for node in walk(case.tree)
        if node.op == "over"
    )

    heights: Counter[object] = Counter(case.height for case in cases)
    frames: Counter[str] = Counter()
    group_counts: Counter[object] = Counter()
    group_sizes: Counter[object] = Counter()
    keys_seen: Counter[str] = Counter()
    for case in cases:
        rows = rows_of(case.data)
        frames["empty frame"] += case.height == 0
        frames["singleton frame"] += case.height == 1
        nulls = [
            name for name, cells in case.data.items() if cells and all(v is None for v in cells)
        ]
        frames["frame with an all-null operand column"] += bool(nulls)
        frames["frame with a nullable operand column"] += any(
            None in cells and any(v is not None for v in cells)
            for name, cells in case.data.items()
            if name not in ("k", "j")
        )
        for keys in key_sets(case):
            parts = groups(rows, keys)
            group_counts[min(len(parts), 6)] += 1
            group_sizes.update(min(len(part), 6) for part in parts)
            keys_seen["key sets evaluated"] += 1
            keys_seen["composite key"] += len(keys) > 1
            keys_seen["computed key"] += COMPUTED_KEY in keys
            keys_seen["singleton group present"] += any(len(part) == 1 for part in parts)
            keys_seen["null key group present"] += any(
                rows[part[0]].get(name) is None
                for part in parts
                for name in keys
                if name in rows[0]
            )
            keys_seen["interleaved groups"] += any(
                part != list(range(part[0], part[0] + len(part))) for part in parts
            )

    probe = Probe()
    outcomes: Counter[str] = Counter()
    sliding: Counter[str] = Counter()
    for case in cases:
        rows = rows_of(case.data)
        local = Probe()
        try:
            if case.context == "agg":
                agg_values(case.tree, rows, case.keys, local)
            else:
                select_values(case.tree, rows, local)
            outcomes[f"{case.domain}: values"] += 1
        except Int64Overflow:
            outcomes[f"{case.domain}: ComputeError Int64 overflow"] += 1
        probe.windows.update(local.windows)
        if any(node.op.startswith("rolling") for node in walk(case.tree)):
            sliding["trees with a rolling node"] += 1
            sliding["... where a window drops a row"] += local.windows["slid"] > 0
            sliding["... where a window is partial"] += local.windows["growing"] > 0
    widths: Counter[object] = Counter(
        node.size for case in cases for node in walk(case.tree) if node.op.startswith("rolling")
    )
    oracle: Counter[str] = Counter()
    for case in cases:
        contextual = any(family(node.op) != "row" and node.children for node in walk(case.tree))
        engine = "Polars and Python model" if case.domain == "shared" else "Python model only"
        oracle[f"{engine}{' with a contextual node' if contextual else ', row-local only'}"] += 1

    show("tree depth (levels)", depths, total)
    show("node count (16 = 16 or more)", sizes, total)
    show("root operation", roots, total)
    show("operation anywhere in the tree (trees containing it)", anywhere, total)
    show("row-local operation kinds anywhere in the tree", kinds, total)
    show("root family", root_families, total)
    show("family anywhere in the tree", families, total)
    show("contextual operand -> result dtypes (node occurrences)", dtypes, sum(dtypes.values()))
    show("node shapes (node occurrences)", shapes, sum(shapes.values()))
    show("scalar operands broadcast before a contextual node", scalar_operands, total)
    show("contextual nesting (trees containing the chain)", nesting, total)
    show("over usage (node occurrences)", over_roots, sum(over_roots.values()))
    show("frame height", heights, total)
    show("frame shapes", frames, total)
    show("groups per evaluated key set (6 = 6 or more)", group_counts, sum(group_counts.values()))
    show("group sizes (6 = 6 or more)", group_sizes, sum(group_sizes.values()))
    show("key sets", keys_seen, keys_seen["key sets evaluated"])
    show("rolling window widths (node occurrences)", widths, sum(widths.values()))
    show("rolling evaluation (rows and contexts in the Python model)", probe.windows, total)
    show("rolling trees", sliding, sliding["trees with a rolling node"])
    show("expected outcome (Python model)", outcomes, total)
    show("oracles applied by the property", oracle, total)


if __name__ == "__main__":
    main()
