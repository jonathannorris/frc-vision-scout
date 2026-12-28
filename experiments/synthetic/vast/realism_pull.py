"""Fetch a new, complete OptiX range and verify all four passes without a directory walk.

The remote realism_range.sh creates disjoint jobs/prefixK records. Combine
them into one render_PREFIX on the fast disk. Only read exact names from
the server, never extract paths, links, permissions or executable scripts.
A retry skips the checked complete parts and rechecks existing local files.
Run from the Mac with --job /path/to/newjob --tag prefix --span LO:HI --parts 4.
Optional --prefetch id (or view_red or view_blue) fetches the passes
*before* that pass once it has begun on every worker. This produces no
timing.json. Always run again without --prefetch to validate every part.
"""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tarfile
import time

PASSES = ('beauty', 'id', 'view_red', 'view_blue')
VIEW_IDS = ('view_red_id', 'view_blue_id')
END_IDS = ('id_view_red', 'id_view_blue')


def decode_record(data, previous, kind):
    """Verify a lossless RGB record before passing it on to a local consumer."""
    import cv2
    import numpy as np

    size, w, h, checksum, delta = struct.unpack_from('>IHH32sB', data)
    webp = memoryview(data)[41:]
    # Bound the decoder allocation. Only accept a simple lossless WebP.
    if (len(webp) < 25 or webp[:4] != b'RIFF' or webp[8:16] != b'WEBPVP8L'
            or webp[20] != 0x2f or not 0 < w*h <= 12_000_000 or not 0 < size <= 16_000_000):
        raise ValueError('Bad WebP record')
    dims = int.from_bytes(webp[21:25], 'little')
    if (dims & 16383, dims >> 14) != (w-1,h-1):
        raise ValueError('Expected lossless RGB at the declared dimensions')
    bgr = cv2.imdecode(np.frombuffer(webp, np.uint8), cv2.IMREAD_UNCHANGED)
    if bgr is None or bgr.shape != (h,w,3) or delta not in (0,1):
        raise ValueError('Bad decoded image')
    if delta:
        if kind not in previous or previous[kind].shape != bgr.shape:
            raise ValueError('Missing base image')
        bgr += previous[kind]  # uint8 wrap is the inverse of subtract_modulo
    if hashlib.sha256(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)).digest() != checksum:
        raise ValueError('Pixel checksum mismatch')
    previous[kind] = bgr
    return bgr, [size, len(data), checksum.hex(), delta]


def unpack(data, previous, kind):
    """Verify a lossless RGB record before recreating the local PNG."""
    import cv2
    bgr, record = decode_record(data, previous, kind)
    ok, png = cv2.imencode('.png', bgr)
    if not ok:
        raise ValueError('Could not write PNG')
    return png.tobytes(), record


def save_received(fn, data, hashes, packed=None, previous=None, kind=None):
    if packed is not None and fn.suffix == '.wpr':
        _, record = decode_record(data, previous, kind)
    elif packed is not None:
        data, record = unpack(data,previous,kind)
    value = hashlib.sha256(data).hexdigest()
    if fn.suffix == '.png' and not (data.startswith(b'\x89PNG\r\n\x1a\n') and data.endswith(b'IEND\xaeB`\x82')):
        raise ValueError(fn)
    if fn.exists():
        if digest(fn) != value:
            raise ValueError(f'local and remote files differ: {fn}')
    else:
        tmp = fn.with_suffix(fn.suffix+'.partial')
        tmp.write_bytes(data)
        tmp.replace(fn)
    if packed is not None:
        packed[fn.name] = record
    hashes[fn.name] = value


def transfer(requests, hashes, host, packed=None):
    """Stream regular files by exact name over one SSH session, no directory listings."""
    sender = ('tar cf - --no-recursion --verbatim-files-from -T -' if packed is None
              else 'python3 -I -B webp_stream.py')
    cmd = ['ssh', '-o', 'ServerAliveInterval=25', host, 'cd /root/blender && '+sender]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        # Keep each batch small enough that the list fits down the input pipe.
        proc.stdin.write(('\n'.join(requests) + '\n').encode())
        proc.stdin.close()
        try:
            pending, previous = deque(), {}
            with ExitStack() as stack, tarfile.open(fileobj=proc.stdout, mode='r|', bufsize=262144) as archive:
                # Keep each pass in order. Limit pending work on slow disks.
                pools = {k:stack.enter_context(ThreadPoolExecutor(1)) for k in PASSES + VIEW_IDS + END_IDS} if packed is not None else {}
                seen = set()
                for member in archive:
                    if (not member.isfile() or member.name not in requests or member.name in seen
                            or member.size < 1 or member.size > 16_000_000):
                        raise RuntimeError(member.name)
                    data = archive.extractfile(member).read()
                    fn = requests[member.name]
                    if pools:
                        kind = fn.stem.rsplit('_',1)[0]
                        pending.append(pools[kind].submit(save_received,fn,data,hashes,packed,previous,kind))
                        if len(pending) >= 8:
                            pending.popleft().result()
                    else:
                        save_received(fn,data,hashes)
                    seen.add(member.name)
                for future in pending:
                    future.result()
            proc.stdout.read()
        except BaseException:
            proc.stdout.close()
            raise
        if proc.wait() or set(requests) != seen:
            raise RuntimeError(f'failed transfer, missing {len(set(requests)-seen)} files')


def digest(fn):
    return hashlib.sha256(fn.read_bytes()).hexdigest()


def batches(todo, hashes, hs, host, nbytes=0, chunk=480, packed=None, streams=1):
    """Keep partial progress after a disconnect. One writer per tag. A far host gives each connection about 5 MB/s:
    several streams carry that many batches at once, each with its own books, joined here."""
    free = shutil.disk_usage(hs.parent).free
    need = sum(2_000_000 if f.name.startswith('beauty') else
               100_000 if f.name.startswith('id') else 1_200_000 for f in todo.values())
    if free < need + 5_000_000_000:
        raise OSError(f'Need at least {need + 5_000_000_000} free bytes, got {free}')
    names = list(todo)

    def one(b):
        batch, sums, records = {n: todo[n] for n in names[b:b+chunk]}, {}, None if packed is None else {}
        error = None
        try:
            transfer(batch, sums, host, records)
        except Exception as e:
            error = e
        return batch, sums, records, error

    done, t, sent = 0, time.perf_counter(), 0
    with ThreadPoolExecutor(streams) as pool:
        for future in as_completed([pool.submit(one, b) for b in range(0, len(todo), chunk)]):
            batch, sums, records, error = future.result()
            hashes.update(sums)
            if packed is not None:
                packed.update(records)
                tmp = hs.with_name('packed.partial')
                tmp.write_text(json.dumps(packed,sort_keys=True))
                tmp.replace(hs.with_name('packed.json'))
            tmp = hs.with_suffix('.partial')
            tmp.write_text(json.dumps(hashes, sort_keys=True, indent=1))
            tmp.replace(hs)
            if error:
                pool.shutdown(wait=False, cancel_futures=True)
                raise error
            done += len(batch)
            size = sum(f.stat().st_size for f in batch.values())
            nbytes += size
            sent += size if packed is None else sum(packed[f.name][1] for f in batch.values())
            print('checked', done, '/', len(todo), 'PNGs', round(nbytes/1e9, 3), 'GB on disk',
                  round(sent/1e6/(time.perf_counter()-t),2),'MB/s transferred',flush=True)
    return nbytes


def source_name(prefix, part, name, frame, native):
    if native:
        return f'{prefix}{part}/{name}/frame_{frame:04d}.png'
    return f'{prefix}{part}/{name}_b{frame:05d}.png'


def prefetch(job_dir, rd, prefix, span, k, phase, hashes, hs, host, native, packed):
    """Sequence order on run_part.sh only. The first file in a later
    pass proves all earlier render calls have returned on that worker.
    Save the mapping so no prefetched image can silently change its index.
    """
    job = json.loads((job_dir/'job.json').read_bytes())
    frames = job['blender_frames']
    if [v['name'] for v in job['views']] != list(PASSES[2:]):
        raise ValueError('Expected the Ontario three-camera order')
    lo, hi = span
    if not (0 <= lo < hi <= len(frames) and hi-lo >= k):
        raise ValueError(span)
    take = PASSES[:PASSES.index(phase)]
    pre = rd/'prefetch.json'
    mapping = json.loads(pre.read_text()) if pre.exists() else {}
    checks, todo = [], {}
    for p in range(k):
        a = lo+(hi-lo)*p//k
        b = lo+(hi-lo)*(p+1)//k
        checks.append('test -s ' + source_name(prefix,p,phase,int(frames[a]),native))
        for i in range(a,b):
            if not (0 < frames[i] < 1_000_000):
                raise ValueError(frames[i])
            for name in take:
                remote = source_name(prefix,p,name,frames[i],native)
                local = rd/f'{name}_{i:05d}.png'
                if mapping.setdefault(local.name,remote) != remote:
                    raise ValueError(f'Check job, range and worker count for {local}')
                if local.name not in hashes or not local.exists() or digest(local) != hashes[local.name]:
                    todo[remote] = local
    status = subprocess.run(['ssh', host, 'cd /root/blender && '+' && '.join(checks)],
                            stdin=subprocess.DEVNULL)
    if status.returncode:
        raise SystemExit('Later pass not yet confirmed on every worker. No transfer.')
    pre.write_text(json.dumps(mapping,indent=1))
    start = time.perf_counter()
    n = batches(todo,hashes,hs,host,packed=packed)
    row = dict(phase=phase,images=len(todo),seconds=time.perf_counter()-start,png_bytes=n)
    print(row)
    with (rd/'prefetch.jsonl').open('a') as f:
        f.write(json.dumps(row)+'\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job', type=Path, required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--span', required=True)
    ap.add_argument('--window', help='pull just LO:HI within a completed range to a separate part folder')
    ap.add_argument('--parts', type=int, required=True)
    ap.add_argument('--view-ids', action='store_true', help='also require the two Cycles alliance ID passes (view_ids)')
    ap.add_argument('--field-only', action='store_true', help='require just field colour and ID (FRESH_FIELD=1 retry)')
    ap.add_argument('--colour-only', action='store_true', help='OptiX field colour with previously saved IDs')
    ap.add_argument('--keep-records', action='store_true', help='retain verified lossless WebP records for serial finishing')
    ap.add_argument('--host', default='frc-codex', help='SSH alias for this job')
    ap.add_argument('--webp', action='store_true', help='transfer lossless RGB via webp_stream.py, '
                    'check pixel hashes and restore PNGs. Use the same flag on retries and prefetch')
    ap.add_argument('--prefetch', choices=PASSES[1:])
    ap.add_argument('--native', action='store_true', help='prefetch ba.render.sequence paths (0.7.5). '
                    'A complete pull detects these from the worker records')
    ap.add_argument('--streams', type=int, default=3, help='connections at once')
    a = ap.parse_args()
    if a.keep_records and not (a.webp and a.colour_only and not a.window):
        ap.error('--keep-records needs a complete --colour-only --webp range')
    ext = 'wpr' if a.keep_records else 'png'
    if a.colour_only and (a.field_only or a.prefetch or a.view_ids):
        ap.error('--colour-only needs a completed range without views or ID')
    if a.field_only and (a.prefetch or a.view_ids):
        ap.error('--field-only needs a completed range without views')
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*', a.host):
        ap.error('Expected an SSH alias')
    tag, job, k = a.tag, a.job.name, a.parts
    lo, hi = map(int, a.span.split(':'))
    assert re.fullmatch('[a-zA-Z0-9_]+', tag) and re.fullmatch('[a-zA-Z0-9_]+', job)
    assert 1 <= k <= 8 and hi > lo >= 0
    rd = a.job / ('render_' + tag)
    first, last = lo, hi
    if a.window:
        first, last = map(int, a.window.split(':'))
        if a.prefetch or not lo <= first < last <= hi:
            ap.error('Window needs a completed range containing the requested frames')
        rd = a.job / f'render_{tag}_{first}_{last}'
    assert (a.job / 'job.json').is_file()
    rd.mkdir(exist_ok=True)
    hs = rd/'checksums.json'
    if (rd/'timing.json').exists():
        raise SystemExit('already pulled, use a fresh tag')
    hashes = json.loads(hs.read_text()) if hs.exists() else {}
    manifest = rd/'packed.json'
    if (manifest.exists() or any(n.endswith('.png') for n in hashes)) and a.webp != manifest.exists():
        ap.error('Use the same transfer format as the earlier pull of this tag')
    packed = (json.loads(manifest.read_bytes()) if manifest.exists() else {}) if a.webp else None
    prefix = f'jobs/{job}/render_{tag}'
    if a.prefetch:
        prefetch(a.job,rd,prefix,(lo,hi),k,a.prefetch,hashes,hs,a.host,a.native,packed)
        return
    pre = rd/'prefetch.json'
    mapping = json.loads(pre.read_text()) if pre.exists() else {}
    t0 = time.perf_counter()
    want = {f'logs/{tag}.{ext}': rd/ext for ext in ('wall', 'gpu', 'out')}
    want.update({f'{prefix}{p}/timing.json': rd/f'part{p}.json' for p in range(k)})
    transfer(want, hashes, a.host)
    start, end, flag = (rd/'wall').read_text().strip().splitlines()
    assert flag == 'success'
    seconds = float(end)-float(start)
    samples = [list(map(float, row.split(',')[1:])) for row in (rd/'gpu').read_text().splitlines()]
    peak = max(s[0] for s in samples)
    busy = sum(s[1] for s in samples)/len(samples)
    parts = [json.loads((rd/f'part{p}.json').read_text()) for p in range(k)]
    ref = parts[0]
    todo, frames, nbytes = {}, [], 0
    # Early prefix-style workers only recorded the two pass times.
    declared = tuple(ref.get('view_ids', ()))
    if a.view_ids and declared and declared != END_IDS:
        raise ValueError('--view-ids expects the id_view_red and id_view_blue passes')
    passes = PASSES + (END_IDS if a.view_ids else declared)
    if a.field_only or a.colour_only:
        if declared or ref['views']:
            raise ValueError('Expected a completed field-only range without views')
        passes = PASSES[:1 if a.colour_only else 2]
    elif passes not in (PASSES, PASSES + END_IDS, PASSES + VIEW_IDS):
        raise ValueError('Unexpected view ID names')
    for p, record in enumerate(parts):
        assert record['tag'] == tag+str(p)
        assert tuple(record.get('view_ids', ())) == declared
        assert record['engine'] == 'CYCLES' and record['order'] == 'sequence'
        seq = record['sequence']
        assert seq['via'] == ref['sequence']['via']
        native = seq['via'] == 'ba.render.sequence'
        if a.colour_only:
            assert native and not record['views'] and all('id_s' not in f for f in record['frames'])
        if native:
            # Baku 0.7 reports the actual render device on the sequence,
            # not through the Blender preferences used by 0.5.
            assert set(seq['devices']) == ({'CYCLES:OPTIX'} if a.colour_only else {'CYCLES:OPTIX', 'BLENDER_WORKBENCH:GPU'})
            gpu = dict(backend='OPTIX', render='GPU', sequence=seq['devices'])
        else:
            assert seq['via'] == 'bpy.ops.render.render'
            gpu = record['compute']
            assert gpu['backend'] == 'OPTIX' and gpu['render'] == 'GPU'
            assert [x[1] for x in gpu['devices'] if x[2]] == ['OPTIX']
        for key in ('samples','views','view_ids','lens','resolution','view_scale','scale','exposure','compute','border_px',
                    'view_exposure','shutter','view_shutter','through_id','solid_glass',
                    'png_compression','ray_plan'):
            assert record.get(key) == ref.get(key)
        for frame in record['frames']:
            if any((name + '_s' in frame) != (name in passes) for name in END_IDS + VIEW_IDS):
                raise ValueError('Use --view-ids exactly when the render includes both alliance masks')
            i, bf = frame['index'], frame['blender_frame']
            assert i == lo+len(frames) and lo <= i < hi and 0 < bf < 1000000
            frames.append(frame)
            if not first <= i < last:
                continue
            for name in passes:
                fn = rd / f'{name}_{i:05d}.{ext}'
                remote = source_name(prefix,p,name,bf,native)
                if mapping.pop(fn.name,remote) != remote:
                    raise ValueError(f'Prefetched wrong source for {fn.name}')
                if fn.name not in hashes or not fn.exists() or digest(fn) != hashes[fn.name]:
                    todo[remote] = fn
                else:
                    nbytes += fn.stat().st_size
    assert len(frames) == hi-lo
    frames = frames[first-lo:last-lo]
    count = len(frames)
    if mapping:
        raise ValueError('Prefetched files from another range')
    nbytes = batches(todo,hashes,hs,a.host,nbytes,packed=packed,streams=a.streams)
    prelog = rd/'prefetch.jsonl'
    early = [json.loads(row) for row in prelog.read_text().splitlines()] if prelog.exists() else []
    perf = dict(count=count, parts=k, wall_s=seconds, wall_per_frame=seconds/count, busy_pct=busy,
                peak_mib=peak, png_bytes=nbytes, pull_s=time.perf_counter()-t0,
                prefetch=early,
                pass_s={key:sum(f[key+'_s'] for f in frames)/count for key in passes},
                run_s=[q['total_s'] for q in parts], device=gpu)
    if packed is not None:
        if set(packed) != {f'{name}_{i:05d}.{ext}' for name in passes for i in range(first,last)}:
            raise ValueError('Incomplete packed picture manifest')
        perf.update(transfer='lossless WebP', source_png_bytes=sum(r[0] for r in packed.values()),
                    transfer_bytes=sum(r[1] for r in packed.values()), deltas=sum(r[3] for r in packed.values()))
    if a.window:
        perf.update(window=[first,last], range_count=hi-lo, wall_per_frame=seconds/(hi-lo))
    if a.keep_records:
        ref['packed_beauty'] = True
    print(json.dumps(perf, indent=1))
    (rd/'timing.json').write_text(json.dumps(dict(ref, tag=tag, frames=frames, total_s=seconds, benchmark=perf),
                                              indent=1))


if __name__ == '__main__':
    main()
