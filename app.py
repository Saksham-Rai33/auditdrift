import difflib
import html
import altair as alt
import pandas as pd
import streamlit as st
import config

DATA = "data"
st.set_page_config(page_title=config.APP_TITLE, page_icon=":material/query_stats:", layout="wide")


@st.cache_data
def load(name):
    return pd.read_csv(f"{DATA}/{name}.csv")


@st.cache_data
def load_companies():
    return pd.read_csv("companies.csv").set_index("ticker")


def events_near(events, ticker, year):
    mine = events[(events["ticker"] == ticker) & (events["year"] >= year - 1)
                  & (events["year"] <= year + config.EVENT_WINDOW_YEARS)]
    return "; ".join(f"{e.event_type.replace('_', ' ')} {e.date}" for e in mine.itertuples())


def draw_chart(scores, events):
    year = alt.X("year:O", title="Fiscal year", axis=alt.Axis(labelAngle=0, labelOverlap=True))
    similarity = alt.Y("similarity:Q", title="Similarity to previous year", scale=alt.Scale(zero=False))
    tooltip = [alt.Tooltip("year:O", title="Year"),
               alt.Tooltip("similarity:Q", title="Similarity", format=".3f"),
               alt.Tooltip("z_score:Q", title="Z-score", format=".2f")]
    base = alt.Chart(scores).encode(x=year, y=similarity, tooltip=tooltip)
    line = base.mark_line(point=True)
    flagged = base.transform_filter("datum.flagged").mark_point(
        color=config.FLAG_COLOR, size=160, filled=True, opacity=1)
    if events.empty:
        return line + flagged
    rules = alt.Chart(events).mark_rule(strokeDash=[4, 4], color=config.EVENT_COLOR).encode(
        x=year, tooltip=[alt.Tooltip("event_type:N", title="Event"), alt.Tooltip("date:N", title="Filed")])
    return rules + line + flagged


def highlight(old_text, new_text):
    old_words, new_words = old_text.split(), new_text.split()
    left, right = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old_words, new_words, autojunk=False).get_opcodes():
        old_part, new_part = html.escape(" ".join(old_words[i1:i2])), html.escape(" ".join(new_words[j1:j2]))
        if tag == "equal":
            left.append(old_part)
            right.append(new_part)
            continue
        if old_part:
            left.append(f'<span style="background:{config.DIFF_REMOVED_COLOR};color:#000">{old_part}</span>')
        if new_part:
            right.append(f'<span style="background:{config.DIFF_ADDED_COLOR};color:#000">{new_part}</span>')
    return " ".join(left), " ".join(right)


def show_side_by_side(sections, ticker, year):
    company = sections[sections["ticker"] == ticker].sort_values("year")
    current = company[company["year"] == year].iloc[0]
    previous = company[company["year"] < year].iloc[-1]
    part = st.segmented_control("Section", list(config.SECTION_LABELS), default="audit_text",
                                format_func=config.SECTION_LABELS.get, required=True)
    st.caption("Red text was removed. Green text was added.")
    texts = highlight(previous[part], current[part])
    titles = [f"**{previous['year']}** (previous)", f"**{year}** (flagged)"]
    for column, title, text in zip(st.columns(2), titles, texts):
        column.markdown(title)
        with column.container(border=True, height=config.TEXT_PANEL_HEIGHT):
            if text:
                st.html(f"<div>{text}</div>")
            else:
                st.caption("This section was not found in the filing.")


def show_explanation(explanations, ticker, year):
    row = explanations[(explanations["ticker"] == ticker) & (explanations["year"] == year)]
    if row.empty:
        st.info("No explanation saved for this year. Run 05_explain.py.")
        return
    row = row.iloc[0]
    with st.container(border=True):
        with st.container(horizontal=True):
            st.badge(row["category"], icon=":material/label:",
                     color="gray" if row["category"] == "wording only" else "orange")
            st.badge(row["source"].replace("_", " "), color="blue")
        st.write(row["explanation"])


def show_company(ticker, scores, events, sections, explanations):
    mine = scores[scores["ticker"] == ticker].copy()
    my_events = events[events["ticker"] == ticker]
    flagged_years = mine.loc[mine["flagged"], "year"].tolist()
    cols = st.columns(3)
    cols[0].metric("Years scored", int(mine["z_score"].notna().sum()), border=True)
    cols[1].metric("Flagged years", len(flagged_years), border=True)
    cols[2].metric("8-K events", len(my_events), border=True)

    with st.container(border=True):
        st.subheader("Year-over-year similarity")
        st.altair_chart(draw_chart(mine, my_events), width="stretch")
        st.caption("Large red points are flagged years. Dashed lines mark years with an 8-K event. "
                   "A lower similarity means the wording changed more.")

    with st.expander("Scores for every year", icon=":material/table_chart:"):
        mine["events nearby"] = [events_near(events, ticker, y) for y in mine["year"]]
        st.dataframe(mine.drop(columns="ticker"), hide_index=True, column_config={
            "year": st.column_config.NumberColumn("Year", format="%d"),
            "similarity": st.column_config.NumberColumn("Similarity", format="%.3f"),
            "z_score": st.column_config.NumberColumn("Z-score", format="%.2f"),
            "flagged": st.column_config.CheckboxColumn("Flagged"),
            "events nearby": st.column_config.TextColumn("Events nearby", width="large")})

    st.subheader("Flagged years")
    if not flagged_years:
        st.info("No flagged years for this company.", icon=":material/check_circle:")
        return
    year = st.segmented_control("Flagged year", flagged_years, default=flagged_years[0],
                                required=True, key=f"year_{ticker}")
    show_explanation(explanations, ticker, year)
    show_side_by_side(sections, ticker, year)


def show_validation(summary, results, companies):
    s = summary.iloc[0]
    st.caption("Results across all companies, not only the one selected.")
    cols = st.columns(4)
    cols[0].metric("Flags", int(s["flags"]), border=True, height="stretch")
    cols[1].metric("Precision", f"{s['precision']:.1%}", f"random {s['baseline_precision']:.1%}",
                   delta_color="off", delta_arrow="off", border=True, height="stretch")
    cols[2].metric("Recall", f"{s['recall']:.1%}", f"random {s['baseline_recall']:.1%}",
                   delta_color="off", delta_arrow="off", border=True, height="stretch")
    cols[3].metric("Recall (testable events)", f"{s['recall_testable']:.1%}", border=True, height="stretch")
    st.caption(f"Window: event in the same year or the next {config.EVENT_WINDOW_YEARS} years. "
               f"Share of random trials at least as good: precision {s['p_precision']:.0%}, recall {s['p_recall']:.0%}.")
    st.caption("Events are matched by year, not filing date, so a hit can be a report filed after its event.")
    table = results.assign(company=results["ticker"].map(companies["name"]), matched=results["matched"].fillna(""))
    st.dataframe(table, hide_index=True,
                 column_order=["ticker", "company", "year", "z_score", "hit", "matched"],
                 column_config={
                     "ticker": "Ticker",
                     "company": "Company",
                     "year": st.column_config.NumberColumn("Year", format="%d"),
                     "z_score": st.column_config.NumberColumn("Z-score", format="%.2f"),
                     "hit": st.column_config.CheckboxColumn("Hit"),
                     "matched": st.column_config.TextColumn("Matched event", width="large")})


def main():
    companies = load_companies()
    scores, events = load("scores"), load("events")
    sections, explanations = load("sections").fillna(""), load("explanations")
    events = events.assign(year=events["date"].str[:4].astype(int))

    with st.sidebar:
        st.title(config.APP_TITLE)
        st.caption("Tracks unusual changes in auditor reports and internal-control text.")
        ticker = st.radio("Company", sorted(scores["ticker"].unique()),
                          format_func=lambda t: f"{t} ({companies.at[t, 'name']})")

    name, group = companies.at[ticker, "name"], companies.at[ticker, "group"]
    st.title(f"{name} ({ticker})")
    st.badge(config.GROUP_LABELS[group], color="orange" if group == "event" else "green")
    company_tab, validation_tab = st.tabs([":material/business: Company", ":material/fact_check: Validation"])
    with company_tab:
        show_company(ticker, scores, events, sections, explanations)
    with validation_tab:
        show_validation(load("validation_summary"), load("results"), companies)


main()
