#!/usr/bin/env python3
"""Make two chapter choices without reusing a photographed take."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def fixture(folder, name, shape):
    paths=[]
    for frame in range(2):
        path=folder/f'{name}-{frame}.png'
        image=Image.new('L',(224,120),20)
        d=ImageDraw.Draw(image)
        if shape=='warehouse':
            for x in (10,45,82,120,175):
                d.rectangle((x+frame,17,x+12,104),fill=170)
        else:
            d.ellipse((70,10+frame,176,110),fill=218)
            d.rectangle((8,58,69,83),fill=109)
        image.save(path)
        paths.append(str(path))
    return {'sourceId':name,'sha256':f'demo-{name}','license':'Synthetic demo media','frames':paths}


def main():
    with TemporaryDirectory() as stage:
        path=Path(stage)
        wide=fixture(path,'warehouse-take','warehouse')
        second=fixture(path,'classroom-take','classroom')
        request={'assets':{'warehouse':wide,'alias':{**wide,'sourceId':'second-upload','sha256':'second-file'},
                          'classroom':second},
                 'shots':[{'id':'chapter-01','candidates':{'warehouse':100}},
                          {'id':'chapter-02','candidates':{'alias':95,'classroom':80}}]}
        timeline=path/'request.json'
        output=path/'locked.json'
        timeline.write_text(json.dumps(request))
        subprocess.run([sys.executable,ROOT/'scripts/plan_shots.py',timeline,output],check=True)
        result=json.loads(output.read_text())
        assert result['distinctSourceGroups']==2
        assert result['allocation'][1]['asset']=='classroom'
        assert result['possibleDuplicatePairs']
        print('Duplicate upload excluded across chapters; alternate footage selected.')


if __name__=='__main__':
    main()
