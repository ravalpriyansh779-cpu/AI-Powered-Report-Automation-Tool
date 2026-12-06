import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from report_engine import clean_data, compute_metrics, rule_based_commentary


def _raw():
    return pd.DataFrame({
        "date": ["2026-01-10", "2026-01-10", "bad", "2026-01-12"],
        "product": ["A", "A", "B", "B"],
        "units": [2, 2, 1, None],
        "unit_price": [100, 100, 50, 80],
        "revenue": [200, 200, "N/A", None],
        "region": [" north ", " north ", None, "south"],
    })


def test_cleaning():
    df, log = clean_data(_raw())
    assert len(df) == 2                      # duplicate + invalid date removed
    assert df["revenue"].notna().all()
    assert set(df["region"]) == {"North", "South"}


def test_metrics_and_commentary():
    df, _ = clean_data(_raw())
    m = compute_metrics(df)
    assert m["orders"] == 2
    assert "Revenue" in rule_based_commentary(m)
