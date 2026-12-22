"""Check white Workbench fuel IDs against raw pinhole field pictures before finish.

Run after realism_pull.py. A low yellow fraction fails the check even when the
balls are too small for the 25-pixel detector. Review individual dark groups
in the output separately (shadows can cross that threshold).

To recover a suspect span, run realism_range.sh on the same scene under a new
tag with FRESH_FIELD=1, pull with --field-only, then check that pull too.
Use --replace FIRST:STOP:RETRY_DIR for each confirmed span and --stage NEW_DIR
to make a separate finish input. Only field colour is replaced. The source
receipts and pictures stay untouched. The two pulls must be in the same job.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

import cv2
import numpy as np


def measure(image, ids):
    if image is None or ids is None or image.shape != ids.shape:
        raise ValueError('Expected registered field RGB and ID pictures')
    mask = cv2.inRange(ids, (255,)*3, (255,)*3)
    pixels = cv2.countNonZero(mask)
    b, g, r = image[mask != 0].astype(np.int16).T
    yellow = int(((g > 65) & (g > b+30) & (r > b+30)).sum())
    dark = cv2.bitwise_and(mask, cv2.inRange(image, (0,)*3, (44,)*3))
    count = cv2.countNonZero(dark)
    groups = []
    if count >= 25:
        _, _, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
        groups = [box.tolist() for box in stats[1:] if box[4] >= 25]
    return dict(pixels=pixels, yellow=yellow, dark=count, groups=groups,
                suspect=pixels >= 25 and yellow*2 < pixels)


def load(path, kept_ids=False):
    timing = json.loads((path/'timing.json').read_bytes())
    expected = {'CYCLES:OPTIX'} if kept_ids else {'CYCLES:OPTIX', 'BLENDER_WORKBENCH:GPU'}
    if (not timing['frames'] or timing['lens'] != 'pinhole' or
            set(timing['sequence']['devices']) != expected):
        raise ValueError(f'Expected an OptiX range with Workbench IDs in {path}')
    return timing


def scan(root, timing, replacements, reference):
    records = None
    if timing.get('packed_beauty'):
        if __package__:
            from .field_records import FieldRecords
        else:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from field_records import FieldRecords
        records = FieldRecords(root)
    for row in timing['frames']:
        i = row['index']
        name = f'id_{i:05d}.png'
        data = (root/name).read_bytes()
        source = replacements.get(i, root)
        if source != root and (source/name).read_bytes() != data:
            raise ValueError(f'Retry ID differs at {i}')
        if reference and (reference/name).read_bytes() != data:
            raise ValueError(f'Reference ID differs at {i}')
        ids = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        picture = records.image(i) if records and source == root else None
        if records is None or source != root:
            picture = cv2.imread(str(source/f'beauty_{i:05d}.png'))
        yield dict(index=i, **measure(picture, ids))


def stage(dest, root, timing, replacements):
    dest.mkdir()
    hashes = {}
    passes = ['beauty', 'id', *timing['views'], *timing.get('view_ids', [])]
    # An Ontario render does not name its end cameras' masks in timing.json. Without them finish.py cannot steady robots.
    first = timing['frames'][0]['index']
    passes += [k for k in ('id_'+v for v in timing['views']) if k not in passes and (root/f'{k}_{first:05d}.png').exists()]
    for row in timing['frames']:
        i = row['index']
        for kind in passes:
            source = replacements.get(i, root) if kind == 'beauty' else root
            if kind == 'beauty' and timing.get('packed_beauty'):
                packed = f'beauty_{i:05d}.wpr'
                os.link(root/packed, dest/packed)
                hashes[packed] = hashlib.sha256((dest/packed).read_bytes()).hexdigest()
                if source == root:
                    continue
            name = f'{kind}_{i:05d}.png'
            if (source/name).is_symlink():
                (dest/name).symlink_to((source/name).resolve())
            else:
                os.link(source/name, dest/name)
            hashes[name] = hashlib.sha256((dest/name).read_bytes()).hexdigest()
    (dest/'checksums.json').write_text(json.dumps(hashes, sort_keys=True))
    timing['field_retries'] = {i: d.name for i, d in replacements.items()}
    (dest/'timing.json').write_text(json.dumps(timing, indent=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('render', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--reference', type=Path, help='compare every field ID byte for byte')
    parser.add_argument('--kept-ids', action='store_true', help='require a reference with the colour-only OptiX pass')
    parser.add_argument('--replace', action='append', default=[], metavar='FIRST:STOP:RETRY_DIR')
    parser.add_argument('--stage', type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    root = args.render.resolve()
    if args.kept_ids and not args.reference:
        parser.error('--kept-ids requires --reference')
    timing = load(root, args.kept_ids)
    frames = {f['index']: f['blender_frame'] for f in timing['frames']}
    replacements = {}
    if bool(args.replace) != bool(args.stage):
        parser.error('--replace and --stage must be used together')
    for spec in args.replace:
        a, b, directory = spec.split(':', 2)
        path = Path(directory).resolve()
        retry = load(path)
        if path.parent != root.parent or path == root or retry['views'] or int(a) >= int(b):
            parser.error('Expected a separate field-only retry in the same job and a nonempty span')
        for key in ('samples','field_aa','exposure','resolution','motion_blur','shutter','border_px','raster_px','scale','denoise'):
            if timing.get(key) != retry.get(key):
                parser.error(f'Retry setting differs: {key}')
        witness = {f['index']: f['blender_frame'] for f in retry['frames']}
        for i in range(int(a),int(b)):
            if i in replacements or i not in frames or witness.get(i) != frames[i]:
                parser.error(f'Overlapping or unmatched retry at {i}')
            replacements[i] = path
    rows = list(scan(root, timing, replacements, args.reference))
    args.out.write_text(json.dumps(rows, separators=(',', ':')) + '\n')
    print(len(rows), 'frames,', sum(bool(r['groups']) for r in rows), 'with dark groups,',
          sum(len(r['groups']) for r in rows), 'groups total')
    bad = [r['index'] for r in rows if r['suspect']]
    if bad:
        raise SystemExit(f'Check fuel before finish at {bad}')
    if args.stage:
        stage(args.stage, root, timing, replacements)


if __name__ == '__main__':
    main()
