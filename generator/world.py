"""Names, places, companies and translations used by the generator."""

FIRST = {
    "anglo": ["James", "Oliver", "Jack", "William", "Thomas", "Henry", "Lucas", "Noah", "Charlie", "Samuel", "Daniel",
              "Matthew", "Benjamin", "Robert", "Michael", "David", "Andrew", "Christopher", "Jonathan", "Nicholas",
              "Olivia", "Charlotte", "Amelia", "Isla", "Mia", "Grace", "Chloe", "Emily", "Sophie", "Hannah", "Elizabeth",
              "Katherine", "Rebecca", "Jessica", "Sarah", "Laura", "Emma", "Lucy", "Zoe", "Megan", "Alexander", "Patrick"],
    "chinese": ["Wei", "Jun", "Hao", "Ming", "Lei", "Yan", "Xin", "Li", "Jing", "Mei", "Hui", "Kevin", "Jason", "Vivian",
                "Grace", "Eric", "Alice", "Tony", "Cindy", "Ryan", "Jenny", "Wilson"],
    "indian": ["Arjun", "Rahul", "Priya", "Ananya", "Vikram", "Aditya", "Rohan", "Sneha", "Kavya", "Karthik", "Nikhil",
               "Pooja", "Deepak", "Lakshmi", "Suresh", "Divya", "Siddharth", "Meera", "Aakash", "Ishaan", "Neha", "Varun"],
    "vietnamese": ["Minh", "Anh", "Huy", "Linh", "Trang", "Duc", "Thao", "Quang", "Ngoc", "Tuan", "Hoa", "Long"],
    "indonesian": ["Budi", "Siti", "Agus", "Dewi", "Putri", "Rizky", "Andi", "Wahyu", "Ayu", "Fajar", "Indah"],
    "filipino": ["Jose", "Maria", "Mark", "Angelica", "Paolo", "Kristine", "Carlo", "Patricia", "Miguel"],
    "japanese": ["Haruto", "Yuto", "Sota", "Yui", "Aoi", "Hina", "Ren", "Kenji", "Takashi", "Yuki", "Sakura"],
    "maori_pacific": ["Tama", "Aroha", "Mere", "Wiremu", "Ana", "Hemi", "Losa", "Sione"],
    "european": ["Luca", "Sofia", "Mateo", "Elena", "Marco", "Giulia", "Ivan", "Anna", "Pierre", "Chloe", "Hugo", "Lena"],
}
LAST = {
    "anglo": ["Smith", "Jones", "Williams", "Brown", "Wilson", "Taylor", "Johnson", "White", "Martin", "Anderson",
              "Thompson", "Walker", "Harris", "Ryan", "Robinson", "Kelly", "King", "Campbell", "Mitchell", "Hughes",
              "O'Brien", "Murphy", "Clarke", "Edwards", "Turner", "Cooper", "Wright", "Stewart", "Morgan", "Bennett"],
    "chinese": ["Wang", "Li", "Zhang", "Chen", "Liu", "Yang", "Huang", "Zhao", "Wu", "Zhou", "Lin", "Tan", "Lim", "Ng",
                "Wong", "Lee", "Cheng", "Lau"],
    "indian": ["Sharma", "Patel", "Singh", "Kumar", "Gupta", "Reddy", "Iyer", "Nair", "Rao", "Menon", "Joshi", "Desai",
               "Mehta", "Krishnan", "Pillai", "Bhat", "Agarwal", "Kapoor"],
    "vietnamese": ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu", "Dang", "Bui", "Do", "Ngo"],
    "indonesian": ["Santoso", "Wijaya", "Halim", "Saputra", "Hidayat", "Kusuma", "Pratama", "Setiawan"],
    "filipino": ["Santos", "Reyes", "Cruz", "Bautista", "Garcia", "Mendoza", "Torres", "Ramos"],
    "japanese": ["Sato", "Suzuki", "Takahashi", "Tanaka", "Watanabe", "Ito", "Yamamoto", "Nakamura", "Kobayashi"],
    "maori_pacific": ["Ngata", "Parata", "Walker", "Tamihana", "Fonoti", "Tuilagi"],
    "european": ["Rossi", "Ferrari", "Novak", "Müller", "Schmidt", "Dubois", "Moreau", "García", "Kowalski", "Jansen"],
}
ETHNIC_MIX = {
    "AU": {"anglo": 50, "chinese": 15, "indian": 14, "vietnamese": 5, "european": 8, "filipino": 3, "maori_pacific": 2, "japanese": 1, "indonesian": 2},
    "NZ": {"anglo": 52, "maori_pacific": 16, "chinese": 12, "indian": 10, "european": 6, "filipino": 4},
    "SG": {"chinese": 60, "indian": 18, "anglo": 8, "indonesian": 5, "filipino": 5, "european": 4},
    "US": {"anglo": 55, "chinese": 12, "indian": 15, "european": 10, "vietnamese": 3, "filipino": 3, "japanese": 2},
    "UK": {"anglo": 65, "indian": 15, "european": 14, "chinese": 6},
    "IN": {"indian": 95, "anglo": 5},
    "VN": {"vietnamese": 92, "anglo": 4, "chinese": 4},
    "ID": {"indonesian": 90, "chinese": 8, "anglo": 2},
    "JP": {"japanese": 92, "anglo": 8},
}
NICKNAMES = {"William": ["Will", "Bill"], "Robert": ["Rob", "Bob"], "Michael": ["Mike"], "Christopher": ["Chris"],
             "Jonathan": ["Jon"], "Nicholas": ["Nick"], "Benjamin": ["Ben"], "Matthew": ["Matt"], "Daniel": ["Dan"],
             "Elizabeth": ["Liz", "Beth"], "Katherine": ["Kate", "Kat"], "Rebecca": ["Bec", "Becky"], "Jessica": ["Jess"],
             "Samuel": ["Sam"], "Alexander": ["Alex"], "Andrew": ["Andy"], "Thomas": ["Tom"], "James": ["Jim", "Jamie"],
             "David": ["Dave"], "Patrick": ["Pat"], "Siddharth": ["Sid"], "Karthik": ["Karthi"], "Vikram": ["Vik"]}

CITIES = {
    # city: (country, region, formats)
    "Sydney": ("AU", "ANZ", ["Sydney, New South Wales, Australia", "Sydney NSW", "Greater Sydney Area", "Sydney, AU", "SYD", "Sydney"]),
    "Melbourne": ("AU", "ANZ", ["Melbourne, Victoria, Australia", "Melbourne VIC", "Greater Melbourne Area", "MEL", "Melbourne"]),
    "Brisbane": ("AU", "ANZ", ["Brisbane, Queensland, Australia", "Brisbane QLD", "Greater Brisbane Area", "Brisbane"]),
    "Perth": ("AU", "ANZ", ["Perth, Western Australia, Australia", "Perth WA", "Greater Perth Area", "Perth"]),
    "Adelaide": ("AU", "ANZ", ["Adelaide, South Australia, Australia", "Adelaide SA", "Adelaide"]),
    "Karratha": ("AU", "ANZ", ["Karratha, Western Australia, Australia", "Karratha WA", "Pilbara, WA"]),
    "Kalgoorlie": ("AU", "ANZ", ["Kalgoorlie, Western Australia, Australia", "Kalgoorlie-Boulder WA", "Kalgoorlie"]),
    "Moranbah": ("AU", "ANZ", ["Moranbah, Queensland, Australia", "Moranbah QLD", "Bowen Basin"]),
    "Auckland": ("NZ", "ANZ", ["Auckland, New Zealand", "Auckland, Auckland, New Zealand", "AKL", "Auckland"]),
    "Wellington": ("NZ", "ANZ", ["Wellington, New Zealand", "Wellington, Wellington, New Zealand", "Wellington"]),
    "Singapore": ("SG", "SEA", ["Singapore", "Singapore, Singapore", "SG", "Central Region, Singapore"]),
    "Jakarta": ("ID", "SEA", ["Jakarta, Indonesia", "Jakarta Raya, Indonesia", "DKI Jakarta", "Jakarta"]),
    "Ho Chi Minh City": ("VN", "SEA", ["Ho Chi Minh City, Vietnam", "HCMC", "Thành phố Hồ Chí Minh", "Saigon"]),
    "Hanoi": ("VN", "SEA", ["Hanoi, Vietnam", "Hà Nội", "Hanoi"]),
    "Manila": ("PH", "SEA", ["Manila, Philippines", "Metro Manila", "Makati City, Philippines"]),
    "Kuala Lumpur": ("MY", "SEA", ["Kuala Lumpur, Malaysia", "KL", "Kuala Lumpur"]),
    "San Francisco": ("US", "North America", ["San Francisco, California, United States", "San Francisco Bay Area", "SF", "San Francisco, CA"]),
    "New York": ("US", "North America", ["New York, New York, United States", "New York City Metropolitan Area", "NYC", "New York, NY"]),
    "Austin": ("US", "North America", ["Austin, Texas, United States", "Austin, TX", "Austin"]),
    "Seattle": ("US", "North America", ["Seattle, Washington, United States", "Greater Seattle Area", "Seattle, WA"]),
    "Toronto": ("CA", "North America", ["Toronto, Ontario, Canada", "Greater Toronto Area", "Toronto"]),
    "London": ("UK", "EMEA", ["London, England, United Kingdom", "Greater London", "London, UK", "LDN", "London"]),
    "Dublin": ("IE", "EMEA", ["Dublin, Ireland", "County Dublin, Ireland", "Dublin"]),
    "Bengaluru": ("IN", "India", ["Bengaluru, Karnataka, India", "Bangalore", "Bangalore Urban", "Bengaluru"]),
    "Mumbai": ("IN", "India", ["Mumbai, Maharashtra, India", "Mumbai Metropolitan Region", "Bombay", "Mumbai"]),
    "Hyderabad": ("IN", "India", ["Hyderabad, Telangana, India", "Hyderabad"]),
    "Pune": ("IN", "India", ["Pune, Maharashtra, India", "Pune"]),
    "Tokyo": ("JP", "Japan", ["Tokyo, Japan", "東京都", "Tokyo"]),
}
COUNTRY_CITIES = {
    "AU": ["Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide"], "NZ": ["Auckland", "Wellington"],
    "SG": ["Singapore"], "US": ["San Francisco", "New York", "Austin", "Seattle"], "UK": ["London"],
    "IN": ["Bengaluru", "Mumbai", "Hyderabad", "Pune"], "VN": ["Ho Chi Minh City", "Hanoi"], "ID": ["Jakarta"],
    "JP": ["Tokyo"],
}
REGION_CITIES = {
    "ANZ": ["Sydney", "Melbourne", "Brisbane", "Auckland"], "SEA": ["Singapore", "Jakarta", "Ho Chi Minh City", "Manila", "Kuala Lumpur"],
    "North America": ["San Francisco", "New York", "Austin", "Toronto"], "EMEA": ["London", "Dublin"],
    "India": ["Bengaluru", "Mumbai"], "Japan": ["Tokyo"],
}
COUNTRY_REGION = {"AU": "ANZ", "NZ": "ANZ", "SG": "SEA", "US": "North America", "UK": "EMEA", "IN": "India",
                  "VN": "SEA", "ID": "SEA", "JP": "Japan"}
SUFFIX = {"AU": ["Pty Ltd", "Group", "Pty. Ltd.", "Limited", "Holdings"], "NZ": ["Ltd", "Limited", "NZ Ltd"],
          "SG": ["Pte Ltd", "Pte. Ltd.", "Group"], "US": ["Inc", "Inc.", "LLC", "Corp"], "UK": ["Ltd", "plc", "Limited"],
          "IN": ["Pvt Ltd", "Private Limited", "Technologies"], "VN": ["JSC", "Co., Ltd", "Joint Stock Company"],
          "ID": ["PT", "Tbk"], "JP": ["K.K.", "Co., Ltd.", "Inc."]}

NAME_A = ["Blue", "Harbour", "Southern", "Coral", "Iron", "Summit", "Silver", "Red", "Granite", "Eucalypt", "Pacific",
          "Northstar", "Bright", "Clear", "Wattle", "Kestrel", "Atlas", "Lumen", "Tidal", "Ember", "Orbit", "Copper",
          "Sandstone", "Banksia", "Echo", "Vertex", "Nimbus", "Quartz", "Saltwater", "Highline", "Meridian", "Opal",
          "Basalt", "Cobalt", "Kauri", "Lotus", "Monsoon", "Jade", "Sakura", "Tasman", "Outback", "Harvest", "Pinnacle"]
NAME_B = ["Analytics", "Labs", "Systems", "Health", "Logistics", "Capital", "Partners", "Retail", "Mining", "Works",
          "Industries", "Learning", "Advisory", "Bank", "Pay", "Cloud", "Robotics", "Foods", "Freight", "Minerals",
          "Medical", "Software", "Digital", "Commerce", "Energy", "Academy", "Consulting", "Finance", "Engineering", "Data"]
INDUSTRY_WORDS = {
    "Software": ["Labs", "Systems", "Cloud", "Software", "Digital", "Data", "Analytics", "AI"],
    "Fintech": ["Pay", "Capital", "Finance", "Money", "Lending", "Ledger"],
    "Banking": ["Bank", "Banking Group", "Savings Bank", "Financial", "Mutual"],
    "Healthcare": ["Health", "Medical", "Care", "Hospitals", "Clinics"],
    "Retail": ["Retail", "Apparel", "Living", "Outfitters", "Home", "Co"],
    "Manufacturing": ["Industries", "Manufacturing", "Engineering", "Works", "Fabrication"],
    "Mining": ["Mining", "Minerals", "Resources", "Metals", "Gold"],
    "Professional Services": ["Partners", "Advisory", "Consulting", "& Associates", "Group"],
    "Education": ["College", "Institute", "Academy", "Grammar School", "Learning"],
    "Logistics": ["Logistics", "Freight", "Transport", "Express", "Distribution"],
}

BIG_COS = ["Atlassian", "Canva", "Google", "Amazon", "Deloitte", "KPMG", "Commonwealth Bank", "Westpac", "Grab",
           "Shopee", "Infosys", "Accenture", "Salesforce", "Xero", "Telstra", "BHP", "Woolworths"]
SKILLS = ["Python", "AWS", "Kubernetes", "React", "SaaS", "B2B", "Leadership", "Agile", "SQL", "Salesforce",
          "Strategy", "M&A", "Lean Six Sigma", "MBA", "CPA", "PMP", "GenAI", "Data", "Growth"]

# (function, rank-bucket) -> {country: translated title}
# rank buckets: ceo, exec, head, manager, ic
TRANSLATIONS = {
    ("ceo", "ceo"): {"VN": "Giám đốc điều hành", "ID": "Direktur Utama", "JP": "代表取締役社長"},
    ("engineering", "exec"): {"VN": "Giám đốc Công nghệ", "ID": "Direktur Teknologi", "JP": "最高技術責任者"},
    ("finance", "exec"): {"VN": "Giám đốc Tài chính", "ID": "Direktur Keuangan", "JP": "最高財務責任者"},
    ("sales", "head"): {"VN": "Giám đốc Kinh doanh", "ID": "Kepala Penjualan", "JP": "営業本部長"},
    ("sales", "manager"): {"VN": "Trưởng phòng Kinh doanh", "ID": "Manajer Penjualan", "JP": "営業部長"},
    ("sales", "ic"): {"VN": "Nhân viên Kinh doanh", "ID": "Staf Penjualan", "JP": "営業担当"},
    ("engineering", "manager"): {"VN": "Quản lý Kỹ thuật", "ID": "Manajer Teknik", "JP": "開発マネージャー"},
    ("engineering", "ic"): {"VN": "Kỹ sư phần mềm", "ID": "Insinyur Perangkat Lunak", "JP": "ソフトウェアエンジニア"},
    ("marketing", "head"): {"VN": "Giám đốc Marketing", "ID": "Kepala Pemasaran", "JP": "マーケティング部長"},
    ("marketing", "ic"): {"VN": "Chuyên viên Marketing", "ID": "Staf Pemasaran", "JP": "マーケティング担当"},
    ("people", "manager"): {"VN": "Trưởng phòng Nhân sự", "ID": "Manajer SDM", "JP": "人事部長"},
    ("people", "ic"): {"VN": "Chuyên viên Nhân sự", "ID": "Staf SDM", "JP": "人事担当"},
    ("finance", "ic"): {"VN": "Kế toán", "ID": "Akuntan", "JP": "経理担当"},
    ("finance", "manager"): {"VN": "Kế toán trưởng", "ID": "Manajer Keuangan", "JP": "経理部長"},
    ("operations", "manager"): {"VN": "Trưởng phòng Vận hành", "ID": "Manajer Operasional", "JP": "業務部長"},
    ("support", "ic"): {"VN": "Nhân viên Chăm sóc Khách hàng", "ID": "Staf Layanan Pelanggan", "JP": "カスタマーサポート"},
}
