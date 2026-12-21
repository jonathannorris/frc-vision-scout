"""Regenerate the experiment ledger from the local per-worker timing and pair records."""
from pathlib import Path
import os,json,sys
import numpy as np
W=Path(os.environ['W'])
D=Path(os.environ['D'])
def read(p):
    return json.loads(p.read_bytes())
def scores(k,tag,lo,n):
    rows=read(W/'results'/f'{k}_{tag}.json')
    teams=['2609','5409','floor'] if k=='wat' else ['5031','floor']
    values=[np.array([r[5:] for r in rows if r[1]==s and lo<=r[0]<lo+n-1]).mean(0) for s in teams]
    return [v[0] for v in values]+[values[0][2]]
def records(k):
    entries=[]
    for p in (W/'pull'/k).glob('*/meta.json'):
        tag=p.parent.name
        m=read(p)
        for suffix in ('','_clean','_steady','_linesoff','_soft','_calm','_guard'):
            if not (W/'results'/f'{k}_{tag}{suffix}.json').exists():continue
            rawname=tag if suffix in ('_calm','_soft','_guard') else tag+suffix
            vals=scores(k,tag+suffix,m['lo'],m['n'])
            raw=scores(k,rawname+'_raw',m['lo'],m['n'])
            parts=[read(p.parent/f'{i}.json') for i in range(m['parts'])]
            assert all(t['sequence']['devices'][0]=='CYCLES:OPTIX' for t in parts)
            aa=json.loads(m['notes'][0])
            assert all(json.loads(t['notes'][0])==aa for t in parts)
            entries.append((float((p.parent/('aa'+k+tag+'p.wall')).read_text().split()[0]),tag+suffix,m,aa,raw,vals))
    return sorted(entries)
OBS={
'control':'8 spp. Sparkle on posts and mesh',
'control_clean':'Grain and JPEG off. Clean carpet, crawling edges',
'control_linesoff':'Line response off. Stripes recede in motion',
'control_steady':'Raw average. Less glint, still some flicker',
'control_calm':'Post average. Quieter braces, no pose check',
'control_guard':'Post with pose check. Quieter, still flecked',
's16':'16 spp. Better edge continuity',
's16_guard':'16 + guard. Steadier braces, readable digits',
's32':'32 spp. Finer reflections',
's32_guard':'32 + guard. Small further gain',
's64':'64 spp. Clear thin edges, some crawl',
's64_guard':'64 + guard. Least crawl on 2609',
'wide':'Width 2.5. Softer numbers and mesh',
'animated':'New seed per frame. Strong moving speckle',
'matte':'Roughness 0.82. Fewer bright glints, dull panels',
'fast':'Fast prefilter. Fine specks remain',
'color':'RGB input. Less defined joints',
'optix':'OptiX denoiser. Sharp glints, variable stability',
'adaptive':'8–64 adaptive. Clear edges like 32',
'off32':'32 undenoised. Grain on posts and carpet',
'x133':'133%. Crisp tubes, still crawling',
'x150':'150%. Clear crossbars and lettering',
'x200':'200%. Fine edges hold up well',
'verify':'16 spp, six passes. Before local filtering',
'verify_guard':'16 + guard, six passes. Selected for review',
'base8':'8 spp, six passes. Matched timing control',
}
def table(k):
    rows=records(k)
    if not rows:return ''
    out=[]
    more='5409 | ' if k=='wat' else ''
    team='2609' if k=='wat' else '5031'
    timed=read(W/'pull'/k/'verify/meta.json')
    rest=timed['all']-timed['avg']['beauty_s']
    out.append(f'| OptiX trial | frames / workers¹ | Raw {team} | {team} | {more}Floor | Detail | Field s | Six s² | Wall s | Settings and appearance |')
    out.append('|---|'+'---:|'*(9 if k=='wat' else 8)+'---|')
    for start,name,m,a,raw,v in rows:
        field=m['avg']['beauty_s']
        six=f"{m['all']:.2f} actual" if len(m['avg'])==6 else f'{rest+field*5/m["parts"]:.2f}'
        out.append(f"| {name} | {m['n']} / {m['parts']} | {raw[0]:.3f} | "+' | '.join(f'{q:.3f}' for q in v)+f" | {field:.3f} | {six} | {m['wall']:.1f} | {OBS[name]} |")
    return '\n'.join(out)
if __name__=='__main__':
    msg='\n\n'.join(['### Waterloo',table('wat'),'### Georgian',table('bar')])
    print(msg)
    if '--write' in sys.argv:
        p=D/'REPORT.md'
        header='## Trial ledger'
        s=p.read_text().split(header)[0]
        p.write_text(s+header+'\n\n'+msg+'\n\n¹ Total frames divided among the stated workers. All workers returned CYCLES:OPTIX. Raw is lens-mapped before camera finish. Detail is the primary robot’s spatial detail in Y levels. Wall is the time for the listed GPU run in seconds, including session start-up.\n\n² Field seconds are per worker-frame. Six-pass seconds are estimates except where marked actual. For field-only trials I add the five other passes measured on this card at 16 field samples (2.095 s in Waterloo, 1.874 s in Georgian) to field time × 5 ÷ worker count. The result estimates total worker-seconds per frame on a five-worker basis, assuming unchanged aggregate throughput for larger rasters. Divide by five for an approximate elapsed time per frame, before startup and variation among workers. Local encoding and the optional filter are separate.\n')
