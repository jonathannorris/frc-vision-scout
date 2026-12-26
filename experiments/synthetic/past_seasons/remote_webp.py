"""on the machine: turn finished pictures into small WebP files as they appear, and drop the PNGs"""
import sys,time,glob,os
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
J=sys.argv[1]; OUT=f'/root/blender/out/{J}'
def one(p):
    v=p.split('/')[-2]; q=f'{OUT}/{v}/{os.path.basename(p)[:-4]}.webp'; os.makedirs(os.path.dirname(q),exist_ok=True)
    try: im=Image.open(p); im.load()
    except Exception: return 0
    im.convert('RGB').save(q+'.t','WEBP',quality=94,method=2); os.rename(q+'.t',q); os.remove(p); return 1
if __name__=='__main__':
    with ProcessPoolExecutor(4) as ex:
        while True:
            L=[p for p in glob.glob(f'/root/blender/jobs/{J}p*/render_w/*/frame_*.png') if time.time()-os.path.getmtime(p)>8]; n=sum(ex.map(one,L,chunksize=4)); end=os.path.exists(f'/root/blender/logs/{J}.end')
            if end and not glob.glob(f'/root/blender/jobs/{J}p*/render_w/*/frame_*.png'): open(f'{OUT}/done','w').write('ok'); break
            time.sleep(3 if L else 6)
