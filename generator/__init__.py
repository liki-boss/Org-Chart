"""Synthetic company directory generator with hidden ground truth.

Two stages, kept strictly apart:

1. TRUTH: sample a company (industry, country, size, offices), then grow a
   real reporting tree: CEO -> execs / function heads (with realistic and
   deliberately ambiguous cross-function reporting, e.g. Security under the
   CTO, CIO or CEO) -> VPs / directors / managers / leads -> ICs. Every node
   has a canonical title, function, area, team, office and start date.

2. OBSERVATION: what a data vendor actually sees. Only a fraction of the
   people are observed (so true managers are sometimes missing), and each
   observed record is rendered through a noisy channel: abbreviations,
   typos, vanity titles, missing fields, fluff ("| AWS | Ex-Atlassian"),
   non-English titles, duplicates from second sources, stale ex-employees
   and board members/advisors who are not in the reporting tree at all.

Output (per dataset split):
    companies.csv         what the platform sees about each company
    people.csv            what the platform sees about each person (messy)
    truth_entities.csv    hidden: every true employee incl. unobserved ones
    truth_records.csv     hidden: record -> entity mapping, status, noise tags

Usage:  py -m generator                  (writes data/main and data/stress)
        py -m generator stress --out DIR  (one dataset into another folder)

Modules: config.py (dataset settings), company.py (stage 1), observe.py (stage 2), generate.py (write CSVs).
"""
