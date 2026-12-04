"""The org-chart inference engine. It never reads the answer key or imports the generator (tests/test_no_peeking.py).

Pipeline for one company, cheapest steps first:

    titles.py, fields.py   read each title, department, location and date (deterministic rules)
    title_answers.py       optionally fill gaps from cached AI answers (off by default)
    people.py, dedupe.py   build the person list, merge duplicates, set aside board members and leavers
    features.py            list every plausible manager for every person and describe each pair
    ranker.py              score the candidates (conditional logit, incl. "manager not in the data")
    confidence.py          turn scores into honest probabilities (gradient-boosted, fitted out of fold)
    decider.py             draw a solid line, a "reports up through" line, or nothing

dataset.py loads a folder of CSVs and runs the per-company preparation.
"""
