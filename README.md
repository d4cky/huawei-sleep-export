# huawei-sleep-export

whoop is cool. paying a subscription so a band can tell me how i slept, not so much.

and i already had a huawei band 7 on my wrist. it tracks deep, light and rem just fine, i just had no way to get it out minute by minute when i started. buying a new gadget to replace one that already works felt dumb. so i did the nerdy thing and went digging instead.

turns out it's all in a normal iphone backup, every single minute. so this pulls it out, tells you what changed, and puts it in your notion if you want. runs on your own mac, and nothing leaves it unless you turn notion on.

![one night of sleep stages, fake data](night.svg)

## run it

you need python 3.9+ and an iphone backup made with finder.

```sh
git clone https://github.com/d4cky/huawei-sleep-export
cd huawei-sleep-export
python3 huawei_sleep.py
```

it finds your newest backup and spits out `sleep.csv`:

```
date,start,end,stage,minutes
2026-01-01,2025-12-31T22:00:00+07:00,2025-12-31T22:02:00+07:00,light,2
2026-01-01,2025-12-31T22:02:00+07:00,2025-12-31T22:05:00+07:00,deep,3
```

`date` is the day you woke up, same as in the app.

- backup lives somewhere else? `python3 huawei_sleep.py /path/to/backup`
- macos says no? give your terminal full disk access (system settings > privacy & security)
- encrypted backup? `pip install iphone_backup_decrypt`, it will ask for your password and not save it

## ok but what does it say

minutes in a csv are cool for about five seconds. so:

```sh
python3 sleep_report.py
```

last 7 nights vs the 28 before (made up numbers, not mine):

```
| | last 7 nights | 28 before | change |
|---|---|---|---|
| asleep | 4h00 | 6h00 | -2h00 |
| fell asleep | 02:00 | 00:00 | +2h00 |

## what stands out

- asleep is 2h00 down per night
- you fell asleep 2h00 later than usual
```

it only calls something out if it moved more than it normally does from night to night. it also checks if going to bed late actually costs you sleep. no ai, no score, just averages. not a doctor either.

`-o report.md` saves it.

## put it in notion

1. make an integration at [notion.so/my-integrations](https://www.notion.so/my-integrations) and copy its token
2. make an empty database, open its `...` menu > connections, add the integration
3. the database id is the long code in its link, before the `?`

```sh
export NOTION_TOKEN=...
export NOTION_DATABASE=...
python3 sleep_to_notion.py
```

one row per night, newest 7 by default, `--all` for everything. it adds the columns it needs. run it again and it updates the same rows, no doubles.

your token stays in your terminal. don't commit it.

## is it legit tho

huawei keeps its own totals for each night, so you can check my math:

```sh
python3 huawei_sleep.py --check
```

on my data it's 141 out of 141 nights, same to the minute. another 64 nights only have totals and no minutes, so those get skipped.

## wait, doesn't it sync now?

kinda, yeah. in december 2026 sleep stages from huawei health started showing up in my apple health. so check there first (health > sleep > show all data). if your nights are there with stages, you might not need this.

still useful if:

- you want the old nights that never made it to apple health
- you want the report, or your nights in notion
- you want one plain csv, not apple's giant xml export
- you want to check huawei's numbers yourself

## why bother

- **it's your sleep.** you wore the band all night, you should get to keep the numbers
- **old gadgets are fine.** a band from 2022 doesn't belong in a drawer just because getting the data out is annoying
- **no subscription, no account, no cloud** (unless you want notion). three small python files, zero packages to install

got a huawei band and an iphone? try it and tell me if `--check` matches. even "it broke" helps, that's how it gets to work on more than just my band.

## how it works

```mermaid
flowchart LR
    band[huawei band] -->|bluetooth| app[huawei health on iphone]
    app -->|normal iphone backup| mac[backup folder on your mac]
    mac -->|huawei_sleep.py| csv[sleep.csv]
    mac -->|sleep_report.py| report[what changed]
    mac -->|sleep_to_notion.py| notion[your notion]
```

1. you sleep. the band sends the night to huawei health, like it always does
2. your mac backs up your iphone, and the app's database comes along for the ride
3. the script opens the backup's index, finds `wear_14.db` and copies it to a temp folder. your backup never gets touched
4. it takes the minutes between falling asleep and waking up, and glues the same ones together. 38 rows of "deep" become one line
5. out comes the csv, in the time zone you slept in

at home i go one step further: my mac checks every hour from 9am to 1am if it's time for a new backup, then sends the new nights to my notion and my own gym app. the scheduling part isn't in this repo, it's still full of my own stuff.

## how i got here

**plan a: hack the band.** very cool plan. i was going to reverse engineer the bluetooth protocol. gadgetbridge already did a lot of that, but their docs say sleep stages only work on newer devices, and i needed an android phone to test. i don't have an android phone. so much for that.

**plan b: wait, the app already knows.** huawei health literally shows me the stages. so they have to be saved somewhere, right? made an iphone backup, dug through it, and there it was: `wear_14.db`. one row per minute. not even encrypted. no bluetooth needed.

**ok but what is a 4.** no labels, just numbers: 1, 3, 4, 5. so i added up the minutes for each number and held them against the nightly totals in another table. four nights, all exact. 4 is rem. that little check is now `--check`.

**then my mac ran out of space.** the first automatic backup wanted a second full copy of my phone, and there was no room for it. moved the finder backup into the same folder, and now it only copies what changed.

**the actual boss fight was running it every day.** two months in, 22 of 316 scheduled backups had worked. twenty two. one got stuck for 10 hours and blocked everything behind it. then i read the logs properly: in 37 of the 117 good runs the backup was already done, apple's tool just never quit. so now my script watches the status file and moves on once it says finished. still not perfect, wifi backups are moody.

**i also woke up in the past.** the first real run of the report had me sleeping longer than the time between falling asleep and waking up. waking up after noon wrapped the clock around. fixed, and there's a test for it now.

**no hrv.** the column exists, it's just zero. all 167 nights i checked. rip. whoop wins that one.

## where the data hides

`wear_14.db`, inside `AppDomain-com.huawei.global.health` in the backup. table names end with your huawei account id.

| table | what's in it |
|---|---|
| `m_14_FineSleepMergeTable_<id>` | one row per minute, `SportType` is the stage |
| `m_14_FineSleepDayMergeTable_<id>` | one row per night, totals + time zone |

1 = awake, 3 = light, 4 = rem, 5 = deep

## haven't tried yet

- any band or watch that isn't a band 7
- encrypted backups
- `sleep_to_notion.py` against the real notion. i tested it with a fake one, my own setup goes through a different script
- backups made on windows

got one of these? open an issue with your `--check` output. **don't upload your database**, it has your health data in it.

## tests

`pip install pytest && pytest`

they build a tiny fake backup, so none of my real sleep is in here.
