import os
import sys
import time
import pandas as pd
import requests
from dotenv import load_dotenv
import config

DATA = "data"
LAST_REQUEST = [0.0]


def load_user_agent():
    load_dotenv()
    agent = os.getenv("EDGAR_USER_AGENT")
    if not agent:
        sys.exit("EDGAR_USER_AGENT is missing from .env")
    return agent


def get(url, headers):
    for attempt in range(config.RETRIES):
        wait = 1 / config.MAX_REQUESTS_PER_SECOND - (time.time() - LAST_REQUEST[0])
        if wait > 0:
            time.sleep(wait)
        LAST_REQUEST[0] = time.time()
        try:
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException:
            if attempt == config.RETRIES - 1:
                raise
            time.sleep(config.RETRY_WAIT_SECONDS)


def load_cik_map(headers):
    data = get("https://www.sec.gov/files/company_tickers.json", headers).json()
    return {row["ticker"]: str(row["cik_str"]).zfill(10) for row in data.values()}


def list_filings(cik, headers):
    base = f"https://data.sec.gov/submissions/CIK{cik}.json"
    info = get(base, headers).json()
    tables = [pd.DataFrame(info["filings"]["recent"])]
    for extra in info["filings"]["files"]:
        url = "https://data.sec.gov/submissions/" + extra["name"]
        tables.append(pd.DataFrame(get(url, headers).json()))
    filings = pd.concat(tables, ignore_index=True)
    return filings[filings["filingDate"] >= f"{config.START_YEAR}-01-01"]


def pick_annual_reports(filings):
    tenks = filings[filings["form"] == "10-K"].copy()
    tenks["year"] = tenks["reportDate"].str[:4].astype(int)
    return tenks.sort_values("filingDate").drop_duplicates("year")


def find_events(ticker, filings):
    rows = []
    for _, f in filings[filings["form"] == "8-K"].iterrows():
        for item, name in config.EVENT_ITEMS.items():
            if item in str(f["items"]).split(","):
                rows.append({"ticker": ticker, "event_type": name, "date": f["filingDate"]})
    return rows


def log_failure(ticker, year, url, error):
    row = pd.DataFrame([{"ticker": ticker, "year": year, "url": url, "error": str(error)}])
    path = "download_log.csv"
    row.to_csv(path, mode="a", header=not os.path.exists(path), index=False)


def download_reports(ticker, cik, reports, headers):
    folder = f"{DATA}/raw_10k/{ticker}"
    os.makedirs(folder, exist_ok=True)
    for _, r in reports.iterrows():
        path = f"{folder}/{r['year']}.htm"
        if os.path.exists(path):
            continue
        acc = r["accessionNumber"].replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{r['primaryDocument']}"
        try:
            with open(path, "wb") as f:
                f.write(get(url, headers).content)
        except requests.RequestException as error:
            if os.path.exists(path):
                os.remove(path)
            log_failure(ticker, r["year"], url, error)


def save_events(new_rows, tickers):
    path = f"{DATA}/events.csv"
    columns = ["ticker", "event_type", "date"]
    old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=columns)
    old = old[~old["ticker"].isin(tickers)]
    pd.concat([old, pd.DataFrame(new_rows, columns=columns)]).to_csv(path, index=False)


def main():
    headers = {"User-Agent": load_user_agent()}
    companies = pd.read_csv("companies.csv")
    if len(sys.argv) > 1:
        companies = companies[companies["ticker"].isin(sys.argv[1:])]
    cik_map = load_cik_map(headers)
    missing = [t for t in companies["ticker"] if t not in cik_map]
    if missing:
        print("Tickers not found, skipped:", missing)
    events, done = [], []
    for ticker in companies["ticker"]:
        if ticker not in cik_map:
            continue
        filings = list_filings(cik_map[ticker], headers)
        reports = pick_annual_reports(filings)
        download_reports(ticker, cik_map[ticker], reports, headers)
        events += find_events(ticker, filings)
        done.append(ticker)
        print(ticker, "10-Ks listed:", len(reports))
    save_events(events, done)


main()
