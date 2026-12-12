#!/usr/bin/env python3
"""Plan cited evidence for a new script and search only its uncovered claims."""
import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import re
from urllib.error import URLError
from urllib.parse import urlencode

from scout import download, read, write


def identity(value):
    value = value.strip().rstrip('/')
    doi = re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)', '', value, flags=re.I)
    if re.match(r'^10\.\d{4,}/', doi):
        return re.sub(r'^(10\.\d{4,})/+', r'\1/', doi).lower()
    return value


def crossref(query, known):
    url = 'https://api.crossref.org/works?' + urlencode({
        'query.bibliographic': query, 'rows': 8,
        'select': 'DOI,title,published,URL,type',
    })
    with download(url) as response:
        data = json.load(response)
    rows = []
    seen = set(known)
    for item in data['message']['items']:
        canonical = identity(item['DOI'])
        if canonical in seen or not item.get('title'):
            continue
        seen.add(canonical)
        rows.append({'doi': item['DOI'], 'title': item['title'][0], 'url': item['URL'],
                     'published': item.get('published', {}).get('date-parts'),
                     'status': 'candidate_metadata_only'})
    return rows


def index_bank(bank):
    aliases = {}
    grouped = defaultdict(list)
    for entry in bank:
        group = identity(entry['study_id'])
        if not group or not entry['finding'] or not entry['boundary'] or not entry['reference']:
            raise ValueError('Every study card needs identity, finding, boundary and reference')
        grouped[group].append(entry)
        for alias in [group, *entry.get('aliases', ())]:
            seen = aliases.setdefault(identity(alias), group)
            if seen != group:
                raise ValueError(f'Conflicting study alias {alias}')
    return aliases, grouped


def plan(bank, history, slate, as_of, discover=False):
    aliases, grouped = index_bank(bank)
    seen = defaultdict(set)
    emitted = set()
    used = defaultdict(set)
    for event in history:
        source = identity(event['study_id'])
        source = aliases.get(source, source)
        seen[(event['audience'], source)].add((event['work'], event['unit']))
        used[(event['audience'], event['work'])].add(source)

    results = []
    for brief in slate:
        key = (brief['audience'], brief['work'], brief['unit'])
        if key in emitted:
            raise ValueError(f'Duplicate slate unit {key}')
        emitted.add(key)
        audience, work, unit = key
        edition = (work, unit)
        choices = []
        selected_here = set()
        for slot in brief['slots']:
            eligible, omitted = [], []
            for source, entries in grouped.items():
                for entry in entries:
                    if slot['topic'] not in entry['topics']:
                        continue
                    if date.fromisoformat(entry['published']) > as_of:
                        continue
                    prior = seen[(audience, source)] - {edition}
                    same_work = source in used[(audience, work)] and bool(prior)
                    reason = ''
                    if slot.get('min_period_end') and (
                            not entry.get('period_end') or
                            date.fromisoformat(entry['period_end']) < date.fromisoformat(slot['min_period_end'])):
                        reason = 'outside observation window'
                    elif slot.get('scopes') and entry['scope'] not in slot['scopes']:
                        reason = 'outside scope'
                    elif slot.get('designs') and entry['design'] not in slot['designs']:
                        reason = 'method cannot support this claim'
                    elif slot.get('outcomes') and entry.get('outcome') not in slot['outcomes']:
                        reason = 'outcome differs from the claim'
                    elif source in selected_here and not slot.get('reuse_reason'):
                        reason = 'same study already selected for this unit'
                    elif (same_work or len(prior) >= brief.get('max_prior_uses', 2)) and not slot.get('reuse_reason'):
                        reason = 'repeated audience exposure'
                    if reason:
                        omitted.append({'study_id': source, 'reason': reason, 'prior_uses': len(prior)})
                    else:
                        eligible.append((len(prior), source, entry))
            choice = {'topic': slot['topic'], 'question': slot['question'], 'omitted': omitted}
            if eligible:
                _, source, entry = min(
                    eligible, key=lambda item: (
                        item[2]['scope'] != brief['scope'], item[0],
                        -date.fromisoformat(item[2]['published']).toordinal(), item[1],
                    ),
                )
                prior = seen[(audience, source)] - {edition}
                choice.update(status='selected', study_id=source, prior_uses=len(prior),
                              evidence=entry, reuse_reason=slot.get('reuse_reason') if prior or source in selected_here else None)
                selected_here.add(source)
                seen[(audience, source)].add(edition)
                used[(audience, work)].add(source)
            else:
                choice.update(status='research_gap', query=slot.get('query', ''),
                              next_step='Verify primary-source fit or script a hypothesis with a measurement plan')
                if discover and choice['query']:
                    try:
                        choice['discovery'] = crossref(choice['query'], {*aliases, *grouped})
                    except (URLError, TimeoutError, ValueError, KeyError) as error:
                        choice['discovery_error'] = str(error)
            choices.append(choice)
        results.append({'work': work, 'unit': unit, 'audience': audience, 'slots': choices})
    return {'as_of': as_of.isoformat(), 'plans': results}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--bank', type=Path, required=True)
    cli.add_argument('--history', type=Path, required=True)
    cli.add_argument('--slate', type=Path, required=True)
    cli.add_argument('--as-of', type=date.fromisoformat, default=date.today())
    cli.add_argument('--discover', action='store_true', help='Send public gap search terms to Crossref')
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    result = plan(read(args.bank), read(args.history), read(args.slate), args.as_of, args.discover)
    write(args.out, result)
    slots = [slot for brief in result['plans'] for slot in brief['slots']]
    print(f"{sum(slot['status'] == 'selected' for slot in slots)} of {len(slots)} evidence slots filled")
