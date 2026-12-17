"""The public demonstration uses fictional subscriptions only."""
import json
import subprocess
import sys
from pathlib import Path

from fsr.scoring import UNDECIDED
from fsr.synthetic_demo import run


def test_synthetic_demo_counts_each_subscription_and_organisation_once():
    result = run()
    summary = result["monthly"]
    assert result["synthetic"] is True
    assert (summary["month"], summary["snapshot"]) == ("2031-08", "2031-10-01")
    assert summary["subscriptions"] == {"renewed": 2, "not renewed": 2, "pending": 1, "extended": 1}
    assert summary["organisations"] == {
        "all renewed": 1, "partly renewed": 1, "none renewed": 1, UNDECIDED: 2,
    }
    assert result["one_subscription"] == {
        "row_cutoff": "2031-09-25", "row_outcome": "renewed", "month_outcome": "pending: unpaid",
    }


def test_command_prints_only_the_synthetic_report():
    source = Path(__file__).resolve().parents[1] / "src"
    output = subprocess.check_output([sys.executable, "-m", "fsr.synthetic_demo"], cwd=source, text=True)
    assert json.loads(output) == run()
