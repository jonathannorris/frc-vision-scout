"""Pull only requested images into local scratch. Check OptiX and each RGB checksum."""
import json, sys, tarfile, shutil, re, subprocess as sp, io, hashlib
from pathlib import Path
import cv2 as cv
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'vast')]
from realism_pull import decode_record
from measure import JOBS, W, folder
from field import process
SSH=['ssh','-o','ServerAliveInterval=20','frc-aa1']
def receive(k,tag,parts,passes):
    assert re.fullmatch('[a-z0-9]+',tag) and 1<=parts<=5
    job=JOBS[k].name
    prefix='aa'+k+tag+'p'
    directory=W/'pull'/k/tag
    directory.mkdir(exist_ok=True,parents=True)
    base=f'jobs/{job}/render_{prefix}'
    names=[f'{base}{i}/timing.json' for i in range(parts)]+[f'logs/{prefix}.{s}' for s in ['gpu','wall']]
    blob=sp.check_output(SSH+['cd /root/blender && tar cf - '+' '.join(names)],stdin=sp.DEVNULL)
    with tarfile.open(fileobj=io.BytesIO(blob)) as stream:
        assert stream.getnames()==names
        for item in stream:
            assert item.isreg() and 0<item.size<2000000
            path=directory/(item.name.split('/')[-2][-1]+'.json' if item.name.endswith('.json') else item.name.split('/')[-1])
            path.write_bytes(stream.extractfile(item).read())
    wall=(directory/(prefix+'.wall')).read_text().split()
    assert wall[2]=='success'
    records={}
    header=None
    for a in range(parts):
        t=json.loads((directory/f'{a}.json').read_bytes())
        device=t['sequence']['devices']
        assert t['engine']=='CYCLES' and t['device']=='GPU' and device[0]=='CYCLES:OPTIX' and set(device)<={'CYCLES:OPTIX','BLENDER_WORKBENCH:GPU'}
        assert t['sequence']['via']=='ba.render.sequence'
        hdr={s:t[s] for s in ['raster_px','border_px','samples','shutter','denoise','notes','sequence']}
        hdr['device']=device
        if header is None: header=hdr
        else: assert hdr['device']==header['device'] and hdr['raster_px']==header['raster_px']
        for f in t['frames']:
            i=f['index']
            assert 1740<=i<2040 and i not in records and f['blender_frame']==i+1
            records[i]=(a,f)
    lo,n=min(records),len(records)
    assert list(records)==list(range(lo,lo+n))
    avg={s:sum(f[s] for a,f in records.values())/n for s in records[lo][1] if s.endswith('_s')}
    header.update(lo=lo,n=n,wall=float(wall[1])-float(wall[0]),parts=parts,avg=avg,all=sum(avg.values()))
    print(k,tag,header,flush=True)
    (directory/'meta.json').write_text(json.dumps(header,indent=1))
    need={}
    for kind in passes:
        assert kind in ['beauty','id','id_view_red','id_view_blue','view_red','view_blue']
        if kind=='id':assert 'BLENDER_WORKBENCH:GPU' in device
        for i,(a,f) in records.items():
            if kind in ('view_red','view_blue') and not 1798<=i<1810:continue
            assert kind+'_s' in f
            target=directory/f'{kind}_{i:05d}.png'
            if not target.exists(): need[f'{base}{a}/{kind}/frame_{i+1:04d}.png']=(kind,target)
    if not need:return
    # Reserve more than raw RGB bytes, including file-system overhead.
    x,y,x1,y1=header['border_px']
    field_limit=4*(x1-x)*(y1-y)+65536
    reserve=sum(field_limit if kind in ('beauty','id') else 3_000_000 for kind,fn in need.values())
    assert shutil.disk_usage(W).free>33*1024**3+reserve
    hashes={}
    previous={}
    with sp.Popen(SSH+['cd /root/blender && python3 webp_stream.py'],stdin=sp.PIPE,stdout=sp.PIPE) as proc:
        proc.stdin.write(('\n'.join(need)+'\n').encode())
        proc.stdin.close()
        with tarfile.open(fileobj=proc.stdout,mode='r|') as stream:
            for item in stream:
                assert item.isreg() and 0<item.size<20_000_000
                if len(need)%25==0:assert shutil.disk_usage(W).free>32*1024**3
                kind,fn=need.pop(item.name)
                array,rec=decode_record(stream.extractfile(item).read(),previous,kind)
                hashes[fn.name]=rec[2]
                assert cv.imwrite(str(fn),array,[cv.IMWRITE_PNG_COMPRESSION,1])
        assert proc.wait()==0 and not need
    with (directory/'rgb.txt').open('a') as out:
        for name,hashcode in hashes.items():print(hashcode,name,file=out)
    print('Verified RGB',len(hashes),flush=True)
if __name__=='__main__':
    k,parts,mode,*tags=sys.argv[1:]
    for tag in tags:
        passes={'field':['beauty'],'all':['beauty','id','id_view_red','id_view_blue'],'id':['id','id_view_red','id_view_blue'],'meta':[], 'ends':['view_red','view_blue']}[mode]
        receive(k,tag,int(parts),passes)
        if 'beauty' in passes:process(k,tag)
