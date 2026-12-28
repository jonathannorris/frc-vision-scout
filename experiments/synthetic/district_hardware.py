"""Optional structures identified from the Ontario district footage. Dimensions in metres."""
from batch_hardware import K,Al,B,G,wheels,np,pi,sin,cos
W='powder';R='salmon';F='fabricator';T='tyre'
def mount(k,s,m,p,b,d):
    if d['type'].startswith('hou_'):
        import championship_hardware as hou
        getattr(hou,d['type'])(k,s,m,p,b,d)
        return hou.details(k,s,m,p,b,d)
    if d['type'].startswith('div_'):
        import division_hardware
        getattr(division_hardware,d['type'])(k,s,m,p,b,d)
        import division_detail
        return division_detail.build(k,s,m,p,b,d)
    if d['type'].startswith('pit_'):
        import pit_hardware
        return getattr(pit_hardware,d['type'])(k,s,m,p,b,d)
    if d['type'] not in globals():
        import lakes_hardware
        return getattr(lakes_hardware,d['type'])(k,s,m,p,b,d)
    globals()[d['type']](k,s,m,p,b,d)
def arc(k,mat,centre,r,start,end,t=.009,n=21):
    x,y,z=centre
    path=[(x+r*cos(q),y,z+r*sin(q)) for q in np.linspace(start,end,n)]
    k.tube(mat,path,[t]*n,8,ref=(0,1,0))
def labels(k,x,y,z,w,h,dark=False):
    sign=np.sign(y)
    k.box(K if dark else W,x,y,z-h/2,w,.004,h)
    for j in range(3):
        for i in range(3):
            length=w*(.045+.017*((j+2*i)%4))
            k.box((W if dark else F) if j!=1 else B,x+w*(i-1)*.266,y+sign*.003,z+h*(j-1)*.257,length*2,.002,h*(.08+.023*(i%2)))
    for i in (-1,1):
        k.cyl(Al,(x+w*i*.455,y,z),(x+w*i*.455,y+.005*sign,z),.0035,8)
def split_nose(k,s,m,p,b,d):
    x=d['face']
    for side in (-1,1):
        v=side*.19
        k.extrude('clear_guard',[(x,v,.143),(x-.023,v,.438),(.078,v,.474),(-.16,v,.363),(-.11,v,.184)],(0,side*.009,0))
        k.bar(K,(x+.043,v,.103),(x-.012,v,.35),.019)
        k.bar(Al,(x,v,.319),(-.06,v,.175),.016)
        k.gear(.192,v+side*.012,.304,.062,K)
        k.cyl(K,(.168,side*.323,.305),(.168,side*.358,.305),.061,28)
        k.cyl(B,(.168,side*.358,.305),(.168,side*.365,.305),.013)
        k.bar(F,(x,side*.278,.16),(.16,side*.325,.471),.035)
        k.bar(Al,(x,side*.278,.16),(-.193,side*.296,.191),.022)
        k.bar(K,(.167,side*.33,.302),(.271,side*.318,.181),.022)
        k.gear(.228,side*.328,.416,.032,K)
        k.gear(x-.012,v+side*.015,.299,.021,Al)
        for j in range(3):
            k.bar(Al,(-.252,side*.274,.186),(-.195+j*.06,side*.29,.395),.011)
            labels(k,-.183+j*.098,side*.347,.348,.089,.058,j==1)
        k.box(K,-.196,side*.297,.288,.235,.006,.046)
        labels(k,-.163,side*.348,.25,d['plate'],.062)
        k.cyl('lamp_green',(-.256,side*.143,.409),(-.285,side*.143,.409),.017)
    for j in range(3): k.roller(x-.019*j,.319+j*d['step'],.009,Al,.225,3,K)
    for z in (.24,.287,.365,.433):
        k.roller(x-.043,z,.009,F,.153,4,K)
    k.box(Al,.35,0,.093,.089,.357,.012)
    k.bar(K,(x-.01,0,.171),(x-.034,0,.473),.012)
    wheels(k,.38,.096,.133,5,.029,G)
    wheels(k,.337,.177,.146,6,.025,G)
    k.roller(.274,.221,.014,K,.159,6,B)
def blue_lip(k,s,m,p,b,d):
    x0,x1,y,h,lip=b
    for side in (-1,1):
        v=side*.313
        k.box(G,-.227,v,.206,.135,.011,.278)
        k.bar(R,(-.298,v,.164),(-.284,v,.503),.027)
        k.bar(R,(-.202,v,.177),(-.14,v,.44),.018)
        for z in [.234,.289,.358,.437]:
            k.cyl(K,(-.245,v,z),(-.245,v+.031*side,z),.018)
            k.gear(-.245,v+.035*side,z,.015,Al)
        k.bar(G,(-.286,v,.458),(-.117,v,.498),.029)
        v=side*.35
        for j in (0,1):
            s.bar(Al,(-.118,v,d['braces']-.056*j),(x1+.033,v,.231-.056*j),.024,.031)
            s.bar(B,(-.048,v+side*.014,d['braces']-.029-.056*j),(x1,v+side*.014,.241-.056*j),.008)
        for u,z in [(-.09,.421),(.094,.344),(x1,.231)]:
            s.gear(u,v+side*.017,z,.023,'orange_print')
        s.bar(R,(-.12,v,.179),(-.12,v,d['braces']),.02)
        s.bar(R,(-.12,v,.26),(x1,v,.173),.016)
        s.bar(Al,(x1,v,.189),(x1,v,h),.017)
    s.box(R,x1-.055,0,h,d['roof'],.68,.012)
    wheels(s,x1+.058,d['roll'],.296,14,.029,'rib_red')
    s.roller(x1+.042,.29,.011,B,.326,4,Al)
    k.roller(-.295,.467,.035,G,.193,4,K)
    k.roller(-.289,.425,.02,K,.212)
    for sign in (-1,1):
        k.bar(G,(-.28,.26*sign,.214),(-.29,.169*sign,.479),.037)
        k.gear(-.236,sign*.328,.451,.04,K)
        k.bar(R,(-.19,.333*sign,.19),(-.076,.333*sign,.466),.022)
        s.bar(K,(x1,.338*sign,.237),(x1,.338*sign,h),.014)
    s.roller(x1+.043,.241,.012,B,.349,6,K)
    k.box(G,-.316,0,.231,.013,.343,.135)
    for side in (-1,1):
        k.bar(K,(-.341,side*.158,.195),(-.345,side*.172,.463),.023)
        k.gear(-.294,side*.297,.387,.034,G)
        s.bar(Al,(x1,side*.308,.182),(x1,side*.219,.403),.015)
    s.roller(x1+.071,.215,.009,F,.335,7,K)
def red_hoops(k,s,m,p,b,d):
    x0,x1,y,h,lip=b
    for sign in (-1,1):
        v=sign*.314
        k.bar(Al,(-.33,v,.17),(-.292,v,.463),.016)
        k.bar(B,(-.309,v,.45),(.273,v,.41),.015)
        k.bar(F,(-.29,v,.321),(-.079,v,.161),.024)
        for x,z in [(-.233,.333),(-.201,.223)]:
            k.gear(x,v+.013*sign,z,.038,K)
        labels(k,.067,sign*.361,.369,d['card'],.098)
        labels(k,.058,sign*.362,.271,.195,.059)
        k.bar(B,(-.299,v,.47),(.288,v,.47),.013)
        k.bar(K,(-.105,v,.181),(-.105,v,.473),.023)
        k.gear(-.137,v+.029*sign,.425,.034,K)
        k.box(F,-.263,v,.241,.087,.022,.146)
        for j in (0,1):
            y=sign*(d['span']+.045*j)
            arc(k,R,(-.221,y,.36),d['radius'],1.5,3.86,.018)
            k.bar(R,(-.315,y,.257),(-.241,y,.168),.023)
        s.gear(.277,v,.207,.033,B)
    for z in (.247,.361,.455):s.roller(x1,z,.008,Al,.322)
    s.roller(.334,.188,.028,K,.31,9,Al)
    for side in (-1,1):
        k.bar(Al,(-.235,side*.285,.462),(.177,side*.285,.487),.017)
        k.gear(-.242,side*.325,.359,.054,F)
        k.box(K,-.211,side*.303,.344,.189,.022,.029)
    k.roller(-.223,.482,.021,B,.23,6,K)
    k.box('lamp_tail',-.257,0,.496,.045,.089,.012)
def lit_bin(k,s,m,p,b,d):
    a,c,y,h,_=b
    for side in (-1,1):
        v=y*side
        s.bar('salmon',(a,v,.168),(a,v,h),.024)
        s.bar('salmon',(c,v,.168),(c,v,h),.026)
        s.bar('lamp_ice',(c+.015,v,.183),(c+.015,v,h-.018),.013)
        s.bar('salmon',(c,v,.164),(a,v,.164),.017)
        s.gear(c,v+side*.013,.186,.029,K)
    s.roller(c-.025,.216,.034,K,.293,7,'salmon')
    s.roller(c,.408,.014,'salmon',.333)
    for z in (.211,.291,.371,.45):
        k.roller(-.341,z,.022,K,.267,6,'tyre')
    for v in (-.262,.262):
        k.bar(B,(-.358,v,.16),(-.343,v,.493),.036)
def twin_green(k,s,m,p,b,d):
    a,c,y,h,lip=b
    # The axle must clear the top seam even at the retracted stop.
    axle=max(d['lower'],.161+.037+.005)
    for sign in [-1,1]:
        v=sign*.305
        s.bar(K,(a,v,.177),(c+.046,v,axle),.023)
        s.bar(K,(c+.051,v,axle),(c,v,d['high']+.018),.021)
        s.bar(K,(c,v,d['high']),(c,v,d['rail']),.012)
        s.bar(Al,(a,v,h),(c,v,d['rail']),.014)
        s.gear(c+.048,v,axle,.037,K)
        s.gear(c,v,d['high'],.037,B)
        k.box(K,-.19,sign*.226,.18,.243,.014,.256)
        k.bar(F,(-.323,v,.164),(-.246,v,.418),.032)
        k.bar(K,(-.323,v,.437),(-.088,v,.437),.026)
        labels(k,-.232,v,.342,.154,.058,True)
        k.box(K,-.213,sign*.283,.164,.241,.011,.22)
        k.bar(K,(-.322,v,.182),(-.322,v,.457),.035)
        k.bar(K,(-.119,v,.177),(-.119,v,.501),.024)
        k.bar(K,(-.253,v,.386),(.271,v,.344),.023)
        s.bar(Al,(.064,v,.256),(c,v,.357),.019)
        s.bar(K,(c,v,.248),(c-.014,v,.47),.018)
        for i in range(3):
            k.gear(-.282+i*.073,v+sign*.012,.233+i*.067,.035 if i==0 else .024,K)
        k.cyl('lamp_green',(-.291,v,.401),(-.291,v+sign*.006,.401),.007)
    wheels(s,c+.049,axle,.261,14,.035,G)
    wheels(s,c,d['high'],.256,13,.034,G)
    k.roller(-.339,.268,.029,K,.238,8,T)
    k.roller(-.333,.403,.023,K,.273,9,K)
    head=m[0][1]
    z=p['outlet']['xyz'][2]
    for sign in [-1,1]:
        v=sign*.116
        head.bar(Al,(-.113,v,z-.139),(.072,v,z-.015),.018)
        head.bar(F,(-.098,v,z-.18),(.11,v,z-.05),.019)
        head.bar(K,(-.107,v,z-.14),(-.096,v,z-.181),.022)
        head.gear(.062,v,z-.047,.033,B)
        head.bar(K,(-.1,v,z-.176),(.06,v,z-.023),.029)
        head.gear(-.074,v+sign*.011,z-.132,.043,K)
        head.gear(.044,v+sign*.012,z-.049,.027,K)
        head.bar(B,(-.11,v,z-.09),(.019,v,z-.021),.017)
        k.bar(K,(-.328,sign*.238,.512),(-.328,sign*.238,.163),.035)
        k.cyl(K,(-.341,sign*.245,.311),(-.34,sign*.265,.31),.039)
    k.bar(F,(-.321,-.238,.432),(-.321,.238,.432),.018)
    s.bar(K,(c,-.29,d['high']+.045),(c,.29,d['high']+.045),.016)
    head.roller(.063,z-.084,.028,K,.123,5,T)
def trellis(k,s,m,p,b,d):
    a,c,y,h,lip=b
    for sign in (-1,1):
        v=sign*.337
        for x in (-.331,-.212,-.113,.008):
            k.bar(K,(x,v,.171),(x,v,h),.021)
        k.bar(K,(-.33,v,h),(.049,v,h),.027)
        k.bar(K,(-.33,v,.432),(.039,v,.432),.018)
        for j in range(d['columns']):
            x=-.328+j*.058
            for l in range(5):
                z=.18+l*d['pitch']
                u=x+.054*(l%2)
                end=x+.054*(1-l%2)
                k.bar(K,(u,v,z),(end,v,z+d['pitch']),.012)
        k.bar(F,(-.32,v,.238),(-.313,v,.571),.062,.034)
        k.box(B,-.294,v+sign*.014,.402,.108,.022,.14)
        k.bar(K,(.037,v,.17),(.067,v,.615),.024)
        s.bar(K,(c,v,.262),(a,v,.262),.017)
        for t in [.24,.308,.373]:
            k.cyl(F,(-.291,v,t),(-.291,v+sign*.023,t),.018)
        k.bar(K,(-.288,v,.21),(-.292,v,.531),.039)
        for z in (.224,.272,.32,.372):k.gear(-.288,v+sign*.014,z,.021,K)
        k.cyl('lamp_tail',(-.318,v,.194),(-.347,v,.194),.018)
        s.bar(K,(c,v,.163),(c,v,h),.019)
        s.bar(K,(c,v,.181),(-.03,v,.181),.021)
        s.bar(K,(c,v,.402),(-.03,v,.402),.012)
        s.bar(K,(c,v,h),(-.071,v,h),.013)
    for z in (.224,.296,.365,.434):
        k.roller(-.336,z,.018,K,.276,7,T)
    for v in np.linspace(-.269,.269,4):
        k.bar(K,(-.349,v,.173),(-.333,v,.577),.027)
        k.box(K,-.348,v,.445,.029,.04,.121)
    k.roller(-.336,.633,.033,K,.279,4,F)
    s.roller(c+.012,.125,.024,K,.293,13,K)
    for u in (-.276,-.091,.091,.276):
        k.box(K,-.342,u,.469,.048,.042,.18)
        k.box(B,-.364,u,.56,.016,.024,.056)
    for sign in (-1,1):
        for row in range(5):
            for j in range(5):
                x=-.314+.064*j
                z=.18+row*.082
                k.bar(K,(x,.343*sign,z),(x+.067,.343*sign,z+.082),.008)
                k.bar(K,(x,.343*sign,z+.082),(x+.067,.343*sign,z),.009)
        k.bar(K,(-.31,sign*.144,.641),(.047,sign*.144,.641),.017)
    s.box(K,c,0,d['band'],.014,.662,.122)
    s.box(W,c+.008,0,d['band'],.003,.655,.017)
    for j in range(6):
        for i in range(3):
            s.box(W,c+.011,.285-j*.112,d['band']+.035+.026*i,.039+.012*((j+i)%4),.003,.008,pi/2)
    for v in [-.268,-.127,.127,.268]:
        s.bar(K,(c,v,.13),(c,v,d['band']),.012)
    s.roller(c,.388,.008,K,.318)
def green_riser(k,s,m,p,b,d):
    from batch_hardware import green
    green(k,s,m,p,b,d)
    h=d['height']
    for sign in (-1,1):
        v=sign*.342
        for x in [-.34,0,.34]:
            k.bar(Al,(x,v,.437),(x,v,h),.019)
        for x in [-.34,0]:
            k.bar(Al,(x,v,.477),(x+.333,v,h),.012)
            k.bar(B,(x,v,h),(x+.333,v,.487),.012)
        k.bar(Al,(-.34,v,h),(.34,v,h),.019)
    k.roller(-.353,.535,.018,'anod_red',.278,14,'rib_red')
    k.roller(-.379,.36,.044,K,.258,9,T)
    k.roller(-.365,.535,.022,'anod_red',.264,14,'anod_red')
    for j in (-1,1):
        v=.337*j
        k.bar(Al,(-.333,v,.17),(.326,v,.575),.019)
        k.bar(Al,(.32,v,.18),(-.331,v,.566),.016)
        k.bar(Al,(0,v,.175),(0,v,.542),.016)
        k.cyl('lamp_ice',(-.353,v,.303),(-.371,v,.303),.011)
        k.tube(B,[(-.354,j*.147,.332),(-.386,j*.147,.204),(-.357,j*.065,.187),(-.354,j*.055,.337)],[.008]*4,7,ref=(0,1,0))
def white_shields(k,s,m,p,b,d):
    a,c,y,h,lip=b
    for sign in (-1,1):
        v=.342*sign
        rr=d['radius']
        poly=[(.044+rr*cos(u),v,.384+rr*sin(u)) for u in np.linspace(-pi,pi,33)[:-1]]
        s.extrude(W,poly,[0,.01*sign,0])
        s.bar(Al,(c,v,.186),(c,v,d['cap']),.022)
        s.bar(F,(c,v,d['cap']),(c-.135,v,.452),.013)
        k.bar(R,(-.322,sign*.283,.158),(-.296,sign*.283,.454),.035)
        k.bar(Al,(-.324,sign*.277,.227),(-.031,sign*.277,.462),.021)
        k.gear(-.314,sign*.295,.266,.046,F)
        k.gear(-.296,sign*.301,.45,.027,K)
        k.bar(K,(-.185,v,.179),(.119,v,.183),.013)
        k.cyl('lamp_blue',(-.304,v,.165),(-.334,v,.165),.008)
    s.box(W,c,0,.182,.009,.689,.368)
    for j in (-1,1):
        s.box(W,c-.043,j*.284,.544,.1,.054,.045)
        s.bar(F,(c-.087,j*.296,.552),(c+.004,j*.296,.224),.013)
        k.box(K,-.281,j*.138,.237,.117,.144,.115)
        k.gear(-.326,j*.204,.304,.048,B)
        k.bar(Al,(-.284,j*.169,.241),(-.311,j*.204,.429),.019)
    k.bar(W,(-.274,-.287,.409),(-.274,.287,.409),.038,.058)
    for j in range(4):
        for i in range(3):
            z=.247+i*.113
            s.box(F,c+.008,.25-j*.166,z,.001,.085+.022*((j+i)%3),.017)
            s.box(B,c+.008,.25-j*.166,z-.018,.001,.053,.009)
    s.bar(Al,(c,-.34,d['cap']),(c,.34,d['cap']),.014)
    s.roller(c+.022,.142,.031,K,.304,8,T)
    s.roller(c+.043,.199,.017,B,.327,5,Al)
    k.box(W,-.194,0,.394,.115,.643,.079)
    k.bar(W,(-.274,-.285,.376),(-.131,-.285,.542),.037)
    k.bar(W,(-.274,.285,.376),(-.131,.285,.542),.037)
    k.extrude(W,[(-.311,-.273,.449),(-.162,-.273,.573),(-.157,-.273,.56),(-.306,-.273,.435)],[0,.546,0])
    for sign in (-1,1):
        k.bar(R,(-.333,sign*.282,.317),(-.244,sign*.282,.514),.028)
        k.box(R,-.326,.295*sign,.287,.063,.028,.107)
        k.bar(K,(-.317,.26*sign,.452),(-.222,.26*sign,.53),.014)
    for j in range(4):
        for i in range(3):
            s.box(F,c+.009,.272-j*.166,.275+i*.113,.001,.043,.007)
    k.roller(-.332,.318,.031,Al,.218,4,R)
def open_deck(k,s,m,p,b,d):
    a,c,y,h,lip=b
    s.box(F,.075,0,.274,.325,.631,.014)
    for side in (-1,1):
        v=side*.313
        s.bar(B,(a,v,.18),(a,v,h),.014)
        s.bar(Al,(c,v,.169),(c,v,h),.012)
        s.bar(F,(a,v,h),(c,v,h),.014)
        s.bar(B,(a,v,.193),(c,v,.193),.016)
        s.bar(Al,(a,v,.196),(c,v,.314),.012)
        k.bar(Al,(-.292,side*d['span'],.18),(-.243,side*d['span'],.455),.028)
        k.bar(F,(-.039,side*d['span'],.174),(-.241,side*d['span'],.433),.018)
        k.bar(B,(-.291,v,.175),(.273,v,.175),.022)
        k.box(K,-.179,side*.235,.19,.089,.062,.073)
        k.gear(-.235,side*.235,.279,.041,F)
        k.gear(-.242,side*.23,d['roller'],.057,K)
        k.tube(K,[(-.175,v,.179),(-.119,v,.233),(-.032,v,.247),(.151,v,.191)],[.006]*4,8,ref=(0,1,0))
    k.roller(-.239,d['roller'],.048,K,d['span'],3,T)
    for sign in (-1,1):
        k.cyl(K,(-.242,.141*sign,.418),(-.242,.277*sign,.418),.047)
        k.cyl(B,(-.242,.246*sign,.418),(-.242,.258*sign,.418),.048)
        k.box(K,-.205,.077*sign,.251,.131,.064,.222)
        k.gear(-.278,.262*sign,.276,.032,B)
        k.bar(Al,(-.231,.237*sign,.355),(.26,.266*sign,.29),.013)
        s.bar(F,(c,.312*sign,h),(.096,.312*sign,h+.059),.008)
        s.bar(B,(.096,.312*sign,h+.059),(a,.312*sign,h),.009)
        k.bar(F,(-.33,.266*sign,.175),(-.179,.266*sign,.315),.018)
        k.bar(B,(-.277,.246*sign,.301),(-.174,.246*sign,.408),.025)
        k.gear(-.121,.232*sign,.235,.052,F)
        k.gear(-.121,.246*sign,.235,.024,K)
        k.cyl(B,(-.179,.278*sign,.211),(-.209,.278*sign,.319),.024)
    k.bar(Al,(-.206,-.132,.397),(-.186,-.126,.509),.014)
    k.box('lamp_amber',-.186,-.126,.508,.037,.037,.019)
    k.roller(-.251,.309,.014,Al,.212,6,F)
    k.box('lamp_amber',-.248,-.162,.455,.036,.027,.021)
    k.bar(Al,(.312,-.319,.167),(.312,.319,.167),.02)
    s.roller(c,.395,.009,Al,.321)
    s.roller(c,.289,.009,F,.321)
    k.bar(F,(-.24,-.246,.481),(-.24,.246,.481),.014)
    s.roller(c,.227,.013,F,.319)
def transverse(k,s,p,b,rng,team):
    """3543. Silver stack on the back deck, with its exit over the left side."""
    import competition_kit as ck, modular_rack as rack
    bank=p['working_shooter']
    cx=bank['outlets']['head'][0]
    local=dict(bank,bearing_deg=180,outlets={key:[-y,x-cx,z] for key,(x,y,z) in bank['outlets'].items()})
    side=ck.Assembly()
    rack.basket(s,b,p['rack']['basket'])
    rack.upper(side,p['rack'],local,rng,team)
    ck.exit_wheels(side,local,guide=Al)
    for mat,V in side.v.items():
        k.add(mat,[(cx+y,-x,z) for x,y,z in V],side.f[mat])
    return []

def green_visor(k,s,m,p,b,d):
    v=d['span']
    for j in range(2):
        k.roller(.337,.266+j*(d['roller']-.266),.038,G,v,9,G)
    k.roller(.359,.166,.029,K,.149,7,T)
    k.box(F,.333,0,.072,.151,.302,.021)
    for sign in (-1,1):
        y=sign*.234
        k.bar(F,(.346,y,.178),(.338,y,.436),.015)
        k.gear(.314,y,.378,.025,Al)
        k.bar(B,(.308,y,.433),(-.257,y,.434),.017)
        for j in range(4):
            low=.198+j*.066
            x=-.338+j*.041
            k.box(Al,x,y,low,.124,.022,.025)
            k.bar(F,(x-.051,y,low),(x+.047,y,low+.062),.013)
            k.cyl(K,(x+.038,y,low+.01),(x+.038,y+sign*.009,low+.01),.008)
        k.bar(Al,(-.334,y,.16),(-.223,y,.458),.021)
        k.bar(K,(-.224,y,.274),(-.139,y,.469),.013)
        k.bar(Al,(-.136,y,.441),(-.136,y,d['lid']),.018)
        k.bar(Al,(.196,y,.406),(.196,y,d['lid']),.018)
    if d.get('steps'):
        for i in range(4):
            z=.227+i*.071
            x=-.368+i*.024
            k.box(B,x,.03,z,.044,.322,.046)
            k.box(Al,x-.026,.03,z+.029,.009,.325,.008)
            for j in (-1,1):
                k.cyl(K,(x-.024,.03+j*.115,z+.017),(x-.027,.03+j*.115,z+.017),.007,9)
                k.bar(Al,(x,.03+j*.16,z),(x+.03,.03+j*.16,z+.067),.012)
    k.roller(-.321,.233,.018,B,.243,5,K)
    k.box('lamp_amber',-.351,0,.184,.031,.05,.038)
    if not d.get('open_top'):
        k.box(W,.111,0,d['lid'],.44,.56,.009)
    else:
        k.box(K,-.106,0,d['lid']-.023,.017,.541,.022)
        for i in range(3):
            k.roller(-.318+.032*i,.279+i*.069,.031,Al,.177,4,F)
    for sign in (-1,1):
        k.bar(F,(-.331,.156*sign,.206),(-.191,.146*sign,.431),.024)
        k.bar(Al,(-.112,.205*sign,.277),(.166,.249*sign,.345),.016)
        k.bar(K,(.297,.217*sign,.196),(.297,.217*sign,.449),.023)
        k.cyl(F,(.339,.175*sign,d['roller']),(.339,.257*sign,d['roller']),.026)
        k.gear(-.144,.232*sign,.382,.048,B)
    k.roller(-.338,.357,.022,Al,.188,5,F)
    k.box(Al,.437,0,.047,.01,.299,.104)
    k.box(W,.438,0,.055,.01,.279,.089)
    k.roller(.34,.456,.014,Al,.235)
    k.box(K,-.335,-.199,.188,.056,.065,.081)
    k.box('lamp_amber',-.368,-.199,.204,.017,.046,.034)
    for i in range(0 if d.get("open_top") else 10):
        k.box(F,.047+i*.023,0,d['lid']+.009,.003,.457,.001)
    for v in (-.276,.276):
        k.box(K,.038,v,d['lid']-.038,.489,.014,.04)
    k.box(K,.278,0,d['lid']-.039,.017,.56,.039)
def yellow_comb(k,s,m,p,b,d):
    a,c,y,h,lip=b
    for sign in (-1,1):
        v=sign*.342
        for u in [a,c]:
            s.bar(Al,(u,v,.157),(u,v,h),.016)
        for j in range(d['webs']):
            l=a+(c-a)*j/d['webs'];r=l+(c-a)/d['webs']
            s.bar(B,(l,v,.18),(r,v,h-.02),.011)
            s.bar(Al,(l,v,h-.02),(r,v,.18),.012)
            for z in (.18,h-.02):
                s.cyl(K,(l,v,z),(l,v+.011*sign,z),.006)
        k.bar(K,(-.342,v,.164),(-.29,v,.475),.021)
        k.bar(F,(-.339,v,.191),(-.173,v,.474),.015)
        k.bar(Al,(-.186,v,.197),(-.319,v,.478),.014)
        k.bar(F,(-.345,sign*.196,.17),(-.345,sign*.196,.466),.03)
        k.gear(-.268,v,.404,.049,F)
        for j in range(3):k.gear(-.282+j*.048,v,.331-j*.064,.03,K)
        s.gear(c,v,.201,.037,K)
    # The same arm carries the print strip and pickup comb. A pickup lowers it.
    from competition_kit import Assembly
    joint,_=next(item for item in m if item[0]['motion']=='fold')
    pick=Assembly()
    m[:]=[(joint,pick)]
    wheels(pick,.062,-.009,.283,15,.035,G)
    pick.roller(.161,0,.014,Al,.317,12,B)
    pick.roller(.269,.009,.02,K,.317,6,T)
    for v in np.linspace(-.287,.287,12):
        pick.bar(G,(.04,v,-.017),(.119,v,-.019),.018)
        pick.bar(K,(.119,v,-.019),(.179,v,.014),.013)
        pick.cyl(Al,(.121,v,-.031),(.121,v,-.018),.008,9)
    pick.box(K,.211,0,-.006,.082,.626,.014)
    for j in range(4):
        pick.box(W,.202,-.243+.153*j,-.009,.018,.10,.003)
        pick.box(B,.234,-.243+.153*j,-.008,.013,.071,.002)
    for j in (-1,1):
        v=j*.319
        pick.bar(Al,(0,v,0),(.277,v,0),.018,.024)
        pick.gear(.265,v,.01,.02,F)
        pick.gear(.013,v,.006,.035,K)
        k.bar(B,(.273,v,.164),(.34,v,.196),.021)
        k.cyl(Al,(.34,v-.025,.196),(.34,v+.025,.196),.019)
    for sign in (-1,1):
        k.bar(Al,(-.363,sign*.24,.17),(-.363,sign*.24,.46),.024)
        k.box('lamp_tail',-.374,sign*.23,.257,.018,.045,.052)
        k.gear(-.244,sign*.326,.423,.058,B)
        s.bar(F,(a,sign*.335,h-.019),(c,sign*.335,h-.019),.013)
    k.roller(-.231,.484,.036,K,.285,10,T)
    k.roller(-.312,.441,.018,B,.275,6,T)
    k.box('lamp_tail',-.369,.037,.368,.025,.072,.082)
    k.box('lamp_tail',-.356,0,.264,.027,.056,.04)
def orange_loop(k,s,m,p,b,d):
    a,c,y,h,lip=b
    orange='orange_print'
    for sign in (-1,1):
        v=sign*.309
        k.bar(K,(-.315,v,.159),(-.286,v,.567),.031)
        k.bar(Al,(-.347,v,.183),(-.345,v,.589),.017)
        k.bar(orange,(-.283,v,.56),(-.111,v,.582),.024)
        k.box(K,-.245,v,.174,.171,.026,.342)
        k.box(orange,-.173,v+.025*sign,.194,.028,.016,.307)
        k.box('rib_red',-.424,sign*.424,.043,.044,.041,.119)
        k.gear(-.244,v+.019*sign,.336,.04,F)
        k.cyl('lamp_amber',(-.286,v,.573),(-.315,v,.573),.014)
        s.bar(Al,(c,v,.182),(c,v,h),.011)
        s.bar(F,(a,v,.156),(c,v,.156),.017)
        s.bar(Al,(a,v,h),(c,v,h),.01)
        s.bar(W,(a,v,d['guard']),(c-.061,v,d['guard']),.018)
        s.bar(B,(a,v,.174),(a,v,h),.022)
        s.cyl(K,(.092,v,.459),(.092,v+sign*.008,.459),.018)
        arc(k,orange,(-.156,v+.036*sign,.302),d['radius'],-1.45,1.63,.016)
        k.bar(orange,(-.15,v,.19),(-.097,v,.176),.017)
        k.bar(orange,(-.179,v,.403),(-.301,v,.476),.013)
    s.roller(c+.011,.115,.037,K,.186,6,F)
    s.roller(c,.197,.012,B,.254)
    k.roller(-.312,.536,.041,K,.187,6,F)
    k.box(orange,-.232,.079,.589,.151,.225,.025)
    k.box(K,-.313,.076,.446,.077,.201,.145)
    k.roller(-.348,.572,.031,F,.179,5,Al)
    k.box('lamp_amber',-.331,-.23,.497,.045,.065,.067)
    k.bar(Al,(-.369,-.261,.184),(-.314,-.211,.509),.026)
    k.cyl(F,(-.272,-.177,.246),(-.272,-.177,.532),.042)
    for i in range(4):
        k.box(K,-.318,-.211,.234+i*.063,.097,.11,.018)
        k.box(orange,-.347,.15,.219+i*.065,.018,.096,.018)
    k.roller(-.334,.584,.017,Al,.19,2,K)
    k.box(K,-.342,.066,.21,.05,.151,.208)
    k.roller(-.36,.456,.039,B,.126,3,T)
    k.box(Al,-.354,.092,.536,.046,.197,.039)
    k.box(orange,-.353,.092,.627,.038,.198,.026)
    k.box(F,-.355,-.229,.21,.038,.117,.316)
    for i in range(5):
        k.box(orange,-.379,-.229,.248+i*.053,.009,.11,.012)
    for j in (-1,1):
        s.bar(Al,(a,j*.31,h-.062),(c,j*.31,h-.062),.011)
        s.box(K,c,j*.312,.208,.029,.028,.042)
        k.cyl(Al,(-.205,j*.325,.358),(-.158,j*.325,.423),.014)

def low_print(k,s,m,p,b,d):
    a,c,y,h,lip=b
    k.box(K,-.343,0,.172,.011,.571,.134)
    for j in range(6):
        k.box(W,-.35,-.238+j*.095,.207,.003,.076,.015)
        k.box(B,-.35,-.238+j*.095,.268,.003,.052,.012)
        k.box(W,-.35,-.238+j*.095,.237,.003,.029,.009)
    k.box('lamp_amber',-.331,-.27,.351,.033,.04,.052)
    for sign in (-1,1):
        k.bar(Al,(-.326,sign*.276,.163),(-.326,sign*.276,.422),.017)
        k.bar(Al,(-.326,sign*.276,.422),(-.129,sign*.276,.41),.014)
        s.bar(K,(a,sign*.303,.414),(c,sign*.303,.192),.013)
        s.bar(B,(a,sign*.303,.17),(a,sign*.303,.441),.019)
        for i in range(3):
            s.bar(K,(a,sign*.304,.306+i*.038),(c,sign*.307,.188+i*.012),.006)
        k.bar(Al,(-.345,sign*.27,.438),(-.098,sign*.268,.473),.021)
        k.bar(K,(-.344,sign*.279,.306),(-.344,sign*.279,.444),.024)
        k.box(K,-.272,sign*.257,.193,.126,.024,.156)
        k.box(B,-.164,sign*.279,.209,.034,.014,.195)
        k.bar(B,(-.165,sign*.28,.386),(-.278,sign*.28,.327),.014)
        k.gear(-.219,sign*.29,.359,.036,B)
    k.roller(-.317,.431,.013,K,.29)
    s.roller(c,.191,.022,K,.309,8,B)

def side_light(k,s,m,p,b,d):
    k.box(K,-.331,0,.258,.019,.41,.102)
    for sign in (-1,1):
        y=.276*sign
        k.bar(Al,(-.299,y,.166),(-.299,y,.448),.016)
        k.extrude('salmon',[(-.32,y,.431),(-.073,y,.452),(-.172,y,.178)],(0,sign*.008,0))
        k.gear(-.121,y+sign*.016,.286,.036,B)
        k.gear(-.092,y+sign*.016,.421,.026,K)
        k.bar(K,(-.299,y,.458),(-.065,y,.386),.023)
        k.bar(Al,(-.087,y,.433),(.143,y,.363),.011)
        for i in range(4):k.box(W,-.06,y+sign*.032,.31+i*.033,.022,.004,.013)
    k.box('lamp_tail',-.35,-.218,.374,.026,.041,.038)
    k.box('lamp_amber',-.349,.059,.379,.025,.04,.029)
