# AI-Powered Report Automation Tool

Desktop app (Tkinter, packaged as a standalone `.exe`) that automates the weekly business report:
pulls data from **CSV or SQL**, **cleans** it, computes KPIs, writes **AI commentary** with the OpenAI API,
and exports a formatted **PDF**.

**Stack:** Python, Pandas, Matplotlib, ReportLab, Tkinter, OpenAI API, SQLite / SQLAlchemy

## Pipeline
1. **Load** - CSV file, SQLite file, or any SQLAlchemy URL (e.g. PostgreSQL) plus a SQL query.
2. **Clean** - duplicates, invalid dates, text in numeric columns, missing values; every step is logged and printed in the PDF.
3. **Metrics** - revenue, orders, units, average order value, week-over-week change, top products, revenue by region, daily trend.
4. **Commentary** - OpenAI writes a short management summary from the computed numbers only. With no API key (or if the call fails) it falls back to rule-based text, so the tool never breaks.
5. **PDF** - KPI table, commentary, trend chart, ranking tables, data-quality notes.

## Run
```bash
pip install -r requirements.txt
python generate_sample_data.py          # messy demo data (CSV + SQLite)
python app.py                           # GUI
python run_cli.py sample_data/sales_sample.csv report.pdf   # headless
pytest                                  # tests
```
Set `OPENAI_API_KEY` (env var or the GUI field) to enable AI commentary. The key is never stored.

## Build the .exe (Windows)
Run `build_exe.bat` -> `dist/ReportAutomationTool.exe`.

## Structure
```
app.py                 Tkinter GUI (threaded so the window never freezes)
report_engine.py       load -> clean -> metrics -> commentary -> PDF
run_cli.py             command-line entry point
generate_sample_data.py
tests/test_engine.py
sample_data/           demo CSV, SQLite DB, sample_report.pdf
```

## Notes
- Input needs columns: `date, product, units, unit_price` (optional: `revenue, region`).
- To adapt to a company's data, change `REQUIRED` and the column names in `report_engine.py`.
- Sample data is synthetic. Time saved depends on the original manual process; measure it before quoting a percentage.
