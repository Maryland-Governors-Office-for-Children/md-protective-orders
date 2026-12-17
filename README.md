# Maryland domestic violence protective orders: annual counts from the Judiciary's monthly reports

This repository shows what can be pulled from the Maryland Judiciary's public monthly domestic violence reports.
The Governor's Office for Children (GOC) built it as a demonstration for the Judiciary: a script reads every table in
10 years of reports (2016 to 2025, for the state and all 24 counties), checks each one, and turns the results into
annual counts of domestic violence (DV) protective orders. It also lists the months that have no report, or a report
with blank tables, so the Judiciary and GOC can close those gaps together.

GOC uses these counts for "# of Domestic violence protection orders", a measure on its ENOUGH Datahub. The Datahub
tracks conditions for children and families in Maryland communities where at least 30% of children live in poverty.
The scripts can be rerun each year when the Judiciary publishes a new year of reports.

Every count here is as the Judiciary published it. Nothing is hidden or rounded.

## The source

The Administrative Office of the Courts publishes a "Domestic Violence Monthly Summary Reporting" PDF each month for
the state and for each of the 24 counties (Baltimore City counts as one). The files are named
`DVCR_<place>_<year>_<month>.pdf`, at `https://www.mdcourts.gov/data/dv/DVCR_<place>_<year>_<month>.pdf` (for
example, `DVCR_Statewide_2024_12.pdf`). [What the reports hold](docs/report-contents.md) describes their 8 sections.

The reports give 2 different counts of DV protective orders:

- **All final-order hearings**, whatever the outcome. Sex and race of the respondent are given for this count.
- **Granted final orders** only. Sex and race are not given for this count.

GOC builds both. All final-order hearings is the Datahub's main count, because it is the one with sex and race, and
it is the count the Datahub has shown in past years. Granted final orders sits beside it, so readers can see how
many hearings ended in an order.

| Year | All final-order hearings | Granted final orders |
|---|---|---|
| 2016 | 22,554 | 10,332 |
| 2017 | 22,344 | 10,396 |
| 2018 | 22,116 | 10,652 |
| 2019 | 24,804 | 13,811 |
| 2020 | 22,343 | 10,248 |
| 2021 | 24,587 | 10,507 |
| 2022 | 24,163 | 10,550 |
| 2023 | 24,982 | 10,833 |
| 2024 | 24,738 | 10,700 |
| 2025 | Not complete: no September report | Not complete: no September report |

These are statewide figures, the sum of each year's 12 monthly reports.

## Which months are missing

We read 3,000 place-months: 25 places, 12 months a year, 2016 to 2025.

| What we found | Place-months |
|---|---|
| A report with data | 2,961 |
| A report whose tables are blank | 13 |
| No report | 26 |

**No report:**
- September 2025, for the state and all 24 counties;
- Caroline County, January 2021.

**A report with blank tables.** The file exists, but every table is empty. It may mean no hearings that month, or
data that wasn't recorded:
- Kent County: February, June, July, August, September and October 2017; April 2018; April and May 2020;
- Caroline County: April and May 2020;
- Garrett County: April and May 2020.

The full list is in [`output/gaps.csv`](output/gaps.csv).

**The counties and the state.** The county reports add up to the statewide report almost exactly. Of the 106 months
with a report for every county, they match in 102 and differ by 1 or 2 hearings in the other 4: October 2016, April
2017, April 2019 and November 2023 ([`output/statewide_vs_counties.csv`](output/statewide_vs_counties.csv)).

### Questions for the Judiciary

GOC is asking the Judiciary:

1. Is a September 2025 report coming, and is there one for Caroline County in January 2021?
2. Do the blank reports above mean no final-order hearings that month, or data that wasn't recorded?
3. Can the Judiciary give granted final orders by respondent sex and race?

## How it works

1. **Get the PDFs.** Put each report in `data/pdfs/<place>/<year>/`, named as the Judiciary names it. The Judiciary's website
   blocks automated downloads, so new reports are downloaded by hand. The PDFs aren't stored in this repository.
2. **Extract every table.** `scripts/extract.py` reads every section of every report, for all 3 case types (DV
   protective, peace and juvenile peace orders). It checks each report 3 ways:
   - each table's groups add up to its total, where they should;
   - the sex table and the race table give the same total;
   - the month and place printed on the report match its file name.

   A report also fails if it has a line the script can't read, such as a total line it doesn't recognize. A
   report that fails isn't counted: its year is marked `withheld`, and the month is listed in `output/gaps.csv`. That
   way a change in the reports' layout can't slip through as data. All 2,974 reports passed every check.
3. **Build the annual files.** `scripts/build.py` adds up the months into annual counts, statewide and by county, in
   GOC's standard layout for Datahub datasets: one row per year, place and group, with each value's status. A year
   missing any month's report is left blank, marked `withheld`, and its comment names the missing months: 11 months of
   reports don't make a year.

```bash
uv sync
uv run python -I scripts/extract.py data/pdfs output
uv run python scripts/build.py output
```

## The outputs

| File | What it holds |
|---|---|
| `output/monthly_tables.csv` | Every row of every table in every report: place, year, month, section, case type, category, count and percent |
| `output/monthly_file_log.csv` | One row per place and month: whether a report exists, what it held, and the results of the checks |
| `output/annual/M-0078_all_final_order_hearings_statewide.csv`, `..._county.csv` | Annual counts of all final-order hearings, with sex and race |
| `output/annual/M-0078_granted_final_orders_statewide.csv`, `..._county.csv` | Annual counts of granted final orders |
| `output/gaps.csv` | Every place and month with no report or a report with blank tables |
| `output/statewide_vs_counties.csv` | For each month with every county's data: the counties added up, compared with the statewide count |

Sex and race labels are kept as the Judiciary writes them. A group that doesn't appear in any month's report for a place
has no row for that year.

## License

The code is under the [MIT License](LICENSE). The counts in `output/` come from the Maryland Judiciary's public
monthly reports; the license doesn't change who owns that data. Please cite the Judiciary as the source.
