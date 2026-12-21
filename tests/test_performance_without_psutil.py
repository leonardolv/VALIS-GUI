"""PerformanceMonitor must not require psutil to import or construct."""
from valis_workstation.utils import performance


def test_monitor_works_without_psutil(monkeypatch):
    monkeypatch.setattr(performance, "psutil", None)
    monitor = performance.PerformanceMonitor()
    assert monitor.sample_memory() == 0.0
    assert monitor.get_summary() is not None


def test_history_lists_are_capped_but_counts_are_not(monkeypatch):
    monkeypatch.setattr(performance, "_monitoring_enabled", lambda: True)
    monkeypatch.setattr(performance, "MAX_HISTORY_SAMPLES", 10)
    monitor = performance.PerformanceMonitor()
    for i in range(25):
        monitor.track_thumbnail_load(float(i))
        monitor.track_registration(float(i))
    m = monitor.metrics
    assert len(m.thumbnail_load_times) == 10
    assert m.thumbnail_load_times[0] == 15.0  # oldest dropped
    assert len(m.registration_times) == 10
    assert m.get_summary()["thumbnails"]["total_generated"] == 25
