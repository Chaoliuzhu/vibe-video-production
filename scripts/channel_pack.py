#!/usr/bin/env python3
"""Package edited video for upload, using conservative local profiles and a receipt."""
import argparse
import json
from pathlib import Path
import tempfile
from shutil import copyfile

from finish_timeline import ffprobe, invoke
from scout import sha, write

# These are project export targets, not platform limits.
VERTICAL = (720,1280,60,15)
HORIZONTAL = (1280,720,600,125)
PROFILES = {
    'douyin': VERTICAL,'wechat-channels': VERTICAL,'xiaohongshu': VERTICAL,
    'wechat-moments': (720,1280,60,11),'wechat-official': HORIZONTAL,
    'toutiao': HORIZONTAL,'weibo': VERTICAL,'x': (720,1280,120,30),
    'youtube-shorts': VERTICAL,'tiktok': VERTICAL,'instagram-reels': VERTICAL,
}


def pack(video, channel, output, copy):
    width,height,cap,limit = PROFILES[channel]
    probe=ffprobe(video,'-show_streams','-show_format')
    duration=float(probe['format']['duration'])
    if not 0<duration<=cap+.001:
        raise ValueError(f'{channel} project cut is limited to {cap}s; edit a shorter cut')
    source=next(v for v in probe['streams'] if v['codec_type']=='video')
    if (source['width']>source['height']) != (width>height):
        raise ValueError('Reframe the clean source in the target aspect ratio before packaging')
    destination=output/f'{channel}.mp4'
    if destination.resolve()==video.resolve():
        raise ValueError('Choose a separate output directory for the upload package')
    input_sha=sha(video)
    cover=output/f'{channel}.jpg'
    cover_time=float(copy.get('cover_at_s',min(1.5,duration/3)))
    if not 0<=cover_time<duration:
        raise ValueError('Cover frame must fall inside the clip')
    output.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.channel-',dir=output) as tmp:
        scratch=Path(tmp)
        staged=scratch/'video.mp4'
        fit=f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2'
        vf=f'{fit},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p'
        measured=source.get('bit_rate')
        if not measured or not measured.isdecimal():
            measured=video.stat().st_size*8/duration
        target=max(1000,round(float(measured)/1000*1.25))
        rate=min(4800,target,int(limit*8000*.95/duration-160))
        if rate<350:
            raise ValueError('The upload budget leaves too little bitrate')
        v=['-vf',vf,'-c:v','libx264','-threads','4','-preset','fast','-b:v',f'{rate}k',
           '-profile:v','high','-passlogfile',scratch/'pass']
        invoke('-i',video,'-map','0:v:0',*v,'-pass','1','-an','-f','null','-')
        invoke('-i',video,'-map','0:v:0','-map','0:a:0?',*v,'-pass','2',
               '-c:a','aac','-b:a','128k','-ar','48000','-movflags','+faststart',staged)
        after=ffprobe(staged,'-show_streams','-show_format')
        picture=next(v for v in after['streams'] if v['codec_type']=='video')
        actual=float(after['format']['duration'])
        if ((picture['width'],picture['height'],picture['codec_name'])!=(width,height,'h264')
                or staged.stat().st_size>limit*1_000_000 or abs(actual-duration)>.075):
            raise ValueError('Measured export falls outside the format or size budget')
        invoke('-i',staged,'-f','null','-')
        frame=scratch/'cover.jpg'
        invoke('-ss',cover_time,'-i',staged,'-frames:v','1','-q:v','2',frame)
        staged.replace(destination)
        frame.replace(cover)
    attached=None
    subtitle=video.with_suffix('.srt')
    if not subtitle.is_file():
        subtitle=video.with_suffix('.zh-en.srt')
    if subtitle.is_file():
        sidecar=output/f'{channel}.srt'
        if subtitle.resolve()!=sidecar.resolve():
            copyfile(subtitle,sidecar)
        attached=sidecar.name
    result={'channel':channel,'status':'READY_FOR_UPLOAD','picture':[width,height],'fps':30,
            'duration_s':actual,'bytes':destination.stat().st_size,'sha256':sha(destination),
            'input_sha256':input_sha,'file':destination.name,'cover':cover.name,
            'cover_at_s':cover_time,'subtitles':attached,'copy':copy}
    write(output/f'{channel}.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video',type=Path)
    parser.add_argument('--channel',choices=PROFILES,action='append',required=True)
    parser.add_argument('--copy',type=Path,help='JSON caption, title, disclosure and original credits by channel')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    copies=json.loads(args.copy.read_text()) if args.copy else {}
    for channel in dict.fromkeys(args.channel):
        result=pack(args.video,channel,args.out,copies.get(channel,{}))
        print(f"{channel} {result['duration_s']:.3f}s {result['bytes']} bytes")
