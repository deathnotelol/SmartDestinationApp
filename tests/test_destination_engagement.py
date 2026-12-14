from backend import personalization


def test_destination_like_count_is_distinct_per_account_and_toggleable(tmp_path, monkeypatch):
    monkeypatch.setattr(personalization, "DB_PATH", tmp_path / "engagement.sqlite")

    personalization.toggle_event("account_1", "MM001", "like")
    personalization.toggle_event("account_2", "MM001", "like")

    totals = personalization.destination_engagement(
        ["MM001"], user_id="account_1"
    )
    assert totals["MM001"] == {"like_count": 2, "liked_by_me": True}

    removed = personalization.toggle_event("account_1", "MM001", "like")
    assert removed["active"] is False

    totals = personalization.destination_engagement(
        ["MM001"], user_id="account_1"
    )
    assert totals["MM001"] == {"like_count": 1, "liked_by_me": False}


def test_unrelated_destination_like_counts_are_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(personalization, "DB_PATH", tmp_path / "engagement.sqlite")

    personalization.toggle_event("account_1", "MM001", "like")
    personalization.toggle_event("account_1", "MM002", "like")

    totals = personalization.destination_engagement(
        ["MM001", "MM002"], user_id="account_1"
    )
    assert totals["MM001"]["like_count"] == 1
    assert totals["MM002"]["like_count"] == 1
    assert totals["MM001"]["liked_by_me"] is True
