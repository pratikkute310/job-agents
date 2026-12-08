from jobagents.ingestion.dispatch import batch_ids, select_companies


def test_overrides_move_company_to_watchlist(company_factory):
    a = company_factory("greenhouse", "a", tier="watchlist", company_id="a")
    b = company_factory("greenhouse", "b", tier="normal", company_id="b")
    c = company_factory("greenhouse", "c", tier="normal", company_id="c")
    assert [x.id for x in select_companies([a, b, c], "watchlist", {"c"})] == ["a", "c"]
    assert [x.id for x in select_companies([a, b, c], "normal", {"c"})] == ["b"]


def test_no_overrides_splits_by_tier(company_factory):
    a = company_factory("greenhouse", "a", tier="watchlist", company_id="a")
    b = company_factory("greenhouse", "b", tier="normal", company_id="b")
    assert [x.id for x in select_companies([a, b], "watchlist", set())] == ["a"]
    assert [x.id for x in select_companies([a, b], "normal", set())] == ["b"]


def test_batch_ids_chunks_by_25(company_factory):
    assert [len(b) for b in batch_ids([company_factory("greenhouse", "a")] * 60)] == [25, 25, 10]


def test_batch_ids_of_nothing_is_no_batches():
    assert batch_ids([]) == []
