"""The nightly job must not report a failed night as a clean one (#75).

Run: python agents/scripts/test_nightly_failures.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nightly_harness as nh

CLEAN = {"meta": {"shifted": [], "summary": {}}, "retune": [{"deck": "A", "status": "completed"}],
         "mtga": {"status": "no_new_matches"}, "calibration": {"status": "no_data"},
         "gauntlet": {"status": "skipped"}, "playbooks": {"status": "skipped"},
         "inbox": {"status": "empty"}}


def test_clean_night_has_no_failures():
    assert nh.nightly_failures(CLEAN) == ([], [])


def test_core_step_failure_is_reported():
    for name, bad in (("gauntlet", {"status": "timeout"}), ("calibration", {"status": "error"}),
                      ("meta", {"shifted": [], "error": "db locked"}),
                      ("retune", [{"deck": "A", "status": "completed"}, {"deck": "B", "status": "failed"}])):
        core, other = nh.nightly_failures({**CLEAN, name: bad})
        assert len(core) == 1 and core[0].startswith(name), (name, core)
        assert other == []


def test_best_effort_failure_does_not_fail_the_night():
    core, other = nh.nightly_failures({**CLEAN, "inbox": {"status": "failed"}, "mtga": {"status": "timeout"}})
    assert core == [] and len(other) == 2


def test_run_nightly_marks_failed_and_returns_failures():
    calls = []

    class Guard:
        def has_run_today(self, *a): return False
        def mark_started(self, *a): calls.append("started")
        def mark_completed(self, *a, **k): calls.append("completed")
        def mark_failed(self, *a, **k): calls.append("failed")

    saved = {n: getattr(nh, n) for n in ("guard", "detect_meta_shifts", "retune_shifted_decks",
             "parse_mtga_logs", "run_calibration_step", "process_inbox",
             "write_nightly_summary", "write_dashboard", "log")}
    try:
        nh.guard = Guard()
        nh.datetime = type("D", (), {"now": staticmethod(lambda: __import__("datetime").datetime(2026, 12, 1))})  # a Tuesday: no gauntlet
        nh.log = lambda *a, **k: None
        nh.detect_meta_shifts = lambda *a, **k: {"shifted": [], "summary": {}}
        nh.retune_shifted_decks = lambda *a, **k: []
        nh.parse_mtga_logs = lambda *a, **k: {"status": "completed", "matches": 0}
        nh.process_inbox = lambda *a, **k: {"status": "empty", "files": 0}
        nh.write_nightly_summary = lambda *a, **k: None
        nh.write_dashboard = lambda *a, **k: None
        nh.run_calibration_step = lambda *a, **k: {"status": "error", "divergent": 0}
        assert nh.run_nightly("modern", skip_mtga=True)            # non-empty -> exit 2
        assert calls == ["started", "failed"], calls
        del calls[:]
        nh.run_calibration_step = lambda *a, **k: {"status": "completed", "divergent": 0}
        assert nh.run_nightly("modern", skip_mtga=True) == []
        assert calls == ["started", "completed"], calls
    finally:
        for n, v in saved.items():
            setattr(nh, n, v)
        nh.datetime = __import__("datetime").datetime


def _run_all():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")


if __name__ == "__main__":
    _run_all()
