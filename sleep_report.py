"""what do all those minutes actually say? last 7 nights vs the 28 before that

no ai, no score, just averages you can check by hand.
"""
import argparse
from datetime import datetime
from pathlib import Path
from statistics import mean, median, stdev

import huawei_sleep as hs

RECENT = 7
USUAL = 28
MIN_USUAL = 7  # less than a week to compare with is just vibes

MINUTES = ["asleep", "deep", "rem", "light", "awake"]
CLOCKS = {"fell_asleep": "fell asleep", "woke_up": "woke up"}


def minutes_after_noon(timestamp, tz):
    # noon to noon, so 23:50 and 00:10 are 20 minutes apart and not a whole day
    local = datetime.fromtimestamp(timestamp, tz)
    return (local.hour * 60 + local.minute - 12 * 60) % (24 * 60)


def summarize(night):
    """one night -> one flat row"""
    row = hs.stage_minutes(night)
    row["asleep"] = row["deep"] + row["light"] + row["rem"]
    row["date"] = night["date"]
    start, end = night["segments"][0][0], night["segments"][-1][1]
    row["fell_asleep"] = minutes_after_noon(start, night["tz"])
    # count from when you fell asleep. waking up at 12:30 would wrap around to 0:30 otherwise.
    row["woke_up"] = row["fell_asleep"] + round((end - start) / 60)
    return row


def duration(minutes):
    hours, minutes = divmod(round(minutes), 60)
    return f"{hours}h{minutes:02d}" if hours else f"{minutes}m"


def clock(after_noon):
    hours, minutes = divmod((round(after_noon) + 12 * 60) % (24 * 60), 60)
    return f"{hours:02d}:{minutes:02d}"


def change(now, before):
    diff = round(now) - round(before)
    return "same" if diff == 0 else ("+" if diff > 0 else "-") + duration(abs(diff))


def stands_out(recent, usual):
    """only things that moved more than they normally do from one night to the next"""
    notes = []
    for column in MINUTES + list(CLOCKS):
        before = [row[column] for row in usual]
        diff = mean(row[column] for row in recent) - mean(before)
        if abs(diff) > stdev(before) and abs(diff) >= 10:
            if column in CLOCKS:
                notes.append(f"you {CLOCKS[column]} {duration(abs(diff))} {'later' if diff > 0 else 'earlier'} than usual")
            else:
                notes.append(f"{column} is {duration(abs(diff))} {'up' if diff > 0 else 'down'} per night")
    return notes


def late_vs_early(rows):
    """does going to bed late cost you sleep, or do you just wake up later?"""
    middle = median(row["fell_asleep"] for row in rows)
    early = [row["asleep"] for row in rows if row["fell_asleep"] <= middle]
    late = [row["asleep"] for row in rows if row["fell_asleep"] > middle]
    if not late:
        return None
    return (f"asleep by {clock(middle)}: {duration(mean(early))} a night. "
            f"later than that: {duration(mean(late))}")


def build_report(nights):
    rows = [summarize(night) for night in nights]
    recent, usual = rows[-RECENT:], rows[-RECENT - USUAL:-RECENT]
    if not recent:
        return "no nights to look at\n"

    lines = [f"# sleep, {recent[0]['date']} to {recent[-1]['date']}", ""]
    if len(usual) < MIN_USUAL:
        lines += [f"only {len(rows)} nights so far, need {RECENT + MIN_USUAL} to compare. here's the average:", "",
                  "| | last nights |", "|---|---|"]
        lines += [f"| {column} | {duration(mean(r[column] for r in recent))} |" for column in MINUTES]
        return "\n".join(lines) + "\n"

    lines += [f"| | last {len(recent)} nights | {len(usual)} before | change |", "|---|---|---|---|"]
    for column in MINUTES:
        now, before = mean(r[column] for r in recent), mean(r[column] for r in usual)
        lines.append(f"| {column} | {duration(now)} | {duration(before)} | {change(now, before)} |")
    for column, name in CLOCKS.items():
        now, before = mean(r[column] for r in recent), mean(r[column] for r in usual)
        lines.append(f"| {name} | {clock(now)} | {clock(before)} | {change(now, before)} |")

    notes = stands_out(recent, usual) or ["nothing moved more than it normally does"]
    lines += ["", "## what stands out", ""] + [f"- {note}" for note in notes]
    late = late_vs_early(recent + usual)
    if late:
        lines += ["", "## does going to bed late cost you sleep?", "", late]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Compare your last 7 nights with the 28 before.")
    parser.add_argument("backup", nargs="?", type=Path, default=hs.FINDER_BACKUPS)
    parser.add_argument("-o", "--output", type=Path, help="also save it as markdown")
    args = parser.parse_args()

    report = build_report(hs.load_nights(args.backup))
    print(report)
    if args.output:
        args.output.write_text(report)


if __name__ == "__main__":
    main()
