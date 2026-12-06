"""Core logic: load -> clean -> metrics -> commentary -> PDF.
Kept separate from the GUI so it can be tested and reused from the command line."""
from __future__ import annotations
import os
import sqlite3
import tempfile
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

REQUIRED = ["date", "product", "units", "unit_price"]


# ------------------------------------------------------------------ LOAD
def load_csv(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def load_sql(db_path: str, query: str) -> pd.DataFrame:
    """SQLite by default. For other databases pass a SQLAlchemy URL (e.g. postgresql://...)."""
    if "://" in db_path:
        from sqlalchemy import create_engine  # optional dependency
        return pd.read_sql(query, create_engine(db_path))
    con = sqlite3.connect(db_path)
    try:
        return pd.read_sql(query, con)
    finally:
        con.close()


# ----------------------------------------------------------------- CLEAN
def clean_data(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    log: list[str] = []
    df = df.copy()
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    log.append(f"Loaded {len(df):,} rows.")

    before = len(df)
    df = df.drop_duplicates()
    if before - len(df):
        log.append(f"Removed {before - len(df):,} duplicate rows.")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    bad_dates = df["date"].isna().sum()
    df = df.dropna(subset=["date"])
    if bad_dates:
        log.append(f"Dropped {bad_dates:,} rows with invalid dates.")

    for col in ["units", "unit_price", "revenue"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "region" in df.columns:
        df["region"] = df["region"].astype("string").str.strip().str.title()
        n_missing = df["region"].isna().sum()
        df["region"] = df["region"].fillna("Unknown")
        if n_missing:
            log.append(f"Filled {n_missing:,} missing regions with 'Unknown'.")

    n_units = df["units"].isna().sum()
    if n_units:
        df["units"] = df["units"].fillna(df["units"].median())
        log.append(f"Filled {n_units:,} missing units with the median.")

    if "revenue" not in df.columns:
        df["revenue"] = pd.NA
    n_rev = df["revenue"].isna().sum()
    df["revenue"] = df["revenue"].fillna(df["units"] * df["unit_price"])
    if n_rev:
        log.append(f"Recomputed {n_rev:,} missing/invalid revenue values as units x unit_price.")

    df = df.dropna(subset=["revenue"])
    df = df[df["revenue"] >= 0]
    log.append(f"Clean dataset: {len(df):,} rows.")
    return df.reset_index(drop=True), log


# --------------------------------------------------------------- METRICS
def compute_metrics(df: pd.DataFrame) -> dict:
    end = df["date"].max().normalize()
    this_wk = df[df["date"] > end - pd.Timedelta(days=7)]
    prev_wk = df[(df["date"] <= end - pd.Timedelta(days=7)) &
                 (df["date"] > end - pd.Timedelta(days=14))]

    def pct(a, b):
        return None if not b else (a - b) / b * 100

    m = {
        "period_start": (end - pd.Timedelta(days=6)).date(),
        "period_end": end.date(),
        "revenue": this_wk["revenue"].sum(),
        "orders": len(this_wk),
        "units": int(this_wk["units"].sum()),
        "aov": this_wk["revenue"].mean() if len(this_wk) else 0,
        "rev_wow": pct(this_wk["revenue"].sum(), prev_wk["revenue"].sum()),
        "orders_wow": pct(len(this_wk), len(prev_wk)),
        "top_products": (this_wk.groupby("product")["revenue"].sum()
                         .sort_values(ascending=False).head(5)),
        "by_region": (this_wk.groupby("region")["revenue"].sum()
                      .sort_values(ascending=False)) if "region" in df else None,
        "daily": this_wk.groupby(this_wk["date"].dt.date)["revenue"].sum(),
    }
    return m


# ------------------------------------------------------------ COMMENTARY
def _fmt(v, suffix="%"):
    return "n/a" if v is None else f"{v:+.1f}{suffix}"


def rule_based_commentary(m: dict) -> str:
    top = m["top_products"]
    s = (f"Revenue for the week was Rs {m['revenue']:,.0f} across {m['orders']:,} orders "
         f"({_fmt(m['rev_wow'])} vs previous week). Average order value was Rs {m['aov']:,.0f}. ")
    if len(top):
        s += f"{top.index[0]} led sales with Rs {top.iloc[0]:,.0f}. "
    if m["by_region"] is not None and len(m["by_region"]):
        s += f"{m['by_region'].index[0]} was the strongest region."
    return s


def generate_commentary(m: dict, api_key: str | None = None, model: str = "gpt-4o-mini") -> tuple[str, str]:
    """Returns (text, source). Falls back to rule-based text if no key or the API fails."""
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        return rule_based_commentary(m), "rule-based (no OpenAI key)"
    try:
        from openai import OpenAI
        facts = (f"Week {m['period_start']} to {m['period_end']}. Revenue Rs {m['revenue']:,.0f} "
                 f"({_fmt(m['rev_wow'])} WoW). Orders {m['orders']} ({_fmt(m['orders_wow'])} WoW). "
                 f"AOV Rs {m['aov']:,.0f}. Top products: {m['top_products'].round(0).to_dict()}. "
                 f"By region: {m['by_region'].round(0).to_dict() if m['by_region'] is not None else 'n/a'}.")
        resp = OpenAI(api_key=api_key).chat.completions.create(
            model=model, temperature=0.3,
            messages=[
                {"role": "system", "content": "You are a business analyst. Write a concise 4-5 sentence "
                 "commentary on weekly sales for management. Use only the numbers given. No bullet points."},
                {"role": "user", "content": facts}])
        return resp.choices[0].message.content.strip(), f"OpenAI ({model})"
    except Exception as e:  # network, auth, quota...
        return rule_based_commentary(m), f"rule-based (OpenAI failed: {type(e).__name__})"


# ------------------------------------------------------------------- PDF
def _chart(m: dict, path: str) -> None:
    fig, ax = plt.subplots(figsize=(7, 2.8))
    d = m["daily"]
    ax.plot([str(x) for x in d.index], d.values, marker="o", color="#1f4e79")
    ax.set_title("Daily revenue (last 7 days)", fontsize=10)
    ax.set_ylabel("Rs")
    ax.grid(alpha=.3)
    plt.xticks(rotation=30, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def build_pdf(m: dict, commentary: str, out_path: str, title: str = "Weekly Business Report",
              cleaning_log: list[str] | None = None) -> str:
    styles = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=styles["Title"], textColor=colors.HexColor("#1f4e79"))
    doc = SimpleDocTemplate(out_path, pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    el = [Paragraph(title, h),
          Paragraph(f"Period: {m['period_start']} to {m['period_end']} &nbsp;|&nbsp; "
                    f"Generated: {datetime.now():%d %b %Y %H:%M}", styles["Normal"]),
          Spacer(1, .5 * cm)]

    kpi = [["Revenue", "Orders", "Units", "Avg order value"],
           [f"Rs {m['revenue']:,.0f}", f"{m['orders']:,}", f"{m['units']:,}", f"Rs {m['aov']:,.0f}"],
           [f"WoW {_fmt(m['rev_wow'])}", f"WoW {_fmt(m['orders_wow'])}", "", ""]]
    t = Table(kpi, colWidths=[4.2 * cm] * 4)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                           ("FONTSIZE", (0, 1), (-1, 1), 13),
                           ("BOX", (0, 0), (-1, -1), .5, colors.grey),
                           ("GRID", (0, 0), (-1, 1), .25, colors.lightgrey)]))
    el += [t, Spacer(1, .5 * cm), Paragraph("Commentary", styles["Heading2"]),
           Paragraph(commentary, styles["BodyText"]), Spacer(1, .4 * cm)]

    with tempfile.TemporaryDirectory() as tmp:
        img = os.path.join(tmp, "trend.png")
        _chart(m, img)
        el.append(Image(img, width=16 * cm, height=6.4 * cm))

        rows = [["Top products", "Revenue (Rs)"]] + [[p, f"{v:,.0f}"] for p, v in m["top_products"].items()]
        tp = Table(rows, colWidths=[9 * cm, 5 * cm])
        tp.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9e2f3")),
                                ("GRID", (0, 0), (-1, -1), .25, colors.grey),
                                ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
        el += [Spacer(1, .4 * cm), tp]
        if m["by_region"] is not None:
            rr = [["Region", "Revenue (Rs)"]] + [[r, f"{v:,.0f}"] for r, v in m["by_region"].items()]
            rt = Table(rr, colWidths=[9 * cm, 5 * cm])
            rt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9e2f3")),
                                    ("GRID", (0, 0), (-1, -1), .25, colors.grey),
                                    ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
            el += [Spacer(1, .4 * cm), rt]
        if cleaning_log:
            el += [Spacer(1, .5 * cm), Paragraph("Data quality notes", styles["Heading3"])]
            el += [Paragraph(f"- {line}", styles["Normal"]) for line in cleaning_log]
        doc.build(el)
    return out_path


def run_pipeline(source: dict, out_path: str, api_key: str | None = None,
                 log=print) -> str:
    """source = {'type': 'csv', 'path': ...} or {'type': 'sql', 'db': ..., 'query': ...}"""
    raw = load_csv(source["path"]) if source["type"] == "csv" else load_sql(source["db"], source["query"])
    df, clog = clean_data(raw)
    for line in clog:
        log(line)
    m = compute_metrics(df)
    text, src = generate_commentary(m, api_key)
    log(f"Commentary source: {src}")
    build_pdf(m, text, out_path, cleaning_log=clog)
    log(f"Report saved: {out_path}")
    return out_path
