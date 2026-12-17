"""From extract.py's monthly tables, build (1) the annual Datahub files for "# of Domestic violence protection
orders" in the GOC Datahub dataset standard (v1 draft, 29 columns), statewide and by county, and (2) the gap report.

    uv run python scripts/build.py output

A year is built only from 12 months of reports. A year missing a month keeps its row, blank, `withheld`, with the
missing months in `comment`: a sum of 11 months is not the year's count.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

MEASURE = '# of Domestic violence protection orders'
COLUMNS = ['timeperiod', 'startdate', 'enddate', 'actualvalue', 'targetvalue', 'forecastvalue', 'geography',
           'category', 'subcategory', 'comment', 'measurename', 'numeratormeasurename', 'denominatormeasurename',
           'subcategorylabel', 'numerator', 'denominator', 'marginoferror', 'value_status', 'numeratortargetvalue',
           'numeratorforecastvalue', 'numeratormarginoferror', 'numeratorcomment', 'denominatortargetvalue',
           'denominatorforecastvalue', 'denominatormarginoferror', 'denominatorcomment', 'geography_code',
           'valuetype', 'confidencelevel']
# The Courts' file name -> (the standard's place name, its FIPS code), in the standard's row order.
PLACES = {
    'Statewide': ('Maryland', '24'), 'Allegany': ('Allegany', '24001'), 'Anne_Arundel': ('Anne Arundel', '24003'),
    'Baltimore': ('Baltimore County', '24005'), 'Calvert': ('Calvert', '24009'), 'Caroline': ('Caroline', '24011'),
    'Carroll': ('Carroll', '24013'), 'Cecil': ('Cecil', '24015'), 'Charles': ('Charles', '24017'),
    'Dorchester': ('Dorchester', '24019'), 'Frederick': ('Frederick', '24021'), 'Garrett': ('Garrett', '24023'),
    'Harford': ('Harford', '24025'), 'Howard': ('Howard', '24027'), 'Kent': ('Kent', '24029'),
    'Montgomery': ('Montgomery', '24031'), 'Prince_Georges': ("Prince George's", '24033'),
    'Queen_Annes': ("Queen Anne's", '24035'), 'Saint_Marys': ("St. Mary's", '24037'),
    'Somerset': ('Somerset', '24039'), 'Talbot': ('Talbot', '24041'), 'Washington': ('Washington', '24043'),
    'Wicomico': ('Wicomico', '24045'), 'Worcester': ('Worcester', '24047'), 'Baltimore_City': ('Baltimore City', '24510'),
}
MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December']
# The two counts the reports give for DV protective orders, and where each comes from.
SERIES = {
    'all_final_order_hearings': ('sex', 'race'),   # every final-order hearing, any outcome; by sex and race
    'granted_final_orders': ('relief',),            # granted final orders only; no sex or race given
}
BREAKDOWN = {'sex': 'Sex', 'race': 'Race/ethnicity'}


CATEGORY_ORDER = ['Race/ethnicity', 'Sex']             # the standard's breakdown_axes order
LAST = ('OTHER', 'UNDETERMINED', 'UNKNOWN')             # the standard: Unknown or Other last within a category


def row_order(key):
    label, sub = key
    return CATEGORY_ORDER.index(label), sub.upper() in LAST, sub


def read(path):
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def months_text(ms):
    return ', '.join(MONTH_NAMES[m - 1] for m in sorted(ms))


def main(out):
    out = Path(out)
    log = read(out / 'monthly_file_log.csv')
    tables = read(out / 'monthly_tables.csv')
    # a report that failed a check doesn't count, so a layout change can't reach the annual files as data
    status = {(e['place'], int(e['year']), int(e['month'])):
              'failed a check' if e['status'] == 'data' and (e['checks_failed'] or e['stated_matches_file'] == '0')
              else e['status'] for e in log}
    years = sorted({k[1] for k in status})

    # (series, place, year) -> {(subcategorylabel, subcategory): count}, from the DV protective tables
    sums = defaultdict(lambda: defaultdict(int))
    for r in tables:
        if r['case_type'] != 'DV PROTECTIVE':
            continue
        y, place, sec = int(r['year']), r['place'], r['section']
        for series, secs in SERIES.items():
            if sec not in secs:
                continue
            if r['is_total'] == '1' and sec == secs[0]:
                sums[(series, place, y)][('All', 'All')] += int(r['count'])
            elif r['is_total'] == '0' and sec in BREAKDOWN:
                sums[(series, place, y)][(BREAKDOWN[sec], r['category'])] += int(r['count'])

    for series in SERIES:
        for level, places in (('Statewide', ['Statewide']), ('County', [p for p in PLACES if p != 'Statewide'])):
            rows = []
            for y in sorted(years, reverse=True):
                for place in places:
                    name, code = PLACES[place]
                    missing = [m for m in range(1, 13) if status.get((place, y, m)) != 'data']
                    base = dict.fromkeys(COLUMNS, '')
                    base.update(timeperiod=str(y), startdate=f'01/01/{y}', enddate=f'12/31/{y}', geography=name,
                                category=level, measurename=MEASURE, geography_code=code)
                    groups = sums.get((series, place, y), {})
                    keys = [('All', 'All')] + sorted((k for k in groups if k != ('All', 'All')), key=row_order)
                    for label, sub in keys:
                        row = dict(base, subcategorylabel=label, subcategory=sub)
                        if missing:
                            gone = [m for m in missing if status.get((place, y, m)) == 'no report']
                            bad = [m for m in missing if status.get((place, y, m)) == 'failed a check']
                            empty = [m for m in missing if m not in gone and m not in bad]
                            why = []
                            if gone:
                                why.append(f'no report for {months_text(gone)}')
                            if empty:
                                why.append(f'report with empty tables for {months_text(empty)}')
                            if bad:
                                why.append(f'report that failed a check for {months_text(bad)}')
                            row.update(value_status='withheld', comment=f'GOC: {len(missing)} of 12 months missing '
                                       f'({"; ".join(why)}).')
                        else:
                            row.update(actualvalue=groups.get((label, sub), 0), value_status='ok',
                                       valuetype='Complete records')
                        rows.append(row)
            path = out / 'annual' / f'M-0078_{series}_{level.lower()}.csv'
            path.parent.mkdir(exist_ok=True)
            with open(path, 'w', newline='') as f:
                w = csv.DictWriter(f, COLUMNS)
                w.writeheader()
                w.writerows(rows)
            print(path, len(rows), 'rows')

    # The gap report: every place-month that isn't a report with data, and the county-sum check.
    gaps = [dict(place=e['place'], year=e['year'], month=e['month'], status=e['status'],
                 note=e.get('checks_failed', '') or ('' if e.get('stated_matches_file') in ('1', '', None)
                                                     else f"report says {e['stated_period']} {e['stated_place']}"))
            for e in log if e['status'] != 'data' or e.get('checks_failed') or e.get('stated_matches_file') == '0']
    with open(out / 'gaps.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, ['place', 'year', 'month', 'status', 'note'])
        w.writeheader()
        w.writerows(gaps)

    hearings = {(e['place'], int(e['year']), int(e['month'])): e['dv_protective_hearings'] for e in log}
    county_check = []
    for y in years:
        for m in range(1, 13):
            state = hearings.get(('Statewide', y, m))
            counties = [hearings.get((p, y, m)) for p in PLACES if p != 'Statewide']
            if state in ('', None) or any(c in ('', None) for c in counties):
                continue
            total = sum(int(c) for c in counties)
            county_check.append(dict(year=y, month=m, statewide=state, counties_sum=total,
                                     difference=total - int(state)))
    with open(out / 'statewide_vs_counties.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, ['year', 'month', 'statewide', 'counties_sum', 'difference'])
        w.writeheader()
        w.writerows(county_check)
    print(len(gaps), 'gap rows;', sum(1 for c in county_check if c['difference']), 'of', len(county_check),
          'months where the counties do not add to the statewide count')


if __name__ == '__main__':
    main(sys.argv[1])
