"""pull your sleep stages out of huawei health, no band hacking needed

the app keeps every minute of your sleep in a sqlite file, and that file is
sitting in your iphone backup. so just read it from there.
"""
import argparse
import csv
import getpass
import plistlib
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

FINDER_BACKUPS = Path.home() / "Library/Application Support/MobileSync/Backup"
DOMAIN = "AppDomain-com.huawei.global.health"
DB_FILE = "Documents/wear_14.db"

# there's also 2 (naps i think) and 22107 (no clue lol)
# totals match without them so whatever, skip
STAGES = {1: "awake", 3: "light", 4: "rem", 5: "deep"}


def latest_backup(folder):
    if (folder / "Manifest.plist").exists():
        return folder
    backups = [p.parent for p in folder.glob("*/Manifest.plist")]
    if not backups:
        sys.exit(f"No iPhone backup in {folder}")
    return max(backups, key=lambda p: (p / "Manifest.plist").stat().st_mtime)


def copy_sleep_db(backup, target):
    with open(backup / "Manifest.plist", "rb") as f:
        encrypted = plistlib.load(f).get("IsEncrypted", False)

    if encrypted:
        try:
            from iphone_backup_decrypt import EncryptedBackup
        except ImportError:
            sys.exit("This backup is encrypted. Run: pip install iphone_backup_decrypt")
        password = getpass.getpass("Backup password: ")
        EncryptedBackup(backup_directory=str(backup), passphrase=password).extract_file(
            relative_path=DB_FILE, domain_like=DOMAIN, output_filename=str(target))
        return

    manifest = sqlite3.connect(f"file:{backup / 'Manifest.db'}?mode=ro&immutable=1", uri=True)
    row = manifest.execute("SELECT fileID FROM Files WHERE domain = ? AND relativePath = ?",
                           (DOMAIN, DB_FILE)).fetchone()
    manifest.close()
    if not row:
        sys.exit("Huawei Health is not in this backup. Is the app installed on that iPhone?")
    shutil.copy(backup / row[0][:2] / row[0], target)


def find_user(db):
    # table names end with your account id. there can be empty ones too, so grab the one with data
    prefix = "m_14_FineSleepDayMergeTable_"
    tables = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    for (name,) in tables:
        if name.startswith(prefix) and db.execute(f'SELECT 1 FROM "{name}" LIMIT 1').fetchone():
            return name[len(prefix):]
    sys.exit("No sleep data found. Open Huawei Health, let it sync, then back up again.")


def parse_offset(text):
    # "+0700" -> utc+7
    try:
        minutes = int(text[1:3]) * 60 + int(text[3:5])
    except (TypeError, ValueError):
        return timezone.utc
    return timezone(timedelta(minutes=-minutes if text[0] == "-" else minutes))


def read_nights(db):
    user = find_user(db)
    rows = db.execute(f'''
        SELECT TimeStamp, FallAsleepTime, WakeUpTime, TimeZone,
               DeepSleepTime, LightSleepTime, SleepDreamTime, AwakeSleepTime
        FROM "m_14_FineSleepDayMergeTable_{user}"
        WHERE FallAsleepTime > 0 AND WakeUpTime > FallAsleepTime
        ORDER BY TimeStamp''').fetchall()

    nights = []
    for day, asleep, awake, offset, *totals in rows:
        minutes = db.execute(f'''
            SELECT TimeStamp, EndTime, SportType FROM "m_14_FineSleepMergeTable_{user}"
            WHERE TimeStamp >= ? AND EndTime <= ? ORDER BY TimeStamp''', (asleep, awake))
        day = str(day)
        nights.append({
            "date": f"{day[:4]}-{day[4:6]}-{day[6:8]}",  # day you woke up, not the day you fell asleep
            "tz": parse_offset(offset),
            "segments": merge_minutes(minutes),
            "huawei_totals": dict(zip(["deep", "light", "rem", "awake"], totals)),
        })
    return nights


def merge_minutes(rows):
    """3 3 3 5 5 -> light 3 min, deep 2 min"""
    segments = []
    last_start = None
    for start, end, kind in rows:
        stage = STAGES.get(kind)
        # some minutes are saved twice, don't count them twice
        if stage is None or end <= start or start == last_start:
            continue
        last_start = start
        if segments and segments[-1][2] == stage and segments[-1][1] == start:
            segments[-1][1] = end
        else:
            segments.append([start, end, stage])
    return segments


def stage_minutes(night):
    totals = dict.fromkeys(STAGES.values(), 0)
    for start, end, stage in night["segments"]:
        totals[stage] += (end - start) / 60
    return {stage: round(minutes) for stage, minutes in totals.items()}


def matches_huawei(night):
    ours = stage_minutes(night)
    return all(ours[stage] == (total or 0) for stage, total in night["huawei_totals"].items())


def load_nights(folder=FINDER_BACKUPS):
    try:
        backup = latest_backup(folder)
    except PermissionError:
        sys.exit("macOS blocked the backup folder. Give your terminal Full Disk Access and try again.")

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "wear_14.db"
        copy_sleep_db(backup, db_path)
        db = sqlite3.connect(db_path)
        all_nights = read_nights(db)
        db.close()

    nights = [n for n in all_nights if n["segments"]]
    if len(nights) < len(all_nights):
        print(f"{len(all_nights) - len(nights)} nights skipped, Huawei only kept their totals")
    return nights


def write_csv(nights, out):
    writer = csv.writer(out)
    writer.writerow(["date", "start", "end", "stage", "minutes"])
    for night in nights:
        for start, end, stage in night["segments"]:
            writer.writerow([
                night["date"],
                datetime.fromtimestamp(start, night["tz"]).isoformat(),
                datetime.fromtimestamp(end, night["tz"]).isoformat(),
                stage,
                round((end - start) / 60),
            ])


def main():
    parser = argparse.ArgumentParser(description="Export Huawei Health sleep stages from an iPhone backup.")
    parser.add_argument("backup", nargs="?", type=Path, default=FINDER_BACKUPS,
                        help="backup folder (default: the newest Finder backup)")
    parser.add_argument("-o", "--output", type=Path, default=Path("sleep.csv"))
    parser.add_argument("--check", action="store_true",
                        help="compare with the nightly totals Huawei stores, write nothing")
    args = parser.parse_args()

    nights = load_nights(args.backup)

    if args.check:
        wrong = [n["date"] for n in nights if not matches_huawei(n)]
        print(f"{len(nights) - len(wrong)} of {len(nights)} nights match Huawei's own totals")
        if wrong:
            print("different:", ", ".join(wrong))
        return

    with open(args.output, "w", newline="") as f:
        write_csv(nights, f)
    print(f"{len(nights)} nights written to {args.output}")


if __name__ == "__main__":
    main()
