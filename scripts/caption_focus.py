#!/usr/bin/env python3
"""Burn editorial keyword emphasis into a clean MP4 and retain plain bilingual subtitles."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageDraw, ImageFont

from finish_timeline import ffprobe, invoke, validate_captions, write_captions
from scout import sha, write

PRESETS = {
    'documentary': {'ratio': 1.19, 'color': '#FFD481', 'shadow': '#0B1319'},
    'punch': {'ratio': 1.31, 'color': '#8CF2E1', 'shadow': '#10212A'},
}
# Keep decimal measurements, date spans and other ASCII tokens on one line.
TOKENS = re.compile(r'[A-Za-z0-9][A-Za-z0-9.,%+–/-]*|\s+|.', re.DOTALL)


def words(text, emphasis):
    marked = []
    for value in emphasis:
        if not value.strip() or text.count(value) != 1:
            raise ValueError(f'Expected one exact occurrence of {value!r} in {text!r}')
        start = text.index(value)
        marked.append((start, start+len(value), True))
    parts = []
    cursor = 0
    for start, end, _ in sorted(marked):
        if start < cursor:
            raise ValueError(f'Overlapping keyword spans in {text!r}')
        parts.extend((token, False) for token in TOKENS.findall(text[cursor:start]))
        parts.append((text[start:end], True))
        cursor = end
    parts.extend((token, False) for token in TOKENS.findall(text[cursor:]))
    return parts


def face(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    try:
        axes = f.get_variation_axes()
    except OSError:
        axes = []
    if len(axes)==1 and axes[0]['name'] == b'Weight':
        f.set_variation_by_axes([min(axes[0]['maximum'], max(axes[0]['minimum'], weight))])
    return f


def layout(text, focus, faces, max_width):
    lines = [[]]
    width = 0
    for token, marked in words(text, focus):
        ft = faces[int(marked)]
        step = ft.getlength(token)
        if step > max_width:
            raise ValueError(f'Keyword or unbroken text exceeds subtitle width: {token!r}')
        if not lines[-1] and token.isspace():
            continue
        if width + step > max_width and lines[-1]:
            if lines[-1][-1][0].isspace():
                lines[-1].pop()
            lines.append([])
            width = 0
            if token.isspace():
                continue
        lines[-1].append((token, marked, step))
        width += step
    if len(lines)>3:
        raise ValueError(f'Subtitle exceeds three lines: {text}')
    return lines


def artwork(cue, geometry, path, style, font_path, primary):
    width, height = geometry
    scale = min(width/720, height/405)
    bottom = round(height*(.81 if height>width else .89))
    padding = round(width*(.085 if height>width else .09))
    drawing = Image.new('RGBA', geometry)
    palette = PRESETS[style]
    pen = ImageDraw.Draw(drawing)
    rows = []
    highlights = cue.get('focus', {})
    order = [('zh',33),('en',21)] if primary=='zh' else [('en',31),('zh',25)]
    for language, size in order:
        accent = highlights.get(language, [])
        if len(accent) > 2:
            raise ValueError('Choose up to two highlights per language and split larger claims into separate cues')
        base = round(size*scale)
        bigger = round(base*palette['ratio'])
        faces = (face(font_path,base,550),face(font_path,bigger,760))
        lead = round(bigger*1.26)
        rows.extend((line, faces, lead) for line in layout(cue[language],accent,faces,width-padding*2))
    top = bottom - sum(row[2] for row in rows)
    if top < height*.52:
        raise ValueError('Captions invade the central subject area')
    bounds = []
    for line, faces, lead in rows:
        total = sum(segment[2] for segment in line)
        x = (width-total)/2
        baseline = top + round(lead*.80)
        for word, marked, advance in line:
            ft = faces[int(marked)]
            pen.text((round(x),baseline), word, font=ft, anchor='ls',
                     fill=palette['color'] if marked else '#FFF9EB',
                     stroke_width=max(1,round(scale*1.8)), stroke_fill=palette['shadow'])
            x += advance
        bounds.append([round((width-total)/2),top,round((width+total)/2),top+lead])
        top += lead
    drawing.save(path)
    return bounds


def burn(source, cues, font, style, output, *, primary='zh'):
    if source.resolve()==output.resolve():
        raise ValueError('Use a distinct output name and keep the clean source')
    meta = ffprobe(source, '-show_streams','-show_format')
    video = next(s for s in meta['streams'] if s['codec_type']=='video')
    geometry = (video['width'],video['height'])
    duration = float(video.get('duration') or meta['format']['duration'])
    validate_captions(cues,duration)
    if not cues:
        raise ValueError('At least one bilingual cue is required')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.focus-',dir=output.parent) as tmp:
        folder = Path(tmp)
        marks=[]
        for index,cue in enumerate(cues):
            image=folder/f'{index:04}.png'
            marks.append(artwork(cue,geometry,image,style,font,primary))
        # Use one timestamped overlay input. Gaps carry a transparent frame.
        clear=folder/'clear.png'
        Image.new('RGBA',geometry).save(clear)
        commands=['ffconcat version 1.0']
        cursor=0
        for index,cue in enumerate(cues):
            if cue['start']>cursor:
                commands.extend(["file 'clear.png'", "option framerate 1000", f"duration {cue['start']-cursor:.8f}"])
            commands.extend([f"file '{index:04}.png'","option framerate 1000",f"duration {cue['end']-cue['start']:.8f}"])
            cursor=cue['end']
        commands.extend(["file 'clear.png'","option framerate 1000",f"duration {max(.001,duration-cursor):.8f}",
                         "file 'clear.png'","option framerate 1000"])
        edit=folder/'caption.ffconcat'
        edit.write_text('\n'.join(commands)+'\n')
        staged=folder/'result.mp4'
        invoke('-filter_complex_threads','2','-i',source,'-f','concat','-safe','0','-i',edit,
               '-filter_complex','[0:v][1:v]overlay=eof_action=pass,format=yuv420p[v]',
               '-map','[v]','-map','0:a:0?','-c:v','libx264','-threads','4',
               '-crf','20','-preset','fast','-c:a','aac','-b:a','128k','-movflags','+faststart',staged)
        info=ffprobe(staged,'-show_streams')
        picture=next(s for s in info['streams'] if s['codec_type']=='video')
        if abs(float(picture['duration'])-duration)>.06:
            raise ValueError('Caption burn changed video duration')
        invoke('-i',staged,'-f','null','-')
        staged.replace(output)
    write_captions(cues,output.with_suffix('.srt'))
    receipt={'preset':style,'primary_language':primary,'rendered_size':geometry,'seconds':duration,
             'cue_bounds':marks,'cues':cues,'sha256':sha(output),'font_sha256':sha(font),'decoded':True}
    write(output.with_suffix('.caption.json'),receipt)
    return receipt


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('video',type=Path)
    cli.add_argument('cues',type=Path,help='JSON array of start, end, zh, en and optional focus by language')
    cli.add_argument('out',type=Path)
    cli.add_argument('--font',type=Path,required=True)
    cli.add_argument('--preset',choices=PRESETS,default='documentary')
    cli.add_argument('--primary-language',choices=('zh','en'),default='zh')
    args=cli.parse_args()
    result=burn(args.video,json.loads(args.cues.read_text()),args.font,args.preset,args.out,primary=args.primary_language)
    print(f"{len(result['cues'])} cues · {result['seconds']:.3f}s")
