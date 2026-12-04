"""The inference engine must never see the answer key or the generator's catalog.

1. Static: no module in inference/ imports the generator, training, evaluation, the AI tier or the network, and no
   string literal names a truth file or column.
2. Dynamic: the whole engine runs on a hand-made company with no truth files anywhere in sight.
"""
import ast
import datetime as dt
import os

import numpy as np

from inference.decider import Decider, apply_threshold
from inference.features import FEATURES, build_features
from inference.people import prepare
from inference.ranker import RankModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INF = os.path.join(ROOT, "inference")

FORBIDDEN_MODULES = {"generator", "training", "evaluation", "title_tier", "run", "export", "paths",
                     "urllib", "requests", "http", "socket"}
FORBIDDEN_STRINGS = ("truth_", "truth.csv", "manager_entity_id", "canonical_title", "noise_tags", "entity_id")


def _modules():
    for fn in sorted(os.listdir(INF)):
        if fn.endswith(".py"):
            path = os.path.join(INF, fn)
            yield fn, ast.parse(open(path, encoding="utf-8").read(), filename=path)


def test_inference_imports_nothing_from_generator_or_evaluation():
    for fn, tree in _modules():
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for n in names:
                assert n.split(".")[0] not in FORBIDDEN_MODULES, f"{fn} imports {n}"


def test_inference_never_names_truth_files_or_columns():
    for fn, tree in _modules():
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for bad in FORBIDDEN_STRINGS:
                    assert bad not in node.value, f"{fn} contains string {node.value!r}"


# ----------------------------------------------------------------- dynamic: run on a hand-made company

def _row(rid, name, title, dept="", loc="Sydney NSW", start="2022-01-01", end="", updated="2026-11-01", bio="",
         src="linkedin"):
    return dict(record_id=rid, company_id="T1", full_name=name, title=title, department=dept, location=loc,
                start_date=start, end_date=end, last_updated=updated, headline=bio, source=src)


TOY = [
    _row("r0", "Ada Lovelace", "Founder & CEO", start="2015-01-01"),
    _row("r1", "Grace Hopper", "Chief Technology Officer", start="2016-03-01"),
    _row("r2", "Alan Turing", "Engineering Manager, Payments", start="2018-01-01"),
    _row("r3", "Edsger Dijkstra", "Engineering Manager - Search", loc="Melbourne VIC", start="2019-01-01"),
    _row("r4", "Barbara Liskov", "Senior Software Engineer - Payments", bio="Part of the Payments team at Toy."),
    _row("r5", "Ken Thompson", "Software Engineer, Search", loc="Melbourne VIC"),
    _row("r6", "Margaret Hamilton", "Non-Executive Director"),
    _row("r7", "Dennis Ritchie", "Former Engineering Manager"),
    _row("r8", "William Smith", "Data Analyst", src="linkedin"),
    _row("r9", "Bill Smith", "Data Analyst", src="company_website", updated="2023-02-01"),
    _row("r10", "David Nguyen", "Software Engineer", src="linkedin"),
    _row("r11", "David Nguyen", "Software Engineer", src="linkedin"),
]


def _prepared():
    return prepare({"company_id": "T1", "name": "Toy Pty Ltd", "industry": "Software"}, TOY, dt.date(2026, 11, 30))


def _zero_decider():
    m = RankModel()
    m.w = np.zeros(len(FEATURES))
    return Decider(m, None, None, t_direct=0.99, t_indirect=0.99)


def test_engine_runs_without_any_truth():
    cd = _prepared()
    out = _zero_decider().resolve(cd)
    assert set(out) == set(range(len(cd.reps)))
    names = {cd.reps[a].name: d["kind"] for a, d in out.items()}
    assert names["Ada Lovelace"] == "root"


def test_exclusions_and_dedupe():
    cd = _prepared()
    why = {p.name: p.excluded for p in cd.people}
    assert why["Margaret Hamilton"].startswith("board")
    assert why["Dennis Ritchie"].startswith("former")
    by = {p.rid: p for p in cd.people}
    assert by["r9"].dup_of == "r8" or by["r8"].dup_of == "r9"          # nickname + second source = same person
    assert by["r10"].dup_of is None and by["r11"].dup_of is None        # identical name, same source: not merged


def test_candidates_include_null_and_respect_seniority():
    cd = _prepared()
    P, Q, X = build_features(cd, None)
    assert (Q == -1).any(), "every person needs a 'manager not in the data' option"
    for p, q in zip(P, Q):
        if q >= 0:
            assert cd.reps[q].rank < (cd.reps[p].rank if cd.reps[p].rank is not None else 9)


def test_chain_of_command_masses_are_probabilities():
    cd = _prepared()
    coll = []
    _zero_decider().resolve(cd, collect=coll)
    pos = {p.name: k for k, p in enumerate(cd.reps)}
    masses = {}
    for a, node, f in coll:
        assert 0.0 <= f[0] <= 1.0 + 1e-9
        masses[(a, node)] = f[0]
    # the CTO sits above both engineering managers, so is at least as likely to be above an engineer as either one
    eng, cto = pos["Barbara Liskov"], pos["Grace Hopper"]
    assert masses[(eng, cto)] >= max(masses.get((eng, pos["Alan Turing"]), 0), masses.get((eng, pos["Edsger Dijkstra"]), 0))


def test_apply_threshold_policy():
    d = dict(kind="none", conf=0.6, top=3, ladder=[(3, 0.7, 0.7), (1, 0.95, 0.95)])
    assert apply_threshold(d, 0.5, 0.9) == ("indirect", 3)     # direct needs its own bar; slider moves dashed lines
    assert apply_threshold(d, 0.9, 0.9) == ("indirect", 1)
    assert apply_threshold(d, 0.99, 0.9) == ("none", None)
    d["conf"] = 0.95
    assert apply_threshold(d, 0.5, 0.9) == ("direct", 3)
