import os
import sys
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
import config

DATA = "data"


def split_into_chunks(text):
    words = text.split()
    size = config.CHUNK_WORDS
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def embed_text(model, text):
    if not text.strip():
        return None
    vectors = model.encode(split_into_chunks(text))
    return vectors.mean(axis=0)


def cosine_similarity(a, b):
    if a is None or b is None:
        return np.nan
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def year_over_year_similarity(model, company):
    audit = [embed_text(model, t) for t in company["audit_text"]]
    icfr = [embed_text(model, t) for t in company["icfr_text"]]
    rows = []
    for i in range(1, len(company)):
        if (audit[i] is None) != (audit[i - 1] is None):
            rows.append({"ticker": company["ticker"].iloc[i], "year": company["year"].iloc[i], "similarity": np.nan})
            continue
        sims = [cosine_similarity(audit[i], audit[i - 1]), cosine_similarity(icfr[i], icfr[i - 1])]
        rows.append({"ticker": company["ticker"].iloc[i], "year": company["year"].iloc[i],
                     "similarity": np.nanmean(sims) if not np.isnan(sims).all() else np.nan})
    return pd.DataFrame(rows)


def add_z_scores(scores):
    z_scores = []
    for i in range(len(scores)):
        prior = scores["similarity"].iloc[:i].dropna()
        current = scores["similarity"].iloc[i]
        std = prior.std(ddof=config.ZSCORE_DDOF) if len(prior) >= config.MIN_PRIOR_YEARS else np.nan
        ok = not np.isnan(current) and std > 0
        z_scores.append((current - prior.mean()) / std if ok else np.nan)
    scores["z_score"] = z_scores
    scores["flagged"] = scores["z_score"] < config.Z_THRESHOLD
    return scores


def save_scores(new_scores, tickers):
    path = f"{DATA}/scores.csv"
    old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    if not old.empty:
        old = old[~old["ticker"].isin(tickers)]
    pd.concat([old, new_scores]).to_csv(path, index=False)


def main():
    sections = pd.read_csv(f"{DATA}/sections.csv").fillna("")
    tickers = sys.argv[1:] or pd.read_csv("companies.csv")["ticker"].tolist()
    model = SentenceTransformer(config.EMBEDDING_MODEL)
    results = []
    for ticker in tickers:
        company = sections[sections["ticker"] == ticker].sort_values("year")
        results.append(add_z_scores(year_over_year_similarity(model, company)))
    all_scores = pd.concat(results)
    save_scores(all_scores, tickers)
    print(all_scores.round(3).to_string(index=False))


main()
