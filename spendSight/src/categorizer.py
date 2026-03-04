"""Transaction categorizer using keyword-based rules.

Maps merchant descriptions to spending categories. Covers the most common
US merchants across all major spending categories. Returns "Other" for
merchants that don't match any known pattern.
"""

import pandas as pd

# ---------------------------------------------------------------------------
# Keyword rules — each value is a list of lowercase substrings to match
# against the transaction description.
# ---------------------------------------------------------------------------
CATEGORY_RULES: dict[str, list[str]] = {
    "Income": [
        "direct deposit", "payroll", "salary", "payment received",
        "zelle credit", "venmo credit", "wire transfer credit", "ach credit",
    ],
    "Groceries": [
        "whole foods", "trader joe", "safeway", "kroger", "albertsons",
        "publix", "wegmans", "heb ", "aldi", "costco", "sam's club",
        "sprouts", "fresh market", "ralphs", "vons", "winco", "food lion",
        "giant food", "stop & shop", "meijer", "harris teeter",
    ],
    "Dining": [
        "chipotle", "mcdonald", "subway ", "burger king", "wendy",
        "taco bell", "chick-fil-a", "panera", "olive garden",
        "cheesecake factory", "applebee", "chili's", "ihop", "denny",
        "local thai", "sushi", "panda express", "in-n-out", "shake shack",
        "five guys", "jersey mike", "jimmy john", "potbelly",
        "fancy restaurant", "el torito", "p.f. chang",
    ],
    "Coffee": [
        "starbucks", "dunkin", "peet's", "dutch bros", "caribou coffee",
        "tim horton", "coffee bean", "blue bottle", "philz coffee",
    ],
    "Food Delivery": [
        "doordash", "uber eats", "grubhub", "instacart", "postmates",
        "seamless", "caviar", "gopuff",
    ],
    "Transportation": [
        "uber trip", "lyft ride", "chevron", "shell ", "bp gas",
        "exxon", "mobil gas", "speedway", "parking lot", "parking ",
        "metro card", "cta ", "bart ", "mta ", "amtrak", "greyhound",
    ],
    "Utilities": [
        "pg&e", "at&t", "verizon", "comcast", "xfinity", "spectrum",
        "t-mobile", "sprint", "directv", "con ed", "national grid",
        "water utility", "sewage", "waste management", "electric ",
    ],
    "Entertainment": [
        "netflix", "spotify", "hulu", "disney+", "hbo max", "apple tv",
        "amazon prime", "youtube premium", "amc theater", "regal cinema",
        "cinemark", "ticketmaster", "stubhub", "eventbrite",
        "steam purchase", "xbox game", "playstation",
    ],
    "Shopping": [
        "amazon.com", "target", "walmart", "macy", "nordstrom",
        "gap ", "h&m ", "zara ", "old navy", "banana republic",
        "best buy", "apple store", "microsoft store", "home depot",
        "lowe's", "ikea", "wayfair", "etsy",
    ],
    "Health": [
        "planet fitness", "la fitness", "anytime fitness", "equinox",
        "cvs pharmacy", "walgreen", "rite aid", "urgent care",
        "doctor", "dentist", "optometrist", "hospital", "pharmacy",
        "headspace", "calm app",
    ],
    "Travel": [
        "airbnb", "marriott", "hilton", "hyatt", "holiday inn",
        "expedia", "booking.com", "united airlines", "delta air",
        "american airlines", "southwest air", "alaska air",
    ],
}


def categorize(description: str) -> str:
    """Categorize a single transaction description. O(n*k) but fast enough."""
    desc_lower = description.lower()
    for category, keywords in CATEGORY_RULES.items():
        if any(kw in desc_lower for kw in keywords):
            return category
    return "Other"


def categorize_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Add a 'Category' column to a transactions DataFrame in-place copy."""
    out = df.copy()
    out["Category"] = out["Description"].apply(categorize)
    return out
