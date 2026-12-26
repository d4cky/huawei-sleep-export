"""put your nights in a notion database, one row per night

run it as often as you want, it updates the row instead of adding a second one.
needs NOTION_TOKEN and NOTION_DATABASE, the readme says where to get them.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import huawei_sleep as hs
from sleep_report import MINUTES, clock, summarize

API = "https://api.notion.com/v1"
TEXTS = ["fell asleep", "woke up"]


def call(method, path, body, token):
    request = urllib.request.Request(API + path, method=method, data=body and json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28",
    })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # notion's own message is way more useful than "http error 400"
        sys.exit(f"Notion said no ({error.code}): {error.read().decode()}")


def add_columns(database, token):
    """add only the columns that are missing. returns the title column's name"""
    existing = call("GET", f"/databases/{database}", None, token)["properties"]
    wanted = {"date": {"date": {}}}
    wanted.update({name: {"number": {}} for name in MINUTES})
    wanted.update({name: {"rich_text": {}} for name in TEXTS})
    # never send one that's already there, notion would change its type and eat what's in it
    missing = {name: column for name, column in wanted.items() if name not in existing}
    if missing:
        call("PATCH", f"/databases/{database}", {"properties": missing}, token)
    return next(name for name, column in existing.items() if column["type"] == "title")


def to_properties(night, title):
    row = summarize(night)
    properties = {
        title: {"title": [{"text": {"content": row["date"]}}]},
        "date": {"date": {"start": row["date"]}},
        "fell asleep": {"rich_text": [{"text": {"content": clock(row["fell_asleep"])}}]},
        "woke up": {"rich_text": [{"text": {"content": clock(row["woke_up"])}}]},
    }
    properties.update({name: {"number": row[name]} for name in MINUTES})
    return properties


def save_night(night, database, title, token):
    found = call("POST", f"/databases/{database}/query",
                 {"filter": {"property": "date", "date": {"equals": night["date"]}}, "page_size": 1}, token)
    properties = to_properties(night, title)
    if found["results"]:
        call("PATCH", f"/pages/{found['results'][0]['id']}", {"properties": properties}, token)
        return "updated"
    call("POST", "/pages", {"parent": {"database_id": database}, "properties": properties}, token)
    return "added"


def main():
    parser = argparse.ArgumentParser(description="Push your nights to a Notion database.")
    parser.add_argument("backup", nargs="?", type=Path, default=hs.FINDER_BACKUPS)
    parser.add_argument("--nights", type=int, default=7, help="how many of the newest nights (default: 7)")
    parser.add_argument("--all", action="store_true", help="every night you have, takes a few minutes")
    args = parser.parse_args()

    token, database = os.environ.get("NOTION_TOKEN"), os.environ.get("NOTION_DATABASE")
    if not token or not database:
        sys.exit("Set NOTION_TOKEN and NOTION_DATABASE first.")

    nights = hs.load_nights(args.backup)
    if not args.all:
        nights = nights[-args.nights:]
    title = add_columns(database, token)
    for night in nights:
        print(night["date"], save_night(night, database, title, token))


if __name__ == "__main__":
    main()
