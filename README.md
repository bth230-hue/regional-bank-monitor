# Regional Bank Monitor

Open **site/index.html** in a browser to use the dashboard immediately. Select a bank, quarter and metric to update the chart, research note and peer comparison. Everything below runs in the browser:

- **Peer group.** Tick the banks to compare against. Medians, gaps, deposit flags and the CSV recalculate live. Every bank is selected by default. With one peer, the page names that bank instead of a median. With none, it shows "Insufficient peer data" everywhere, including the CSV.
- **Deposit review threshold.** A slider sets how far below the peer median deposit growth must fall, two quarters in a row, to raise a flag. The default is 2.0 percentage points. The flag, research note and brief state how many straight quarters the bank has been beyond the threshold and when the run started.
- **Stress test.** Enter an uninsured deposit outflow from 0 to 100%. Other entries are rejected with a message. The page estimates each bank's CET1 ratio after selling securities at quarter-end fair value to pay for it. The assumptions are listed under **Sources, calculations and underlying balances**.
- **Phones.** Below 700 px wide the table opens in a compact view: the selected metric, its change since last quarter and its rank in the group, with a button for the full table. Bank names stay fixed while the table scrolls sideways at every width, and tapping a metric heading scrolls back to the chart.
- **Two-metric scatterplot.** Under the peer table, pick any two metrics (deposit growth against cost of deposits by default). Every bank is a labeled dot, the selected bank is highlighted, dashed lines mark its peer medians, and selecting a dot switches to that bank.
- **Ranks.** Ranks run highest first among the selected bank and its peers. Banks with equal values at the displayed precision share a rank, shown as "T-3 of 12".
- **Copy for AI.** A button in the research panel copies a plain-text prompt for the selected bank and quarter: every metric with its changes, peer median and rank, pro forma labels, flags, merger and one-time notes, the peer group, metric definitions, instructions to use only these figures and give no investment advice, and the current research question. Private notes are never included. If the clipboard is blocked, the text appears in a box to copy by hand.
- **Private notes.** Type a note for any bank and quarter in the research panel. It is saved in this browser's local storage only, so it never reaches the repository or the published page.
- **Earnings banner.** When a parent has filed an earnings release (8-K, Item 2.02) for a quarter the FDIC data does not cover yet, a banner links to it. The offline report uses free public FDIC data. An account is needed only for the optional hosted workflow.

The included Q3 2026 snapshot covers the lead banks of 12 regional bank holding companies: Regions, Citizens, KeyBank, M&T, Huntington, Fifth Third, First Citizens, Zions, First Horizon, East West, Pinnacle and Western Alliance. All four new risk measures are populated for 240 observations over 20 quarters. Four starting quarters provide prior-year comparisons, which leaves 16 selectable periods. The chart displays up to eight periods at a time.

Webster is not included. Santander Bank absorbed Webster Bank, N.A. (certificate 18221) on August 20, 2026, so it filed no call report for Q3 2026. Western Alliance takes its place.

Several banks grew through whole-bank acquisitions during the window: First Citizens (CIT in January 2022, Silicon Valley Bridge Bank in March 2023), Citizens (Investors, April 2022), M&T (People's United, April 2022), Huntington (Veritex, October 2025, and Cadence, February 2026), Pinnacle (Synovus, January 2026) and Fifth Third (Comerica, February 2026). First Citizens also bought United Fidelity Bank, fsb from the FDIC in November 2026. These deals are listed under `mergers` in `banks.json`, and `notes.json` links each affected quarter to the merger announcement. In those quarters deposit and loan growth are pro forma: the year-ago base adds the acquired bank's own FDIC balances, so the figure measures organic growth and the bank stays in every peer median. Pro forma values are marked in the table, CSV and research note, which also gives the reported figure. FDIC-assisted purchases of failed banks (SVB and United Fidelity) are the exception. The buyer took only part of the failed bank, so a whole-bank base would be wrong, and the acquirer stays out of the growth medians, marked "includes acquisition". The same fallback applies if a target has no FDIC history for the year-ago quarter.

## Quick check for Q3 2026

| Operating bank | Estimated uninsured / domestic deposits | CET1 ratio | Securities losses / CET1 | CRE proxy / capital |
|---|---:|---:|---:|---:|
| Regions | 38.94% | 11.59% | 14.43% | 64.54% |
| Citizens | 47.84% | 12.02% | 18.98% | 93.44% |
| KeyBank | 52.42% | 12.23% | 25.67% | 66.64% |
| M&T | 48.65% | 11.68% | 11.43% | 109.60% |
| Huntington | 33.10% | 11.95% | 20.76% | 81.97% |
| Fifth Third | 46.46% | 11.74% | 19.84% | 67.76% |
| First Citizens | 36.18% | 12.15% | 11.78% | 87.11% |
| Zions | 47.08% | 11.77% | 22.77% | 154.84% |
| First Horizon | 44.13% | 10.88% | 14.15% | 149.86% |
| East West | 55.50% | 13.67% | 19.68% | 206.03% |
| Pinnacle | 50.71% | 11.08% | 11.14% | 219.92% |
| Western Alliance | 39.73% | 11.45% | 19.09% | 163.06% |

**Executive brief** prints a one-page Letter summary of the selected bank, quarter and metric: headline, summary, an eight-quarter chart with peer counts, a table that follows the metric's category (funding and profitability; credit quality with noncurrent loans, adjusted noncurrent loans, net charge-offs, reserve coverage and CRE; or capital with CET1, securities losses, return on assets, loan growth and uninsured deposits), what to watch with one question for that category, the comparison group and sources. **Full report** (or the browser's own print command) prints every metric, the stress test and the methodology in landscape. Neither ever includes private notes. Choose **Save as PDF** in the print dialog to export. **Export CSV** saves all banks and quarters. Balances are in thousands of US dollars. Percentage fields use percentage units, so 11.59 means 11.59%. In Excel, divide by 100 before applying Percentage format. The source URL and retrieval date in UTC are in **Sources, calculations and underlying balances** and the snapshot file.

## What it tracks

| Group | Metrics | FDIC inputs |
|---|---|---|
| Growth | Year-over-year deposit and net loan growth | DEP, LNLSNET |
| Profitability | Quarterly annualized net interest margin and return on assets, quarterly efficiency | NIMYQ, ROAQ, EEFFQR |
| Credit | Noncurrent loans (also excluding U.S. government-guaranteed loans), quarterly annualized net charge-offs, reserve coverage of noncurrent loans (also excluding guaranteed loans), and estimated CRE exposure relative to risk-based capital | NCLNLSR, (NCLNLS − P9GTY − NAGTY − P9GTYGNM − NAGTYGNM) / LNLSGR, NTLNLSQR, LNATRES / NCLNLS and the same with guaranteed loans removed, and (LNRECONS + LNREMULT + LNRENROT) / RBC |
| Funding | Net loans / deposits, noninterest-bearing share, estimated uninsured share, quarterly annualized cost of deposits | LNLSDEPR, DEPNIDOM / DEPDOM, DEPUNINS / DEPDOM, 4 × (EDEPDOMQ + EDEPFORQ) / DEP2 |
| Capital | CET1 ratio and net unrealized securities losses relative to CET1 | RBCT1CER and (SCAA − SCAF + SCHA − SCHF) / RBCT1C |

- **Single-quarter basis.** Income and loss ratios use only FDIC quarterly fields, annualized by multiplying by four. Year-to-date fields are never mixed in. Cost of deposits divides by DEP2, the average of the current and prior quarter-end total deposits. Reserve coverage uses quarter-end balances and is blank when a bank reports no noncurrent loans.
- **Peer counts and gap changes.** Each peer median shows how many banks it includes. When the gap to peers changes from the prior quarter, the research note splits the change into the bank's own move and the peer median's move, and says when the set of banks in the median changed.
- **Research notes.** Each generated note has three parts. *What changed* gives the figure, the peer comparison and how the gap moved. *What explains it* splits the gap change and reads related measures together, for example deposit growth with the cost of deposits, the noninterest-bearing share and the uninsured share, or return on assets with the margin, efficiency and charge-offs. *Why it matters* says what the measure means for an investor. The note ends with one research question, replaced by the `notes.json` question when there is one. No number appears twice in a note.
- **Guaranteed loans.** The Call Report lists the guaranteed portion of past-due and nonaccrual loans and, separately, rebooked GNMA loans. Both are removed for the adjusted ratios. Rebooked GNMA loans are treated as fully guaranteed. This explains most of Western Alliance's low headline coverage in Q3 2026: 27% on all noncurrent loans, 93% excluding guaranteed ones.
- **Entity and peer selection.** Figures are for operating banks. Tickers identify the listed parents. Check parent filings separately. Each unweighted peer median excludes the selected bank and missing values. The historical comparison uses the selected cohort and includes revisions. It is unsuitable for point-in-time backtests.
- **Growth.** Compare each balance with the same quarter a year earlier. When one of a bank's listed mergers closed after the year-ago quarter end and on or before the current quarter end, growth is pro forma: current balance / (acquirer year-ago balance + target year-ago balance) − 1, using DEP and LNLSNET for the target's FDIC certificate. Reported growth is kept in the CSV. Deals marked `"assisted": true` (FDIC-assisted purchases of part of a failed bank) and targets without a year-ago FDIC record fall back to the old rule: the acquirer's growth is shown as reported, marked "includes acquisition", and left out of the deposit and loan growth medians. Other metrics use every bank. A gap of at least two percentage points below the peer median for two consecutive quarters triggers a deposit review. ACTEVT codes in the last four quarters prompt a [structure history check](https://banks.data.fdic.gov/bankfind-suite/oscr). A code alone cannot quantify how acquisitions or sales affected growth.
- **CRE concentration.** The proxy includes construction and land development, multifamily, and non-owner-occupied nonfarm nonresidential loans. It omits certain CRE exposures without real estate collateral. The [2006 interagency guidance, page 7](https://www.federalreserve.gov/Boarddocs/srletters/2007/SR0701a2.pdf#page=7) pairs at least 300% of total risk-based capital with at least 50% growth in CRE loan balances over 36 months. The report tests this pair on its proxy only. A separate construction and land screen and other considerations can also prompt review. Growth is blank without a valid balance 12 quarters earlier. The flag is a research prompt and cannot determine regulatory status.
- **Securities losses.** The combined pre-tax gap between amortized cost and fair value for available-for-sale and held-to-maturity securities is divided by reported CET1 capital. Negative values indicate net gains. Tax effects, prior recognition and regulatory treatment can make the actual capital impact different. See the [FDIC examination manual](https://www.fdic.gov/resources/supervision-and-examinations/examination-policies-manual/risk-management-manual-complete.pdf#page=164).

## Run it on a laptop

Use Python 3.10 or later. No external packages are required. Open a terminal in the extracted folder containing this file. On Windows, use `py` if `python3` is unavailable.

```sh
python3 -m unittest -v        # 44 checks; the browser check runs only with Node.js and Playwright
node tools/browser_check.js   # the browser checks on their own
python3 build.py              # rebuild from the saved snapshot
python3 build.py --refresh    # download, validate and rebuild
```

Open the newly built `site/index.html` to see updates. A separately downloaded HTML file stays a snapshot. When the data are unchanged, the program preserves the stored retrieval date and generates an identical report. The GitHub Actions log shows each attempted check.

## Choose banks and add research notes

Edit `banks.json`. Each record links an FDIC certificate number to a display name and the parent’s ticker, name and SEC CIK.

```json
{"cert":12368,"label":"Regions Bank","ticker":"RF","parent":"Regions Financial","cik":1281761}
```

Record whole-bank acquisitions in an optional `mergers` list on the acquiring bank. Each entry gives the target's FDIC certificate, its name and the close date from the FDIC structure history. Add `"assisted": true` for an FDIC-assisted purchase of a failed bank. A refresh downloads each target's historical DEP and LNLSNET for pro forma growth.

```json
{"cert":6672,"label":"Fifth Third Bank","ticker":"FITB","parent":"Fifth Third Bancorp","cik":35527,
 "mergers":[{"cert":983,"target":"Comerica Bank","closed":"2026-02-01"}]}
```

Find certificates in [BankFind](https://banks.data.fdic.gov/bankfind-suite/bankfind) and CIKs in [EDGAR](https://www.sec.gov/edgar/search/). Select at least four comparable banks with continuous data back to Q4 2021. Delete or update notes for removed banks before refreshing. Verify the legal name and two quarters in a [BankFind financial report](https://banks.data.fdic.gov/bankfind-suite/financialreporting).

`notes.json` contains an optional list of source-linked research questions. Add an entry like the following to that list.

```json
{"cert":12368,"quarter":"20260930","metric":"dep",
 "question":"How did the bank’s deposit mix change?",
 "link":"https://www.sec.gov/Archives/edgar/data/1281761/000128176126000063/rf-2026930xexhibit991.htm",
 "link_label":"Read the Regions Financial release"}
```

Use one of `dep, loan, nim, eff, ncl, cre, ldr, mix, unins, cet1, aoci, roa, cod, nco, cov, ncla, cova`. Add `"one_off": true` to mark a quarter with a one-time item. The table then labels that metric, or the whole bank row when the note has no metric. The key `aoci` is retained for compatibility and identifies the securities-loss comparison. The metric differs from reported AOCI. Omit the metric to supply a default for the bank and quarter. Specific notes take precedence. Only HTTPS links are supported.

## Turn on automatic updates

No GitHub site has been published as part of this package. The supplied workflow runs on the main branch every Tuesday at 13:17 UTC after setup. It also runs manually and when the watchlist, notes, template, builder or workflow changes.

1. Create a public GitHub repository on a free account. Anyone can see the files. Remove confidential content, including private research notes, before uploading.
2. Put the contents of the extracted project at the repository root on `main`, including the hidden `.github/workflows/refresh.yml`. If browser upload skips it, use **Add file → Create new file** and enter that exact path, then paste the workflow contents.
3. In **Settings → Pages**, set **Source** to **GitHub Actions**.
4. Open **Actions → Weekly bank report → Run workflow** and select `main`. Check the run summary for the published URL and open it to verify the quarter and figures.

The job needs permission to write its generated files to main. It commits the report and snapshot together with a plain push when there are changes. It records the month of the most recent successful check in `data/checked.txt`. If another edit moves main or branch protection blocks a push, check the failure log and rerun from the latest revision. A validation failure leaves the previously published report in place. Schedules may start late, and GitHub can disable them after 60 days of inactivity in a public repository. Check the Actions tab monthly.

## Profile links and share card

`site.json` holds the public URL and your name for the About section and link previews. The `linkedin` and `github` keys show `[paste your URL]` on the page until you replace each with a full https:// URL, which turns it into a link. Delete a key to hide it. The URL must be the published GitHub Pages address, ending in `/`, because LinkedIn and X need an absolute address for the preview image.

The preview image (`site/preview.png`, 1200 × 630) and the PNG icons are saved in the repository. After a visible change to the page, rebuild them with `python3 build.py && node tools/preview.js`. That needs Node.js and Playwright. To check how a link will look, paste the page URL into the [LinkedIn Post Inspector](https://www.linkedin.com/post-inspector/). It also refreshes LinkedIn's cached preview.

## Earnings release check

`.github/workflows/edgar.yml` runs `edgar.py` every day at 12:41 UTC. It reads each parent's filing list from SEC EDGAR, keeps 8-K filings that report Item 2.02 (results of operations) back to the Q4 2021 results, reading the older pages of each filing history, and saves them to `data/edgar.json` when the list changes. A parent's former CIK, listed as `former_ciks` in `banks.json` (legacy Pinnacle, CIK 1115055, before the Synovus merger), is read for quarters before the change. A release covers the quarter that ended 10 to 75 days before it was filed. Each quarter links to the earliest release that covers it, and to the parent's EDGAR filings page when none does, so a quarter never links to another quarter's release. The page is then rebuilt from the saved FDIC snapshot and republished. The SEC asks automated clients to identify themselves, so add a repository variable named `SEC_USER_AGENT` under **Settings → Secrets and variables → Actions → Variables**, with a name and contact email such as `Example Research admin@example.com`. The check stops with a message until it is set. To run it by hand: `SEC_USER_AGENT="Name email@example.com" python3 edgar.py`.

The FDIC API sends `Access-Control-Allow-Origin: *`, so a browser page can also call it directly. The monitor still uses a saved, validated snapshot.

## Data checks

The builder rejects duplicate rows, gaps in history, incomplete downloads, missing core fields and invalid denominators. It cross-checks net loans to deposits within one basis point. A partial newest quarter stays pending until all banks report. The last complete quarter cannot move backwards for the same watchlist.

Missing risk inputs produce gaps and are excluded from the peer median. For an unchanged watchlist, loss of a whole previously populated input column stops a refresh. If FDIC revises shared data fields, the previous snapshot is saved to `data/previous.json`. The fetch limit is 1,000 records. Implement pagination before expanding past that size.

[FDIC BankFind API](https://api.fdic.gov/banks/docs/) · [Field definitions](https://api.fdic.gov/banks/docs/risview_properties.yaml) · [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Pages workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

