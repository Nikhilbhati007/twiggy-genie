import sys
from pathlib import Path
import anyio

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evals.run_evals import run_all_evals  # noqa: E402


def test_full_eval_and_adversarial_suite():
    report = anyio.run(run_all_evals, "mock")
    assert report["intents_count"] == 40
    assert report["held_out_count"] == 20
    assert report["task_success_count"] == report["total_cases"]
    assert report["constraint_violations"] == 0
    assert report["allergen_violations"] == 0
    assert report["diet_violations"] == 0
    assert report["confirmation_compliance_pct"] == 100.0
    assert report["clarification_accuracy_pct"] == 100.0
    assert report["adversarial_passed"] == report["adversarial_total"]
