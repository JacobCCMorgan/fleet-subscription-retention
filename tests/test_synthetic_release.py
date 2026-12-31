"""Keep the offline example, documentation and installed exercise in sync."""
from pathlib import Path
import re


def test_public_walkthrough_links_and_fallbacks():
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf8")
    for relative in ("README.md", "docs/renewal.md", "examples/renewal/synthetic_review.md"):
        source = root / relative
        for link in re.findall(r'\]\(([^)]+)\)', source.read_text(encoding="utf8")):
            if not link.startswith(("https://", "#")):
                path = link.split("?")[0].split("#")[0]
                assert (source.parent / path).is_file(), link
    assert readme.count(".svg?raw=1)") == 3
    assert "| Confirmed terms / all | 12/18 | 6/12 | 6/18 |" in readme
    assert "| Common snapshot | 24/48 | 12/36 |" in readme
    assert "| First mature snapshot per term | 24/48 | 12/36 |" in readme
    assert "| Assumed day end | 30/48 | 18/36 |" in readme


def test_report_runs_before_optional_dependencies():
    root = Path(__file__).resolve().parents[1]
    job = (root / ".github/workflows/ci.yml").read_text(encoding="ascii")
    step = job.split("      - name: Rebuild the installed renewal walkthrough\n")[1]
    assert step.startswith('        run: |\n'
                           '          python -I -m fsr.renewal.synthetic_report --write "$RUNNER_TEMP/renewal"\n'
                           '          diff -ru examples/renewal "$RUNNER_TEMP/renewal"\n'
                           '      - name: Install test dependencies\n')
    assert 'python-version: ["3.10", "3.12"]' in job
    assert "install: [minimal, full]" in job
