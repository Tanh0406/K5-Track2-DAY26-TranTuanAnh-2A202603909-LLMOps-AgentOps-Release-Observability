"""B1 — test riêng cho StickyRouter (canary giữ nguyên bundle theo session)."""

from lab.canary import StickyRouter


def _sessions(n=400):
    return [f"TICKET-{i:04d}" for i in range(n)]


def test_open_sessions_keep_cohort_when_ramping_up():
    """Tăng 5% -> 25% -> 50%: ticket đang mở KHÔNG được đổi cohort giữa chừng.

    Session ở "stable" lúc 5% nhưng có bucket < 50 sẽ bị đổi sang canary nếu assign bốc thăm lại
    theo tỉ lệ hiện tại -> test này fail với cài đặt không sticky.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in _sessions()}
    movable = [s for s in first if first[s] == "stable" and r.bucket(s) < 50]
    assert movable, "cần có session sẽ bị đổi cohort nếu bốc thăm lại"
    for pct in (25, 50):
        r.set_percent(pct)
        for s in first:  # lượt hội thoại tiếp theo của cùng ticket
            assert r.assign(s) == first[s]


def test_new_sessions_follow_current_percent():
    """Session MỚI dùng tỉ lệ hiện tại: bucket < percent -> canary."""
    r = StickyRouter()
    r.set_percent(25)
    for s in _sessions(200):
        assert r.assign(s) == ("canary" if r.bucket(s) < 25 else "stable")


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(50)
    olds = _sessions(100)
    cohorts = {s: r.assign(s) for s in olds}
    expected_drain = sorted(s for s, c in cohorts.items() if c == "canary")

    drained = r.abort()
    assert drained == expected_drain and drained == sorted(drained)
    assert r.canary_percent == 0 and r.aborted
    # Session cũ vẫn giữ cohort (drain có kiểm soát, không cắt ngang hội thoại).
    assert all(r.assign(s) == cohorts[s] for s in olds)
    # Session mới (kể cả bucket nhỏ) đều đi stable; set_percent sau abort cũng không mở lại canary.
    r.set_percent(100)
    assert all(r.assign(f"NEW-{i}") == "stable" for i in range(100))


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    s = next(x for x in _sessions() if r.bucket(x) < 10)
    assert r.assign(s) == "canary"
    r.end_session(s)
    r.set_percent(0)
    assert r.assign(s) == "stable"  # ticket mở lại sau khi đóng -> gán lại theo tỉ lệ mới
