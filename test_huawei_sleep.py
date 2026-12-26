import csv
import io
import plistlib
import sqlite3

import pytest

import huawei_sleep as hs

FELL_ASLEEP = 1767193200  # 2025-12-31 22:00 in UTC+7
FILE_ID = "ab12cd"


def make_backup(folder, minutes, totals=(3, 2, 2, 1), offset="+0700"):
    """A tiny fake backup. minutes = the stage code of each minute of the night."""
    (folder / FILE_ID[:2]).mkdir(parents=True)
    (folder / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": False}))
    manifest = sqlite3.connect(folder / "Manifest.db")
    manifest.execute("CREATE TABLE Files (fileID, domain, relativePath)")
    manifest.execute("INSERT INTO Files VALUES (?, ?, ?)", (FILE_ID, hs.DOMAIN, hs.DB_FILE))
    manifest.commit()
    manifest.close()

    db = sqlite3.connect(folder / FILE_ID[:2] / FILE_ID)
    day_columns = ("TimeStamp, FallAsleepTime, WakeUpTime, TimeZone, "
                   "DeepSleepTime, LightSleepTime, SleepDreamTime, AwakeSleepTime")
    for user in ("111", "222"):  # 111 is an old account with no data
        db.execute(f"CREATE TABLE m_14_FineSleepDayMergeTable_{user} ({day_columns})")
        db.execute(f"CREATE TABLE m_14_FineSleepMergeTable_{user} (TimeStamp, EndTime, SportType)")
    db.execute("INSERT INTO m_14_FineSleepDayMergeTable_222 VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (20260101, FELL_ASLEEP, FELL_ASLEEP + len(minutes) * 60, offset, *totals))
    for i, kind in enumerate(minutes):
        start = FELL_ASLEEP + i * 60
        db.execute("INSERT INTO m_14_FineSleepMergeTable_222 VALUES (?, ?, ?)", (start, start + 60, kind))
    db.commit()
    return db


@pytest.fixture
def night(tmp_path):
    db = make_backup(tmp_path, [3, 3, 5, 5, 5, 1, 4, 4])
    yield hs.read_nights(db)[0]
    db.close()


def test_minutes_become_segments(night):
    assert night["date"] == "2026-01-01"
    assert [(end - start, stage) for start, end, stage in night["segments"]] == [
        (120, "light"), (180, "deep"), (60, "awake"), (120, "rem")]


def test_matches_huawei_totals(night):
    assert hs.matches_huawei(night)
    night["huawei_totals"]["deep"] = 99
    assert not hs.matches_huawei(night)


def test_csv_uses_the_time_zone_of_that_night(night):
    out = io.StringIO()
    hs.write_csv([night], out)
    rows = list(csv.DictReader(io.StringIO(out.getvalue())))
    assert rows[0] == {"date": "2026-01-01", "start": "2025-12-31T22:00:00+07:00",
                       "end": "2025-12-31T22:02:00+07:00", "stage": "light", "minutes": "2"}


def test_duplicates_and_unknown_codes_are_skipped():
    rows = [(0, 60, 5), (0, 60, 5), (60, 120, 2), (120, 180, 5)]
    assert hs.merge_minutes(rows) == [[0, 60, "deep"], [120, 180, "deep"]]


@pytest.mark.parametrize("text, hours", [("+0700", 7), ("-0330", -3.5), ("", 0), (None, 0)])
def test_offsets(text, hours):
    assert hs.parse_offset(text).utcoffset(None).total_seconds() == hours * 3600


def test_command_line(tmp_path, monkeypatch, capsys):
    make_backup(tmp_path / "phone", [3, 3, 5, 5, 5, 1, 4, 4]).close()
    out = tmp_path / "sleep.csv"
    monkeypatch.setattr("sys.argv", ["huawei_sleep.py", str(tmp_path), "-o", str(out)])
    hs.main()
    assert len(out.read_text().splitlines()) == 5
    monkeypatch.setattr("sys.argv", ["huawei_sleep.py", str(tmp_path), "--check"])
    hs.main()
    assert "1 of 1 nights match" in capsys.readouterr().out


def test_night_with_totals_only(tmp_path):
    db = make_backup(tmp_path, [])
    db.execute("UPDATE m_14_FineSleepDayMergeTable_222 SET WakeUpTime = FallAsleepTime + 3600")
    assert hs.read_nights(db)[0]["segments"] == []
    db.close()


def test_no_backup(tmp_path):
    with pytest.raises(SystemExit, match="No iPhone backup"):
        hs.latest_backup(tmp_path)
