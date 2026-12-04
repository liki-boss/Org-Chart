"""The shared vocabulary of seniority levels and functions (departments)."""

# seniority: lower is more senior
RANK_LABEL = {0: "CEO", 1: "C-suite", 2: "Function head / VP", 3: "Director", 4: "Manager", 5: "Lead / Supervisor",
              6: "Senior IC", 7: "IC", 8: "Junior / Intern", None: "Unknown"}

# the level names the AI title tier answers with, mapped to ranks
LEVEL_RANK = {"ceo": 0, "c_suite": 1, "function_head": 2, "director": 3, "manager": 4, "lead": 5, "senior_ic": 6,
              "ic": 7, "junior": 8}

FUNCS = ["engineering", "product", "design", "data", "security", "it", "sales", "marketing", "customer_success", "support",
         "finance", "people", "legal", "operations", "risk", "markets", "wealth", "clinical", "research", "quality",
         "store_ops", "merchandising", "supply_chain", "production", "mech_engineering", "hse", "geology", "site_ops",
         "maintenance", "consulting", "bizdev", "academic", "student_services", "warehouse", "fleet", "exec_office"]
FIDX = {f: i for i, f in enumerate(FUNCS)}
NF = len(FUNCS)

FUNC_LABEL = {
    "engineering": "Engineering", "product": "Product", "design": "Design", "data": "Data & Analytics",
    "security": "Security", "it": "IT", "sales": "Sales", "marketing": "Marketing", "customer_success": "Customer Success",
    "support": "Customer Support", "finance": "Finance", "people": "People / HR", "legal": "Legal",
    "operations": "Operations", "risk": "Risk & Compliance", "markets": "Markets / Banking", "wealth": "Wealth",
    "clinical": "Clinical", "research": "Research", "quality": "Quality", "store_ops": "Retail Stores",
    "merchandising": "Merchandising", "supply_chain": "Supply Chain", "production": "Production",
    "mech_engineering": "Engineering (industrial)", "hse": "Health & Safety", "geology": "Exploration / Geology",
    "site_ops": "Mining Operations", "maintenance": "Maintenance", "consulting": "Consulting",
    "bizdev": "Business Development", "academic": "Academic", "student_services": "Student Services",
    "warehouse": "Warehousing", "fleet": "Fleet & Transport", "exec_office": "Office of the CEO",
}
