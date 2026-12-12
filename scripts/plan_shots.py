#!/usr/bin/env python3
"""Allocate visually separated licensed stock across a complete edit before rendering."""
import argparse
from collections import Counter
from pathlib import Path
import json

import imagehash
import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment
from scipy.sparse.csgraph import connected_components


def sample_hashes(paths):
    output = []
    for p in paths:
        with Image.open(p) as frame:
            output.append(imagehash.phash(frame))
    return output


def likely_same_take(left, right, threshold):
    """Require two distinct sampled frames on both sides to agree."""
    pairs = [(i, j) for i, a in enumerate(left) for j, b in enumerate(right) if a-b<=threshold]
    return any(i!=k and j!=m for i,j in pairs for k,m in pairs)


def duplicate_groups(assets, threshold):
    keys=list(assets)
    hashes={key:sample_hashes(assets[key]['frames']) for key in keys}
    duplicates=[]
    edges=np.eye(len(keys),dtype=bool)
    for i,key in enumerate(keys):
        left=assets[key]
        for j in range(i):
            other=keys[j]
            right=assets[other]
            same_scene=bool(left.get('sceneId')) and left['sceneId']==right.get('sceneId')
            identity=left['sourceId']==right['sourceId'] or left['sha256']==right['sha256'] or same_scene
            visual=not identity and likely_same_take(hashes[key],hashes[other],threshold)
            if identity or visual:
                edges[i,j]=edges[j,i]=True
                duplicates.append({'assets':[other,key],'reason':'source' if identity else 'sampled-frames'})
    _,labels=connected_components(edges,directed=False)
    return dict(zip(keys,map(int,labels))),duplicates


def exposure(asset, history, hashes, threshold):
    for previous in history:
        if any(asset.get(k) and asset[k] == previous.get(k) for k in ('sourceId','sha256','sceneId')):
            return True
        old = previous.get('sampleHashes', [])
        if old and likely_same_take(hashes, [imagehash.hex_to_hash(x) for x in old], threshold):
            return True
    return False


def build_history(asset):
    return {k: asset[k] for k in ('sourceId','sha256','sceneId') if asset.get(k)} | {
        'sampleHashes': [str(x) for x in sample_hashes(asset['frames'])]
    }


def allocate(shots, assets, threshold=8, *, history=(), reuse_penalty=20):
    if not shots or not assets:
        raise ValueError('Shot requirements and licensed asset candidates are both required')
    if len({slot['id'] for slot in shots})!=len(shots):
        raise ValueError('Every shot in the complete sequence needs a unique ID')
    groups,duplicate_pairs=duplicate_groups(assets,threshold)
    repeated = {name for name, asset in assets.items()
                if history and exposure(asset, history, sample_hashes(asset['frames']), threshold)}
    total_groups=len(set(groups.values()))
    if len(shots)>total_groups:
        raise ValueError(f'{len(shots)} shots need distinct media, but only {total_groups} groups are available')
    cost=np.full((len(shots),total_groups),np.inf)
    chosen={}
    pair_counts={}
    for row,shot in enumerate(shots):
        for key,score in shot['candidates'].items():
            if key not in assets or not assets[key]['license'].strip():
                continue
            group=groups[key]
            score -= reuse_penalty if key in repeated else 0
            if -score<cost[row,group]:
                cost[row,group]=-score
                chosen[(row,group)]=key
        pair_counts[shot['id']]=int(np.count_nonzero(np.isfinite(cost[row])))
    try:
        row_ids,group_ids=linear_sum_assignment(cost)
    except ValueError as error:
        raise ValueError(f'Unique footage cannot satisfy the full edit. Available groups per shot: {pair_counts}') from error
    if len(row_ids)!=len(shots):
        raise ValueError(f'{len(shots)} shots need distinct media, but only {total_groups} groups are available')
    allocation=[]
    for row,group in zip(row_ids,group_ids):
        selected=chosen[(row,group)]
        info=assets[selected]
        allocation.append({'id':shots[row]['id'],'asset':selected,'sourceId':info['sourceId'],
                           'sha256':info['sha256'],'group':int(group),'score':round(float(-cost[row,group]),3)})
    assert max(Counter(row['group'] for row in allocation).values())==1
    if history:
        for row in allocation:
            row['seenInHistory']=row['asset'] in repeated
    return {'shotCount':len(allocation),'distinctSourceGroups':len(allocation),
            'sampleHash':'ImageHash pHash, 64-bit','distanceThreshold':threshold,
            'possibleDuplicatePairs':duplicate_pairs,'allocation':allocation,
            'historyCompared':len(history),'historicalReuseCount':sum(x.get('seenInHistory',False) for x in allocation)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--distance',type=int,default=8)
    parser.add_argument('--history', type=Path, help='Previous edits’ compact source history')
    parser.add_argument('--write-history', type=Path, help='Write merged history for the next production')
    parser.add_argument('--reuse-penalty', type=float, default=20)
    args=parser.parse_args()
    data=json.loads(args.input.read_text())
    history=json.loads(args.history.read_text()) if args.history else []
    result=allocate(data['shots'],data['assets'],args.distance,
                    history=history,reuse_penalty=args.reuse_penalty)
    if args.write_history:
        merged={(item.get('sourceId'),item.get('sha256')):item for item in history}
        for row in result['allocation']:
            item=build_history(data['assets'][row['asset']])
            merged[(item.get('sourceId'),item.get('sha256'))]=item
        args.write_history.parent.mkdir(parents=True,exist_ok=True)
        args.write_history.write_text(json.dumps(list(merged.values()),indent=2)+'\n')
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(f'{result["shotCount"]} shots, {result["distinctSourceGroups"]} source groups')
