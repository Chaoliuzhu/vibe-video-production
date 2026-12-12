#!/usr/bin/env python3
"""Discover Free Music Archive tracks and verify each recording's license."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit

from scout import download, run, sha, write

HOST = 'freemusicarchive.org'
FILE_HOST = 'files.freemusicarchive.org'
LIMIT_BYTES = 24 * 1024 * 1024
LICENSES = {
    'https://creativecommons.org/publicdomain/zero/1.0/': 'CC0-1.0',
    'https://creativecommons.org/licenses/by/4.0/': 'CC-BY-4.0',
}


def official(url, host, prefix='/'):
    parts = urlsplit(url)
    return parts.scheme == 'https' and parts.netloc == host and parts.path.startswith(prefix)


class ArchivePage(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tracks = {}
        self.licenses = set()
        self.links = set()
        self.feed(source.decode('utf-8'))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'data-track-info' in attrs:
            track = json.loads(attrs['data-track-info'])
            if track.get('id') is not None:
                self.tracks[str(track['id'])] = track
        href = attrs.get('href') or ''
        if tag == 'a' and 'license' in (attrs.get('rel') or '').split():
            self.licenses.add(href)
        if tag == 'a' and official(href, HOST, '/genre/'):
            self.links.add(href.rsplit('/', 2)[-2].replace('_', ' '))


def read_page(url):
    with download(url) as response:
        if not official(response.url, HOST):
            raise ValueError('Page redirected outside the official archive')
        data = response.read(3_000_001)
    if len(data) > 3_000_000:
        raise ValueError('Archive page exceeds the metadata size limit')
    return data, ArchivePage(data)


def inspect(track, allowed):
    url = track['url']
    if not official(url, HOST, '/music/'):
        raise ValueError('Expected an official track page')
    source, page = read_page(url)
    track = page.tracks.get(str(track['id']), {})
    if not track.get('artistName') or not official(track.get('fileUrl', ''), FILE_HOST):
        raise ValueError('Official recording and artist could not be confirmed')
    if len(page.licenses) != 1:
        raise ValueError('Track has missing or ambiguous license links')
    license_url = next(iter(page.licenses))
    license_id = LICENSES.get(license_url)
    if license_id not in allowed:
        raise ValueError(f'License not allowed: {license_url}')
    return {'id': str(track['id']), 'title': track['title'], 'author': track['artistName'],
            'album': track.get('albumTitle'), 'genres': sorted(page.links),
            'page': url, 'file': track['fileUrl'], 'license': license_id,
            'license_url': license_url, 'checked_at': datetime.now(timezone.utc).isoformat(),
            'license_page_sha256': hashlib.sha256(source).hexdigest(),
            'attribution_required': license_id == 'CC-BY-4.0'}


def words(value):
    return set(re.findall(r'[a-z][a-z0-9]+', value.lower()))


def search(args):
    pool = {}
    errors = []
    for query in args.query:
        url = 'https://' + HOST + '/search?' + urlencode({'quicksearch': query})
        try:
            _, page = read_page(url)
            if not page.tracks:
                errors.append({'query': query, 'reason': 'No structured track results'})
            for ident, track in list(page.tracks.items())[:args.per_query]:
                pooled = pool.setdefault(ident, {'track': track, 'queries': []})
                pooled['queries'].append(query)
        except (URLError, TimeoutError, ValueError) as error:
            errors.append({'query': query, 'reason': str(error)})

    allowed = {'CC0-1.0', 'CC-BY-4.0'} if args.allow_credit else {'CC0-1.0'}

    def verify(item):
        try:
            result = inspect(item['track'], allowed)
        except (URLError, TimeoutError, ValueError) as error:
            return None, {'page': item['track'].get('url'), 'reason': str(error)}
        tags = words(' '.join([result['title'], result['album'] or '', *result['genres']]))
        result['matched_terms'] = sorted(tags & words(args.mood))
        result['queries'] = item['queries']
        return result, None

    with ThreadPoolExecutor(max_workers=4) as jobs:
        checked = list(jobs.map(verify, pool.values()))
    candidates = [result for result, _ in checked if result]
    candidates.sort(key=lambda row: (-len(row['matched_terms']), row['attribution_required'], row['id']))
    write(args.out, {'provider': HOST, 'mood': args.mood, 'queries': args.query,
                     'license_verified_candidates': candidates, 'errors': errors,
                     'rejected': [error for _, error in checked if error],
                     'editorial_status': 'Audition before assigning a track or confirming instrumental fit'})
    print(f'{len(candidates)} license-verified tracks from {len(pool)} candidates')


def fetch(args):
    data = json.loads(args.inventory.read_text())
    item = next((item for item in data['license_verified_candidates'] if item['id'] == args.id), None)
    if item is None:
        raise ValueError(f'{args.id} is missing from the verified inventory')
    checked = inspect({'id': args.id, 'url': item['page']}, {item['license']})
    if checked['file'] != item['file']:
        raise ValueError('The archive recording changed after selection')
    args.out.mkdir(parents=True, exist_ok=True)
    with download(checked['file']) as response:
        if not official(response.url, FILE_HOST):
            raise ValueError('Recording redirected outside the official archive')
        body = response.read(LIMIT_BYTES + 1)
    if len(body) > LIMIT_BYTES:
        raise ValueError('Recording exceeds the preview download size limit')
    path = args.out / f'fma-{args.id}.mp3'
    partial = path.with_suffix('.partial.mp3')
    try:
        partial.write_bytes(body)
        probe = json.loads(run('ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', partial))
        if [stream['codec_type'] for stream in probe['streams']].count('audio') != 1:
            raise ValueError('Expected a single decodable audio stream')
        run('ffmpeg', '-v', 'error', '-xerror', '-i', partial, '-map', '0:a:0', '-f', 'null', '-')
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
    credit = f"{checked['title']} / {checked['author']} / {checked['license']} / {checked['license_url']} / {checked['page']}"
    write(path.with_suffix('.json'), {**checked, 'credit': credit, 'bytes': len(body),
                                     'sha256': sha(path), 'seconds': float(probe['format']['duration']),
                                     'decoded': True})
    print(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    finder = commands.add_parser('search')
    finder.add_argument('--query', action='append', required=True)
    finder.add_argument('--mood', required=True)
    finder.add_argument('--per-query', type=int, choices=range(1, 11), default=4)
    finder.add_argument('--allow-credit', action='store_true')
    finder.add_argument('--out', type=Path, required=True)
    getter = commands.add_parser('fetch')
    getter.add_argument('inventory', type=Path)
    getter.add_argument('id')
    getter.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    (search if args.action == 'search' else fetch)(args)
