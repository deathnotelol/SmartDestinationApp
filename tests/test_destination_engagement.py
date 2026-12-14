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


def test_interaction_analytics_separates_live_and_synthetic_daily_trend(
    tmp_path, monkeypatch
):
    from datetime import datetime, timezone

    today = datetime.now(timezone.utc).date().isoformat()
    demo_file = tmp_path / "synthetic_events.csv"
    demo_file.write_text(
        "event_id,user_id,destination_id,event_type,rating,event_timestamp,is_synthetic\n"
        f"SYN1,demo_user,MM001,like,,{today}T08:00:00Z,true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(personalization, "DB_PATH", tmp_path / "engagement.sqlite")
    monkeypatch.setattr(personalization, "DEMO_EVENTS", demo_file)

    personalization.toggle_event("account_1", "MM001", "like")
    # Pin the SQLite event timestamp to the same UTC day as the demo row;
    # this makes the daily aggregation assertion deterministic across runners.
    with personalization._conn() as conn:
        conn.execute(
            "UPDATE live_user_events SET created_at=? WHERE user_id=?",
            (f"{today} 08:00:00", "account_1"),
        )
    result = personalization.interaction_analytics()

    assert result["totals"]["live_events"] == 1
    assert result["totals"]["synthetic_events"] == 1
    assert len(result["activity_trend"]) == 14
    today_row = next(row for row in result["activity_trend"] if row["date"] == today)
    assert today_row == {"date": today, "live": 1, "synthetic": 1}
