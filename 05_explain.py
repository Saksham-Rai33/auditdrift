import difflib
import json
import os
import re
import sys
import time
import pandas as pd
from dotenv import load_dotenv
from google import genai
from google.genai import types
import config

DATA = "data"
COLUMNS = ["ticker", "year", "category", "explanation", "source"]


def changed_sentences(old_text, new_text):
    old = re.split(r"(?<=[.;:])\s+", old_text)
    new = re.split(r"(?<=[.;:])\s+", new_text)
    removed, added = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if tag != "equal":
            removed += old[i1:i2]
            added += new[j1:j2]
    return removed, added


def build_diff(previous, current):
    parts = [f"Auditor named last year: {find_auditor(previous['audit_text'])}; "
             f"this year: {find_auditor(current['audit_text'])}"]
    for column in ["audit_text", "icfr_text"]:
        removed, added = changed_sentences(previous[column], current[column])
        parts.append(f"[{column}]\nREMOVED:\n" + "\n".join(removed) + "\nADDED:\n" + "\n".join(added))
    return "\n\n".join(parts)[:config.MAX_DIFF_CHARS]


def find_auditor(text):
    return next((name for name in config.AUDITOR_NAMES if name.lower() in text.lower()), None)


def keyword_fallback(diff, previous, current):
    old_firm, new_firm = find_auditor(previous["audit_text"]), find_auditor(current["audit_text"])
    if old_firm and new_firm and old_firm != new_firm:
        return "auditor change", f"Auditor name changed from {old_firm} to {new_firm}. Rule-based guess."
    added = diff.split("ADDED:")[1:]
    for keyword, category in config.KEYWORD_RULES.items():
        if any(keyword in part.lower() for part in added):
            return category, f"Added text mentions '{keyword}'. Rule-based guess."
    return "wording only", "No key phrases found in the added text. Rule-based guess."


def ask_gemini(client, diff):
    prompt = (f"Below are sentences removed and added between two consecutive years of a company's "
              f"auditor report and internal-control text.\nClassify the change as exactly one of: "
              f"{config.CATEGORIES}.\nReply as JSON with keys 'category' and 'explanation' "
              f"(2 sentences).\n\n{diff}")
    reply = client.models.generate_content(
        model=config.GEMINI_MODEL, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"))
    answer = json.loads(reply.text)
    if answer["category"] not in config.CATEGORIES:
        raise ValueError("unknown category " + str(answer["category"]))
    return answer["category"], answer["explanation"]


def explain_one(client, previous, current):
    diff = build_diff(previous, current)
    try:
        time.sleep(config.GEMINI_DELAY_SECONDS)
        return (*ask_gemini(client, diff), "gemini")
    except Exception as error:
        print("Gemini failed, using keyword rule:", str(error)[:120])
        return (*keyword_fallback(diff, previous, current), "keyword_fallback")


def load_targets(scores):
    flagged = scores[scores["flagged"]]
    if len(sys.argv) > 1:
        wanted = [tuple(a.split(":")) for a in sys.argv[1:]]
        flagged = flagged[[(t, str(y)) in wanted for t, y in zip(flagged["ticker"], flagged["year"])]]
    return flagged


def main():
    load_dotenv()
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is missing from .env")
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    sections = pd.read_csv(f"{DATA}/sections.csv").fillna("")
    path = f"{DATA}/explanations.csv"
    cache = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=COLUMNS)
    done = set(zip(cache.loc[cache["source"] == "gemini", "ticker"], cache.loc[cache["source"] == "gemini", "year"]))
    scores = pd.read_csv(f"{DATA}/scores.csv")
    still_flagged = set(zip(scores.loc[scores["flagged"], "ticker"], scores.loc[scores["flagged"], "year"]))
    rows = [r for r in cache.to_dict("records") if (r["ticker"], r["year"]) in still_flagged]
    for flag in load_targets(scores).itertuples():
        if (flag.ticker, flag.year) in done:
            continue
        company = sections[sections["ticker"] == flag.ticker].sort_values("year")
        current = company[company["year"] == flag.year].iloc[0]
        previous = company[company["year"] < flag.year].iloc[-1]
        category, text, source = explain_one(client, previous, current)
        rows = [r for r in rows if (r["ticker"], r["year"]) != (flag.ticker, flag.year)]
        rows.append(dict(zip(COLUMNS, [flag.ticker, flag.year, category, text, source])))
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    print(pd.DataFrame(rows, columns=COLUMNS).to_string(index=False))


main()
