"""Write the app data: docs/data/index.json, docs/data/c/<company>.json and docs/data/metrics.json.

Short field names keep the 520 company files small; docs/app.js and the Streamlit app read them:
  people  rid, n name, t title, d department, l location, s start, b headline, src source, r level, f function,
          fs function source, c city, tk team words, fl title flags, clean cleaned title, m merged duplicates,
          ai 1 if the title was read by the AI tier (Gemini)
  dec     k kind (direct / indirect / none / root), lf probably left, t top candidate, c confidence,
          a alternatives [[person, prob]], e evidence, nc candidates, L dashed-line ladder [[person, confidence]],
          why reason for no line
  truth   p true manager (nearest placed ancestor), st status, title canonical title, f function
"""
import json

import paths
from inference.taxonomy import FUNC_LABEL

OUT = paths.WEB_DATA


def r4(x):
    """Round to 4 places for the JSON; None stays None."""
    return None if x is None else round(float(x), 4)


def company_payload(cd, decisions):
    """One prepared company in the app's format, without the answer key: company summary, people, decisions and
    the records set aside. Also used by the Streamlit app for uploaded files."""
    byrid = {p.rid: p for p in cd.people}
    people = [_person(pr, byrid) for pr in cd.reps]
    dec = [_decision(decisions[k]) for k in range(len(cd.reps))]
    excluded = [dict(rid=pr.rid, n=pr.name, t=pr.raw, why=pr.excluded) for pr in cd.people if pr.excluded]
    n_dir = sum(1 for x in dec if x["k"] == "direct")
    n_ind = sum(1 for x in dec if x["k"] == "indirect")
    company = dict(id=cd.id, name=cd.name, industry=cd.industry, industry_src=cd.ind_src, bank_ladder=cd.bank,
                   records=len(cd.people), people=len(cd.reps), excluded=len(excluded),
                   merged=sum(len(p.members) for p in cd.reps), direct=n_dir, indirect=n_ind,
                   unresolved=len(cd.reps) - n_dir - n_ind)
    return dict(company=company, people=people, dec=dec, excluded=excluded)


def _person(pr, byrid):
    p = pr.p
    return dict(rid=pr.rid, n=pr.name, t=pr.raw, d=pr.dept, l=pr.loc, s=pr.start.isoformat() if pr.start else "",
                b=pr.bio, src=pr.src, r=pr.rank, f=pr.func, fs=pr.func_src, c=pr.city,
                tk=sorted(pr.tokens | pr.bio_tokens), fl=sorted(p.flags), clean=p.text,
                m=[dict(rid=m, n=byrid[m].name, t=byrid[m].raw, src=byrid[m].src) for m in pr.members],
                **({"ai": 1} if pr.llm else {}))


def _decision(d):
    row = dict(k=d["kind"])
    if d.get("left"):
        row["lf"] = 1
    if "top" in d:
        row.update(t=d["top"], c=r4(d["conf"]), a=[[q, r4(w)] for q, w in d["alts"]], e=d["evidence"],
                   nc=d["n_cands"])
        if d.get("ladder"):
            row["L"] = [[n, r4(c)] for n, c, _ in d["ladder"]]
    if d.get("reason"):
        row["why"] = d["reason"]
    return row


def _answer_key(cd, truth):
    """Per person: the nearest true manager among the placed people, their status, canonical title and function."""
    ent2rep = {}
    for k, pr in enumerate(cd.reps):
        ent2rep.setdefault(truth.entity(pr.rid), k)
    out = []
    for pr in cd.reps:
        e = truth.entity(pr.rid)
        tgt = truth.target(e)
        out.append(dict(p=ent2rep.get(tgt) if tgt else None, st=truth.ent[e]["status"],
                        title=truth.ent[e]["canonical_title"], f=truth.ent[e]["function"]))
    return out


def export(cds, decisions, truth, split, decider, report):
    (OUT / "c").mkdir(parents=True, exist_ok=True)
    index = []
    for cid, cd in cds.items():
        pl = company_payload(cd, decisions[cid])
        for x in pl["excluded"]:
            x["ts"] = truth.status(x["rid"])
        c = pl["company"]
        comp = dict(id=c["id"], name=c["name"], industry=c["industry"], industry_src=c["industry_src"],
                    true_industry=truth.comp[cid]["industry"], bank_ladder=c["bank_ladder"], split=split[cid],
                    **{k: c[k] for k in ("records", "people", "excluded", "merged", "direct", "indirect", "unresolved")})
        with open(OUT / "c" / f"{cid}.json", "w", encoding="utf-8") as f:
            json.dump(dict(company=comp, people=pl["people"], dec=pl["dec"], truth=_answer_key(cd, truth),
                           excluded=pl["excluded"]), f, separators=(",", ":"), ensure_ascii=False)
        index.append(comp)
    index.sort(key=lambda c: c["name"].lower())
    meta = dict(thresholds=dict(direct=decider.t_direct, indirect=decider.t_indirect), func_labels=FUNC_LABEL)
    with open(OUT / "index.json", "w", encoding="utf-8") as f:
        json.dump(dict(companies=index, meta=meta), f, separators=(",", ":"), ensure_ascii=False)
    with open(OUT / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(report, f, separators=(",", ":"))
    print(f"  exported {len(index)} companies -> {OUT}")
