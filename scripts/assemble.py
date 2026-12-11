#!/usr/bin/env python3
"""Assemble approved chapter hashes into a compact H.264/AAC portrait MP4."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def run(*args):
    return subprocess.run([str(item) for item in args], check=True, text=True, capture_output=True).stdout


def probe(path):
    return json.loads(run('ffprobe', '-v', 'error', '-show_streams', '-show_format', '-show_chapters', '-of', 'json', path))


def milliseconds(timestamp):
    hours, minutes, seconds, millis = map(int, re.split('[:,]', timestamp))
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def stamp(ms):
    seconds, remainder = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d},{remainder:03d}'


def approved_chapters(manifest_path, approval_path):
    folder = manifest_path.parent
    manifest = json.loads(manifest_path.read_text())
    approval = json.loads(approval_path.read_text())
    if approval['manifestSha256'] != digest(manifest_path) or not approval['approvalReference'].strip():
        raise ValueError('Approval does not identify this review manifest')
    approved = approval['chapters']
    ids = [row['episode'] for row in manifest['episodes']]
    if len(set(ids)) != len(ids) or ids != list(approved):
        raise ValueError('Approval must identify all chapters in the manifest order')
    rows = []
    for row in manifest['episodes']:
        ident = row['episode']
        source = folder / row['filename']
        if source.parent != folder or digest(source) != row['sha256'] or approved[ident] != row['sha256'] or not row['decoded']:
            raise ValueError(f'Approved picture hash or decode receipt differs for {ident}')
        picture, audio = probe(source)['streams']
        if (picture['codec_type'], audio['codec_type'], picture['avg_frame_rate'], int(picture['nb_frames'])) != (
            'video', 'audio', '30/1', row['videoFrames'],
        ) or picture['width'] * 16 != picture['height'] * 9:
            raise ValueError(f'Unexpected format or length in {ident}')
        rows.append((row, source))
    return rows


def timeline(rows, folder):
    frames = 0
    captions = []
    chapters = []
    for row, _ in rows:
        ident = row['episode']
        start = round(frames * 1000 / 30)
        previous_frames = frames
        frames += row['videoFrames']
        end = round(frames * 1000 / 30)
        for block in re.split(r'\n\s*\n', (folder / '字幕' / f'{ident}.zh-en.srt').read_text().strip()):
            _, span, *lines = block.splitlines()
            begin, stop = map(milliseconds, span.split(' --> '))
            if not (0 <= begin < stop <= end - start + 1):
                raise ValueError(f'Invalid caption timing in {ident}')
            captions.append((start + begin, min(end, start + stop), lines))
        chapters.append({'episode': ident, 'title': row['title'], 'firstFrame': previous_frames,
                         'endFrame': frames, 'sha256': row['sha256']})
    if any(left[1] > right[0] for left, right in zip(captions, captions[1:])):
        raise ValueError('Overlapping captions in merged timeline')
    return chapters, captions


def render(rows, work, output, width, height, target_kbps):
    graph = []
    base = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-xerror', '-y', '-filter_complex_threads', '2']
    for index, (row, path) in enumerate(rows):
        base.extend(['-threads', '2', '-i', path])
        frames = row['videoFrames']
        graph.extend([
            f'[{index}:v]trim=end_frame={frames},setpts=N/(30*TB),scale={width}:{height}:flags=lanczos,setsar=1[v{index}]',
            f'[{index}:a]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,apad,atrim=end_sample={frames * 1600},asetpts=N/SR/TB[a{index}]',
        ])
    graph.append(''.join(f'[v{i}][a{i}]' for i in range(len(rows))) + f'concat=n={len(rows)}:v=1:a=1[v][a]')
    # The mobile file carries only picture and sound. The receipt holds exact chapter starts.
    shared = [*base, '-filter_complex', ';'.join(graph),
              '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-threads:v', '6', '-preset', 'fast',
              '-profile:v', 'high', '-b:v', f'{target_kbps}k', '-pix_fmt', 'yuv420p', '-r', '30', '-g', '60',
              '-passlogfile', work / 'x264']
    run(*shared, '-pass', '1', '-c:a', 'pcm_s16le', '-f', 'null', '-')
    run(*shared, '-pass', '2', '-c:a', 'aac', '-b:a', '96k', '-map_metadata', '-1', '-map_chapters', '-1',
        '-movflags', '+faststart', '-video_track_timescale', '30000', output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('approval', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--size', choices=('900x1600', '720x1280', '1080x1920'), default='900x1600')
    parser.add_argument('--video-kbps', type=int, default=1350)
    args = parser.parse_args()
    if args.video_kbps < 250 or args.output.suffix.lower() != '.mp4':
        parser.error('Use an MP4 output and an average video rate of at least 250 kbps')
    output = args.output.resolve()
    receipt = output.with_suffix('.json')
    subtitle = output.with_suffix('.zh-en.srt')
    if any(path.exists() for path in (output, receipt, subtitle)):
        parser.error('Choose a new output name to preserve the existing files')
    manifest = args.manifest.resolve()
    rows = approved_chapters(manifest, args.approval)
    chapters, captions = timeline(rows, manifest.parent)
    width, height = map(int, args.size.split('x'))
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.assembly-', dir=output.parent) as temp:
        folder = Path(temp)
        movie = folder / 'result.mp4'
        render(rows, folder, movie, width, height, args.video_kbps)
        details = probe(movie)
        picture, audio, *_ = details['streams']
        frames = chapters[-1]['endFrame']
        duration = frames / 30
        if (int(picture['nb_frames']) != frames or len(details['streams']) != 2 or details['chapters']
                or abs(float(audio['duration']) - duration) > 0.025):
            raise ValueError('Final stream layout or duration differs from the approved timeline')
        run('ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', movie, '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-')
        movie.rename(output)
    subtitle.write_text('\n\n'.join(f'{index}\n{stamp(start)} --> {stamp(end)}\n' + '\n'.join(lines)
                                   for index, (start, end, lines) in enumerate(captions, 1)) + '\n')
    receipt.write_text(json.dumps({'sha256': digest(output), 'manifestSha256': digest(manifest),
                                   'approvalSha256': digest(args.approval), 'bytes': output.stat().st_size,
                                   'inputBytes': sum(path.stat().st_size for _, path in rows),
                                   'seconds': duration, 'videoFrames': frames, 'captionCount': len(captions),
                                   'video': f'H.264 {width}x{height} 30 fps', 'audio': 'AAC 48 kHz stereo',
                                   'decoded': True, 'runtime_s': round(time.monotonic() - started, 2),
                                   'chapters': chapters}, ensure_ascii=False, indent=2) + '\n')
    print(output)


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr or str(error)) from error
