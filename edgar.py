"""Check SEC EDGAR for new earnings releases (Form 8-K, Item 2.02) from the parents in banks.json.

Writes data/edgar.json when the list of releases changes. It keeps every release back to the
Q4 2021 results, reading the older pages of each parent's EDGAR filing history, and includes a
parent's former CIK (listed as `former_ciks` in banks.json) for quarters before it changed.

A release covers the quarter that ended 10 to 75 days before it was filed. The page links each
quarter to the earliest release that covers it, and shows a banner for releases that cover a
quarter the FDIC data does not have yet.

The SEC asks automated clients to identify themselves. Set SEC_USER_AGENT to a name and contact
address, for example "Example Research admin@example.com". See
https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import sleep
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "edgar.json"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{:010d}.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{}/{}/{}"
PAGE = "https://data.sec.gov/submissions/{}"
FIRST_FILED = "2022-01-10"  # 10 days after Q4 2021, the first quarter in the monitor
WINDOW = (10, 75)           # days from quarter end to filing for a release to cover that quarter


def quarter_end(day):
    """The last calendar-quarter end on or before `day`."""
    month = (day.month - 1) // 3 * 3
    if month == 0:
        return date(day.year - 1, 12, 31)
    return date(day.year, month + 1, 1) - timedelta(days=1)


def release_quarter(filed):
    """Quarter (YYYYMMDD) that a release filed on `filed` covers, or None outside the window."""
    day = date.fromisoformat(filed)
    end = quarter_end(day - timedelta(days=1))
    for _ in range(2):
        if WINDOW[0] <= (day - end).days <= WINDOW[1]:
            return end.strftime("%Y%m%d")
        end = quarter_end(end - timedelta(days=1))
    return None


def earnings_filings(submissions, bank, since, cik=None, until=None):
    """8-K filings that report Item 2.02 (results of operations), filed on or after `since`.

    `submissions` is an EDGAR submissions file or one of its older pages. `cik` names the filer
    when it is a former CIK; releases for quarters on or after `until` are then left out."""
    recent = submissions.get("filings", {}).get("recent", submissions)
    cik = cik or bank["cik"]
    columns = ("form", "items", "filingDate", "reportDate", "accessionNumber", "primaryDocument")
    rows = zip(*(recent.get(c, []) for c in columns))
    out = []
    for form, items, filed, report, accession, document in rows:
        listed = {i.strip() for i in str(items or "").split(",")}
        if form not in ("8-K", "8-K/A") or "2.02" not in listed or filed < since:
            continue
        quarter = release_quarter(filed)
        if until and (quarter is None or quarter >= until.replace("-", "")):
            continue
        out.append({
            "cik": cik, "ticker": bank["ticker"], "parent": bank["parent"],
            "form": form, "filed": filed, "report_date": report or "", "quarter": quarter,
            "items": sorted(i for i in listed if i),
            "url": ARCHIVE.format(cik, accession.replace("-", ""), document),
        })
    return out


def fetch(url, agent):
    request = Request(url, headers={"User-Agent": agent, "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def history(cik, agent, since):
    """The submissions file and any older pages that reach back to `since`."""
    first = fetch(SUBMISSIONS.format(cik), agent)
    pages = [first]
    for older in first.get("filings", {}).get("files", []):
        if older.get("filingTo", "9999") >= since:
            sleep(0.25)
            pages.append(fetch(PAGE.format(older["name"]), agent))
    return pages


def main():
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in agent:
        sys.exit("Set SEC_USER_AGENT to a name and contact email, as the SEC requires.")
    banks = json.loads((ROOT / "banks.json").read_text(encoding="utf-8"))
    filings = []
    for bank in banks:
        filers = [(bank["cik"], None)] + [(f["cik"], f["until"]) for f in bank.get("former_ciks", [])]
        for cik, until in filers:
            for page in history(cik, agent, FIRST_FILED):
                filings += earnings_filings(page, bank, FIRST_FILED, cik, until)
            sleep(0.25)  # stays well under the SEC limit of 10 requests a second
    filings = list({f["url"]: f for f in filings}.values())
    filings.sort(key=lambda f: (f["filed"], f["ticker"], f["url"]), reverse=True)
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if previous.get("filings") == filings:
        print("No new earnings releases.")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"checked": datetime.now(timezone.utc).date().isoformat(),
                               "filings": filings}, indent=2) + "\n", encoding="utf-8")
    print(len(filings), "earnings releases saved to", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
