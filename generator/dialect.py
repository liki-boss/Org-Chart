"""A held-out title dialect, applied ONLY to the stress set.

These phrasings were written in one pass after the title parser was built, and the parser is not tuned against them.
The stress-set report slices records tagged "dialect", to show how the engine copes with phrasing it has never seen
(the realistic case when a new data source is added).
"""
import re

RULES = [
    (r"^Head of (.+)$", [r"\1 Lead", r"Leader, \1", r"\1 Head", r"Head - \1"]),
    (r"^(?:VP|Vice President)(?: of|,)? (.+)$", [r"Vice-President of \1", r"VP-\1", r"\1 VP"]),
    (r"^Director of (.+)$", [r"\1 Dir", r"Group Director, \1", r"Director (\1)"]),
    (r"^(.+) Manager, (.+)$", [r"Manager of \1 (\2)", r"\2 \1 People Leader", r"\1 Team Manager – \2"]),
    (r"^Chief Executive Officer$|^CEO$", ["Chief Exec", "Group Managing Director", "Managing Director & Chief Exec"]),
    (r"Software Engineer", ["Software Dev", "Programmer", "Member of Technical Staff", "Software Developer"]),
    (r"Account Executive", ["Sales Executive", "Account Exec", "New Business Executive"]),
    (r"Customer Support Specialist|Customer Service Representative", ["Customer Advocate", "Support Agent",
                                                                       "Customer Care Agent"]),
    (r"Team Lead(?:er)?", ["Team Captain", "Squad Lead", "Pod Lead"]),
    (r"Registered Nurse", ["RN", "Staff Nurse"]),
    (r"Accountant", ["Accounts Professional", "Chartered Accountant"]),
    (r"^Senior ", ["Experienced ", "Snr. ", "Level 3 "]),
    (r"^Junior |^Graduate ", ["Entry-level ", "Jr. ", "Early Career "]),
    (r"(?:\bIntern\b)$", ["Co-op Student", "Working Student", "Internship"]),
    (r"Consultant", ["Advisor", "Adviser"]),
]
COMPILED = [(re.compile(p), opts) for p, opts in RULES]


def apply_dialect(title, rng):
    """rewrite with the first matching rule; returns (title, changed)"""
    for pat, opts in COMPILED:
        if pat.search(title):
            return pat.sub(rng.choice(opts), title, count=1), True
    return title, False
