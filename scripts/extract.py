"""Read every Maryland Courts Domestic Violence Central Repository monthly report PDF under a folder and write
every table in it, for every case type, to one long CSV, plus a one-row-per-month log of what each file held.

    uv run python -I scripts/extract.py data/pdfs output

The PDFs come from the Courts' site and are read as untrusted input: run with -I, from the repo root.
"""
import csv
import re
import sys
from pathlib import Path

import pdfplumber

PLACES = ['Statewide', 'Allegany', 'Anne_Arundel', 'Baltimore', 'Baltimore_City', 'Calvert', 'Caroline', 'Carroll',
          'Cecil', 'Charles', 'Dorchester', 'Frederick', 'Garrett', 'Harford', 'Howard', 'Kent', 'Montgomery',
          'Prince_Georges', 'Queen_Annes', 'Saint_Marys', 'Somerset', 'Talbot', 'Washington', 'Wicomico', 'Worcester']
MONTHS = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST', 'SEPTEMBER', 'OCTOBER',
          'NOVEMBER', 'DECEMBER']
SECTIONS = {
    'Respondent Demographics (Sex) by Case Type': 'sex',
    'Respondent Demographics (Race) by Case Type': 'race',
    'Respondent Demographics (Age Range) by Case Type': 'age',
    'Grounds by Case Type Summary': 'grounds',
    'Denied & Dismissed Reasons for Final and Temporary Orders': 'denied_dismissed',
    'Hearings Representation by Case Type Summary': 'representation',
    'Forms of Relief Summary': 'relief',
    'Order Duration by Case Type': 'duration',
}
CASE_TYPES = {'DV PROTECTIVE', 'JUVENILE PEACE', 'PEACE'}
MARKER = 'Domestic Violence Monthly Summary Reporting'
FILE_RE = re.compile(r'DVCR_(.+)_(\d{4})_(\d{1,2})\.pdf$')
TOTAL_RE = re.compile(r'^(Total Orders|Total Final Orders for Period|Total Dismissed or Denied Orders):?\s*([0-9][0-9,]*)$')
TOTAL_ALL_RE = re.compile(r'^Total All:\s*([0-9][0-9,]*)?$')
ROW_RE = re.compile(r'^(.*?\S)\s+([0-9][0-9,]*)(?:\s+([0-9]*\.?[0-9]+))?$')
# Sections whose categories each count one order, so they add up to the case type's total.
ADDITIVE = {'sex', 'race', 'age', 'grounds', 'denied_dismissed', 'duration'}

ROW_FIELDS = ['place', 'year', 'month', 'section', 'case_type', 'category', 'count', 'percent', 'is_total', 'page']
LOG_FIELDS = ['place', 'year', 'month', 'file', 'status', 'pages', 'sections_found', 'stated_period', 'stated_place',
              'stated_matches_file', 'dv_protective_hearings', 'dv_protective_granted', 'checks_failed']


def num(s):
    return int(s.replace(',', ''))


def norm_place(s):
    return re.sub(r'[^A-Z]', '', s.upper().replace('SAINT', 'ST').replace('COUNTY', ''))


def read_pdf(path):
    """-> (rows, info). info: pages, the report's own period and place, sections found, any lines not understood."""
    rows, info = [], {'pages': 0, 'stated': set(), 'sections': [], 'unread': []}
    section = case = None
    with pdfplumber.open(path) as pdf:
        info['pages'] = len(pdf.pages)
        for pno, page in enumerate(pdf.pages, 1):
            lines = [re.sub(r'\s+', ' ', ln).strip() for ln in (page.extract_text() or '').splitlines()]
            lines = [ln for ln in lines if ln]
            if not any(MARKER in ln for ln in lines):
                continue
            i = next(k for k, ln in enumerate(lines) if MARKER in ln)
            title, stated = lines[i + 1], lines[i + 2]
            new_section = SECTIONS.get(title)
            if new_section is None:
                info['unread'].append(f'p{pno}: section "{title}"')
                section = case = None
                continue
            if new_section != section:
                section, case = new_section, None
                info['sections'].append(section)
            info['stated'].add(stated)
            started = False
            for ln in lines[i + 3:]:
                if ln.startswith('Generated:'):
                    break
                if ln in CASE_TYPES:
                    case, started = ln, True
                    continue
                m = TOTAL_ALL_RE.match(ln)
                if m:
                    started = True
                    if m.group(1):
                        rows.append(dict(section=section, case_type='ALL', category='Total All', count=num(m.group(1)),
                                         percent='', is_total=1, page=pno))
                    continue
                if case is None or not started and ln.endswith(('.', ')', ',')):
                    continue                                    # the section's description paragraph
                if ln.endswith('Count') or ln.endswith('Count Percent') or ln == 'Order Duration':
                    started = True
                    continue                                    # a table's column header
                m = TOTAL_RE.match(ln)
                if m:
                    rows.append(dict(section=section, case_type=case, category='Total', count=num(m.group(2)),
                                     percent='', is_total=1, page=pno))
                    started = True
                    continue
                m = ROW_RE.match(ln)
                if m and started and m.group(1).startswith('Total'):
                    info['unread'].append(f'p{pno}: a total line not recognized: "{ln}"')
                elif m and started:
                    rows.append(dict(section=section, case_type=case, category=m.group(1), count=num(m.group(2)),
                                     percent=m.group(3) or '', is_total=0, page=pno))
                elif started:
                    info['unread'].append(f'p{pno}: "{ln}"')
    return rows, info


def checks(rows):
    """Each additive table's categories against its own total; the sex and race totals against each other."""
    failed, tot, parts = [], {}, {}
    for r in rows:
        if r['case_type'] == 'ALL':
            continue
        k = (r['section'], r['case_type'])
        if r['is_total']:
            tot[k] = r['count']
        else:
            parts[k] = parts.get(k, 0) + r['count']
    for k, t in tot.items():
        if k[0] in ADDITIVE and k in parts and parts[k] != t:
            failed.append(f'{k[0]}/{k[1]}: parts {parts[k]} vs total {t}')
    for case in CASE_TYPES:
        a, b = tot.get(('sex', case)), tot.get(('race', case))
        if a is not None and b is not None and a != b:
            failed.append(f'{case}: sex total {a} vs race total {b}')
    return failed


def main(pdf_root, out):
    pdf_root, out = Path(pdf_root), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for p in pdf_root.rglob('*.pdf'):
        m = FILE_RE.match(p.name)
        if m:
            files[(m[1], int(m[2]), int(m[3]))] = p
    years = sorted({k[1] for k in files})
    all_rows, log = [], []
    for year in years:
        for month in range(1, 13):
            for place in PLACES:
                p = files.get((place, year, month))
                entry = dict(place=place, year=year, month=month, file=p.name if p else '')
                if p is None:
                    log.append({**entry, 'status': 'no report'})
                    continue
                try:
                    rows, info = read_pdf(p)
                except Exception as e:                       # a damaged or non-PDF file
                    log.append({**entry, 'status': f'unreadable: {type(e).__name__}'})
                    continue
                stated = sorted(info['stated'])
                sp = stated[0].split(' ', 2) if len(stated) == 1 else []
                ok = (len(sp) == 3 and sp[0].upper() == MONTHS[month - 1] and sp[1] == str(year)
                      and norm_place(sp[2]) == norm_place(place.replace('_', '')))
                dv = {(r['section'], r['is_total']): r['count'] for r in rows if r['case_type'] == 'DV PROTECTIVE'}
                case_rows = [r for r in rows if r['case_type'] != 'ALL']
                status = 'data' if case_rows else ('empty tables' if info['sections'] else 'no tables found')
                failed = checks(rows) + info['unread']
                log.append({**entry, 'status': status, 'pages': info['pages'],
                            'sections_found': ';'.join(info['sections']), 'stated_period': ' '.join(sp[:2]),
                            'stated_place': sp[2] if len(sp) == 3 else ' | '.join(stated), 'stated_matches_file': int(ok),
                            'dv_protective_hearings': dv.get(('sex', 1), ''),
                            'dv_protective_granted': dv.get(('relief', 1), ''), 'checks_failed': ' ; '.join(failed)})
                for r in rows:
                    all_rows.append(dict(place=place, year=year, month=month, **r))
    with open(out / 'monthly_tables.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, ROW_FIELDS)
        w.writeheader()
        w.writerows(all_rows)
    with open(out / 'monthly_file_log.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, LOG_FIELDS)
        w.writeheader()
        w.writerows(log)
    by = {}
    for e in log:
        by[e['status']] = by.get(e['status'], 0) + 1
    print(f'{len(log)} place-months, {len(all_rows)} table rows:', by)
    bad = [e for e in log if e.get('checks_failed') or e.get('stated_matches_file') == 0]
    print(f'{len(bad)} months with a failed check or a mislabeled report: see monthly_file_log.csv')


if __name__ == '__main__':
    main(*sys.argv[1:3])
