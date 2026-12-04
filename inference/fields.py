"""Read the other fields of a record: department, location, dates, and the company's industry."""
import datetime as dt
import re

from .text import fold_accents
from .titles import detect_func


# ---------------------------------------------------------------- departments
def dept_function(dept, industry=None):
    """The function a department field names, "board", or None."""
    if not dept:
        return None
    d = dept.lower().strip()
    if d in ("board",):
        return "board"
    if d in ("executive", "office of the ceo", "leadership", "management"):
        return "exec_office"
    if d in ("technology", "tech", "it") and industry not in ("Mining", "Manufacturing"):
        # "Technology" is used both by engineering and IT teams
        return "engineering" if d != "it" else "it"
    f, _ = detect_func(d, industry)
    return f


# ---------------------------------------------------------------- locations
CITY_ALIASES = {
    "sydney": "Sydney", "syd": "Sydney", "new south wales": "Sydney", "nsw": "Sydney",
    "melbourne": "Melbourne", "mel": "Melbourne", "victoria": "Melbourne", "vic": "Melbourne",
    "brisbane": "Brisbane", "queensland": "Brisbane", "qld": "Brisbane", "perth": "Perth", "western australia": "Perth",
    "adelaide": "Adelaide", "karratha": "Karratha", "pilbara": "Karratha", "kalgoorlie": "Kalgoorlie",
    "moranbah": "Moranbah", "bowen basin": "Moranbah", "auckland": "Auckland", "akl": "Auckland",
    "wellington": "Wellington", "singapore": "Singapore", "sg": "Singapore", "jakarta": "Jakarta",
    "ho chi minh": "Ho Chi Minh City", "hcmc": "Ho Chi Minh City", "saigon": "Ho Chi Minh City",
    "thanh pho ho chi minh": "Ho Chi Minh City", "hanoi": "Hanoi", "ha noi": "Hanoi", "manila": "Manila",
    "makati": "Manila", "kuala lumpur": "Kuala Lumpur", "kl": "Kuala Lumpur", "san francisco": "San Francisco",
    "sf": "San Francisco", "bay area": "San Francisco", "new york": "New York", "nyc": "New York", "austin": "Austin",
    "seattle": "Seattle", "toronto": "Toronto", "london": "London", "ldn": "London", "dublin": "Dublin",
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
    "hyderabad": "Hyderabad", "pune": "Pune", "tokyo": "Tokyo", "東京都": "Tokyo",
}


def norm_city(loc):
    """A canonical city, "Remote", or None."""
    if not loc:
        return None
    low = fold_accents(loc.lower())
    if any(w in low for w in ("remote", "hybrid", "work from home")):
        return "Remote"
    if "東京" in loc:
        return "Tokyo"
    # most specific first (city names before state names)
    for k in sorted(CITY_ALIASES, key=lambda x: (-len(x))):
        if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", low):
            return CITY_ALIASES[k]
    return None


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(s, today):
    """A date in a vendor format (2024-03-01, Mar 2024, 03/2024, 2024); None if unreadable or in the future."""
    if not s:
        return None
    s = s.strip()
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            d = dt.date.fromisoformat(s)
        elif re.match(r"^[A-Za-z]{3} \d{4}$", s):
            d = dt.date(int(s[-4:]), MONTHS[s[:3].lower()], 15)
        elif re.match(r"^\d{2}/\d{4}$", s):
            d = dt.date(int(s[3:]), int(s[:2]), 15)
        elif re.match(r"^\d{4}$", s):
            d = dt.date(int(s), 7, 1)
        else:
            return None
    except (ValueError, KeyError):
        return None
    if d.year < 1950 or d > today:
        return None
    return d


# ---------------------------------------------------------------- industry
INDUSTRY_MAP = {
    "software": "Software", "computer software": "Software", "saas": "Software", "information technology & services": "Software",
    "internet": "Software", "fintech": "Fintech", "financial technology": "Fintech", "payments": "Fintech",
    "banking": "Banking", "banking & finance": "Banking", "investment banking": "Banking",
    "financial services": None,   # ambiguous: bank or fintech; resolved from titles
    "hospital & health care": "Healthcare", "healthcare": "Healthcare", "health care": "Healthcare",
    "medical practice": "Healthcare", "retail": "Retail", "apparel & fashion": "Retail", "consumer goods": "Retail",
    "retail apparel": "Retail", "manufacturing": "Manufacturing", "industrial automation": "Manufacturing",
    "machinery": "Manufacturing", "building materials": "Manufacturing", "mining & metals": "Mining", "mining": "Mining",
    "resources": "Mining", "mining & resources": "Mining", "management consulting": "Professional Services",
    "accounting": "Professional Services", "professional services": "Professional Services",
    "consulting": "Professional Services", "education management": "Education", "higher education": "Education",
    "education": "Education", "primary/secondary education": "Education", "logistics & supply chain": "Logistics",
    "transportation/trucking/railroad": "Logistics", "warehousing": "Logistics", "freight & logistics": "Logistics",
}

INDUSTRY_SIGNATURE = {
    "Banking": ["relationship manager", "trader", "private banker", "credit risk", "aml", "kyc", "wealth", "vice president",
                "associate", "analyst"],
    "Fintech": ["software engineer", "product manager", "fraud", "compliance", "risk"],
    "Software": ["software engineer", "product manager", "account executive", "customer success"],
    "Healthcare": ["nurse", "medical", "clinical", "pharmacist", "radiographer"],
    "Retail": ["store", "retail assistant", "buyer", "merchandise"],
    "Manufacturing": ["production", "machine operator", "assembler", "plant manager", "quality"],
    "Mining": ["haul truck", "mining", "geologist", "superintendent", "fitter"],
    "Professional Services": ["consultant", "partner", "senior manager", "audit"],
    "Education": ["lecturer", "teacher", "tutor", "dean", "student"],
    "Logistics": ["warehouse", "forklift", "driver", "transport", "dispatch"],
}


def infer_industry(label, titles):
    """Industry from the company label, or a vote over title words if it is missing or ambiguous.
    Returns (industry, source)."""
    lab = (label or "").lower().strip()
    ind = INDUSTRY_MAP.get(lab)
    if ind:
        return ind, "label"
    low = [(t or "").lower() for t in titles]
    scores = {}
    for k, words in INDUSTRY_SIGNATURE.items():
        if lab == "financial services" and k not in ("Banking", "Fintech"):
            continue
        scores[k] = sum(1 for t in low for w in words if w in t)
    best = max(scores, key=scores.get)
    return best, ("titles" if not lab else "label+titles")


def bank_ladder_score(titles):
    """Share of titles that look like an investment-bank ladder (Analyst, Associate, VP, MD)."""
    pat = re.compile(r"^(analyst|associate|senior associate|vice president|vp|executive director|managing director|avp|"
                     r"assistant vice president)\b", re.I)
    n = len(titles) or 1
    return sum(1 for t in titles if t and pat.match(t.strip())) / n
