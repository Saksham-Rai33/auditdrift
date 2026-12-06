# AuditDrift

**Live demo:** https://auditdrift.streamlit.app/

AuditDrift compares each company's auditor's report and internal-control text (Item 9A) in its 10-K, year over year. It scores how much the wording changed compared with that company's own history, flags unusual years, and checks whether a flagged year was followed by a restatement or an auditor change.

It covers 10 US companies from 2005 on: 5 with a known event (BHC, MAT, KHC, SMCI, HLF) and 5 stable controls (MSFT, JNJ, KO, PG, PEP). All settings live in `config.py`.

## Setup

1. Create `.env` in this folder with two lines (the scripts stop if either is missing):
   ```
   EDGAR_USER_AGENT=Your Name your@email.com
   GEMINI_API_KEY=your_key
   ```
2. `pip install -r requirements-pipeline.txt` (the full pipeline; the Streamlit app alone only needs `requirements.txt`)

## How to run, in order

Every script accepts optional tickers, so `python 01_download.py HLF MSFT` runs on two companies. With no arguments it runs on all of `companies.csv`.

| Step | Command | Output |
|---|---|---|
| 1 | `python 01_download.py` | `data/raw_10k/<TICKER>/<year>.htm`, `data/events.csv`, `download_log.csv` (only if something failed) |
| 2 | `python 02_extract.py` | `data/sections.csv` |
| 3 | `python 03_score.py` | `data/scores.csv` |
| 4 | `python 04_validate.py` | `data/results.csv`, `data/validation_summary.csv` |
| 5 | `python 05_explain.py` | `data/explanations.csv` (also accepts `HLF:2013` style arguments) |
| 6 | `streamlit run app.py` | the dashboard |

## What each file does

- `config.py`: every threshold and setting (z-score cut-off, window, chunk size, model names, delays, regex length limits).
- `companies.csv`: ticker, name and group (event or control) for the 10 companies.
- `01_download.py`: finds each company's CIK, lists its 10-K and 8-K filings from SEC EDGAR, downloads one 10-K per fiscal year, and saves 8-Ks with item 4.01 (auditor change) or 4.02 (restatement) as events. It sends your user agent, makes at most 5 requests per second, retries 3 times, and skips files already downloaded.
- `02_extract.py`: turns each HTML filing into plain text, then uses regular expressions to cut out the auditor's report and Item 9A. It also sets `has_going_concern` when "substantial doubt" appears in the audit text.
- `03_score.py`: turns each section into an embedding, compares each year with the previous one, converts that into a company-specific z-score, and flags unusual years.
- `04_validate.py`: checks whether flagged years were followed by a real event, and compares the result with random flagging.
- `05_explain.py`: for flagged years only, finds the changed sentences with `difflib`, and asks Gemini to classify the change and explain it. Falls back to a keyword rule if the call fails.
- `app.py`: the Streamlit dashboard.
- `.streamlit/config.toml`: the dashboard's colour and shape theme.
- `data/sections.csv`: one row per filing: ticker, year, audit_text, icfr_text, has_going_concern.
- `data/scores.csv`: ticker, year, similarity, z_score, flagged.
- `data/events.csv`: ticker, event_type, date.
- `data/results.csv`: one row per flagged year with whether it was a hit.
- `data/validation_summary.csv`: precision, recall, baseline and counts, used by the app.
- `data/explanations.csv`: category, explanation and source (gemini or keyword_fallback) for each flagged year.

## How the scoring works

**Embedding.** Each section is split into chunks of 200 words, each chunk is embedded with the sentence-transformers model `all-MiniLM-L6-v2`, and the chunk vectors are averaged into one vector per section.

**Cosine similarity** between this year's vector `a` and last year's vector `b`:

```
similarity = (a . b) / (|a| * |b|)
```

It is 1 when the two texts point the same way (nearly identical meaning) and lower when they drift apart. The similarity for a year is the average of the audit-report similarity and the Item 9A similarity (or just one of them if the other is missing for both years).

**Z-score** against the company's own history. For year `t`, take all earlier similarities (at least 3):

```
z = (similarity_t - mean(earlier similarities)) / std(earlier similarities)
```

The standard deviation is the sample standard deviation (ddof = 1). A year is flagged when `z < -1.5`. A negative z means this year changed more than usual for that company.

**Validation.** A flagged year is a hit if an 8-K event (4.01 or 4.02) falls in the same year or the following 2 years, or if `has_going_concern` turns True in that window.

```
precision = hits / flags
recall    = events with a flag in their window / all events
```

The baseline flags random years at the same rate per company, 1,000 times, and averages the precision and recall.

## Current results (14 flags, 154 scored company-years, 15 events)

- Precision 14.3% (2 hits: HLF 2013, the KPMG to PwC auditor change, and SMCI 2017, one year before the 2018 restatement, with z of -1.54, only just past the threshold). Random flagging gives about 9%.
- Recall 26.7% on all 15 events, 44% on the 9 events that a flag could have caught.
- Random trials did as well or better 37% of the time for precision and 19% for recall, so this is not statistically convincing with so few flags.
- In 10 of the 14 flags Gemini judged the change to be wording only, mostly date updates and new report formats. Two were acquisition exclusions at MAT, one was the HLF auditor change and one (SMCI 2017) mentioned an adverse internal-control opinion and a restatement.

## Known limitations

- Small sample: 10 companies, 14 flags and 15 events. Nothing here is statistically strong.
- Neither hit was an advance warning. The HLF 2013 report was signed in February 2014, after the April 2013 auditor change, and the new auditor signing it is the change. The SMCI 2017 report was signed in May 2019, after the November 2018 restatement, and mentions restated figures. Validation matches by year and does not check filing dates.
- With a strict "after the flagged year" window (`WINDOW_START_OFFSET = 1` in `config.py`) there is 1 hit (SMCI 2017): precision 7.1% against 6.6% for random, recall 6.7%.
- Most flags come from reporting-format changes that every filer makes, like critical audit matters in 2019, not from company-specific problems.
- Events come only from 8-K items 4.01 and 4.02. A restatement disclosed in a 10-K/A, or a 4.02 filed under another form, is missed. For example Hain Celestial had no 8-K event, so it was replaced.
- Extraction is regex-based. The 16 filings with no usable audit report are JNJ 2005 to 2008 and 2010 to 2014 and PG 2005 to 2011, where the main report sits in an exhibit I do not download. JNJ's 10-K only contains a report on the financial statement schedule, which I skip on purpose. A few audit sections are over-long.
- Years are fiscal years taken from the filing's report date. Events use calendar years, so matches can be off by one.
- KHC has only 6 scored years. Companies need 3 earlier years before a z-score exists.
- No company in this set has a going-concern paragraph, so that route to a hit never fires.
- Gemini's explanations are a reading of the changed text, not verified facts. The model once labelled a missing section as an auditor change before I fixed the scoring for that case.
- The free Gemini model name changes over time. Check `GEMINI_MODEL` in `config.py` if calls start failing.

## Likely viva questions

1. **What problem does AuditDrift address?** Auditor and control language is usually boilerplate, so an unusual change in it might warn of trouble. It measures that change and tests whether it came before restatements or auditor changes.
2. **Why compare a company with its own history instead of all companies?** Each company has its own wording style and auditor template. A change that is big for one company can be normal for another, so the z-score uses only that company's earlier years.
3. **What is cosine similarity and why use it?** It measures the angle between two embedding vectors, so it compares meaning and ignores text length. 1 means the same direction, lower means more different.
4. **Why embeddings and not a simple word diff?** Embeddings capture meaning, so rephrasing the same idea scores as similar and a changed idea scores as different. A raw diff would flag every reformatted sentence.
5. **Why split text into chunks and average?** MiniLM only reads a limited length of text. Chunks of 200 words fit, and averaging them gives one vector for the whole section.
6. **How is the z-score computed and why at least 3 prior years?** It is the year's similarity minus the mean of earlier similarities, divided by their standard deviation. With fewer than 3 points the mean and spread are too unstable to trust.
7. **Why a threshold of -1.5?** It marks roughly the lowest 7% of a normal distribution, a balance between too many and too few flags. It is a setting in `config.py`, and I can change it.
8. **How did you check the flags?** I looked for an 8-K event or a going-concern turn in the flagged year or the 2 years after it, then computed precision and recall and compared them with 1,000 random-flag trials at the same rate.
9. **What did you find and what is the main weakness?** 2 hits out of 14 flags (14% against about 9% for random), which is not statistically convincing. Both hit reports were filed after their events, so neither was an early warning. The sample is small, and most flags come from format changes that all companies made.
10. **How do you handle API failures and extraction failures?** Gemini results are cached, calls are spaced 5 seconds apart, and a keyword rule takes over if a call fails. Filings where a section cannot be found are listed, left empty, and excluded from any score that would mix sources.

## About this copy

The downloaded filings (`data/raw_10k/`) and `.env` are left out. The dashboard and steps 3 to 5 work from the saved CSV files. Run `01_download.py` before `02_extract.py`.
