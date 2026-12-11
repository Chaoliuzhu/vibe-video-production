#!/usr/bin/env python3
"""Find and import licensed video, review frames, and extract verified time ranges."""
import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen


API = 'https://commons.wikimedia.org/w/api.php'
AGENT = 'VibeVideoProduction/0.2 (interactive documentary reference search)'
MAX_BYTES = 100 * 1024 * 1024


def run(*args):
    return subprocess.run(list(map(str, args)), check=True, capture_output=True).stdout


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def sha(path, algorithm='sha256'):
    result = hashlib.new(algorithm)
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def download(url, headers=None):
    for attempt in range(3):
        try:
            return urlopen(Request(url, headers={'User-Agent': AGENT,**(headers or {})}), timeout=20)
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(1 + attempt)


def visible(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', value)).split())


def search(args):
    by_id = {}
    for query in args.query:
        params = {'action': 'query', 'format': 'json', 'formatversion': 2, 'maxlag': 5,
                  'generator': 'search', 'gsrnamespace': 6, 'gsrsearch': f'{query} filetype:video',
                  'gsrlimit': args.limit, 'prop': 'imageinfo|info', 'inprop': 'url',
                  'iiprop': 'url|size|mime|sha1|timestamp|extmetadata', 'iiextmetadatalanguage': 'en'}
        with download(API + '?' + urlencode(params)) as response:
            result = json.load(response)
        if 'error' in result:
            raise ValueError(result['error']['info'])
        pages = result.get('query', {}).get('pages', [])
        for page in sorted(pages, key=lambda p: p['index']):
            info = page.get('imageinfo', [{}])[0]
            if not info.get('mime', '').startswith('video/'):
                continue
            meta = {key: item['value'] for key, item in info.get('extmetadata', {}).items()}
            details = by_id.setdefault(page['pageid'], {
                'id': page['pageid'], 'title': page['title'], 'page': info['descriptionurl'],
                'file': info['url'], 'sourceTimestamp': info['timestamp'], 'pageRevision': page['lastrevid'],
                'referenceSha1': info['sha1'], 'bytes': info['size'], 'width': info['width'], 'height': info['height'],
                'description': visible(meta.get('ImageDescription', ''))[:750], 'author': visible(meta.get('Artist', '')),
                'license': meta.get('LicenseShortName', ''), 'licenseUrl': meta.get('LicenseUrl', ''),
                'attributionRequired': meta.get('AttributionRequired', ''), 'restrictions': meta.get('Restrictions', ''),
                'queries': [],
            })
            details['queries'].append({'keywords': query, 'rank': page['index']})
    write(args.out, {'api': API, 'checkedAtUtc': datetime.now(timezone.utc).isoformat(), 'queries': args.query,
                     'candidates': list(by_id.values())})
    print(f'{len(by_id)} video candidates in {args.out}')


def get_source(candidate, folder):
    url = urlparse(candidate['file'])
    if url.scheme != 'https' or url.hostname != 'upload.wikimedia.org' or not candidate['referenceSha1']:
        raise ValueError('An official source URL and recorded source hash are required')
    if candidate['bytes'] > MAX_BYTES:
        raise ValueError('Source exceeds preview download limit. Choose an official smaller rendition.')
    path = folder / ('source' + Path(url.path).suffix.lower())
    if path.exists() and sha(path, 'sha1') == candidate['referenceSha1']:
        return path
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temp:
        partial = Path(temp.name)
        try:
            with download(url.geturl()) as response:
                count = 0
                while block := response.read(1024 * 1024):
                    count += len(block)
                    if count > MAX_BYTES:
                        raise ValueError('Exceeded source file download limit')
                    temp.write(block)
            temp.flush()
            if count != candidate['bytes'] or sha(partial, 'sha1') != candidate['referenceSha1']:
                raise ValueError('Downloaded bytes differ from the upstream file identity')
            partial.replace(path)
        finally:
            partial.unlink(missing_ok=True)
    return path


def duration(path):
    return float(run('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path))


def preview(args):
    inventory = read(args.inventory)
    candidate = next(item for item in inventory['candidates'] if item['id'] == args.id)
    if not candidate['license'] or not candidate['author']:
        raise ValueError('Resolve source license and attribution before preview download')
    args.out.mkdir(exist_ok=True, parents=True)
    source = get_source(candidate, args.out)
    preview_source(candidate, source, args)


def mixkit_preview(args):
    page = urlparse(args.url)
    match = re.fullmatch(r'/free-stock-video/[a-z0-9-]+-(\d+)/?', page.path)
    if page.scheme != 'https' or page.hostname != 'mixkit.co' or not match:
        raise ValueError('Use the official Mixkit item page from your search results')
    client={'User-Agent':'Mozilla/5.0', 'Referer':args.url}
    with download(args.url,client) as response:
        original = response.read()
    source_html = original.decode()
    if 'for commercial or personal use' not in source_html or 'Mixkit Stock Video Free License' not in source_html:
        raise ValueError('This item page did not confirm the Stock Video Free License')
    ident = match.group(1)
    route = re.search(rf'value="([^\"]*/download/{ident}/[^\"]*type={args.quality})"', source_html)
    if not route:
        raise ValueError(f'The item did not provide a {args.quality} download option')
    link = urljoin(args.url, html.unescape(route.group(1)))
    with download(link,client) as response:
        attachment = response.read(MAX_BYTES+1)
        landing = response.headers.get_content_type() == 'text/html'
    if landing:
        url = re.search(r'data-download--modal-url-value="([^\"]+)"', attachment.decode())
        if not url or urlparse(url[1]).hostname != 'assets.mixkit.co' or not url[1].startswith('https://'):
            raise ValueError('No supported official asset link on the download page')
        with download(html.unescape(url[1]),client) as media:
            attachment = media.read(MAX_BYTES+1)
    if len(attachment)>MAX_BYTES or attachment[4:8] != b'ftyp':
        raise ValueError('The official download did not return a bounded MP4 file')
    folder = args.out
    folder.mkdir(exist_ok=True, parents=True)
    source = folder/'source.mp4'
    source.write_bytes(attachment)
    title = re.search(r'<title>\s*(.*?)\s*</title>',source_html,re.S)
    credit = {'id':int(ident),'title':visible(title[1]) if title else page.path, 'page':args.url,
              'license':'Mixkit Stock Video Free License','licenseUrl':'https://mixkit.co/license/',
              'downloadQuality':args.quality,'pageSha256':hashlib.sha256(original).hexdigest(),
              'checkedAtUtc':datetime.now(timezone.utc).isoformat(),'bytes':len(attachment)}
    preview_source(credit,source,args)


def pexels_preview(args):
    page = urlparse(args.url)
    match = re.fullmatch(r'/video/[a-z0-9-]+-(\d+)/?', page.path)
    if page.scheme != 'https' or page.hostname != 'www.pexels.com' or not match:
        raise ValueError('Use a reviewed official Pexels item URL')
    ident = match.group(1)
    endpoint = f'https://www.pexels.com/download/video/{ident}/'
    limit = args.max_mb * 1_000_000
    args.out.mkdir(exist_ok=True, parents=True)
    source = args.out / 'source.mp4'
    client = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
              'Referer': args.url}
    with tempfile.TemporaryDirectory(prefix='.pexels-', dir=args.out) as staging:
        staged = Path(staging) / 'import.mp4'
        with download(endpoint, client) as response, staged.open('wb') as fp:
            hostname = urlparse(response.url).hostname or ''
            if response.headers.get_content_type() != 'video/mp4' or not hostname.endswith('.pexels.com'):
                raise ValueError('The official download did not return a Pexels MP4')
            if int(response.headers.get('Content-Length', 0)) > limit:
                raise ValueError(f'The official file exceeds {args.max_mb} MB')
            for block in iter(lambda: response.read(1024*1024), b''):
                fp.write(block)
                if fp.tell() > limit:
                    raise ValueError(f'The official file exceeds {args.max_mb} MB')
        with staged.open('rb') as fp:
            if fp.read(8)[4:] != b'ftyp':
                raise ValueError('The official file is missing its MP4 header')
        raw = json.loads(run('ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_streams',
                             '-of', 'json', staged))
        video = raw['streams'][0]
        run('ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-i',staged,'-map','0:v:0',
            '-an','-f','null','-')
        candidate = {'id': int(ident), 'title': args.title, 'author': args.author, 'page': args.url,
                     'license': 'Pexels License', 'licenseUrl': 'https://www.pexels.com/license/',
                     'licenseEvidence': 'Item page reviewed before official download',
                     'officialDownload': endpoint, 'mediaAuthority': hostname,
                     'width': video['width'], 'height': video['height'], 'bytes': staged.stat().st_size,
                     'checkedAtUtc': datetime.now(timezone.utc).isoformat()}
        staged.replace(source)
    preview_source(candidate, source, args)


def preview_source(candidate, source, args):
    from scenedetect import ContentDetector, detect, __version__ as scene_version

    length = duration(source)
    # Analyze a low-resolution, constant-frame-rate proxy. Preserve original timestamps for the cut.
    proxy = args.out / 'scene-proxy.mp4'
    run('ffmpeg', '-nostdin', '-y', '-v', 'error', '-i', source, '-an', '-vf', 'fps=15,scale=480:-2',
        '-c:v', 'libx264', '-preset', 'veryfast', proxy)
    cuts = [(a.seconds, min(b.seconds, length)) for a, b in detect(str(proxy), ContentDetector(), start_in_scene=True)]
    scene_centers = [round((a+b)/2, 3) for a, b in cuts if b-a >= 1.5]
    interval_frames = [round((index+0.5)*length/args.samples, 3) for index in range(args.samples)]
    positions = sorted(set(interval_frames + [center for center in scene_centers if all(abs(center-p) > 0.6 for p in interval_frames)]))
    # Keep the time samples bounded on long compilations with frequent cuts.
    if len(positions) > args.samples * 2:
        positions = [positions[round(i*(len(positions)-1)/(args.samples*2-1))] for i in range(args.samples*2)]
    frames = []
    for index, seconds in enumerate(positions):
        name = f'sample-{index:02d}.jpg'
        run('ffmpeg', '-nostdin', '-y', '-v', 'error', '-ss', f'{seconds:.3f}', '-i', source,
            '-frames:v', '1', '-vf', 'scale=480:-2', '-q:v', '2', args.out / name)
        frames.append({'seconds': seconds, 'frame': name})
    write(args.out / 'preview.json', {'source': candidate, 'localFile': source.name, 'sha256': sha(source),
                                    'duration': length, 'splits': cuts, 'sceneDetectVersion': scene_version, 'samples': frames})


def cut(args):
    preview_info = read(args.preview)
    source = args.preview.parent / preview_info['localFile']
    if sha(source) != preview_info['sha256'] or not (0 <= args.start < args.end <= preview_info['duration']):
        raise ValueError('Invalid trim or mismatched source file')
    if args.out.exists() or args.out.suffix.lower() != '.mp4' or not args.match.strip():
        raise ValueError('Choose a new .mp4 output and describe the observed shot match')
    args.out.parent.mkdir(exist_ok=True, parents=True)
    video_filter = 'setsar=1'
    if args.portrait:
        video_filter = f"crop='trunc(min(iw,ih*9/16)/2)*2':'trunc(min(ih,iw*16/9)/2)*2':(iw-ow)*{args.x}:0,scale=720:1280,setsar=1"
    with tempfile.TemporaryDirectory(dir=args.out.parent) as folder:
        movie = Path(folder) / 'clip.mp4'
        run('ffmpeg', '-nostdin', '-v', 'error', '-ss', args.start, '-i', source, '-map', '0:v:0',
            '-t', args.end - args.start, '-vf', video_filter, '-r', '30', '-an', '-c:v', 'libx264', '-crf', '20',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', movie)
        run('ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', movie, '-f', 'null', '-')
        movie.replace(args.out)
    write(args.out.with_suffix('.json'), {'source': preview_info['source'], 'sourceSha256': preview_info['sha256'],
                                        'start': args.start, 'end': args.end, 'observedMatch': args.match,
                                        'edited': 'Trimmed and muted' + (' and cropped to 9:16' if args.portrait else ''),
                                        'portraitHorizontalAnchor': args.x if args.portrait else None,
                                        'clipSeconds': duration(args.out),
                                        'clipSha256': sha(args.out), 'decoded': True,
                                        'publicationRights': 'Review credit, license and third-party rights for intended use'})


def tag_frames(args):
    from Foundation import NSURL
    import Vision

    frames = []
    job = Vision.VNClassifyImageRequest.alloc().init()
    for note in args.previews:
        data = read(note)
        for sample in data['samples']:
            path = (note.parent / sample['frame']).resolve()
            handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(path)), {})
            ok, error = handler.performRequests_error_([job], None)
            if not ok:
                raise RuntimeError(f'Vision could not read {path.name}: {error}')
            tags = [{'label': item.identifier(), 'confidence': round(item.confidence(), 5)} for item in job.results()[:20]]
            frames.append({**sample, 'id': data['source']['id'], 'visualTags': tags})
    write(args.out, {'engine': 'Apple Vision VNClassifyImageRequest (on-device)', 'revision': job.revision(), 'frames': frames})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    get = commands.add_parser('search')
    get.add_argument('--query', action='append', required=True)
    get.add_argument('--limit', type=int, choices=range(1, 21), default=8, metavar='1-20')
    get.add_argument('--out', type=Path, required=True)
    get.set_defaults(handler=search)
    sample = commands.add_parser('preview')
    sample.add_argument('inventory', type=Path)
    sample.add_argument('id', type=int)
    sample.add_argument('--samples', type=int, choices=range(4, 17), default=8, metavar='4-16')
    sample.add_argument('--out', type=Path, required=True)
    sample.set_defaults(handler=preview)
    stock = commands.add_parser('mixkit-preview')
    stock.add_argument('url')
    stock.add_argument('--quality', choices=('720p','1080p'), default='1080p')
    stock.add_argument('--samples', type=int, choices=range(4,17), default=8, metavar='4-16')
    stock.add_argument('--out', type=Path, required=True)
    stock.set_defaults(handler=mixkit_preview)
    pexels = commands.add_parser('pexels-preview', help='Import a Pexels item after checking the item license')
    pexels.add_argument('url')
    pexels.add_argument('--title', required=True, help='Title or action as reviewed on the item page')
    pexels.add_argument('--author', required=True)
    pexels.add_argument('--samples', type=int, choices=range(4,17), default=8, metavar='4-16')
    pexels.add_argument('--max-mb', type=int, default=330)
    pexels.add_argument('--out', type=Path, required=True)
    pexels.set_defaults(handler=pexels_preview)
    trim = commands.add_parser('cut')
    trim.add_argument('preview', type=Path)
    trim.add_argument('--start', type=float, required=True)
    trim.add_argument('--end', type=float, required=True)
    trim.add_argument('--match', required=True)
    trim.add_argument('--out', type=Path, required=True)
    trim.add_argument('--portrait', action='store_true')
    trim.add_argument('--x', type=float, default=0.5)
    trim.set_defaults(handler=cut)
    tag = commands.add_parser('tag-frames')
    tag.add_argument('previews', nargs='+', type=Path)
    tag.add_argument('--out', type=Path, required=True)
    tag.set_defaults(handler=tag_frames)
    args = parser.parse_args()
    if hasattr(args, 'x') and not 0 <= args.x <= 1:
        parser.error('--x must be within 0 to 1')
    args.handler(args)


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.decode(errors='replace') or str(error)) from error
