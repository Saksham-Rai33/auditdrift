import os
import re
import sys
import pandas as pd
from bs4 import BeautifulSoup
import config

DATA = "data"
AUDIT_START = re.compile(r"\s*".join("reportofindependentregisteredpublicaccountingfirm"), re.I)
AUDIT_END = re.compile(
    r"(?i:/s/\s*[A-Z][A-Za-z&.,' ]{3,60}?(LLP|PLLC|P\.C\.|Ltd|Limited|Co\.))"
    r"|(?i:(Ernst\s*&\s*Young|KPMG|Deloitte|PricewaterhouseCoopers|Grant Thornton|BDO)[^.]{0,25}(LLP|LLC|Ltd))"
    r"|[A-Z][a-z]+( [A-Z][a-z]+)?, [A-Z][a-z]+( [A-Z][a-z]+)? +(January|February|March|April|May|June"
    r"|July|August|September|October|November|December) +\d{1,2}, +\d{4}")
OPINION_WORDS = re.compile(r"audited|in our opinion", re.I)
ICFR_START = re.compile(r"i\s?tem\s*9\s*a\.?\s*\(?t?\)?\.?\s*c\s?ontrols\s+and\s+p\s?rocedures", re.I)
ICFR_END = re.compile(r"item\s*9\s*b|item\s*10", re.I)


def html_to_text(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        soup = BeautifulSoup(f.read(), "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" "))


def section_bounds(text, start, end_pattern, max_chars):
    end = end_pattern.search(text, start.end())
    stop = end.end() + 80 if end and end_pattern is AUDIT_END else (end.start() if end else None)
    stop = stop or start.end() + max_chars
    return start.start(), min(stop, start.start() + max_chars)


def cut_section(text, start, end_pattern, max_chars):
    first, last = section_bounds(text, start, end_pattern, max_chars)
    return text[first:last]


def extract_audit_report(text):
    latest_start_per_end = {}
    for start in AUDIT_START.finditer(text):
        first, last = section_bounds(text, start, AUDIT_END, config.AUDIT_MAX_CHARS)
        section = text[first:last]
        looks_real = OPINION_WORDS.search(section[:config.AUDIT_HEADING_WINDOW])
        if "schedule" in section[:config.SCHEDULE_REPORT_WINDOW].lower():
            continue
        if len(section) >= config.MIN_SECTION_CHARS and looks_real and "opinion" in section.lower():
            latest_start_per_end[last] = first
    reports = [text[first:last] for last, first in sorted(latest_start_per_end.items())]
    return " ".join(reports)


def extract_icfr(text):
    valid = []
    for start in ICFR_START.finditer(text):
        section = cut_section(text, start, ICFR_END, config.ICFR_MAX_CHARS)
        if len(section) >= config.MIN_SECTION_CHARS:
            valid.append(section)
    return valid[-1] if valid else ""


def process_filing(ticker, year, path):
    text = html_to_text(path)
    audit, icfr = extract_audit_report(text), extract_icfr(text)
    going_concern = "substantial doubt" in audit.lower()
    return {"ticker": ticker, "year": year, "audit_text": audit,
            "icfr_text": icfr, "has_going_concern": going_concern}


def save_sections(rows, tickers):
    path = f"{DATA}/sections.csv"
    old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    if not old.empty:
        old = old[~old["ticker"].isin(tickers)]
    pd.concat([old, pd.DataFrame(rows)]).to_csv(path, index=False)


def print_report(df):
    print("Filings:", len(df))
    print("Audit report found:", (df["audit_text"] != "").sum())
    print("Item 9A found:", (df["icfr_text"] != "").sum())
    failed = df[(df["audit_text"] == "") | (df["icfr_text"] == "")]
    for _, r in failed.iterrows():
        missing = [n for n, c in [("audit", "audit_text"), ("icfr", "icfr_text")] if r[c] == ""]
        print("FAILED", r["ticker"], r["year"], missing)


def print_samples(df, count=2):
    ok = df[(df["audit_text"] != "") & (df["icfr_text"] != "")].sample(count, random_state=1)
    for _, r in ok.iterrows():
        print(f"\n=== {r['ticker']} {r['year']} AUDIT ===\n{r['audit_text'][:config.SAMPLE_CHARS]}")
        print(f"--- ICFR ---\n{r['icfr_text'][:config.SAMPLE_CHARS]}")


def main():
    companies = pd.read_csv("companies.csv")["ticker"].tolist()
    tickers = sys.argv[1:] or companies
    rows = []
    for ticker in tickers:
        folder = f"{DATA}/raw_10k/{ticker}"
        for name in sorted(os.listdir(folder)):
            rows.append(process_filing(ticker, int(name[:4]), f"{folder}/{name}"))
    save_sections(rows, tickers)
    df = pd.DataFrame(rows)
    print_report(df)
    print_samples(df)


main()
