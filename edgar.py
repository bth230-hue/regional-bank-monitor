"""Check SEC EDGAR for new earnings releases (Form 8-K, Item 2.02) from the parents in banks.json.

Writes data/edgar.json when the list of releases changes. The page shows releases filed after
the end of the quarter that follows the latest FDIC quarter, because those cover a quarter the
FDIC data does not have yet.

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
LOOKBACK_DAYS = 200  # keeps the latest release per parent and anything newer


def earnings_filings(submissions, bank, since):
    """8-K filings that report Item 2.02 (results of operations), filed on or after `since`."""
    recent = submissions.get("filings", {}).get("recent", {})
    columns = ("form", "items", "filingDate", "reportDate", "accessionNumber", "primaryDocument")
    rows = zip(*(recent.get(c, []) for c in columns))
    out = []
    for form, items, filed, report, accession, document in rows:
        listed = {i.strip() for i in str(items or "").split(",")}
        if form not in ("8-K", "8-K/A") or "2.02" not in listed or filed < since:
            continue
        out.append({
            "cik": bank["cik"], "ticker": bank["ticker"], "parent": bank["parent"],
            "form": form, "filed": filed, "report_date": report or "",
            "url": ARCHIVE.format(bank["cik"], accession.replace("-", ""), document),
        })
    return out


def fetch(cik, agent):
    request = Request(SUBMISSIONS.format(cik), headers={"User-Agent": agent, "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def main():
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in agent:
        sys.exit("Set SEC_USER_AGENT to a name and contact email, as the SEC requires.")
    banks = json.loads((ROOT / "banks.json").read_text(encoding="utf-8"))
    since = (date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat()
    filings = []
    for bank in banks:
        filings += earnings_filings(fetch(bank["cik"], agent), bank, since)
        sleep(0.25)  # stays well under the SEC limit of 10 requests a second
    filings.sort(key=lambda f: (f["filed"], f["ticker"]), reverse=True)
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
