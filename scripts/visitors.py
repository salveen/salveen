import argparse
import datetime
import json
import os
import sys
import urllib.request

import cards

GRAPHQL_URL = "https://api.cloudflare.com/client/v4/graphql"
EXACT_DAYS = 7

DAY_FIELD = """
  d{key}: rumPageloadEventsAdaptiveGroups(
    limit: 1000
    filter: {{ datetime_geq: "{since}", datetime_lt: "{until}" }}
  ) {{
    count
    sum {{ visits }}
    avg {{ sampleInterval }}
    dimensions {{ requestHost }}
  }}
"""


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def day_start(day):
    return datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.timezone.utc)


def days_to_refresh(today, since_date):
    first = today - datetime.timedelta(days=EXACT_DAYS)
    if first < since_date:
        first = since_date
    days = []
    day = first
    while day <= today:
        days.append(day)
        day += datetime.timedelta(days=1)
    return days


def build_query(days, now):
    fields = []
    for day in days:
        until = day_start(day) + datetime.timedelta(days=1)
        if until > now:
            until = now
        fields.append(DAY_FIELD.format(key=day.strftime("%Y%m%d"), since=iso(day_start(day)), until=iso(until)))
    return "query ($account: String!) { viewer { accounts(filter: { accountTag: $account }) {" + "".join(fields) + "} } }"


def fetch_days(token, account_id, days, now):
    body = json.dumps({"query": build_query(days, now), "variables": {"account": account_id}}).encode()
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError("Cloudflare API error: " + json.dumps(payload["errors"]))
    accounts = payload["data"]["viewer"]["accounts"]
    if not accounts:
        raise RuntimeError("Cloudflare API returned no account; check CF_ACCOUNT_ID")
    groups_by_day = {}
    for day in days:
        groups_by_day[day.isoformat()] = accounts[0]["d" + day.strftime("%Y%m%d")]
    return groups_by_day


def host_belongs_to(host, domain):
    return host == domain or host.endswith("." + domain)


def totals_by_site(groups, sites):
    totals = {}
    for site in sites:
        totals[site["key"]] = {"visits": 0, "page_views": 0}
    for group in groups:
        host = group["dimensions"]["requestHost"].lower()
        for site in sites:
            if host_belongs_to(host, site["domain"]):
                totals[site["key"]]["visits"] += group["sum"]["visits"]
                totals[site["key"]]["page_views"] += group["count"]
                break
    return totals


def is_sampled(groups):
    for group in groups:
        if group.get("avg", {}).get("sampleInterval", 1) > 1:
            return True
    return False


def update_ledger(ledger, groups_by_day, sites):
    updated = dict(ledger)
    for day, groups in groups_by_day.items():
        if day in updated and is_sampled(groups):
            continue
        updated[day] = totals_by_site(groups, sites)
    ordered = {}
    for day in sorted(updated):
        ordered[day] = updated[day]
    return ordered


def window_totals(ledger, sites, today, window_days):
    oldest = today - datetime.timedelta(days=window_days - 1)
    totals = {}
    for site in sites:
        totals[site["key"]] = {"visits": 0, "page_views": 0}
    for day, numbers in ledger.items():
        if datetime.date.fromisoformat(day) < oldest:
            continue
        for site in sites:
            day_numbers = numbers.get(site["key"])
            if day_numbers:
                totals[site["key"]]["visits"] += day_numbers["visits"]
                totals[site["key"]]["page_views"] += day_numbers["page_views"]
    return totals


def build_outputs(ledger, config, now):
    today = now.date()
    since_date = datetime.date.fromisoformat(config["since"])
    totals = window_totals(ledger, config["sites"], today, config["window_days"])
    files = {}
    stats = {"updated_at": iso(now), "window_days": config["window_days"], "since": config["since"], "sites": {}}
    for site in config["sites"]:
        key = site["key"]
        series = cards.daily_series(ledger, key, today, config["window_days"], since_date)
        for theme in cards.THEMES:
            files["%s-%s.svg" % (key, theme)] = cards.render_card(site, totals[key], series, theme, now)
        stats["sites"][key] = {"domain": site["domain"], "visits": totals[key]["visits"], "page_views": totals[key]["page_views"]}
    files["stats.json"] = stats
    files["daily.json"] = ledger
    return files


def load_json(path, default):
    if not path or not os.path.exists(path):
        return default
    with open(path) as handle:
        text = handle.read().strip()
    if not text:
        return default
    return json.loads(text)


def main():
    parser = argparse.ArgumentParser(description="Write light and dark SVG traffic cards per site from Cloudflare Web Analytics visits.")
    parser.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "sites.json"))
    parser.add_argument("--ledger", help="daily.json from the previous run")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    token = os.environ.get("CF_API_TOKEN", "").strip()
    account_id = os.environ.get("CF_ACCOUNT_ID", "").strip()
    if not token or not account_id:
        sys.exit("CF_API_TOKEN and CF_ACCOUNT_ID must be set")

    config = load_json(args.config, None)
    ledger = load_json(args.ledger, {})

    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    today = now.date()
    since_date = datetime.date.fromisoformat(config["since"])
    days = days_to_refresh(today, since_date)
    groups_by_day = fetch_days(token, account_id, days, now)
    ledger = update_ledger(ledger, groups_by_day, config["sites"])
    files = build_outputs(ledger, config, now)

    os.makedirs(args.out, exist_ok=True)
    for name, content in files.items():
        with open(os.path.join(args.out, name), "w") as handle:
            if name.endswith(".svg"):
                handle.write(content)
            else:
                json.dump(content, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
    for key, numbers in files["stats.json"]["sites"].items():
        print("%s: %d visits, %d page views" % (key, numbers["visits"], numbers["page_views"]))


if __name__ == "__main__":
    main()
