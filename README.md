# huawei-sleep-export

Get deep, light, REM and awake times out of Huawei Health on iPhone, as a CSV.

Huawei Health only gives Apple Health your total sleep time. The stages stay inside the app. They are also in every iPhone backup you make, in a plain SQLite file, so this script reads them from there. Nothing leaves your computer.

## Use it

You need Python 3.9+ and a backup of your iPhone made with Finder.

```sh
git clone https://github.com/d4cky/huawei-sleep-export
cd huawei-sleep-export
python3 huawei_sleep.py
```

It picks the newest backup and writes `sleep.csv`:

```
date,start,end,stage,minutes
2026-01-01,2025-12-31T22:00:00+07:00,2025-12-31T22:02:00+07:00,light,2
2026-01-01,2025-12-31T22:02:00+07:00,2025-12-31T22:05:00+07:00,deep,3
```

`date` is the day you woke up, the same as in the app.

Backup somewhere else? Pass the folder: `python3 huawei_sleep.py /path/to/backup`

If macOS says no, give your terminal Full Disk Access in System Settings > Privacy & Security.

Encrypted backups also need `pip install iphone_backup_decrypt`. The script asks for the backup password and does not save it.

## Is it right?

Huawei also stores its own total per stage for each night. `--check` adds up the minutes and compares:

```sh
python3 huawei_sleep.py --check
```

On my data (Huawei Band 7) all 141 nights match to the minute. Another 64 nights only have totals in the database, with no minute rows, so those are skipped.

## Where the data is

`wear_14.db`, in the `AppDomain-com.huawei.global.health` domain of the backup. Table names end with your Huawei account id.

| Table | What is in it |
|---|---|
| `m_14_FineSleepMergeTable_<id>` | one row per minute, `SportType` is the stage |
| `m_14_FineSleepDayMergeTable_<id>` | one row per night, with totals and the time zone |

Stage codes: 1 awake, 3 light, 4 REM, 5 deep.

## Not tested yet

- Any device other than a Band 7
- Encrypted backups
- Windows backups

If you try one of these, please open an issue and paste the `--check` output. Do not attach your database, it has your health data in it.

## Tests

```sh
pip install pytest
pytest
```

The tests build a small fake backup, so there is no real health data in this repo.
