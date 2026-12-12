#!/usr/bin/env python3
"""Build reusable paper-confetti and original chimes for a reversal edit."""
from array import array
import argparse
import json
import math
from pathlib import Path
import random
import subprocess
import wave

from PIL import Image, ImageDraw, ImageFont


def effects(events, video, audio, duration, width=720, height=1280, fps=24, font=None):
    """Events contain at, kind ('burst' or 'reveal'), and optionally color or text."""
    rng=random.Random(20740)
    bursts=[]
    for event in events:
        if event['kind']!='burst':
            continue
        palette=[event.get('color','#8CF2E1'),'#F3E7A9','#F5BEDD','#FFF4DE']
        scale=1+len(bursts)*.25
        particles=[(rng.uniform(-355,355)*scale,rng.uniform(-505,-85)*scale,
                    rng.randint(4,11),rng.choice(palette),rng.uniform(-60,60))
                   for _ in range(int(88*scale))]
        bursts.append((event['at'],particles))
    reveal_font = ImageFont.truetype(str(font), round(width*.095)) if font else None
    child=subprocess.Popen(['ffmpeg','-hide_banner','-v','error','-y','-f','rawvideo','-pix_fmt','rgba',
                            '-s',f'{width}x{height}','-r',str(fps),'-i','-','-c:v','qtrle',
                            '-pix_fmt','argb',str(video)],stdin=subprocess.PIPE)
    for number in range(round(duration*fps)):
        frame=Image.new('RGBA',(width,height))
        pen=ImageDraw.Draw(frame)
        now=number/fps
        for start,parts in bursts:
            age=now-start
            if 0<=age<=.92:
                fade=1-age/.92
                for dx,dy,size,color,drift in parts:
                    x=width*.5+(dx*age+drift*age**2)*width/720
                    y=height*.47+(dy*age+550*age**2)*height/1280
                    fill=tuple(bytes.fromhex(color[1:]))+(round(240*fade),)
                    pen.polygon([(x,y-size),(x+size*.65,y),(x,y+size),(x-size,y)],fill=fill)
        for event in events:
            age=now-event['at']
            if event['kind']=='reveal' and reveal_font and 0<=age<=2:
                opacity=round(255*min(1,age*9,(2-age)*7))
                label=event.get('text','06:00')
                x,y=width*.5,height*.48
                half=reveal_font.getlength(label)*.5+30
                pen.rounded_rectangle((x-half,y-53,x+half,y+47),radius=13,fill=(10,24,29,opacity*4//5),
                                      outline=(125,243,218,opacity),width=2)
                pen.text((x,y-5),label,font=reveal_font,anchor='mm',fill=(234,255,234,opacity))
        child.stdin.write(frame.tobytes())
    child.stdin.close()
    if child.wait():
        raise ValueError('Confetti renderer failed')

    rate=48000
    samples=array('h',[0])*round(duration*rate)
    for i,event in enumerate(events):
        decay,frequency=(15, 880) if event['kind']=='reveal' else (25,320+i*110)
        for n in range(min(rate//2,len(samples)-round(event['at']*rate))):
            t=n/rate
            gain=math.exp(-decay*t)*min(1,t*160)
            angle=math.tau*frequency*t
            wavelet=math.sin(angle)+.4*math.sin(angle*1.91)
            offset=round(event['at']*rate)+n
            samples[offset]=max(-32768,min(32767,samples[offset]+round(7800*gain*wavelet)))
    with wave.open(str(audio),'wb') as out:
        out.setparams((1,2,rate,0,'NONE','not compressed'))
        import sys
        if sys.byteorder!='little':
            samples.byteswap()
        out.writeframes(samples.tobytes())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--duration',type=float,required=True)
    parser.add_argument('--font',type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    effects(json.loads(args.events.read_text()),args.out/'reversal.mov',args.out/'reversal.wav',
            args.duration,font=args.font)
