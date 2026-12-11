#!/usr/bin/env python3
"""Assemble frame-locked H.264 cuts with a continuous audio master."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def invoke(*args, loglevel='error'):
    result = subprocess.run(['ffmpeg','-hide_banner','-nostdin','-v',loglevel,'-xerror',
                             '-y',*map(str,args)], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-3500:])
    return result.stderr


def ffprobe(media, *options):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-of','json',
                                              *options,str(media)]))


def stamp(ms, markup=False):
    h,left=divmod(ms,3_600_000)
    m,left=divmod(left,60_000)
    s,left=divmod(left,1000)
    return f'{h:02}:{m:02}:{s:02}{("." if markup else ",")}{left:03}'


def write_captions(cues, path):
    lines=[]
    for idx,cue in enumerate(cues,1):
        lines.append(f'{idx}\n{stamp(round(cue["start"]*1000))} --> {stamp(round(cue["end"]*1000))}'
                     f'\n{cue["zh"]}\n{cue["en"]}\n')
    path.write_text('\n'.join(lines),encoding='utf-8')


def validate_captions(cues, seconds):
    previous = 0.0
    for cue in cues:
        if not (previous <= cue['start'] < cue['end'] <= seconds+0.0005):
            raise ValueError(f'Invalid or overlapping subtitle near {cue["start"]:.3f}s')
        if not cue['zh'].strip() or not cue['en'].strip():
            raise ValueError('Every delivered subtitle cue needs both translations')
        previous = cue['end']


def ffconcat_path(path):
    return "'" + str(path.resolve()).replace("'", "'\\''") + "'"


def assemble(manifest, output, *, max_mb=None, encoder_preset='fast'):
    fps = Fraction(manifest['fps'])
    total = sum(item['frames'] for item in manifest['cuts'])
    seconds = float(total/fps)
    validate_captions(manifest['cues'], seconds)
    if total <= 0:
        raise ValueError('No frames in edit')
    width,height = manifest['size']
    expected = ('h264',width,height,'yuv420p')
    audio = Path(manifest['audio'])
    # Exact estimated timeline durations keep concat-demuxer offsets tied to the frame grid.
    cut_list=['ffconcat version 1.0']
    for cut in manifest['cuts']:
        file=Path(cut['file'])
        pic=ffprobe(file,'-select_streams','v:0','-show_streams')['streams'][0]
        if (pic['codec_name'],pic['width'],pic['height'],pic['pix_fmt'])!=expected or int(pic['nb_frames'])!=cut['frames']:
            raise ValueError(f'Unexpected cut geometry or frame count: {file.name}')
        cut_list.extend([f'file {ffconcat_path(file)}',f'duration {float(cut["frames"]/fps):.9f}'])
    output=output.resolve()
    output.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.finish-',dir=output.parent) as temp:
        work=Path(temp)
        edit=work/'timeline.ffconcat'
        edit.write_text('\n'.join(cut_list)+'\n')
        metadata=work/'chapters.txt'
        values=[';FFMETADATA1']
        for chapter in manifest.get('chapters',[]):
            title=chapter["title"].replace('\\','\\\\').replace('=','\\=').replace(';','\\;').replace('#','\\#')
            values.extend(['[CHAPTER]','TIMEBASE=1/1000',f'START={round(float(chapter["startFrame"]/fps)*1000)}',
                           f'END={round(float(chapter["endFrame"]/fps)*1000)}',f'title={title}'])
        metadata.write_text('\n'.join(values)+'\n')
        inputs=['-f','concat','-safe','0','-i',edit]
        stage=work/'result.mp4'
        chapter_tags=[]
        for index,chapter in enumerate(manifest.get('chapters',[])):
            chapter_tags.extend([f'-metadata:c:{index}',f'title={chapter["title"]}'])

        def mux(video):
            invoke(*inputs,'-i',audio,'-f','ffmetadata','-i',metadata,
                   '-map','0:v:0','-map','1:a:0','-map_chapters','2','-map_metadata','-1',*chapter_tags,
                   *video,'-c:a','copy','-movflags','+faststart',stage)

        if max_mb is None:
            mux(['-c:v','copy'])
        else:
            budget=max_mb*1_000_000
            audio_rate_kbps=audio.stat().st_size*8/(1000*seconds)
            rate=int(max_mb*8000*.94/seconds-audio_rate_kbps)
            for attempt in range(3):
                if rate < 200:
                    raise ValueError('The requested size leaves too little bitrate for this edit')
                video=['-c:v','libx264','-b:v',f'{rate}k','-preset',encoder_preset,'-threads:v','4',
                       '-pix_fmt','yuv420p','-g',str(round(2*fps)),'-passlogfile',work/f'encode-{attempt}']
                invoke(*inputs,'-map','0:v:0',*video,'-pass','1','-an','-f','null','-')
                mux([*video,'-pass','2'])
                actual=stage.stat().st_size
                if actual<=budget:
                    break
                # Retune against measured video+container size, leaving the AAC untouched.
                nonaudio_budget=budget-audio.stat().st_size
                nonaudio_actual=actual-audio.stat().st_size
                rate=min(rate-15,int(rate*.94*nonaudio_budget/nonaudio_actual))
        raw=ffprobe(stage,'-show_streams','-show_chapters','-show_format')
        picture=next(s for s in raw['streams'] if s['codec_type']=='video')
        sound=next(s for s in raw['streams'] if s['codec_type']=='audio')
        if (int(picture['nb_frames'])!=total or abs(float(picture['duration'])-seconds)>0.015
                or abs(float(sound['duration'])-seconds)>0.024):
            raise ValueError('Final media duration differs from the edit timeline')
        titles=[chapter.get('tags',{}).get('title') for chapter in raw['chapters']]
        if titles!=[chapter['title'] for chapter in manifest.get('chapters',[])]:
            raise ValueError('Container did not preserve named chapter markers')
        if max_mb and stage.stat().st_size>max_mb*1_000_000:
            raise ValueError(f'Finished file is {stage.stat().st_size} bytes, above {round(max_mb*1e6)} bytes')
        invoke('-threads','3','-i',stage,'-map','0:v:0','-map','0:a:0','-f','null','-')
        packets=ffprobe(stage,'-select_streams','v:0','-show_packets',
                        '-show_entries','packet=pts')['packets']
        timebase=Fraction(picture['time_base'])
        ticks=sorted(int(p['pts']) for p in packets)
        error=max(abs(float(t*timebase-n/fps)) for n,t in enumerate(ticks))
        if len(ticks)!=total or error>0.005:
            raise ValueError(f'Picture frames slipped off the edit grid by {error*1000:.2f} ms')
        stage.replace(output)
    write_captions(manifest['cues'],output.with_suffix('.zh-en.srt'))
    with output.open('rb') as media:
        digest=hashlib.sha256()
        for segment in iter(lambda: media.read(1024*1024),b''):
            digest.update(segment)
    receipt={'sha256':digest.hexdigest(),'decoded':True,'bytes':output.stat().st_size,
             'seconds':seconds,'frames':total,'pictureGridErrorMs':round(error*1000,4),
             'durationGapMs':round(abs(float(picture['duration'])-float(sound['duration']))*1000,4),
             'video':picture['codec_name'],'audio':sound['codec_name'],'width':width,'height':height,
             'fps':str(fps),'captionCount':len(manifest['cues']),'chapters':raw['chapters']}
    output.with_suffix('.media.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('timeline',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--max-mb',type=float)
    args=parser.parse_args()
    data=json.loads(args.timeline.read_text())
    result=assemble(data,args.output,max_mb=args.max_mb)
    print(json.dumps(result,ensure_ascii=False))
