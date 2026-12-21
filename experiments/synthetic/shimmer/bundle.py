"""Assemble only synthetic inputs under relative paths with no owner metadata."""
import gzip,hashlib,tarfile,re,sys,os
from pathlib import Path
w=Path(os.environ['W'])
for name in ('2026onwat_qm10_v5','2026onbar_qm46_v4'):
    job=Path(os.environ['E'])/'a2/jobs'/name
    paths=[job/'job.json',job/'scene.blend.gz',*sorted((job/'tags').glob('*.png')),*sorted((job/'surfaces').glob('*.png'))]
    assert len(paths)==39
    assert not re.search(rb'/Users/|/Volumes/|/home/|/private/|\.mp4|\.webm',paths[0].read_bytes())
    with gzip.open(job/'scene.blend.gz') as f:
        h=hashlib.sha256()
        while buf:=f.read(1024**2):
            h.update(buf)
            assert not re.search(rb'/Users/|/Volumes/|/private/|\.mp4\x00|\.webm\x00',buf)
        assert h.hexdigest()==(job/'scene.blend.sha256').read_text().split()[0]
    with tarfile.open(w/(name+'.tar.gz'),'w:gz',compresslevel=1) as tf:
        for p in paths:
            rel=str(p.relative_to(job))
            assert p.is_file() and not p.is_symlink() and re.fullmatch(r'job.json|scene.blend.gz|(tags|surfaces)/\w+.png',rel)
            item=tarfile.TarInfo(rel)
            item.size=p.stat().st_size
            with p.open('rb') as src:tf.addfile(item,src)
    print(name,h.hexdigest(),flush=True)
