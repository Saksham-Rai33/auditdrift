import numpy as np
import pandas as pd
import config

DATA = "data"


def years_after(flag_year, event_year):
    gap = event_year - flag_year
    return config.WINDOW_START_OFFSET <= gap <= config.EVENT_WINDOW_YEARS


def find_hit(flag, events, sections):
    matches = [f"{e.event_type} {e.year}" for e in events.itertuples()
               if e.ticker == flag.ticker and years_after(flag.year, e.year)]
    later = sections[(sections["ticker"] == flag.ticker) & sections["has_going_concern"]]
    start_ok = not sections[(sections["ticker"] == flag.ticker) & (sections["year"] == flag.year)]["has_going_concern"].any()
    if start_ok:
        matches += [f"going_concern {y}" for y in later["year"] if years_after(flag.year, y)]
    return "; ".join(matches)


def label_flags(scores, events, sections):
    rows = []
    for flag in scores[scores["flagged"]].itertuples():
        matched = find_hit(flag, events, sections)
        rows.append({"ticker": flag.ticker, "year": flag.year, "z_score": round(flag.z_score, 2),
                     "hit": matched != "", "matched": matched})
    return pd.DataFrame(rows)


def event_was_flagged(event, flags):
    mine = flags[flags["ticker"] == event.ticker]
    return any(years_after(y, event.year) for y in mine["year"])


def event_is_testable(event, scored):
    mine = scored[scored["ticker"] == event.ticker]
    return any(years_after(y, event.year) for y in mine["year"])


def random_baseline(scored, flags, events, sections):
    rng = np.random.default_rng(config.RANDOM_SEED)
    precisions, recalls = [], []
    for _ in range(config.BASELINE_TRIALS):
        picks = []
        for ticker, group in scored.groupby("ticker"):
            count = (flags["ticker"] == ticker).sum()
            picks.append(group.sample(count, random_state=int(rng.integers(1 << 31))))
        fake = pd.concat(picks)
        hits = sum(find_hit(f, events, sections) != "" for f in fake.itertuples())
        precisions.append(hits / max(len(fake), 1))
        recalls.append(np.mean([event_was_flagged(e, fake) for e in events.itertuples()]))
    return np.array(precisions), np.array(recalls)


def main():
    scores = pd.read_csv(f"{DATA}/scores.csv")
    events = pd.read_csv(f"{DATA}/events.csv")
    events["year"] = events["date"].str[:4].astype(int)
    sections = pd.read_csv(f"{DATA}/sections.csv")[["ticker", "year", "has_going_concern"]]
    scored = scores[scores["z_score"].notna()]
    results = label_flags(scores, events, sections)
    flags = scored[scored["flagged"]]
    precision = results["hit"].mean()
    recalls = [event_was_flagged(e, flags) for e in events.itertuples()]
    testable = [event_is_testable(e, scored) for e in events.itertuples()]
    recall = np.mean(recalls)
    recall_testable = np.mean([r for r, t in zip(recalls, testable) if t])
    base_p, base_r = random_baseline(scored, flags, events, sections)
    summary = {"scored_years": len(scored), "flags": len(results), "hits": int(results["hit"].sum()),
               "precision": precision, "events": len(events), "events_testable": sum(testable),
               "recall": recall, "recall_testable": recall_testable,
               "baseline_precision": base_p.mean(), "baseline_recall": base_r.mean(),
               "p_precision": (base_p >= precision).mean(), "p_recall": (base_r >= recall).mean()}
    results.to_csv(f"{DATA}/results.csv", index=False)
    pd.DataFrame([summary]).to_csv(f"{DATA}/validation_summary.csv", index=False)
    print(results.to_string(index=False))
    print({k: round(float(v), 3) for k, v in summary.items()})


main()
