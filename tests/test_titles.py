"""Regression tests for the deterministic tier: the title traps the inference must get right."""
import pytest

from inference.fields import norm_city
from inference.titles import fix_token, parse_title

CASES = [
    # (raw title, industry, bank ladder, expected rank, expected function or None to skip)
    ("Group Product Manager, Payments", "Software", False, 4, "product"),
    ("Senior Product Manager", "Software", False, 6, "product"),            # "manager" but an IC
    ("Account Manager", "Software", False, 7, "sales"),                      # "manager" but an IC
    ("Head of Sales, ANZ", "Software", False, 3, "sales"),                   # regional head, not the function head
    ("Hd of Eng.", "Software", False, 2, "engineering"),
    ("Head of Health, Safety & Environment", "Mining", False, 2, "hse"),
    ("Vice President, Software Engineer", "Banking", True, 6, "engineering"),  # bank VP that is a senior IC
    ("Vice President, Payments", "Banking", True, 4, None),                  # bank VP that manages a team
    ("Managing Director, Head of Risk", "Banking", True, 2, "risk"),          # bank MD is not the CEO
    ("Managing Director", "Software", False, 0, None),                       # AU/UK MD is the CEO
    ("Partner, Strategy", "Professional Services", False, 2, None),
    ("HR Business Partner", "Professional Services", False, 7, "people"),     # not a consulting partner
    ("CMO", "Healthcare", False, 1, "clinical"),                             # Chief Medical Officer
    ("CMO", "Software", False, 1, "marketing"),
    ("CRO", "Banking", False, 1, "risk"),
    ("Principal", "Education", False, 0, None),                              # school principal = CEO
    ("Principal Data Scientist", "Software", False, 6, "data"),
    ("Chief Geologist", "Mining", False, 3, "geology"),                      # "chief" without "officer"
    ("Chief of Staff", "Software", False, 3, "exec_office"),
    ("HOD Biology", "Education", False, 4, "academic"),
    ("Store Manager - Parramatta", "Retail", False, 4, "store_ops"),
    ("Regional Manager - NSW", "Retail", False, 3, None),
    ("Mining Superintendent, Open Pit", "Mining", False, 4, "site_ops"),
    ("Bowen Basin Maintenance Manager", "Mining", False, 3, "maintenance"),  # mining: manager > superintendent
    ("Kế toán", "Software", False, 7, "finance"),                            # Vietnamese: accountant
    ("営業部長", "Software", False, 4, "sales"),                                # Japanese: sales manager
    ("sr. eng mgr, payments", "Software", False, 4, "engineering"),
    ("Senior Software Engineer | Python | AWS", "Software", False, 6, "engineering"),
    ("Software Engineer II", "Software", False, 7, "engineering"),
    ("Senior Manager, Tax", "Professional Services", False, 4, "consulting"),   # tax practice, not finance
    ("Manager - Data & AI", "Professional Services", False, 4, "consulting"),
    ("Finance Manager", "Professional Services", False, 4, "finance"),          # the firm's own finance team
    ("Tax Accountant", "Professional Services", False, 7, "finance"),
]


def test_consulting_practice_is_the_team():
    assert "tax" in parse_title("Senior Manager, Tax", "Professional Services").tokens
    assert {"data", "ai"} <= parse_title("Manager - Data & AI", "Professional Services").tokens


@pytest.mark.parametrize("raw,industry,bank,rank,func", CASES)
def test_rank_and_function(raw, industry, bank, rank, func):
    p = parse_title(raw, industry, None, bank)
    assert p.rank == rank, (raw, p.text, p.rank)
    if func is not None:
        assert p.func == func, (raw, p.text, p.func)


def test_team_tokens_survive_noise():
    assert "payments" in parse_title("Eng Mgr - Payments", "Software").tokens
    assert {"cloud", "platform"} <= parse_title("Eng. Manger | Cloud Platform", "Software").tokens


def test_flags():
    assert "board" in parse_title("Non-Executive Director", "Software").flags
    assert "board" not in parse_title("CRO & Board Member", "Fintech").flags      # an exec who sits on the board
    assert "board" not in parse_title("Financial Adviser", "Banking").flags       # adviser is a job, not the board
    assert "former" in parse_title("Former Head of Sales", "Software").flags
    assert parse_title("EA to CFO", "Software").ea_target == "chief financial officer"
    assert parse_title("Code Wizard", "Software").rank is None                    # vanity title: refuse to guess


def test_typos_and_places():
    assert fix_token("tuotr") == "tutor"
    assert fix_token("projects") == "projects"                                    # plural, not a typo
    assert norm_city("Greater Sydney Area") == "Sydney"
    assert norm_city("Bangalore Urban") == "Bengaluru"
    assert norm_city("Thành phố Hồ Chí Minh") == "Ho Chi Minh City"
    assert norm_city("Remote - Australia") == "Remote"


def test_public_sector_ladder_is_a_switch_not_a_global():
    # the civil-service reading must only apply when asked for, even after the cached parser has seen it
    assert parse_title("Director General, Policy", None, None, False, "", True).rank == 1
    assert parse_title("Director General, Policy").rank == 3
    assert parse_title("Permanent Secretary", None, None, False, "", True).rank == 0


def test_saved_ai_answers_only_fill_gaps():
    from inference.people import Person
    from inference.title_answers import apply_answer, needs_answer

    p = parse_title("Code Wizard", "Software")
    assert needs_answer(p)
    pr = Person()
    pr.p, pr.rank, pr.func, pr.func_src, pr.tokens = p, p.rank, p.func, None, set()
    apply_answer(pr, {"level": "ic", "level_conf": 0.4, "function": "engineering", "function_conf": 0.95}, 0.5)
    assert pr.rank is None                           # not sure enough
    assert pr.func == "engineering" and pr.func_src == "llm"
    assert not needs_answer(parse_title("Senior Software Engineer", "Software"))
