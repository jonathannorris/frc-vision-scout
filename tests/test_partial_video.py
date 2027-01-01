import json
from hosting.partial import mask, withhold, SLOTS
from frc_vision_scout.dashboard_season import build_season


def sample(event="2026txfor"):
    meta = dict(id=event+"_qm1", event_key=event, field_view=[0,0,100,100],
                events=dict(match_start=0,match_end=6), robots={}, auto={'robots':{}},
                tables=dict(robot_summary=[],scouting_summary=[],alliance_fuel=[]),
                tba={"red":{"score":30,"hub":{"totalCount":25}}})
    frames = dict(tracks={}, fps=1, tracks_f0=0, alliance_fuel={}, shooting={},fuel={})
    for i,s in enumerate(SLOTS):
        side='red' if s.startswith('R') else 'blue'
        meta['robots'][s] = dict(team=str(i+1),alliance=side)
        meta['tables']['robot_summary'].append(dict(slot=s,detected_frac=.89))
        meta['tables']['scouting_summary'].append(dict(slot=s,alliance=side,total_fuel_est=8,confidence='A'))
        meta['auto']['robots'][s]=dict(start=dict(x=1,y=3,status='c'))
        frames['tracks'][s] = dict(status='dcdddd',id_ok='110111',id_state='CCUCCC',
                                  x=[4,4,4,0,4,4],y=[3,3,3,3,7,3],u=[1]*6,v=[2]*6,sp=[1]*6)
        frames['shooting'][s]='111111'
    row=dict(counter={'red':25,'blue':30},official={'red':25,'blue':30})
    row['slots']=mask(meta,frames,{})
    return meta,frames,row


def test_partial_cuts_and_averages(tmp_path):
    m,f,row=sample()
    withhold(m,f,row)
    assert row['slots']['R1']['share']==.89
    assert f['tracks']['R1']['x']==[4,4,4,0,None,4]
    assert f['tracks']['R1']['status']=='dcdd-d'
    assert m['auto']['robots']['R1']['start']['status']=='c'
    assert m['tba']['red']['score']==30
    assert len(m['partial']['note'])<=90
    assert len(row['scoring_slots'])==6
    d=tmp_path/m['id']
    d.mkdir()
    (d/'meta.json').write_text(json.dumps(m))
    figures={}
    season=build_season(tmp_path,figures=figures)
    assert season['teams']['1']['season']['n']==0
    assert figures[m['id']]['off'][0]==25
    assert all(v is None for r in figures[m['id']]['s'] for v in r)


def test_normal_events_keep_verified_partner_grades():
    for event in ('2026mitry','2026necmp2'):
        m,f,r=sample(event)
        withhold(m,f,r)
        assert 'partial' not in m
        m,f,r=sample(event)
        r['counter']['blue']=4
        r['slots']['R1']['share']=.09
        withhold(m,f,r)
        assert m['partial']['count']
        assert r['scoring_slots']==['R2','R3']
        assert m['tables']['scouting_summary'][1]['confidence']=='A'
        assert m['robots']['R1']['doubtful']
        assert f['tracks']['B1']['y'][4]==7


def test_limit_and_tolerance():
    m,f,r=sample()
    r['counter']['blue']=5
    r['human']={'red':{'balls_est':5,'detected_hp_hub_launches':2}}
    withhold(m,f,r)
    assert r['scoring_slots']==['B1','B2','B3']
