"""Rebuild the Regional Bank Monitor page from the saved FDIC response or fresh data."""
import argparse
import html
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import urlopen

import edgar

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "snapshot.json"
TARGET = ROOT / "site" / "index.html"
NOTES = ROOT / "notes.json"
EDGAR = ROOT / "data" / "edgar.json"
SITE = ROOT / "site.json"
PLACEHOLDER = "[paste your URL]"
BASE = "https://api.fdic.gov/banks/financials"

# Core fields. Every bank must report each of these every quarter, or the build stops.
CORE = ["ASSET", "DEP", "LNLSNET", "NIMYQ", "NCLNLSR", "EEFFQR", "LNLSDEPR",
        "DEPNIDOM", "DEPDOM", "LNLSGR"]
# Risk fields. Used when present. A missing or invalid value shows as a gap
# on the page instead of stopping the build.
RISK = ["DEPUNINS",                        # estimated uninsured domestic deposits
        "SCAA", "SCAF",                    # available-for-sale securities: amortized cost, fair value
        "SCHA", "SCHF",                    # held-to-maturity securities: amortized cost, fair value
        "RBCT1C", "RBCT1CER", "RBC",       # CET1 capital, CET1 ratio, total risk-based capital
        "LNRECONS", "LNREMULT", "LNRENROT",  # construction, multifamily, non-owner-occupied CRE
        "ROAQ",                            # quarterly return on assets, annualized
        "NTLNLSQR",                        # quarterly net charge-offs / loans, annualized
        "LNATRES", "NCLNLS",               # allowance for credit losses, noncurrent loans
        "EDEPDOMQ", "EDEPFORQ", "DEP2",    # quarterly deposit interest expense, average deposits
        "P9GTY", "NAGTY",                  # guaranteed portion of 90+ day past due and nonaccrual loans
        "P9GTYGNM", "NAGTYGNM"]            # rebooked GNMA loans, 90+ day past due and nonaccrual
FIELDS = ",".join(["CERT", "NAME", "NAMEHCR", "REPDTE", *CORE, *RISK, "ACTEVT"])
NUMBERS = CORE  # kept for backwards compatibility with earlier scripts

GROWTH = ["dep", "loan"]
KEYS = ["dep", "loan", "nim", "eff", "ncl", "cre", "ldr", "mix", "unins", "cet1", "aoci",
        "roa", "cod", "nco", "cov", "ncla", "cova"]
QUARTERS = ["0331", "0630", "0930", "1231"]
START = "20211231"
GAP = 2.0  # percentage points: deposit growth this far below peers two quarters running opens a review


def add_quarters(d, n):
    year, q = divmod(int(d[:4]) * 4 + QUARTERS.index(d[4:]) + n, 4)
    return str(year) + QUARTERS[q]


def query(banks, end):
    certs = " OR ".join("CERT:" + str(int(b["cert"])) for b in banks)
    params = {"filters": f"({certs}) AND REPDTE:[{START} TO {end}]", "fields": FIELDS,
              "sort_by": "REPDTE", "sort_order": "DESC", "limit": 1000, "format": "json"}
    return BASE + "?" + urlencode(params, safe=",", quote_via=quote)


def target_query(certs, end):
    """Deposit and loan history of acquired banks, for pro forma growth."""
    params = {"filters": f"({' OR '.join('CERT:' + str(c) for c in certs)}) AND REPDTE:[{START} TO {end}]",
              "fields": "CERT,NAME,REPDTE,DEP,LNLSNET", "sort_by": "REPDTE", "sort_order": "DESC",
              "limit": 1000, "format": "json"}
    return BASE + "?" + urlencode(params, safe=",", quote_via=quote)


def download(uri):
    for attempt in range(3):
        try:
            with urlopen(uri, timeout=35) as response:
                return json.load(response)
        except (URLError, TimeoutError) as error:
            if attempt == 2 or (isinstance(error, HTTPError) and error.code < 500 and error.code != 429):
                raise
            sleep(2 ** (attempt + 1))


def fetch(banks):
    today = datetime.now(timezone.utc).date()
    uri = query(banks, today.strftime("%Y%m%d"))
    raw = download(uri)
    raw["retrieved"] = today.isoformat()
    raw["source"] = uri
    certs = sorted({m["cert"] for b in banks for m in b.get("mergers", [])})
    if certs:
        turi = target_query(certs, today.strftime("%Y%m%d"))
        targets = download(turi)
        if len(targets["data"]) != targets["meta"]["total"]:
            raise ValueError("Truncated acquired-bank response.")
        raw["targets"] = {"source": turi, "data": targets["data"]}
    return raw


def number(r, key):
    """Return a usable non-negative number for an optional field, or None."""
    v = r.get(key)
    if type(v) not in (float, int) or not math.isfinite(v) or v < 0:
        return None
    return v


def signed(r, key):
    """Like number(), but keeps negatives (losses, net recoveries)."""
    v = r.get(key)
    return v if type(v) in (float, int) and math.isfinite(v) else None


def cost_of_deposits(r):
    """Quarterly deposit interest expense x 4 over the FDIC's two-point average of total deposits.
    Uses only quarterly fields. Foreign-office expense counts as zero only for banks
    without foreign deposits."""
    dom, avg = number(r, "EDEPDOMQ"), number(r, "DEP2")
    foreign = number(r, "EDEPFORQ")
    if foreign is None and r.get("DEP") == r.get("DEPDOM"):
        foreign = 0
    if dom is None or foreign is None or not avg:
        return None
    return 400 * (dom + foreign) / avg


def cre_balance(row):
    """Selected secured CRE loans only. Missing categories cannot be treated as zeros."""
    inputs = [number(row, k) for k in ("LNRECONS", "LNREMULT", "LNRENROT")]
    return None if None in inputs else sum(inputs)


def cre_context(row, three_years_ago):
    """Compare CRE loan balances 12 quarters apart, keeping capital separate."""
    balance = cre_balance(row)
    base = cre_balance(three_years_ago) if three_years_ago is not None else None
    capital = number(row, "RBC")
    growth = 100 * (balance - base) / base if balance is not None and base else None
    review = None
    if growth is not None and capital:
        review = balance >= 3 * capital and growth >= 50
    return {"growth36": growth, "review": review}


def level_metrics(r):
    """Ratios that need only one quarter of data. Risk metrics are None when inputs are missing."""
    v = dict(nim=r["NIMYQ"], ncl=r["NCLNLSR"], eff=r["EEFFQR"], ldr=r["LNLSDEPR"],
             mix=100 * r["DEPNIDOM"] / r["DEPDOM"])
    unins = number(r, "DEPUNINS")
    v["unins"] = 100 * unins / r["DEPDOM"] if unins is not None else None
    v["cet1"] = number(r, "RBCT1CER")
    afs_cost, afs_fair = number(r, "SCAA"), number(r, "SCAF")
    htm_cost, htm_fair = number(r, "SCHA"), number(r, "SCHF")
    if htm_cost == 0 and htm_fair is None:
        htm_fair = 0  # no held-to-maturity book, so no unrealized loss on it
    cet1_capital = number(r, "RBCT1C")
    if None in (afs_cost, afs_fair, htm_cost, htm_fair) or not cet1_capital:
        v["aoci"] = None
    else:
        v["aoci"] = 100 * ((afs_cost - afs_fair) + (htm_cost - htm_fair)) / cet1_capital
    cre = cre_balance(r)
    total_capital = number(r, "RBC")
    v["cre"] = None if cre is None or not total_capital else 100 * cre / total_capital
    v["roa"] = signed(r, "ROAQ")
    v["nco"] = signed(r, "NTLNLSQR")
    v["cod"] = cost_of_deposits(r)
    allowance, noncurrent = number(r, "LNATRES"), number(r, "NCLNLS")
    v["cov"] = 100 * allowance / noncurrent if allowance is not None and noncurrent else None
    guaranteed = guaranteed_noncurrent(r)
    adjusted = noncurrent - guaranteed if noncurrent is not None and guaranteed is not None else None
    if adjusted is not None and adjusted < 0:
        adjusted = None  # inconsistent inputs
    v["ncla"] = 100 * adjusted / r["LNLSGR"] if adjusted is not None and r.get("LNLSGR") else None
    v["cova"] = 100 * allowance / adjusted if allowance is not None and adjusted else None
    return v


def guaranteed_noncurrent(r):
    """U.S. government-guaranteed noncurrent loans: the guaranteed portion of 90+ day past due and
    nonaccrual loans (Call Report RC-N item 10.a) plus rebooked GNMA loans (item 10.b), which
    item 10.a excludes. None when any input is missing."""
    parts = [number(r, k) for k in ("P9GTY", "NAGTY", "P9GTYGNM", "NAGTYGNM")]
    return None if None in parts else sum(parts)


def metrics(r, prior):
    return dict(dep=100 * (r["DEP"] / prior["DEP"] - 1),
                loan=100 * (r["LNLSNET"] / prior["LNLSNET"] - 1),
                **level_metrics(r))


def merger_dates(banks):
    """Close dates (YYYYMMDD) and target names of whole-bank acquisitions listed in banks.json."""
    out = {}
    for b in banks:
        deals = b.get("mergers", [])
        if not isinstance(deals, list):
            raise ValueError(f"mergers for {b['cert']} must be a list.")
        for m in deals:
            closed = m.get("closed") if isinstance(m, dict) else None
            try:
                day = datetime.strptime(closed, "%Y-%m-%d").strftime("%Y%m%d")
            except (TypeError, ValueError):
                raise ValueError(f"Check this merger for {b['cert']}: {m}") from None
            if not (isinstance(m.get("target"), str) and m["target"].strip() and type(m.get("cert")) == int
                    and isinstance(m.get("assisted", False), bool)):
                raise ValueError(f"Check this merger for {b['cert']}: {m}")
            out.setdefault(b["cert"], []).append((day, m["target"], closed, m["cert"], m.get("assisted", False)))
    return out


def acquisitions(deals, d):
    """Deals that closed after the year-ago quarter end and on or before quarter end d.
    Year-over-year growth for d then compares a combined bank with a pre-merger base."""
    start = add_quarters(d, -4)
    return [dict(target=t, closed=c, cert=cert, assisted=a) for day, t, c, cert, a in deals if start < day <= d]


def pro_forma(now, year_ago, deals, targets, base):
    """Organic growth: the current balance against the acquirer's and targets' combined year-ago
    balances. Returns (growth dict or None, deals with a method each).

    FDIC-assisted deals stay excluded, because the acquirer took only part of the failed bank.
    A target without a usable year-ago balance also falls back to exclusion."""
    marked, combined = [], {"DEP": year_ago["DEP"], "LNLSNET": year_ago["LNLSNET"]}
    for deal in deals:
        row = targets.get((deal["cert"], base))
        if deal["assisted"]:
            method = "assisted"
        elif row and all(type(row.get(f)) in (int, float) and math.isfinite(row[f]) and row[f] >= 0
                         for f in ("DEP", "LNLSNET")):
            method = "pro_forma"
            combined["DEP"] += row["DEP"]
            combined["LNLSNET"] += row["LNLSNET"]
        else:
            method = "missing"
        marked.append(dict(deal, method=method))
    if not deals or any(m["method"] != "pro_forma" for m in marked):
        return None, marked
    return {"dep": 100 * (now["DEP"] / combined["DEP"] - 1),
            "loan": 100 * (now["LNLSNET"] / combined["LNLSNET"] - 1)}, marked


def peer_median(values):
    present = [x for x in values if x is not None]
    return median(present) if present else None


def load_notes(path, banks):
    """Optional analyst notes: a custom research question and link for one bank and quarter."""
    if not path.exists():
        return []
    notes = json.loads(path.read_text(encoding="utf-8"))
    certs = {b["cert"] for b in banks}
    if not isinstance(notes, list):
        raise ValueError("notes.json must be a list of notes.")
    for n in notes:
        ok = (isinstance(n, dict) and n.get("cert") in certs
              and isinstance(n.get("quarter"), str) and len(n["quarter"]) == 8
              and n["quarter"][4:] in QUARTERS
              and n.get("metric", "dep") in KEYS
              and isinstance(n.get("question"), str) and n["question"].strip()
              and str(n.get("link", "https://")).startswith("https://")
              and isinstance(n.get("one_off", False), bool))
        if not ok:
            raise ValueError(f"Check this note in notes.json: {n}")
    return notes


def prepare(raw, banks, notes=()):
    certs = [b["cert"] for b in banks]
    if len(set(certs)) != len(certs) or len(certs) < 4 or not all(type(c) == int and c > 0 for c in certs):
        raise ValueError("Use four or more distinct FDIC certificates.")
    if len(raw["data"]) != raw["meta"]["total"]:
        raise ValueError("Truncated response. Split the cohort or paginate before adding more banks.")
    records = {}
    dates = set()
    for item in raw["data"]:
        r = item["data"]
        c, d = r["CERT"], r["REPDTE"]
        if c not in certs or d < START or add_quarters(d, 0) != d or (c, d) in records:
            raise ValueError(f"Unexpected bank or duplicate / invalid quarter {c} {d}")
        for key in CORE:
            v = r.get(key)
            if type(v) not in (float, int) or not math.isfinite(v):
                raise ValueError(f"Invalid {key} for {c} on {d}")
        if (min(r[k] for k in ["DEP", "DEPDOM", "LNLSNET", "ASSET"]) <= 0 or
                not 0 <= r["DEPNIDOM"] <= r["DEPDOM"] <= r["DEP"] or
                not 0 <= r["NCLNLSR"] <= 100 or
                abs(100 * r["LNLSNET"] / r["DEP"] - r["LNLSDEPR"]) > .01):
            raise ValueError(f"Check units, balances or ratios for {c} on {d}")
        records[c, d] = r
        dates.add(d)
    dates = sorted(dates)
    if not dates or dates != [add_quarters(START, i) for i in range(len(dates))]:
        raise ValueError("Missing quarter or unexpected beginning of series.")
    pending = ""
    if any((c, dates[-1]) not in records for c in certs):
        pending = dates.pop()
    if len(dates) < 5 or any((c, d) not in records for d in dates for c in certs):
        raise ValueError("Incomplete historical panel. Prior publication retained.")
    deals = merger_dates(banks)
    targets = {(x["data"]["CERT"], x["data"]["REPDTE"]): x["data"] for x in raw.get("targets", {}).get("data", [])}
    levels = {c: {d: level_metrics(records[c, d]) for d in dates} for c in certs}
    results = {c: {} for c in certs}
    for i, d in enumerate(dates[4:], 4):
        ms = {c: metrics(records[c, d], records[c, dates[i - 4]]) for c in certs}
        acq, basis, reported = {}, {}, {}
        for c in certs:
            found = acquisitions(deals.get(c, []), d)
            organic, acq[c] = pro_forma(records[c, d], records[c, dates[i - 4]], found, targets, dates[i - 4])
            reported[c] = {k: ms[c][k] for k in GROWTH}
            basis[c] = "reported" if not found else "pro_forma" if organic else "excluded"
            if organic:
                ms[c].update(organic)
        for c in certs:
            # Growth medians keep pro forma banks and leave out banks whose growth still includes
            # an acquisition (FDIC-assisted deals, or a target without history).
            included = {k: [ms[o][k] for o in certs if o != c and not (k in GROWTH and basis[o] == "excluded")
                            and ms[o][k] is not None] for k in KEYS}
            peers = {k: peer_median(included[k]) for k in KEYS}
            counts = {k: len(included[k]) for k in KEYS}
            v = ms[c]
            gap = v["dep"] - peers["dep"]
            last = results[c].get(dates[i - 1])
            flag = gap <= -GAP and last is not None and last["gap"] <= -GAP
            flags = sorted({str(records[c, x]["ACTEVT"]) for x in dates[i - 3:i + 1] if records[c, x].get("ACTEVT")})
            context = cre_context(records[c, d], records.get((c, add_quarters(d, -12))))
            results[c][d] = dict(v=v, p=peers, gap=gap, flag=flag, events=flags,
                                 creContext=context, acquisitions=acq[c], n=counts,
                                 growthBasis=basis[c], reported=reported[c])
    missing = sorted({k for c in certs for d in dates[4:] for k in KEYS if results[c][d]["v"][k] is None})
    return dict(banks=banks, keys=KEYS, dates=dates[4:], allDates=dates, rows=results, levels=levels,
                raw={c: {d: records[c, d] for d in dates} for c in certs}, threshold=GAP,
                pending=pending, missing=missing, notes=list(notes),
                retrieved=raw["retrieved"], source=raw["source"],
                index=raw["meta"].get("index", {}).get("createTimestamp", ""))


def rows_by_key(raw):
    return {(x["data"]["CERT"], x["data"]["REPDTE"]): x["data"] for x in raw["data"]}


def target_rows(raw):
    return {(x["data"]["CERT"], x["data"]["REPDTE"]): x["data"] for x in raw.get("targets", {}).get("data", [])}


def data_changed(prev, raw):
    """True when the bank or acquired-bank rows differ. Retrieval dates and FDIC index timestamps are ignored."""
    return prev is None or rows_by_key(prev) != rows_by_key(raw) or target_rows(prev) != target_rows(raw)


def validated_snapshot(prev, raw, banks, notes):
    """Validate even unchanged downloads, then render the stored vintage on no-op runs."""
    panel = prepare(raw, banks, notes)
    if prev and not data_changed(prev, raw):
        return prepare(prev, banks, notes)
    if prev and {x["data"]["CERT"] for x in prev["data"]} == {b["cert"] for b in banks}:
        # A wholly absent input can mean the upstream response schema has changed.
        for field in RISK:
            if (any(number(row["data"], field) is not None for row in prev["data"]) and
                    all(number(row["data"], field) is None for row in raw["data"])):
                raise ValueError(f"All values for {field} disappeared. Verify the FDIC response.")
    return panel


def revised_rows(prev, raw):
    """Rows whose shared fields changed value. Newly added fields don't count as revisions."""
    old, new = rows_by_key(prev), rows_by_key(raw)
    out = []
    for key in sorted(old.keys() & new.keys()):
        shared = old[key].keys() & new[key].keys()
        if any(old[key][f] != new[key][f] for f in shared):
            out.append(f"{key[0]}/{key[1]}")
    return out


def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


# Item 2.02 filings that are not the quarterly earnings release, found by reading them.
NOT_EARNINGS = {
    # Regions 2023 annual meeting presentation; the Q1 2023 release followed on April 21.
    "https://www.sec.gov/Archives/edgar/data/1281761/000128176123000022/rf-20230418.htm",
}


def self_filed(f):
    """True when the parent filed the 8-K itself (the accession number starts with its CIK).
    Earnings releases are self-filed; deal announcements often come through a filing agent."""
    parts = f["url"].split("/")
    return len(parts) > 7 and parts[7][:10].isdigit() and int(parts[7][:10]) == f["cik"]


def release_rank(f):
    """Lower is a better pick for a quarter's earnings release: an original 8-K, self-filed,
    then the earliest."""
    return (f["url"] in NOT_EARNINGS, f.get("form") != "8-K", not self_filed(f), f["filed"], f["url"])


def load_edgar(path=EDGAR, banks=()):
    """Earnings releases (8-K Item 2.02) saved by edgar.py. Optional; only HTTPS SEC links pass.

    Each release gets the quarter it covers (filed 10 to 75 days after the quarter ended) and the
    certificate of the bank whose parent filed it, including a parent's former CIK before the
    date it changed. `releases` maps certificate and quarter to the earliest covering release."""
    if not path.exists():
        return {"checked": "", "filings": [], "releases": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    owner = {}
    for b in banks:
        owner[b["cik"]] = (b["cert"], None)
        for f in b.get("former_ciks", []):
            owner[f["cik"]] = (b["cert"], f["until"].replace("-", ""))
    keep, releases = [], {}
    for f in data.get("filings", []):
        if not (isinstance(f, dict) and type(f.get("cik")) == int
                and str(f.get("url", "")).startswith("https://www.sec.gov/")
                and isinstance(f.get("filed"), str) and len(f["filed"]) == 10):
            continue
        f = dict(f, quarter=edgar.release_quarter(f["filed"]))
        cert, until = owner.get(f["cik"], (None, None))
        if until and f["quarter"] and f["quarter"] >= until:
            cert = None
        if cert is not None:
            f["cert"] = cert
        keep.append(f)
        if cert is not None and f["quarter"]:
            best = releases.setdefault(str(cert), {}).get(f["quarter"])
            if best is None or release_rank(f) < release_rank(best):
                releases[str(cert)][f["quarter"]] = {k: f[k] for k in ("url", "filed", "form", "cik") if k in f}
    return {"checked": str(data.get("checked", "")), "filings": keep, "releases": releases}


def load_site(path=SITE):
    """Public URL, author and profile links for the page header, About section and share cards."""
    site = json.loads(path.read_text(encoding="utf-8"))
    if not str(site.get("url", "")).startswith("https://"):
        raise ValueError("site.json needs an https:// url.")
    for key in ("linkedin", "github"):  # optional profile links, or the placeholder text
        if key in site and site[key] != PLACEHOLDER and not str(site[key]).startswith("https://"):
            raise ValueError(f"site.json {key} must be an https:// link or {PLACEHOLDER}.")
    if not site["url"].endswith("/"):
        raise ValueError("site.json url must end with /, so preview.png resolves inside the site.")
    if not str(site.get("author", "")).strip():
        raise ValueError("site.json needs an author.")
    return site


def quarter_label(d):
    return f"Q{int(d[4:6]) // 3} {d[:4]}"


def render(panel, site=None):
    site = site or load_site()
    template = (ROOT / "template.html").read_text(encoding="utf-8")
    if template.count("{{DATA}}") != 1:
        raise ValueError("The template needs one data marker.")
    description = (f"Quarterly FDIC data on deposit growth, credit, funding and capital for {len(panel['banks'])} "
                   f"U.S. regional banks, compared with a merger-adjusted peer median. "
                   f"Data through {quarter_label(panel['dates'][-1])}.")
    fields = {"URL": site["url"], "AUTHOR": site["author"], "DESCRIPTION": description}
    links = "".join(
        f" &nbsp;·&nbsp; {name} {html.escape(PLACEHOLDER)}" if site[k] == PLACEHOLDER else
        f' &nbsp;·&nbsp; <a href="{html.escape(site[k], quote=True)}" target="_blank" rel="noopener me">{name}</a>'
        for k, name in (("linkedin", "LinkedIn"), ("github", "GitHub")) if site.get(k))
    payload = json.dumps(panel, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    page = template.replace("{{DATA}}", payload)
    head, marker, tail = page.partition('<script type="application/json" id="panel-data">')
    head = head.replace("{{PROFILE_LINKS}}", links)
    for key, value in fields.items():
        head = head.replace("{{" + key + "}}", html.escape(value, quote=True))
    if "{{" in head.replace("{{DATA}}", ""):
        raise ValueError("Unfilled marker in template.html.")
    return head + marker + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="Retrieve and validate current FDIC data")
    args = ap.parse_args()
    banks = json.loads((ROOT / "banks.json").read_text(encoding="utf-8"))
    notes = load_notes(NOTES, banks)
    prev = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else None
    raw = fetch(banks) if args.refresh else prev
    if not raw:
        raise ValueError("Use --refresh for the first import.")
    panel = validated_snapshot(prev, raw, banks, notes) if args.refresh else prepare(raw, banks, notes)
    panel["edgar"] = load_edgar(EDGAR, banks)
    page = render(panel)
    if args.refresh:
        if prev:
            old = rows_by_key(prev)
            old_dates = {d for _, d in old}
            old_certs = {c for c, _ in old}
            complete = [d for d in old_dates if all((c, d) in old for c in old_certs)]
            if old_certs == {b["cert"] for b in banks} and complete and max(complete) > panel["dates"][-1]:
                raise ValueError("Most recent complete quarter moved backwards. Inspect before replacing.")
            revised = revised_rows(prev, raw)
            if revised:
                print("Rows revised by the FDIC:", ", ".join(revised))
                write_file(DATA.with_name("previous.json"), json.dumps(prev, indent=2))
        if data_changed(prev, raw):
            write_file(DATA, json.dumps(raw, indent=2))
            print("Saved new data to", DATA.relative_to(ROOT))
        else:
            print("No changes in FDIC data since the saved snapshot.")
    write_file(TARGET, page)
    print(len(banks), "banks,", len(panel["allDates"]), "complete quarters through", panel["dates"][-1])
    if panel["pending"]:
        print("Waiting on full peer coverage for", panel["pending"])
    if panel["missing"]:
        old_format = not any(k in x["data"] for x in raw["data"] for k in RISK)
        print("Some values missing for:", ", ".join(panel["missing"]), "(shown as gaps)")
        if old_format:
            print("This snapshot predates the risk metrics. Run `python3 build.py --refresh` to load them.")


if __name__ == "__main__":
    main()
