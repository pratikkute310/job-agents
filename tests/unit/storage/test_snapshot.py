from datetime import date, timedelta

from jobagents.storage.snapshot import SnapshotStore

D0 = date(2026, 12, 7)


def test_first_record_is_silent_baseline(state_table):
    r = SnapshotStore(state_table).record("acme", ["a", "b"], D0)
    assert r.baseline is True and r.new_ids == []


def test_new_id_is_reported_once(state_table):
    s = SnapshotStore(state_table)
    s.record("acme", ["a"], D0)
    second = s.record("acme", ["a", "b"], D0)
    assert second.new_ids == ["b"] and second.baseline is False
    assert s.record("acme", ["a", "b"], D0).new_ids == []


def test_reappearing_job_within_45_days_is_not_new(state_table):
    s = SnapshotStore(state_table)
    s.record("acme", ["a", "b"], D0)
    s.record("acme", ["a"], D0 + timedelta(days=1))
    assert s.record("acme", ["a", "b"], D0 + timedelta(days=40)).new_ids == []


def test_reappearing_after_45_days_is_new(state_table):
    s = SnapshotStore(state_table)
    s.record("acme", ["a", "b"], D0)
    s.record("acme", ["a"], D0 + timedelta(days=1))
    s.record("acme", ["a"], D0 + timedelta(days=40))  # a is still listed; b last seen on day 0
    assert s.record("acme", ["a", "b"], D0 + timedelta(days=47)).new_ids == ["b"]


def test_forget_makes_job_new_again(state_table):
    s = SnapshotStore(state_table)
    s.record("acme", ["a", "b"], D0)
    s.forget("acme", "b")
    assert s.record("acme", ["a", "b"], D0).new_ids == ["b"]


def test_job_listed_unchanged_for_weeks_is_remembered_from_its_last_day(state_table):
    """A list that doesn't change still refreshes "last listed" once a day."""
    s = SnapshotStore(state_table)
    s.record("acme", ["a", "b"], D0)
    s.record("acme", ["a", "b"], D0 + timedelta(days=30))  # unchanged, new day
    s.record("acme", ["a"], D0 + timedelta(days=50))  # b drops off (last listed day 30)
    assert s.record("acme", ["a", "b"], D0 + timedelta(days=60)).new_ids == []


def test_unchanged_list_on_the_same_day_reads_only_meta(state_table):
    class CountingTable:
        def __init__(self, table):
            self.table, self.reads = table, []

        def get_item(self, Key):
            self.reads.append(Key["sk"])
            return self.table.get_item(Key=Key)

        def __getattr__(self, name):
            return getattr(self.table, name)

    counting = CountingTable(state_table)
    s = SnapshotStore(counting)
    s.record("acme", ["a", "b"], D0)
    counting.reads.clear()
    assert s.record("acme", ["b", "a"], D0).new_ids == []
    assert counting.reads == ["META"]


def test_companies_are_tracked_separately(state_table):
    s = SnapshotStore(state_table)
    s.record("acme", ["a"], D0)
    assert s.record("zed", ["a"], D0).baseline is True
