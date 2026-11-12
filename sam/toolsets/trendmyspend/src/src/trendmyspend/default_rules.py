"""Starter categorization rules, in priority order. Each pattern is a case-insensitive regex tested against the
cleaned merchant string (config/rules.json is the editable copy; first match wins). Ambiguous merchants are
left out on purpose so they go to review instead of being guessed (Canadian Tire, parking garages, City of Ottawa...)."""

# (category, "pattern|pattern|...")  -- patterns must not contain parentheses or a literal '|'
_GROUPS = [
    ("Health & Personal Care", r"CANADA LIFE"),  # dental/health claim payouts: net against the spend they reimburse
    ("Subscriptions & Digital", r"SPOTIFY|NETFLIX|APPLE\.COM/BILL|GOOGLE|EXPRESSVPN|MICROSOFT|AMAZON WEB SERV|PRIMEVIDEO|PRIME VIDEO|EPOCHTIMES|GLOBEANDMAI|DOORDASHDASHPASS"),
    ("Utilities", r"HYDRO OTTAWA|ENBRIDGE|OTTAWA WATER|ENERCARE|\bBELL CANADA\b|\bFIDO\b|VIRGIN PLUS"),
    ("Insurance", r"AVIVA"),
    ("Transportation", r"MB FINANCIAL"),  # car lease / financing company
    ("Mortgage & Loans", r"OTTAWA TAXES"),
    ("Travel", r"EXPEDIA|FAIRMONT|CITIZENM|UKVI"),
    ("Transportation", r"\bESSO\b|CIRCLE K|PETRO-CANADA|ULTRAMAR|^SHELL\b|UBERTRIP|CAR PARK|IMPARK|^RIDEAU - LOT|\b407 ETR|DRIVETEST|MR\.? LUBE|CAR WASH|AIR-SERV|TAXI|\bTFL\b|HEATHROWEXPRESS|VIA RAIL"),
    ("Groceries", r"GREEN FRESH|FOOD BASICS|\bT[ &]*T SUPERMARKET|^METRO\b|FARM BOY|\bRCSS\b|FRESHCO|INDIAN SUPE|INSTACART|SEOUL MART|NEEDHAMS MARKET|FORTUNE FARMS|HEALTHY PLANET|COBS BREAD|MACS CONVENIENC"),
    ("Dining & Takeout", r"TIM HORTONS|HAPPY LAMB|GYUBEE|UBEREATS|MCDONALD|CHILLI POINT|JIMMY THE GREEK|BINGO RICEBAR|PHO BO|ALIRANG|WILLY'S PIZZA|THAILICIOUS|SBARRO|KRISPY KREME|^TST-|FIVE GUYS|^KFC|JOLLIBEE|TASTY GREEK|SAMMI SOUPE|^RESTO\b|POPEYES|MARKIES|BURRITO GRINGO|AROUND THE BLOC|AMAYA EXPRESS|STARBUCKS|SMOKIN|SMOKE 'N' ROTI|SHERPA|SHAWARMA|3 BROTHERS SHAW|ST\. LOUIS BAR|PRET A MANGER|PATISSERIE|MOXIES|KANZAN|KABALEN|JEFF HOLLY|HARINA|GONG CHA|FRESH FRUIT TEA|EGGSPECTATION|DOORDASH|DESI TADKA|CHEZ LAM|CHATIME|CHASKA|CHOCOMYTH|CAMP FORTUNE|CALABOGIE BREW|AUTHENTIC VIETN|^A W\b|TAPRI CHAI|SUMUP BOMBAY|SUNDAY PADELLA|NANAS CAFE|JUMA JUBILEE|LOEUFRIER|LAI NING"),
    ("Shopping (General)", r"WINNERS/HOMESEN"),
    ("Home & Furnishings", r"HOMESENSE|HOMEDEPOT|HOME ?DEPOT|\bIKEA\b|\bRONA\b"),
    ("Clothing & Accessories", r"ZARA|MARSHALLS|\bWINNERS\b|CALVIN KLEIN|BOUCLAIR|URBAN PLANET|ARDENE|OLD NAVY|AMERICAN EAGLE|UNIQLO|TOMMY HILFIGER|LA VIE EN ROSE|MAISON SIMONS|LOVISA|EDIKTED|FREEPEOPLE|BELLROY"),
    ("Health & Personal Care", r"SHOPPERS DRUG|PHARMAPRIX|\bBOOTS\b|DENTAL|LENSCRAFTERS|SEPHORA|BODY SHOP|BATH BODY"),
    ("Shopping (General)", r"DOLLARAMA|GIANT TIGER|DOLLAR TREE|^AMAZON|STAPLES|CHAPTERS|WALMART|WAL-MART|\bWMT\b"),
    ("Entertainment & Sports", r"PLAYSTATION|PRO HOCKE|TRUE NORTH HOCKEY|CENTRE BELL|CENTREPOINTE|SPORT CHE"),
    ("Other", r"NON-TD ATM"),
    # generic words last, so named merchants above win
    ("Dining & Takeout", r"RESTAU|KITCH|PIZZA|CAFE|BAKE|GRILL|NOODLE|SUSHI|\bTHAI\b|\bPHO\b|BBQ|BISTRO|DINER|EATERY"),
]

# Rules that also fix the transaction TYPE (the importer cannot know these deposits and transfers are not purchases or refunds).
_TYPED = [
    {"match": r"^WPS-", "category": "Income", "type": "income", "note": "Wire payment received: counted as income, not as a refund."},
    {"match": r"^TAX REFUND", "category": "Income", "type": "income", "note": "Income tax refund: counted as income, not as a refund."},
    {"match": r"TFR-TO", "category": "Transfers", "type": "transfer", "note": "Transfer to another account of yours (savings, RRSP, TFSA): not spending."},
]

DEFAULT_RULES = _TYPED + [{"match": p, "category": cat} for cat, pats in _GROUPS for p in pats.split("|")]


# Brand grouping for reports: one name for every store or descriptor variant, so a refund booked under a different
# store string still nets against its purchase. Regex on the cleaned merchant string, first match wins. Editable in config/brands.json.
_BRANDS = [
    (r"^ZARA", "Zara"), (r"^BELLROY", "Bellroy"), (r"^IKEA", "IKEA"), (r"^MARSHALLS", "Marshalls"), (r"^OLD NAVY", "Old Navy"),
    (r"^RONA\b", "Rona"), (r"^WINNERS/HOMESEN", "Winners / HomeSense"), (r"^WINNERS", "Winners"), (r"^HOMESENSE", "HomeSense"),
    (r"HOME ?DEPOT", "Home Depot"), (r"^CANADIAN TIRE", "Canadian Tire"), (r"^MCDONALD", "McDonald's"),
    (r"UBEREATS", "Uber Eats"), (r"UBERTRIP|UBERPAYMENT", "Uber rides"), (r"^AMAZON WEB", "Amazon Web Services"), (r"^AMAZON", "Amazon"),
    (r"^GREEN FRESH", "Green Fresh"), (r"^T[ &]*T SUPERMARKET", "T&T Supermarket"), (r"^FOOD BASICS", "Food Basics"),
    (r"^FRESHCO", "FreshCo"), (r"^METRO\b", "Metro"), (r"^FARM BOY", "Farm Boy"), (r"^A W\b", "A&W"), (r"^SEPHORA", "Sephora"),
    (r"^GIANT TIGER", "Giant Tiger"), (r"^DOLLAR TREE", "Dollar Tree"), (r"^STARBUCKS", "Starbucks"), (r"\bESSO\b", "Esso"),
    (r"^PETRO-CANADA", "Petro-Canada"), (r"^TFL\b", "TfL"), (r"^VIA RAIL", "VIA Rail"), (r"^CALVIN KLEIN", "Calvin Klein"),
    (r"^BOOTS\b", "Boots"), (r"^SHOPPERS DRUG", "Shoppers Drug Mart"), (r"^TIM HORTONS", "Tim Hortons"),
]
DEFAULT_BRANDS = [{"match": m, "name": n} for m, n in _BRANDS]
