"""Job-title lexicon: translations, abbreviations, function phrases and the words that carry no team meaning.

A general-purpose vocabulary of job-title language. It is not derived from the generator.
"""
import re

# ---------------------------------------------------------------- translations
TRANSLATE = {
    # Vietnamese
    "giám đốc điều hành": "chief executive officer", "giám đốc công nghệ": "chief technology officer",
    "giám đốc tài chính": "chief financial officer", "giám đốc kinh doanh": "head of sales",
    "trưởng phòng kinh doanh": "sales manager", "nhân viên kinh doanh": "sales representative",
    "quản lý kỹ thuật": "engineering manager", "kỹ sư phần mềm": "software engineer",
    "giám đốc marketing": "head of marketing", "chuyên viên marketing": "marketing specialist",
    "trưởng phòng nhân sự": "hr manager", "chuyên viên nhân sự": "hr specialist", "kế toán": "accountant",
    "kế toán trưởng": "finance manager", "trưởng phòng vận hành": "operations manager",
    "nhân viên chăm sóc khách hàng": "customer support specialist",
    # Indonesian
    "direktur utama": "chief executive officer", "direktur teknologi": "chief technology officer",
    "direktur keuangan": "chief financial officer", "kepala penjualan": "head of sales",
    "manajer penjualan": "sales manager", "staf penjualan": "sales representative", "manajer teknik": "engineering manager",
    "insinyur perangkat lunak": "software engineer", "kepala pemasaran": "head of marketing",
    "staf pemasaran": "marketing specialist", "manajer sdm": "hr manager", "staf sdm": "hr specialist",
    "akuntan": "accountant", "manajer keuangan": "finance manager", "manajer operasional": "operations manager",
    "staf layanan pelanggan": "customer support specialist",
    # Japanese
    "代表取締役社長": "chief executive officer", "最高技術責任者": "chief technology officer",
    "最高財務責任者": "chief financial officer", "営業本部長": "head of sales", "営業部長": "sales manager",
    "営業担当": "sales representative", "開発マネージャー": "engineering manager", "ソフトウェアエンジニア": "software engineer",
    "マーケティング部長": "head of marketing", "マーケティング担当": "marketing specialist", "人事部長": "hr manager",
    "人事担当": "hr specialist", "経理担当": "accountant", "経理部長": "finance manager", "業務部長": "operations manager",
    "カスタマーサポート": "customer support specialist",
}

# ---------------------------------------------------------------- abbreviations
ABBREV = {
    "sr": "senior", "snr": "senior", "jr": "junior", "mgr": "manager", "mngr": "manager", "mgmt": "management",
    "engr": "engineer", "engg": "engineering", "dir": "director", "vp": "vice president", "svp": "senior vice president",
    "evp": "executive vice president", "avp": "assistant vice president", "hd": "head", "ops": "operations",
    "asst": "assistant", "assoc": "associate", "mktg": "marketing", "rep": "representative", "exec": "executive",
    "admin": "administrator", "coord": "coordinator", "sw": "software", "dept": "department", "intl": "international",
    "bizdev": "business development", "bd": "business development", "ae": "account executive",
    "sdr": "sales development representative", "bdr": "business development representative",
    "sre": "site reliability engineer", "swe": "software engineer", "sde": "software engineer",
    "gm": "general manager", "ned": "non executive director", "hod": "head of department", "2ic": "second in charge",
    "hr": "hr", "it": "it", "qa": "qa", "fp&a": "fp&a", "ceo": "chief executive officer", "cto": "chief technology officer",
    "cfo": "chief financial officer", "coo": "chief operating officer", "chro": "chief human resources officer",
    "ciso": "chief information security officer", "cio": "chief information officer", "cdo": "chief data officer",
    "clo": "chief legal officer", "csco": "chief supply chain officer", "cno": "chief nursing officer",
    "cao": "chief academic officer", "gc": "general counsel", "v.p.": "vice president", "pm": "product manager",
    "tech": "technology", "dev": "developer", "eng": "engineer",
}
# ambiguous C-level abbreviations: resolved with industry / department context
AMBIG_CX = {"cmo", "cro", "cpo", "cco", "cso"}

# ---------------------------------------------------------------- functions lexicon
# phrase -> function. Longest phrase wins. Used for titles and department fields.
FUNC_PHRASES = {
    "engineering": ["software", "engineering", "engineer", "developer", "devops", "site reliability", "frontend", "backend",
                    "full stack", "mobile", "ios", "android", "qa engineer", "test automation", "test analyst", "infrastructure",
                    "cloud", "platform", "technology", "tech lead", "r&d", "product & engineering", "programmer"],
    "product": ["product manager", "product owner", "product management", "product", "business analyst", "product lead"],
    "design": ["design", "designer", "ux", "ui", "user research", "ux researcher", "creative"],
    "data": ["data", "analytics", "data scientist", "machine learning", "bi analyst", "bi", "analytics engineer",
             "data engineer", "data analyst", "data & analytics"],
    "security": ["security", "cyber", "information security", "soc analyst", "penetration tester", "grc"],
    "it": ["it", "information technology", "service desk", "systems administrator", "network engineer", "it support",
           "technology services", "business systems", "salesforce administrator", "corporate it", "helpdesk"],
    "sales": ["sales", "account executive", "account manager", "business development representative",
              "sales development representative", "revenue", "commercial", "go-to-market", "gtm", "partner manager",
              "channel", "alliance", "alliances", "sales operations", "revenue operations", "sales enablement", "partnerships"],
    "marketing": ["marketing", "brand", "content", "seo", "copywriter", "communications", "pr", "demand generation",
                  "growth marketing", "events", "event", "crm specialist", "lifecycle", "graphic designer", "content writer"],
    "customer_success": ["customer success", "customer experience", "cx", "onboarding", "implementation", "technical account manager",
                         "professional services", "solutions consultant"],
    "support": ["support", "support engineer", "technical support", "customer support", "customer service", "customer care", "service representative", "live chat",
                "escalations", "tier 1", "tier 2"],
    "finance": ["finance", "financial", "accountant", "accounting", "accounts", "payroll", "tax", "treasury", "fp&a",
                "controller", "financial controller", "accounts payable", "management accountant", "g&a", "corporate"],
    "people": ["people", "people operations", "hr", "human resources", "talent", "recruiter", "recruitment", "people & culture", "l&d",
               "learning & development", "remuneration", "total rewards", "hr business partner", "people partner",
               "talent acquisition"],
    "legal": ["legal", "counsel", "paralegal", "contracts", "company secretary", "general counsel", "lawyer", "corporate affairs"],
    "operations": ["operations", "business operations", "procurement", "facilities", "office manager", "fulfilment",
                   "claims", "back office", "service delivery", "ops"],
    "risk": ["risk", "compliance", "fraud", "credit risk", "aml", "kyc", "financial crime", "regulatory compliance",
             "operational risk", "market risk", "credit"],
    "markets": ["markets", "global markets", "trader", "trading", "fx", "rates", "equities", "equity trader", "sales trader",
                "corporate banking", "institutional banking", "relationship manager", "credit analyst", "cib", "banking"],
    "wealth": ["wealth", "wealth management", "private banking", "private banker", "financial planner", "financial adviser",
               "financial planning", "investment advisory", "investment analyst", "private bank"],
    "clinical": ["clinical", "nurse", "nursing", "medical", "registrar", "radiographer", "sonographer", "pathology",
                 "physiotherapist", "pharmacist", "pharmacy", "psychologist", "emergency", "icu", "surgical", "aged care",
                 "allied health", "patient care", "clinical services", "medical officer", "radiology", "physiotherapy",
                 "nurse unit", "care assistant", "assistant in nursing"],
    "research": ["research", "scientist", "laboratory", "lab", "clinical trials", "clinical research", "research scientist",
                 "science", "r&d"],
    "quality": ["quality", "quality assurance", "quality control", "qc", "regulatory affairs", "qa specialist",
                "quality & compliance"],
    "store_ops": ["store", "stores", "retail", "retail assistant", "store team", "visual merchandiser", "store network",
                  "retail operations", "customer service assistant", "sales associate"],
    "merchandising": ["merchandise", "merchandising", "buying", "buyer", "assistant buyer", "merchandise planner",
                      "allocator", "womenswear", "menswear"],
    "supply_chain": ["supply chain", "logistics", "inventory", "demand planner", "supply planner", "distribution",
                     "demand planning", "logistics coordinator"],
    "production": ["production", "manufacturing", "machine operator", "process worker", "assembler", "assembly",
                   "packaging", "machining", "fabrication", "welder", "plant manager", "production operator", "leading hand"],
    "mech_engineering": ["mechanical engineer", "process engineer", "project engineer", "design engineer", "drafter",
                         "electrical engineer", "mechanical", "electrical", "technical services"],
    "hse": ["hse", "safety", "health & safety", "environmental", "hseq", "environment", "health, safety & environment",
            "training coordinator"],
    "geology": ["geology", "geologist", "exploration", "surveyor", "geotechnical", "resource development", "resources"],
    "site_ops": ["mining", "mine", "haul truck", "excavator", "dozer", "underground", "open pit", "open cut", "driller",
                 "shotfirer", "drill & blast", "chpp", "coal handling", "processing plant", "plant operator", "jumbo",
                 "mining operations", "site operations", "process technician"],
    "maintenance": ["maintenance", "fitter", "diesel fitter", "heavy duty fitter", "boilermaker", "fixed plant",
                    "mobile fleet", "asset management", "maintenance technician", "apprentice fitter"],
    "consulting": ["consultant", "consulting", "advisory", "strategy", "transformation", "deals", "audit", "assurance",
                   "valuations", "m&a", "risk advisory", "client services", "delivery"],
    "bizdev": ["business development", "bid manager", "proposal", "bids", "bd executive", "client relationships"],
    "academic": ["lecturer", "teacher", "tutor", "teaching", "professor", "academic", "faculty", "dean", "research fellow",
                 "head of department", "mathematics", "biology", "chemistry", "english", "history", "computer science",
                 "teaching assistant", "education"],
    "student_services": ["student", "admissions", "student services", "student experience", "librarian", "library",
                         "counsellor", "international student"],
    "warehouse": ["warehouse", "warehousing", "forklift", "picker", "packer", "dispatch", "dc", "inventory controller"],
    "fleet": ["fleet", "transport", "driver", "truck driver", "delivery driver", "linehaul", "last mile", "transport planner"],
    "exec_office": ["executive assistant", "chief of staff", "office of the ceo", "executive office"],
}
EXEC_FUNC = {
    "chief executive officer": "exec_office", "chief technology officer": "engineering", "chief financial officer": "finance",
    "chief operating officer": "operations", "chief human resources officer": "people", "chief people officer": "people",
    "chief information security officer": "security", "chief information officer": "it", "chief data officer": "data",
    "chief legal officer": "legal", "general counsel": "legal", "chief supply chain officer": "supply_chain",
    "chief nursing officer": "clinical", "chief medical officer": "clinical", "chief academic officer": "academic",
    "chief revenue officer": "sales", "chief commercial officer": "sales", "chief customer officer": "customer_success",
    "chief marketing officer": "marketing", "chief product officer": "product", "chief risk officer": "risk",
    "chief scientific officer": "research", "chief strategy officer": "exec_office",
}
# a function head title names one of these (=> rank 2 rather than a sub-team head)
FUNCTION_NAMES = {
    "engineering", "software engineering", "product", "design", "data", "data & analytics", "data and ai", "security",
    "information security", "cyber security", "it", "information technology", "technology", "technology services",
    "sales", "global sales", "marketing", "growth & marketing", "customer success", "customer experience",
    "customer support", "support", "customer care", "finance", "people", "people & culture", "human resources", "hr",
    "legal", "legal & compliance", "operations", "risk", "risk & compliance", "global markets", "markets", "wealth",
    "wealth management", "clinical services", "research", "r&d", "quality", "quality & compliance", "retail operations",
    "retail", "stores", "merchandise", "buying", "supply chain", "manufacturing", "production", "hse",
    "health & safety", "health, safety & environment", "health safety & environment", "exploration", "geology & exploration", "mining operations",
    "maintenance", "asset management", "consulting", "business development", "growth", "academic", "student services",
    "student experience", "warehousing", "warehouse operations", "transport", "fleet", "fleet & transport",
}
FUNC_STOP = {w for n in FUNCTION_NAMES for w in re.findall(r"[a-z]+", n)} | set(
    """chief officer vice president board company secretary intern regional site sites plant dean non former ex mining
    retail store clinical nursing medical faculty national state area general second charge in""".split())

PRACTICE_WORDS = set("""strategy transformation technology consulting cloud data ai cyber risk advisory regulatory deals
    m&a valuations tax corporate indirect audit assurance""".split())
CONSULT_LADDER = set("""partner director associate senior manager consultant analyst graduate lead principal of the and &
    executive""".split())

# roles containing "manager" (or "partner") that are individual contributors
IC_MANAGER = ["account manager", "product manager", "customer success manager", "partner manager", "channel account manager",
              "alliance manager", "technical account manager", "relationship manager", "project manager", "program manager",
              "product marketing manager", "event manager", "community manager", "office manager",
              "contracts manager", "bid manager", "business development manager", "case manager", "key account manager",
              "territory manager", "social media manager"]
IC_PARTNER = ["hr business partner", "people partner", "talent acquisition partner", "business partner", "channel partner",
              "finance business partner", "partner manager"]
REGIONS = {"anz": "ANZ", "australia": "ANZ", "nz": "ANZ", "apac": "APAC", "asia pacific": "APAC", "sea": "SEA",
           "southeast asia": "SEA", "asean": "SEA", "na": "NA", "north america": "NA", "americas": "NA", "us": "NA",
           "emea": "EMEA", "europe": "EMEA", "uk": "EMEA", "uk & ireland": "EMEA", "india": "INDIA", "japan": "JAPAN",
           "nsw": "NSW", "vic": "VIC", "qld": "QLD", "wa": "WA"}

STOP = set("""of the and & , - for to in at a an team teams group global senior junior graduate associate assistant staff
principal lead leader leading head chief officer director manager management vice president executive general managing
deputy acting interim i ii iii iv v intern trainee apprentice specialist analyst officer coordinator representative
engineer engineering developer consultant advisor adviser administrator supervisor superintendent partner contract
contractor freelance member professional employee person new founder co cofounder department""".split())

ROLE_NOUNS = set("""engineer developer analyst scientist designer researcher manager specialist officer coordinator consultant
representative executive associate accountant recruiter counsel paralegal trader banker planner adviser advisor nurse
registrar radiographer sonographer collector physiotherapist pharmacist psychologist technician lecturer teacher tutor
librarian counsellor operator driver fitter welder assembler worker electrician boilermaker geologist surveyor miner
driller shotfirer buyer allocator writer copywriter inspector investigator administrator assistant agent""".split())

# every word typo repair may correct towards
VOCAB = set()
for _phr in list(ABBREV.values()) + [p for v in FUNC_PHRASES.values() for p in v] + list(EXEC_FUNC) + IC_MANAGER + IC_PARTNER:
    VOCAB.update(re.findall(r"[a-z]+", _phr))
VOCAB.update(STOP)
VOCAB.update(ROLE_NOUNS)
VOCAB.update("""founder board chair chairman chairperson non investor former ex dean professor platform payments onboarding
growth checkout identity search integrations apis reliability infrastructure experience enterprise market smb commercial
partnerships enablement private institutional nursing ward store parramatta chatswood bondi junction castle hill chadstone
southland doncaster chermside carindale karrinyup joondalup plant site regional area state national superintendent
second charge clinical educator unit summer vacation professor lecturer school principal president subsidiary
""".split())

FLUFF_PAT = re.compile(r"^(ex[- ]\w+|mba|cpa|phd|pmp|hiring!?|\(hiring!?\)|building the future|opinions.*|[a-z]+ ?\+ ?[a-z]+)$")
SKILL_WORDS = {"python", "aws", "kubernetes", "react", "saas", "b2b", "leadership", "agile", "sql", "lean six sigma", "mba",
               "cpa", "pmp", "genai", "java", "golang", "excel", "six sigma"}
