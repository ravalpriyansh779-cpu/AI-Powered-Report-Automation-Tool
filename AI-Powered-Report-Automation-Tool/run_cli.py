"""Headless usage:  python run_cli.py sample_data/sales_sample.csv weekly_report.pdf"""
import sys
from report_engine import run_pipeline

if __name__ == "__main__":
    src, out = (sys.argv + [None, None])[1:3]
    if not src:
        sys.exit("usage: python run_cli.py <data.csv> [out.pdf]")
    run_pipeline({"type": "csv", "path": src}, out or "weekly_report.pdf")
