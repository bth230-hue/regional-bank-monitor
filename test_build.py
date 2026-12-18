"""Offline tests use the packaged response, never the latest download."""
import copy
from datetime import datetime
import json
import tempfile
import unittest
from pathlib import Path
from statistics import median
import build
import edgar

fixtures = Path(__file__).with_name("fixtures")

# Regions Bank, Q3 2026. Amounts in thousands of dollars. Ratios in percent.
RISK_INPUTS = dict(DEPUNINS=51108000, SCAA=28110000, SCAF=26369000, SCHA=5062000, SCHF=4656000,
                   RBCT1C=14880000, RBCT1CER=11.59, RBC=16982000,
                   LNRECONS=2712000, LNREMULT=3810000, LNRENROT=4439000)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((fixtures / "2026Q3.json").read_text(encoding="utf-8"))
        self.banks = json.loads((fixtures / "banks.json").read_text(encoding="utf-8"))

    def panel(self, notes=()):
        return build.prepare(self.raw, self.banks, notes)

    def row(self, cert, date):
        return next(x["data"] for x in self.raw["data"]
                    if x["data"]["CERT"] == cert and x["data"]["REPDTE"] == date)

    # --- original checks -------------------------------------------------
    def test_levels_and_growth(self):
        p = self.panel()
        self.assertEqual((len(p["dates"]), len(p["allDates"])), (16, 20))
        r = p["rows"][12368]["20260930"]
        self.assertAlmostEqual(r["v"]["dep"], 100 * (131251 / 131484 - 1))
        self.assertAlmostEqual(r["v"]["loan"], 100 * (98821 / 95104 - 1))
        self.assertEqual(r["v"]["nim"], 3.82)
        self.assertAlmostEqual(r["v"]["mix"], 100 * 40917 / 131251)
        self.assertEqual(r["p"]["nim"], 3.34)

    def test_medians_exclude_focus(self):
        p = self.panel()
        for cert, series in p["rows"].items():
            for date, row in series.items():
                for key in build.KEYS:
                    other = [v[date]["v"][key] for c, v in p["rows"].items()
                             if c != cert and v[date]["v"][key] is not None]
                    self.assertEqual(row["p"][key], median(other) if other else None)

    def test_persistence(self):
        rows = self.panel()["rows"][12368]
        self.assertFalse(rows["20260630"]["flag"])
        self.assertTrue(rows["20260930"]["flag"])
        self.assertAlmostEqual(rows["20260930"]["gap"], -2.40397462)

    def test_partial_latest(self):
        self.raw["data"].pop(0)
        self.raw["meta"]["total"] -= 1
        panel = self.panel()
        self.assertEqual(panel["pending"], "20260930")
        self.assertEqual(panel["dates"][-1], "20260630")

    def test_duplicate(self):
        self.raw["data"][1] = self.raw["data"][0]
        with self.assertRaises(ValueError):
            self.panel()

    def test_historical_hole(self):
        self.raw["data"].pop(10)
        self.raw["meta"]["total"] -= 1
        with self.assertRaises(ValueError):
            self.panel()

    def test_missing_or_invalid_field(self):
        row = self.raw["data"][0]["data"]
        for key, value in [("DEP", 0), ("NIMYQ", None), ("LNLSDEPR", .75), ("EEFFQR", float("nan"))]:
            before = row[key]
            row[key] = value
            with self.assertRaises(ValueError):
                self.panel()
            row[key] = before

    def test_truncated_response(self):
        self.raw["meta"]["total"] += 1
        with self.assertRaises(ValueError):
            self.panel()

    def test_offline_render(self):
        data = self.panel()
        out = build.render(data)
        self.assertIn("20260930", out)
        self.assertNotIn("{{DATA}}", out)
        self.assertEqual(out, build.render(data))

    # --- risk metrics ----------------------------------------------------
    def test_old_snapshot_builds_with_gaps(self):
        p = self.panel()
        r = p["rows"][12368]["20260930"]
        for key in ["unins", "cet1", "aoci", "cre"]:
            self.assertIsNone(r["v"][key])
            self.assertIsNone(r["p"][key])
        self.assertEqual(p["missing"], ["aoci", "cet1", "cod", "cov", "cova", "cre", "ncla", "nco", "roa", "unins"])
        build.render(p)  # renders without NaN

    def test_risk_metric_math(self):
        self.row(12368, "20260930").update(RISK_INPUTS)
        v = self.panel()["rows"][12368]["20260930"]["v"]
        self.assertAlmostEqual(v["unins"], 100 * 51108000 / 131251000)
        self.assertEqual(v["cet1"], 11.59)
        self.assertAlmostEqual(v["aoci"], 100 * ((28110000 - 26369000) + (5062000 - 4656000)) / 14880000)
        self.assertAlmostEqual(v["cre"], 100 * (2712000 + 3810000 + 4439000) / 16982000)

    def test_peer_median_skips_gaps(self):
        values = {12368: 9.0, 57957: 10.0, 17534: 12.0}  # M&T (588) left without data
        for cert, cet1 in values.items():
            self.row(cert, "20260930").update(RISK_INPUTS, RBCT1CER=cet1)
        rows = self.panel()["rows"]
        self.assertEqual(rows[588]["20260930"]["p"]["cet1"], median([9.0, 10.0, 12.0]))
        self.assertEqual(rows[12368]["20260930"]["p"]["cet1"], median([10.0, 12.0]))
        self.assertIsNone(rows[588]["20260930"]["v"]["cet1"])

    def test_bad_risk_values_become_gaps(self):
        for field, bad in [("RBC", 0), ("RBC", "16982000"), ("SCAF", None), ("RBCT1C", float("inf"))]:
            data = copy.deepcopy(RISK_INPUTS)
            data[field] = bad
            self.row(12368, "20260930").update(data)
            v = self.panel()["rows"][12368]["20260930"]["v"]
            self.assertIsNone(v["cre" if field == "RBC" else "aoci"], field)

    def test_no_htm_book(self):
        self.row(12368, "20260930").update(RISK_INPUTS, SCHA=0, SCHF=None)
        v = self.panel()["rows"][12368]["20260930"]["v"]
        self.assertAlmostEqual(v["aoci"], 100 * (28110000 - 26369000) / 14880000)

    def test_levels_cover_base_quarters(self):
        p = self.panel()
        self.assertEqual(list(p["levels"][12368]), p["allDates"])
        self.assertEqual(p["levels"][12368]["20211231"]["nim"], self.row(12368, "20211231")["NIMYQ"])

    # --- notes, snapshots ------------------------------------------------
    def test_notes(self):
        good = [{"cert": 12368, "quarter": "20260930", "metric": "dep", "question": "Why?",
                 "link": "https://www.sec.gov/"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.json"
            self.assertEqual(build.load_notes(path, self.banks), [])
            path.write_text(json.dumps(good))
            self.assertEqual(build.load_notes(path, self.banks), good)
            for bad in [{"cert": 1}, {"link": "javascript:alert(1)"}, {"quarter": "20260931"},
                        {"metric": "roe"}, {"question": " "}]:
                path.write_text(json.dumps([{**good[0], **bad}]))
                with self.assertRaises(ValueError):
                    build.load_notes(path, self.banks)
        self.assertEqual(self.panel(good)["notes"], good)

    # --- merger exclusion ---------------------------------------------------
    def test_acquisition_window_boundaries(self):
        deals = build.merger_dates([{"cert": 588, "mergers": [
            {"cert": 1, "target": "A", "closed": "2025-09-30"},   # on the year-ago quarter end
            {"cert": 2, "target": "B", "closed": "2025-10-01"},   # day after the year-ago quarter end
            {"cert": 3, "target": "C", "closed": "2026-09-30"},   # on the current quarter end
            {"cert": 4, "target": "D", "closed": "2026-10-01"}]}])[588]  # after the current quarter
        self.assertEqual([a["target"] for a in build.acquisitions(deals, "20260930")], ["B", "C"])
        self.assertEqual([a["target"] for a in build.acquisitions(deals, "20250930")], ["A"])
        self.assertEqual([a["target"] for a in build.acquisitions(deals, "20261231")], ["C", "D"])
        self.assertEqual([a["target"] for a in build.acquisitions(deals, "20270930")], ["D"])  # C now in the base

    def test_merger_leaves_growth_medians_only(self):
        banks = copy.deepcopy(self.banks)
        banks[3]["mergers"] = [{"cert": 1, "target": "Target Bank", "closed": "2026-02-01"}]
        plain, merged = self.panel(), build.prepare(self.raw, banks)
        d = "20260930"
        rows = merged["rows"]
        others = [rows[c][d]["v"] for c in (57957, 17534)]
        for k in build.KEYS:
            if k in build.GROWTH:
                self.assertAlmostEqual(rows[12368][d]["p"][k], median(v[k] for v in others))
            else:
                self.assertEqual(rows[12368][d]["p"][k], plain["rows"][12368][d]["p"][k])
        # The merged bank keeps its own growth and is marked.
        self.assertEqual(rows[588][d]["v"], plain["rows"][588][d]["v"])
        self.assertEqual(rows[588][d]["acquisitions"], [{"target": "Target Bank", "closed": "2026-02-01",
                                                          "cert": 1, "assisted": False, "method": "missing"}])
        self.assertEqual(rows[588][d]["growthBasis"], "excluded")  # no target history, so it falls back
        self.assertEqual(rows[12368][d]["acquisitions"], [])
        # Its own peer median is unaffected because it already excludes itself.
        self.assertEqual(rows[588][d]["p"], plain["rows"][588][d]["p"])
        # Before the close, and once the base quarter includes the deal, nothing changes.
        self.assertEqual(rows[12368]["20251231"]["p"], plain["rows"][12368]["20251231"]["p"])
        self.assertEqual(rows[588]["20251231"]["acquisitions"], [])
        # Flags follow the adjusted median.
        gap = rows[12368][d]["v"]["dep"] - rows[12368][d]["p"]["dep"]
        self.assertAlmostEqual(rows[12368][d]["gap"], gap)

    def target_raw(self, rows):
        raw = copy.deepcopy(self.raw)
        raw["targets"] = {"source": "x", "data": [{"data": dict(CERT=c, REPDTE=d, DEP=dep, LNLSNET=loan)}
                                                   for c, d, dep, loan in rows]}
        return raw

    def test_pro_forma_growth(self):
        banks = copy.deepcopy(self.banks)
        banks[3]["mergers"] = [{"cert": 1, "target": "T1", "closed": "2026-02-01"},
                               {"cert": 2, "target": "T2", "closed": "2026-02-01"}]
        raw = self.target_raw([(1, "20250930", 5000000, 4000000), (2, "20250930", 1000, 0)])
        p = build.prepare(raw, banks)
        d, now, ago = "20260930", self.row(588, "20260930"), self.row(588, "20250930")
        row = p["rows"][588][d]
        self.assertEqual(row["growthBasis"], "pro_forma")
        self.assertAlmostEqual(row["v"]["dep"], 100 * (now["DEP"] / (ago["DEP"] + 5000000 + 1000) - 1))
        self.assertAlmostEqual(row["v"]["loan"], 100 * (now["LNLSNET"] / (ago["LNLSNET"] + 4000000) - 1))
        self.assertAlmostEqual(row["reported"]["dep"], 100 * (now["DEP"] / ago["DEP"] - 1))
        self.assertEqual({a["method"] for a in row["acquisitions"]}, {"pro_forma"})
        # Pro forma banks stay in every peer median.
        others = [p["rows"][c][d]["v"]["dep"] for c in (57957, 17534, 588)]
        self.assertAlmostEqual(p["rows"][12368][d]["p"]["dep"], median(others))
        self.assertEqual(p["rows"][12368][d]["n"]["dep"], 3)
        # Outside the window, growth is as reported.
        self.assertEqual(p["rows"][588]["20251231"]["growthBasis"], "reported")
        # A missing target quarter falls back to exclusion for that quarter only.
        p2 = build.prepare(self.target_raw([(1, "20250930", 5000000, 4000000)]), banks)
        self.assertEqual(p2["rows"][588][d]["growthBasis"], "excluded")
        self.assertEqual(p2["rows"][12368][d]["n"]["dep"], 2)
        self.assertEqual([a["method"] for a in p2["rows"][588][d]["acquisitions"]], ["pro_forma", "missing"])

    def test_assisted_deal_stays_excluded(self):
        banks = copy.deepcopy(self.banks)
        banks[3]["mergers"] = [{"cert": 1, "target": "Failed", "closed": "2026-02-01", "assisted": True}]
        p = build.prepare(self.target_raw([(1, "20250930", 5000000, 4000000)]), banks)
        row = p["rows"][588]["20260930"]
        self.assertEqual((row["growthBasis"], row["acquisitions"][0]["method"]), ("excluded", "assisted"))
        self.assertAlmostEqual(row["v"]["dep"], row["reported"]["dep"])
        self.assertEqual(p["rows"][12368]["20260930"]["n"]["dep"], 2)
        banks[3]["mergers"][0]["assisted"] = "yes"
        with self.assertRaises(ValueError):
            build.prepare(self.raw, banks)

    def test_target_rows_count_as_data_changes(self):
        a = self.target_raw([(1, "20250930", 5, 4)])
        b = self.target_raw([(1, "20250930", 6, 4)])
        self.assertTrue(build.data_changed(a, b))
        self.assertFalse(build.data_changed(a, copy.deepcopy(a)))

    def test_target_query(self):
        url = build.target_query([983, 873], "20261231")
        self.assertIn("CERT%3A983%20OR%20CERT%3A873", url)
        self.assertIn("DEP,LNLSNET", url)

    def test_bad_merger_rejected(self):
        for bad in [{"cert": 1, "target": "X", "closed": "2026/02/01"},
                    {"cert": 1, "target": "", "closed": "2026-02-01"},
                    {"cert": "1", "target": "X", "closed": "2026-02-01"},
                    "Comerica"]:
            banks = copy.deepcopy(self.banks)
            banks[0]["mergers"] = [bad]
            with self.assertRaises(ValueError):
                build.prepare(self.raw, banks)

    def test_packaged_mergers_are_valid(self):
        banks = json.loads((build.ROOT / "banks.json").read_text())
        deals = build.merger_dates(banks)
        self.assertIn(6672, deals)

    def test_one_off_flag_must_be_boolean(self):
        good = {"cert": 12368, "quarter": "20260930", "metric": "roa", "question": "Q?", "one_off": True}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.json"
            path.write_text(json.dumps([good]))
            self.assertEqual(build.load_notes(path, self.banks), [good])
            path.write_text(json.dumps([dict(good, one_off="yes")]))
            with self.assertRaises(ValueError):
                build.load_notes(path, self.banks)

    def test_edgar_earnings_filter(self):
        sample = json.loads((fixtures / "edgar-submissions.json").read_text(encoding="utf-8"))
        bank = {"cik": 1281761, "ticker": "RF", "parent": "Regions Financial"}
        found = edgar.earnings_filings(sample, bank, "2026-08-01")
        self.assertEqual([f["filed"] for f in found], ["2027-01-16", "2026-10-17"])  # 5.02 and 10-Q skipped
        self.assertEqual(found[0]["url"], "https://www.sec.gov/Archives/edgar/data/1281761/"
                                          "000128176127000005/rf-20270116.htm")
        self.assertEqual(len(edgar.earnings_filings(sample, bank, "2026-01-01")), 3)
        self.assertEqual(edgar.earnings_filings({}, bank, "2026-01-01"), [])

    def test_edgar_file_is_optional_and_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "edgar.json"
            self.assertEqual(build.load_edgar(path), {"checked": "", "filings": [], "releases": {}})
            ok = {"cik": 1, "filed": "2027-01-16", "url": "https://www.sec.gov/Archives/x.htm"}
            path.write_text(json.dumps({"checked": "2027-01-17", "filings": [
                ok, dict(ok, url="javascript:alert(1)"), dict(ok, url="https://example.com/x"), dict(ok, cik="1")]}))
            self.assertEqual(build.load_edgar(path)["filings"], [dict(ok, quarter="20261231")])

    def test_release_quarter_window(self):
        q = edgar.release_quarter
        self.assertEqual(q("2026-10-17"), "20260930")
        self.assertEqual(q("2026-10-10"), "20260930")   # day 10
        self.assertIsNone(q("2026-10-09"))              # day 9: too early
        self.assertEqual(q("2026-12-14"), "20260930")   # day 75
        self.assertIsNone(q("2026-12-15"))              # day 76: too late
        self.assertEqual(q("2022-01-19"), "20211231")
        self.assertEqual(q("2024-03-10"), "20231231")   # leap year, day 70
        self.assertIsNone(q("2026-03-20"))              # mid-quarter update

    def test_releases_match_their_quarter(self):
        banks = [{"cert": 1, "cik": 10}, {"cert": 2, "cik": 20, "former_ciks": [{"cik": 21, "until": "2026-01-02"}]}]
        url = "https://www.sec.gov/Archives/{}.htm".format
        rows = [{"cik": 10, "form": "8-K", "filed": "2026-10-17", "url": url("a")},
                {"cik": 10, "form": "8-K", "filed": "2026-12-01", "url": url("b")},   # later update, same quarter
                {"cik": 10, "form": "8-K", "filed": "2026-07-18", "url": url("c")},
                {"cik": 10, "form": "8-K", "filed": "2026-09-05", "url": url("d")},   # outside every window
                {"cik": 21, "form": "8-K", "filed": "2026-01-20", "url": url("e")},   # former CIK, Q4 2025
                {"cik": 21, "form": "8-K", "filed": "2026-04-20", "url": url("f")},   # former CIK after the change
                {"cik": 20, "form": "8-K/A", "filed": "2026-04-18", "url": url("g")},
                {"cik": 20, "form": "8-K", "filed": "2026-04-21", "url": url("h")}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "edgar.json"
            path.write_text(json.dumps({"checked": "2026-12-18", "filings": rows}))
            rel = build.load_edgar(path, banks)["releases"]
        self.assertEqual({q: r["url"] for q, r in rel["1"].items()}, {"20260930": url("a"), "20260630": url("c")})
        self.assertEqual({q: r["url"] for q, r in rel["2"].items()}, {"20251231": url("e"), "20260331": url("h")})

    def test_release_pick_prefers_self_filed_earnings(self):
        banks = [{"cert": 1, "cik": 49196}]
        own = "https://www.sec.gov/Archives/edgar/data/49196/000004919625000056/hban-20250718.htm"
        agent = "https://www.sec.gov/Archives/edgar/data/49196/000110465925069999/ef20051952_8k.htm"
        rows = [{"cik": 49196, "form": "8-K", "filed": "2025-07-14", "url": agent},
                {"cik": 49196, "form": "8-K", "filed": "2025-07-18", "url": own}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "edgar.json"
            path.write_text(json.dumps({"filings": rows}))
            self.assertEqual(build.load_edgar(path, banks)["releases"]["1"]["20250630"]["url"], own)
        saved = build.load_edgar(build.EDGAR, json.loads((build.ROOT / "banks.json").read_text(encoding="utf-8")))["releases"]
        if "12368" in saved and "20230331" in saved["12368"]:
            self.assertNotIn(saved["12368"]["20230331"]["url"], build.NOT_EARNINGS)

    def test_saved_releases_never_cover_another_quarter(self):
        banks = json.loads((build.ROOT / "banks.json").read_text(encoding="utf-8"))
        data = build.load_edgar(build.EDGAR, banks)
        for cert, quarters in data["releases"].items():
            for quarter, release in quarters.items():
                self.assertEqual(edgar.release_quarter(release["filed"]), quarter, (cert, release))
                lag = (datetime.strptime(release["filed"], "%Y-%m-%d") - datetime.strptime(quarter, "%Y%m%d")).days
                self.assertTrue(10 <= lag <= 75, (cert, quarter, release))

    def test_share_tags_and_profile_links(self):
        site = {"url": "https://example.github.io/monitor/", "author": "A <B>",
                "linkedin": "https://www.linkedin.com/in/x", "github": "https://github.com/x"}
        page = build.render(self.panel(), site)
        self.assertIn('<meta property="og:image" content="https://example.github.io/monitor/preview.png">', page)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
        self.assertIn("Data through Q3 2026.", page)
        self.assertIn("A &lt;B&gt;", page)
        self.assertNotIn("{{", page.split('id="panel-data"')[0])
        self.assertIn('href="https://github.com/x"', page)
        bare = build.render(self.panel(), {"url": site["url"], "author": "A"})
        self.assertNotIn("LinkedIn", bare)
        self.assertNotIn("GitHub</a>", bare)
        for bad in [dict(site, url="http://example.com/"), dict(site, url="https://example.com"),
                    dict(site, github="javascript:alert(1)"), dict(site, author=" "), {"author": "A"}]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "site.json"
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    build.load_site(path)
        build.load_site()  # the packaged file is valid

    def test_site_assets_exist(self):
        for name in ("favicon.svg", "favicon-32.png", "apple-touch-icon.png", "preview.png"):
            self.assertTrue((build.ROOT / "site" / name).exists(), name)
        png = (build.ROOT / "site" / "preview.png").read_bytes()
        self.assertEqual((int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")), (1200, 630))

    def test_packaged_notes_are_valid(self):
        build.load_notes(build.NOTES, json.loads((build.ROOT / "banks.json").read_text()))

    def test_snapshot_change_detection(self):
        new = copy.deepcopy(self.raw)
        new["retrieved"] = "2099-01-01"
        new["meta"]["index"]["createTimestamp"] = "2099-01-01T00:00:00Z"
        self.assertFalse(build.data_changed(self.raw, new))
        new["data"][0]["data"]["DEPUNINS"] = 1
        self.assertTrue(build.data_changed(self.raw, new))
        self.assertEqual(build.revised_rows(self.raw, new), [])  # new field, not a revision
        new["data"][0]["data"]["DEP"] += 1
        self.assertEqual(build.revised_rows(self.raw, new), ["12368/20260930"])

    def test_query_requests_every_field(self):
        url = build.query(self.banks, "20261231")
        for field in build.CORE + build.RISK + ["ACTEVT"]:
            self.assertIn(field, url)


class RefreshedDataTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((fixtures / "2026Q3-risk.json").read_text(encoding="utf-8"))
        self.banks = json.loads((fixtures / "banks.json").read_text(encoding="utf-8"))
        self.p = build.prepare(self.raw, self.banks)

    def test_all_reported_values(self):
        self.assertEqual(len(self.raw["data"]), 80)
        self.assertFalse(self.p["missing"])
        self.assertEqual(sum(len(x) for x in self.p["rows"].values()), 64)
        for series in self.p["levels"].values():
            for v in series.values():
                for k in ("cre", "unins", "cet1", "aoci", "roa", "cod", "nco", "cov", "ncla", "cova"):
                    self.assertIsNotNone(v[k])

    def test_real_q3_inputs(self):
        actual = self.p["raw"][12368]["20260930"]
        self.assertEqual({k:actual[k] for k in RISK_INPUTS}, RISK_INPUTS)
        values = self.p["rows"][12368]["20260930"]["v"]
        for k, expected in {"cet1":11.59, "aoci":14.43, "cre":64.54, "unins":38.94,
                            "roa":1.57, "nco":0.29, "cov":172.94, "cod":1.16}.items():
            self.assertEqual(round(values[k], 2), expected)

    # --- quarterly profitability, credit and funding metrics ------------------
    def test_new_metric_math(self):
        r = self.p["raw"][12368]["20260930"]
        v = build.level_metrics(r)
        self.assertEqual(v["roa"], r["ROAQ"])
        self.assertEqual(v["nco"], r["NTLNLSQR"])
        self.assertAlmostEqual(v["cov"], 100 * 1489000 / 861000)
        self.assertAlmostEqual(v["cod"], 100 * 4 * (382000 + 0) / 131513500)

    def test_cost_of_deposits_ignores_year_to_date_fields(self):
        r = dict(self.p["raw"][12368]["20260930"])
        base = build.cost_of_deposits(r)
        r.update(EDEP=9e12, EDEPDOM=9e12, DEP5=1)  # year-to-date expense and average are never read
        self.assertEqual(build.cost_of_deposits(r), base)
        r.update(EDEPDOMQ=None)
        self.assertIsNone(build.cost_of_deposits(r))

    def test_foreign_deposit_expense(self):
        r = dict(self.p["raw"][12368]["20260930"], EDEPFORQ=None)
        self.assertAlmostEqual(build.cost_of_deposits(r), 400 * 382000 / 131513500)  # no foreign deposits
        r.update(DEP=r["DEPDOM"] + 1000)
        self.assertIsNone(build.cost_of_deposits(r))  # foreign deposits but no foreign expense
        r.update(EDEPFORQ=10000)
        self.assertAlmostEqual(build.cost_of_deposits(r), 400 * 392000 / 131513500)
        r.update(DEP2=0)
        self.assertIsNone(build.cost_of_deposits(r))

    def test_losses_and_recoveries_keep_sign(self):
        r = dict(self.p["raw"][12368]["20260930"], ROAQ=-0.42, NTLNLSQR=-0.03)
        v = build.level_metrics(r)
        self.assertEqual((v["roa"], v["nco"]), (-0.42, -0.03))

    def test_coverage_without_noncurrent_loans_is_a_gap(self):
        for bad in (0, None):
            r = dict(self.p["raw"][12368]["20260930"], NCLNLS=bad)
            self.assertIsNone(build.level_metrics(r)["cov"])

    def test_guaranteed_loans_excluded(self):
        r = dict(self.p["raw"][12368]["20260930"], NCLNLS=1000, LNATRES=900, LNLSGR=100000,
                 P9GTY=10, NAGTY=20, P9GTYGNM=300, NAGTYGNM=70)
        v = build.level_metrics(r)
        self.assertEqual(build.guaranteed_noncurrent(r), 400)
        self.assertAlmostEqual(v["ncla"], 100 * 600 / 100000)
        self.assertAlmostEqual(v["cova"], 100 * 900 / 600)
        self.assertAlmostEqual(v["cov"], 90)
        for bad in [dict(NAGTYGNM=None), dict(P9GTY=-1)]:
            self.assertIsNone(build.level_metrics({**r, **bad})["cova"])
        self.assertIsNone(build.level_metrics({**r, "P9GTYGNM": 950})["ncla"])  # more guaranteed than noncurrent
        self.assertIsNone(build.level_metrics({**r, "P9GTYGNM": 900})["cova"])  # all noncurrent guaranteed

    def test_real_q3_guaranteed_inputs(self):
        r = self.p["raw"][12368]["20260930"]
        self.assertEqual(build.guaranteed_noncurrent(r), 1000 + 31000 + 125000 + 7000)
        self.assertEqual(round(self.p["rows"][12368]["20260930"]["v"]["cova"], 2), 213.63)

    def test_peer_counts(self):
        d = "20260930"
        self.assertEqual(self.p["rows"][12368][d]["n"], {k: 3 for k in build.KEYS})
        raw = copy.deepcopy(self.raw)
        for x in raw["data"]:
            if x["data"]["CERT"] == 588 and x["data"]["REPDTE"] == d:
                x["data"]["ROAQ"] = None
        banks = copy.deepcopy(self.banks)
        banks[1]["mergers"] = [{"cert": 1, "target": "T", "closed": "2026-05-01"}]
        n = build.prepare(raw, banks)["rows"][12368][d]["n"]
        self.assertEqual((n["dep"], n["loan"], n["roa"], n["nim"]), (2, 2, 2, 3))

    def test_cre_36_month_balance_growth(self):
        series = self.p["rows"][12368]
        self.assertAlmostEqual(series["20260930"]["creContext"]["growth36"], 100*(10961/9964-1))
        self.assertFalse(series["20260930"]["creContext"]["review"])
        self.assertIsNone(series["20240930"]["creContext"]["growth36"])

    def test_cre_screen_needs_both_conditions(self):
        def loans(balance, capital):
            return dict(LNRECONS=balance, LNREMULT=0, LNRENROT=0, RBC=capital)
        prior = loans(200, 80)
        self.assertTrue(build.cre_context(loans(300,100),prior)["review"])
        self.assertFalse(build.cre_context(loans(300,101),prior)["review"])
        self.assertFalse(build.cre_context(loans(299,90),prior)["review"])
        self.assertIsNone(build.cre_context(loans(300,100),loans(0,90))["review"])
        self.assertIsNone(build.cre_context(loans(300,100),None)["review"])

    def test_negative_securities_gap_is_preserved(self):
        r = {**self.p["raw"][12368]["20260930"], "SCAA":1, "SCAF":2, "SCHA":0, "SCHF":0, "RBCT1C":100}
        self.assertEqual(build.level_metrics(r)["aoci"], -1)

    def test_unchanged_refresh_is_reproducible(self):
        latest = copy.deepcopy(self.raw)
        latest["data"].reverse()
        latest["retrieved"] = "2099-01-01"
        current = build.validated_snapshot(self.raw, latest, self.banks, [])
        self.assertEqual(build.render(current),build.render(self.p))
        latest["meta"]["total"] += 1
        with self.assertRaises(ValueError):
            build.validated_snapshot(self.raw, latest, self.banks, [])

    def test_guard_against_whole_missing_column(self):
        latest = copy.deepcopy(self.raw)
        del latest["data"][0]["data"]["RBCT1CER"]
        partial = build.validated_snapshot(self.raw, latest, self.banks, [])
        self.assertIn("cet1", partial["missing"])
        for x in latest["data"]:
            x["data"].pop("RBCT1CER", None)
        with self.assertRaisesRegex(ValueError, "RBCT1CER"):
            build.validated_snapshot(self.raw, latest, self.banks, [])


class BrowserTests(unittest.TestCase):
    """Runs tools/browser_check.js when Node.js and Playwright are installed. Skipped otherwise."""
    def test_page_in_a_browser(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node or subprocess.run([node, "-e", "require('playwright')"], capture_output=True).returncode:
            self.skipTest("Node.js with Playwright is not installed")
        build.write_file(build.TARGET, build.render(build.prepare(
            json.loads(build.DATA.read_text(encoding="utf-8")),
            json.loads((build.ROOT / "banks.json").read_text(encoding="utf-8")),
            build.load_notes(build.NOTES, json.loads((build.ROOT / "banks.json").read_text(encoding="utf-8"))))
            | {"edgar": build.load_edgar(build.EDGAR, json.loads((build.ROOT / "banks.json").read_text(encoding="utf-8")))}))
        run = subprocess.run([node, str(build.ROOT / "tools" / "browser_check.js")], capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
