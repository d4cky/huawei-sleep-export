from datetime import date, timedelta, timezone

import sleep_report as report
import sleep_to_notion as notion

HANOI = timezone(timedelta(hours=7))
MIDNIGHT = 1767200400  # 1 jan 2026, 00:00 in hanoi
HOUR = 3600


def make_night(day, bedtime=0, deep=1, light=5):
    """bedtime = hours after midnight, deep and light in hours"""
    start = int(MIDNIGHT + day * 24 * HOUR + bedtime * HOUR)
    middle = start + deep * HOUR
    return {"date": (date(2026, 1, 1) + timedelta(days=day)).isoformat(), "tz": HANOI,
            "segments": [[start, middle, "deep"], [middle, middle + light * HOUR, "light"]]}


def test_bedtimes_around_midnight_average_to_midnight():
    before, after = report.summarize(make_night(0, -0.5)), report.summarize(make_night(1, 0.5))
    assert report.clock((before["fell_asleep"] + after["fell_asleep"]) / 2) == "00:00"


def test_waking_up_after_noon_does_not_wrap_around():
    normal, slept_in = report.summarize(make_night(0, 5)), report.summarize(make_night(1, 7))
    assert report.clock(slept_in["woke_up"]) == "13:00"
    assert report.clock((normal["woke_up"] + slept_in["woke_up"]) / 2) == "12:00"


def test_duration():
    assert [report.duration(m) for m in (0, 59, 59.6, 125)] == ["0m", "59m", "1h00", "2h05"]


def test_report_compares_with_the_weeks_before():
    nights = [make_night(d) for d in range(28)] + [make_night(d, bedtime=2, light=3) for d in range(28, 35)]
    text = report.build_report(nights)
    assert "| asleep | 4h00 | 6h00 | -2h00 |" in text
    assert "| fell asleep | 02:00 | 00:00 | +2h00 |" in text
    assert "- asleep is 2h00 down per night" in text
    assert "- you fell asleep 2h00 later than usual" in text
    assert "asleep by 00:00: 6h00 a night. later than that: 4h00" in text


def test_boring_weeks_stay_boring():
    assert "nothing moved" in report.build_report([make_night(d) for d in range(35)])


def test_not_enough_nights_to_compare():
    assert "only 3 nights so far" in report.build_report([make_night(d) for d in range(3)])
    assert "no nights" in report.build_report([])


class FakeNotion:
    def __init__(self):
        self.columns = {"Name": {"type": "title"}, "deep": {"type": "number"}}
        self.pages = {}

    def call(self, method, path, body, token):
        if method == "GET":
            return {"properties": dict(self.columns)}
        if path.endswith("/query"):
            day = body["filter"]["date"]["equals"]
            return {"results": [{"id": day}] if day in self.pages else []}
        if path.startswith("/databases/"):
            assert not set(body["properties"]) & set(self.columns)
            self.columns.update(body["properties"])
        else:
            self.pages[body["properties"]["date"]["date"]["start"]] = body["properties"]


def test_notion_gets_one_row_per_night(monkeypatch):
    fake = FakeNotion()
    monkeypatch.setattr(notion, "call", fake.call)
    title = notion.add_columns("db", "token")
    assert title == "Name"
    assert notion.save_night(make_night(0), "db", title, "token") == "added"
    assert notion.save_night(make_night(0, deep=2), "db", title, "token") == "updated"
    assert len(fake.pages) == 1
    page = fake.pages["2026-01-01"]
    assert page["deep"] == {"number": 120}
    assert set(page) == set(fake.columns)
