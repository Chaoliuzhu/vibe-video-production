#!/usr/bin/env python3
"""Exercise the real release tool with synthetic media, without any account or download."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def ff(*args):
    subprocess.run(['ffmpeg','-v','error','-nostdin','-y',*map(str,args)],check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'.build/demo')
    args=parser.parse_args()
    folder=args.out.resolve()
    folder.mkdir(exist_ok=True,parents=True)
    rows=[]
    cues=[]
    chapters=[]
    for i,(hue,zh,en) in enumerate((('0','演示素材｜取得镜头','Demo footage | acquire the cut'),
                                    ('82','演示素材｜核对交付','Demo footage | verify the release')),1):
        clip=folder/f'cut-{i}.mp4'
        ff('-f','lavfi','-i','testsrc2=size=360x640:rate=24:d=3',
           '-vf',f'hue=h={hue}:s=.36','-an','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',clip)
        rows.append({'file':str(clip),'frames':72})
        start=(i-1)*3
        chapters.append({'title':zh,'startFrame':start*24,'endFrame':i*3*24})
        cues.append({'start':start+.3,'end':i*3-.3,'zh':zh,'en':en})
    audio=folder/'synthetic-tone.m4a'
    ff('-f','lavfi','-i','sine=frequency=262:sample_rate=48000:duration=6','-af',
       'volume=-26dB,afade=t=in:d=0.15,afade=t=out:st=5.8:d=0.2','-ac','2','-c:a','aac','-b:a','64k',audio)
    manifest={'fps':24,'size':[360,640],'cuts':rows,'chapters':chapters,'audio':str(audio),'cues':cues}
    edit=folder/'timeline.json'
    edit.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    program=ROOT/'scripts/finish_timeline.py'
    feature=folder/'demo-chaptered.mp4'
    mobile=folder/'demo-mobile.mp4'
    subprocess.run([sys.executable,program,edit,feature],check=True)
    manifest.pop('chapters')
    edit.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    subprocess.run([sys.executable,program,edit,mobile,'--max-mb','0.6'],check=True)
    print(f'Demo complete: {folder}')


if __name__=='__main__':
    main()
