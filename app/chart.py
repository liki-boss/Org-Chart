"""Turn one company's exported decisions into lines at a chosen confidence, check them against the answer key, and
draw a part of the chart as Graphviz DOT."""
from collections import defaultdict

from inference.decider import apply_threshold
from inference.taxonomy import RANK_LABEL

NO_LINE, SOLID, DASHED = "none", "direct", "indirect"


def decide(row, t, t_direct):
    """(kind, target) for one exported decision row at slider value t (same rule as the engine and the web app)."""
    d = dict(kind=row["k"], left=row.get("lf"))
    if "c" in row:
        d.update(conf=row["c"], top=row["t"], ladder=[(n, c, None) for n, c in row.get("L", [])])
    return apply_threshold(d, t, t_direct)


def lines_at(company, t, t_direct):
    """{person index: (kind, target index or None)}"""
    return {k: decide(row, t, t_direct) for k, row in enumerate(company["dec"])}


def true_chain(company, k):
    """The placed people truly above person k, nearest first (from the answer key)."""
    truth, chain, seen = company.get("truth"), [], {k}
    if not truth:
        return chain
    p = truth[k]["p"]
    while p is not None and p not in seen:
        chain.append(p)
        seen.add(p)
        p = truth[p]["p"]
    return chain


def verdict(company, k, kind, target):
    """'exact', 'right level' (a true ancestor), 'wrong', or None when no line was drawn or there is no answer key."""
    if target is None or not company.get("truth"):
        return None
    if company["truth"][k]["st"] != "active":
        return "wrong"
    if kind == SOLID and target == company["truth"][k]["p"]:
        return "exact"
    return "right level" if target in true_chain(company, k) else "wrong"


def children_of(lines):
    kids = defaultdict(list)
    for k, (kind, target) in lines.items():
        if target is not None:
            kids[target].append(k)
    return kids


def subtree_size(kids, root):
    n, stack, seen = 0, [root], {root}
    while stack:
        for c in kids.get(stack.pop(), []):
            if c not in seen:
                seen.add(c)
                n += 1
                stack.append(c)
    return n


def chart_roots(company, lines):
    """Everyone with at least one person drawn below them: tops of branches first, then by branch size."""
    kids = children_of(lines)
    managers = [k for k in kids if kids[k]]
    return sorted(managers, key=lambda k: (lines[k][1] is not None, -subtree_size(kids, k)))


EDGE_COLOUR = {"exact": "#1a7f37", "right level": "#1a7f37", "wrong": "#cf222e", None: "#57606a"}


def to_dot(company, lines, root, depth=2, max_children=6, check=False):
    """Graphviz DOT for the people under root, depth levels down. Each manager shows at most max_children people;
    the rest are summarised in one box."""
    people = company["people"]
    kids = children_of(lines)
    out = ['digraph G {', 'rankdir=LR; nodesep=0.12; ranksep=0.5;',
           'node [shape=box, style="rounded,filled", fillcolor="#f6f8fa", color="#d0d7de", fontname="Helvetica", '
           'fontsize=10, margin="0.12,0.06"];', 'edge [arrowhead=none, color="#57606a"];']

    def node(k, bold=False):
        p = people[k]
        title = (p["t"] or "(no title)")[:42]
        level = RANK_LABEL.get(p["r"], "Unknown")
        label = f'{_esc(p["n"])}\\n{_esc(title)}\\n{level}'
        extra = ', fillcolor="#ddf4ff", penwidth=1.5' if bold else ""
        out.append(f'n{k} [label="{label}"{extra}];')

    node(root, bold=True)
    frontier = [root]
    for _ in range(depth):
        nxt = []
        for m in frontier:
            ch = sorted(kids.get(m, []), key=lambda k: (people[k]["r"] if people[k]["r"] is not None else 9, people[k]["n"]))
            for k in ch[:max_children]:
                node(k)
                kind = lines[k][0]
                v = verdict(company, k, kind, m) if check else None
                style = "solid" if kind == SOLID else "dashed"
                out.append(f'n{m} -> n{k} [style={style}, color="{EDGE_COLOUR[v]}", penwidth={1.6 if check and v else 1}];')
                nxt.append(k)
            if len(ch) > max_children:
                out.append(f'more{m} [label="+{len(ch) - max_children} more", shape=plaintext, style="", fontcolor="#57606a"];')
                out.append(f'n{m} -> more{m} [style=dotted];')
        frontier = nxt
    out.append("}")
    return "\n".join(out)


def _esc(s):
    return (s or "").replace("\\", "\\\\").replace('"', '\\"')
