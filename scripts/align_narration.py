#!/usr/bin/env python3
"""Match edited narration lines to the voice service's observed timing."""
import argparse
import json
from pathlib import Path
import re
import unicodedata

STAMP = r'(\d{2}):(\d{2}):(\d{2})[,.](\d{3})'
TIMING = re.compile(STAMP + r'\s+-->\s+' + STAMP)


def spoken_text(text):
    return ''.join(ch.lower() for ch in unicodedata.normalize('NFKC', text)
                   if unicodedata.category(ch)[0] in 'LN')


def seconds(groups):
    h, m, s, ms = map(int, groups)
    return h * 3600 + m * 60 + s + ms / 1000


def read_srt(path):
    text = path.read_text(encoding='utf-8-sig').strip()
    for block in re.split(r'\n\s*\n', text):
        lines = block.splitlines()
        match = TIMING.fullmatch(lines[1].strip())
        if not match:
            raise ValueError(f'Malformed service cue {lines[0]}')
        yield seconds(match.groups()[:4]), seconds(match.groups()[4:]), ' '.join(lines[2:])


def align(lines, service_cues, onset=0):
    """Join only consecutive observed service cues with exactly matching words."""
    sources = list(service_cues)
    results = []
    cursor = 0
    for zh in lines:
        key = spoken_text(zh)
        observed = ''
        first = cursor
        while observed != key and cursor < len(sources):
            observed += spoken_text(sources[cursor][2])
            cursor += 1
            if not key.startswith(observed):
                break
        if not key or observed != key:
            raise ValueError(f'Voice service does not align at script line {len(results)+1}: {zh!r}')
        results.append({'start': round(sources[first][0] + onset, 3),
                        'end': round(sources[cursor-1][1] + onset, 3),
                        'serviceCues': [first+1, cursor], 'zh': zh})
    if cursor != len(sources):
        raise ValueError('Unmatched service cues remain at the end of the script')
    for previous, following in zip(results, results[1:]):
        previous['end'] = min(previous['end'], following['start'])
    if any(row['start'] >= row['end'] for row in results):
        raise ValueError('Voice service returned overlapping or empty intervals')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--script', type=Path, required=True)
    parser.add_argument('--service-cues', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--onset', type=float, default=0)
    parser.add_argument('--display-script', type=Path, help='One edited subtitle line per spoken line')
    args = parser.parse_args()
    lines = [line.strip() for line in args.script.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    matches = align(lines, read_srt(args.service_cues), args.onset)
    if args.display_script:
        display = [line.strip() for line in args.display_script.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        if len(display) != len(matches):
            raise ValueError('Spoken script and display script have different segment counts')
        for row, caption in zip(matches, display):
            row['spokenZh'] = row['zh']
            row['zh'] = caption
    args.output.write_text(json.dumps(matches, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    main()
