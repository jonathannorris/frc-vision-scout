"""Optional hardware on the broadcast-specific robot profiles."""
from math import sin,cos,pi
import numpy as np
K='black_oxide';Al='machined';B='brushed';G='gum'
def wheels(k,x,z,span,count,r,ink):
    k.roller(x,z,.012,Al,span+.022)
    for y in np.linspace(-span,span,count):
        k.cyl(ink,(x,y-.016,z),(x,y+.016,z),r,20)
        for t in (-1,1):
            k.cyl(K,(x,y+t*.016,z),(x,y+t*.02,z),r*.64,12)
            k.cyl(Al,(x,y+t*.02,z),(x,y+t*.024,z),r*.29,8)
def gold(k,s,m,p,b,d):
    x0,x1,y,h,lip=b
    for side in (-1,1):
        v=side*.163
        k.bar(K,(-.321,v,.17),(-.321,v,.529),.029)
        k.bar(K,(-.32,v,.50),(-.30,0,.174),.031)
        k.bar(G,(-.32,v,.192),(-.32,0,.495),.013)
        k.bar(Al,(-.32,v,.49),(-.303,v,.58),.018)
        k.box(G,-.314,v,.17,.059,.091,.061)
        for x in (x0,x1):
            s.bar(K,(x,side*y,.185),(x,side*y,h),.019)
            for z in (.21,.4,h-.016):
                s.cyl(Al,(x,side*y,z),(x,side*(y+.014),z),.005,8)
        s.bar(B,(x0,side*y,h),(x1,side*y,h),.014)
        s.bar(K,(x0,side*y,.29),(x1,side*y,.29),.018)
        s.bar(K,(x0,side*y,.19),(x0+.20,side*y,.289),.016)
        s.gear(.376,side*.334,.195,.032,G)
    for z in (.28,d['cross'],.532):k.roller(-.322,z,.013,Al,.168,4,K)
    s.bar(Al,(x1,-y,h),(x1,y,h),.012)
    for t in (-1,1):
        k.bar(G,(-.345,.139*t,.206),(-.345,.024*t,.407),.031,.016)
        k.box(K,-.344,.166*t,.176,.022,.02,.397)
        k.bar(B,(-.345,.164*t,.519),(-.32,.27*t,.215),.013)
    k.bar(K,(-.346,-.18,.463),(-.346,.18,.463),.022,.037)
    s.roller(.435,.19,.024,K,.31,9,K)
    head=m[0][1]
    z=p['outlet']['xyz'][2]
    for t in (-1,1):
        v=t*.117
        head.extrude(G,[(-.067,v,z-.17),(.124,v,z-.17),(.125,v,z-.096),(.048,v,z-.016),(-.065,v,z-.034)],[0,t*.009,0])
        head.bar(K,(-.06,v,z-.041),(.036,v,z-.028),.017)
        head.gear(.077,v+t*.011,z-.104,.029,K)
    head.roller(-.055,z-.052,.027,G,.106,4,K)
def green(k,s,m,p,b,d):
    for side in (-1,1):
        v=.339*side
        for j in range(4):
            a=-.34+.172*j;c=a+.172
            k.bar(Al,(a,v,.185),(a,v,.49),.019)
            k.bar(Al,(a,v,.193),(c,v,.486),.014)
            k.bar(B,(c,v,.19),(a,v,.486),.012)
            for z in (.194,.486):k.cyl(K,(a,v,z),(a,v+side*.015,z),.005)
        for z in (.19,.489):k.bar(Al,(-.34,v,z),(.347,v,z),.021)
        for x in (-.34,.34):
            k.bar(Al,(x,v,.489),(x,.216*side,.194),.016)
            k.bar(Al,(x,v,.19),(x,.218*side,.44),.015)
            k.bar(K,(x,.225*side,.192),(x,.225*side,.452),.026)
        k.bar(K,(.354,side*.113,.18),(.336,side*.113,.418),.022)
    for j in (0,1):
        wheels(k,-.347,.322+j*d['pitch'],.176 if not j else .13,7 if not j else 5,.04,G)
        wheels(k,.348,.322+j*.091,.191,6,.035,G)
    k.roller(-.354,.481,.01,Al,.334)
    k.roller(.342,.411,.009,Al,.322)
    for v in (-.146,0,.146):
        k.bar(K,(.396,v,.18),(.38,v,.418),.019)
        k.box(K,.38,v,.394,.046,.042,.051)
        k.cyl(B,(.391,v,.416),(.407,v,.416),.007)
    for i in (-1,1):
        k.bar(Al,(.39,i*.241,.193),(.339,i*.234,.485),.02)
        k.bar(K,(-.384,i*.24,.193),(-.344,i*.185,.44),.014)
        k.gear(.356,.255*i,.329,.04,Al)
def fit(base,sled,moving,spec,bounds):
    d=spec['hardware']
    if d["type"] not in globals():
        from district_hardware import mount
        return mount(base,sled,moving,spec,bounds,d)
    globals()[d['type']](base,sled,moving,spec,bounds,d)

def ladder(k,s,m,p,b,d):
    a,c,y,h,f=b
    for sign in (-1,1):
        v=sign*.219
        k.bar(Al,(-.361,v,.181),(-.361,v,h),.019,.023)
        k.bar(K,(-.361,v,.21),(-.235,v,.645),.023)
        k.bar(Al,(-.361,v,.65),(-.205,v,.702),.028)
        k.bar(Al,(-.205,v,.702),(-.158,v,.623),.023)
        k.box('powder',-.352,v,.611,.046,.034,.087)
        w=sign*(y+.019)
        s.bar(K,(a,w,.304),(c,w,.304),.024,.036)
        s.bar(B,(a,w,h),(c,w,h-.017),.022)
        s.bar(Al,(c,w,.221),(c,w,h-.017),.018)
        # Milled arcs with the bushing and pin heads exposed below the clear side.
        for side in [-1,1]:
            u=.086+.18*side
            path=[(u+.146*np.cos(t),w,.161+.101*np.sin(t)) for t in np.linspace(.03,3.1,14)]
            s.tube(Al,path,[.019]*len(path),9,ref=(0,1,0))
            for x,_,z in path[1::3]:s.cyl(K,(x,w,z),(x,w+sign*.024,z),.006)
        s.gear(.104,w,.216,.048,B)
        s.box('powder',.127,w+sign*.023,.394,d["tag"],.008,.201)
        for x in (.019,.231):
            for z in (.402,.566):s.cyl(K,(x,w,z),(x,w+sign*.034,z),.005)
        for j in range(4):
            s.box(B,.088,w+sign*.029,.432+.018*j,.1,.002,.006)
    for sign in (-1,1):
        v=sign*.349
        s.box(K,.088,v,.561,.471,.014,.031)
        s.box(K,.088,v,.271,.465,.014,.023)
        s.bar(Al,(a,v,.675),(c,v,.675),.019)
        k.bar(B,(-.24,v,.23),(.327,v,.222),.012,.032)
        k.bar(K,(-.32,v,.478),(-.217,v,.478),.022)
        k.bar(K,(-.292,v,.223),(-.277,v,.53),.017)
        for h0 in (.235,.474):k.bar(K,(-.292,v,h0),(-.305,sign*.219,h0),.021)
        k.bar(Al,(-.322,sign*.219,.649),(-.074,sign*.329,.656),.016)
        s.bar(K,(a,v,.598),(c,v,.598),.013)
    k.bar(Al,(-.21,-.22,.702),(-.21,.22,.702),.019)
    s.roller(c+.016,.332,.015,K,y)
    s.roller(c+.011,h-.036,.012,B,y)
    for i,z in enumerate(np.linspace(.21,.601,d['rungs'])):
        k.roller(-.351,z,.032,K,.207,5,'tyre')
        k.roller(-.385,z+.033,.006,B,.219)
        for side in (-1,1):
            k.gear(-.35,side*.227,z,.021,Al)
    wheels(k,-.324,.629,.157,5,.039,K)

def wheel(k,s,m,p,b,d):
    x=-.09;z=.385
    v=.337;r=d['radius']
    for t in (-1,1):
        k.bar(B,(-.33,t*.31,.174),(-.33,t*.31,.479),.025)
        k.bar(Al,(-.33,t*.31,.479),(-.11,t*.31,.51),.014)
        k.bar(B,(-.14,t*.31,.495),(-.31,t*.31,.18),.014)
        k.bar('black_oxide',(-.069,t*.324,.211),(.232,t*.324,.22),.014)
        k.gear(-.285,t*.317,.212,.046,'fabricator')
        s.bar(Al,(.34,t*.325,.473),(.433,t*.325,.35),.014)
        s.bar(Al,(.432,t*.325,.34),(.434,t*.325,.164),.016)
        k.bar(Al,(-.33,t*.315,.471),(.23,t*.315,.419),.014)
        k.bar(B,(-.32,t*.32,.28),(.136,t*.32,.266),.021)
        k.bar(K,(.03,t*.318,.183),(.29,t*.318,.36),.011)
    k.roller(-.356,.438,.034,B,.318,8,Al)
    for h in (.181,.292,.476):k.roller(-.33,h,.012,Al,.312)
    k.cyl(Al,(x,.203,z),(x,v+.016,z),.016)
    for a in (0,pi):
        path=[(x+r*cos(u),v,z+r*sin(u)) for u in np.linspace(a,a+pi,25)]
        k.tube(K,path,[.016]*len(path),10,ref=(0,1,0))
    k.bar(K,(x-r,v,z),(x+r,v,z),.017)
    k.gear(x,v+.012,z,.032,B)
    for j in np.linspace(-.287,.287,13):
        s.bar(Al,(.442,j,.089),(.396,j,.205),.013)
        s.cyl(B,(.416,j-.008,.124),(.416,j+.008,.124),.046,12)
    s.roller(.441,.449,.009,Al,.324)
    s.bar(Al,(.45,-.306,.08),(.45,.306,.08),.022,.014)
    s.roller(.446,.362,.031,"fabricator",.316,3,K)
    for x in (-.33,-.12):
        for sign in (-1,1):
            k.bar(Al,(x,.29*sign,.18),(x,.29*sign,.376),.021)
            k.gear(x,.29*sign,.218,.022,K)

def cube(k,s,m,p,b,d):
    v=d['edge']
    for t in (-1,1):
        y=t*v
        for x in (-.291,.297):
            k.bar(Al,(x,y,.135),(x,y,.534),.029,.041)
            k.box(B,x,y,.203,.059,.047,.298)
            for z in (.207,.279,.451,.511):
                k.cyl(K,(x,y,z),(x,y+t*.026,z),.006,6)
        k.bar(Al,(-.31,y,.511),(.321,y,.511),.029,.046)
        k.bar(B,(-.3,y,.194),(.297,y,.194),.033)
        k.bar(Al,(-.243,y,.212),(.105,y,.49),.011)
        k.bar(K,(-.17,y,.417),(-.025,y,.231),.012)
        k.wire('coax',(-.235,y,.304),(.184,y,.273),.07,.006)
        k.gear(.274,y+t*.021,.238,.045,K)
        k.gear(.302,y+t*.019,.45,.031,B)
        k.bar(B,(.303,y,.455),(.36,y,.188),.023)
        k.bar(Al,(.395,y,.152),(.289,y,.381),.016)
        k.box(K,.31,y,.223,.046,.031,.042)
    for z in (.182,.368,.502):k.roller(-.288,z,.014,Al,v)
    k.roller(.303,.478,.038,K,v,10,'abs')
    for u in np.linspace(-v+.032,v-.032,8):
        line=[(.335+.052*np.sin(a),u+.005*a,.478+.053*np.cos(a)) for a in np.linspace(-pi,pi,24)]
        k.tube('tyre',line,[.007]*24,7,ref=(0,1,0))
    k.roller(.396,.109,.029,'tyre',.158,6,K)
    k.roller(.421,.082,.021,Al,.161)
    wheels(k,.041,.255,.065,3,.034,G)
    for x in (.297,.404):
        k.roller(x,.169,.017,B,v)
    for t in (-1,1):
        k.box(B,0,t*.294,.203,.541,.012,.035)
        k.sheet("clear_guard",[(-.31,t*.292,.193),(.3,t*.292,.193),(.3,t*.292,.51),(-.31,t*.292,.51)])
        k.box(Al,.292,t*v,.194,.059,.029,.352)
        k.bar(B,(.317,t*.184,.31),(.317,t*.184,.545),.028)
        k.box("fabricator",.054,t*.288,.249,.147,.008,.109)
        for j in range(3):k.box(B,.038,t*.299,.269+.022*j,.132,.005,.011)
        k.gear(.116,t*.27,.287,.025,K)
    k.roller(.335,.478,.053,K,.198,9,"tyre")
    k.roller(.407,.161,.021,K,.167)
    k.box('intake_blue',-.326,0,.216,.015,.31,.106)
    k.box(B,-.337,0,.228,.009,.263,.079)
    for j in range(7):k.box(K,-.342,-.112+.037*j,.244,.006,.014,.042)
def cantilever(k,s,m,p,b,d):
    x0,x1,y,h,lip=b
    low=-.297; high=low+d['lean']
    s.box('abs',.115,0,.264,.353,.661,.009)
    s.box('shroud',x1+.01,0,.13,.012,.662,.139)
    for t in (-1,1):
        s.box('abs',.115,t*.332,.139,.356,.01,.136)
        s.bar(K,(x0,t*.34,.225),(x1,t*.34,.22),.018)
        k.box(K,-.245,t*.248,.169,.181,.078,.052)
        k.box(B,-.238,t*.249,.221,.111,.053,.006)
        v=t*.141
        k.bar(K,(low,v,.171),(high,v,.523),.036,.029)
        k.bar(K,(low+.146,v,.18),(high+.121,v,.492),.029)
        k.bar(K,(high,v,.523),(high+.124,v,.492),.029)
        k.bar('fabricator',(low,v,.203),(high+.112,v,.445),.018)
        k.bar(K,(low+.11,v,.181),(high-.02,v,.417),.023)
        k.gear(high,v,.411,.044,'fabricator')
        k.gear(low,v,.199,.034,K)
        k.bar(K,(-.328,t*.267,.195),(high,v,.403),.019)
        k.wire('coax',(-.241,t*.296,.189),(high,t*.145,.427),.096,.005)
        k.wire(G,(-.241,t*.226,.178),(high+.028,t*.146,.405),.043,.003)
        k.box('lamp_amber',high,v+t*.019,.35,.033,.011,.018)
    for x,z,r in ((-.32,.215,.021),(-.248,.32,.022),(high,.487,.03),(high+.092,.436,.017)):
        k.roller(x,z,r,K,.145,3,'fabricator')
    k.roller(.324,.184,.022,K,.301,7,'abs')
    k.roller(.353,.202,.009,'fabricator',.302)
    s.box("abs",x0-.004,0,.125,.011,.654,.142)
    for t in (-1,1):
        k.bar("fabricator",(-.205,t*.178,.394),(-.109,t*.199,.482),.018)
        k.box("lamp_amber",-.218,t*.18,.359,.054,.015,.03)
        k.cyl(K,(-.135,t*.126,.454),(-.135,t*.261,.454),.032)
        k.gear(-.135,t*.265,.454,.029,"fabricator")
        k.wire("coax",(-.14,t*.259,.452),(-.24,t*.218,.224),.089,.006)
        k.box(K,.204,t*.248,.268,.13,.071,.026)
        k.box(B,.201,t*.227,.294,.061,.052,.003)
        k.bar(K,(.337,t*.297,.212),(.224,t*.302,.267),.016)
    k.roller(.23,.287,.015,K,.244,5,"fabricator")
    for t in (-1,1):
        y=t*.19
        k.bar(K,(-.24,y,.375),(high,y,.507),.023)
        k.bar(K,(high,y,.507),(-.048,y,.495),.021)
        k.wire("coax",(-.028,y,.496),(-.278,y,.227),.102,.006)
        k.wire("coax",(-.039,y,.481),(-.223,y,.209),.073,.004)
        k.box("lamp_amber",-.219,y,.376,.064,.022,.021)
        k.cyl(B,(high,y,.48),(high,y+t*.02,.48),.014)
        k.bar(B,(-.34,t*.249,.177),(-.253,t*.206,.209),.01)
    for u in np.linspace(-.225,.225,6):
        k.bar("fabricator",(.004,u,.274),(.139,u,.274),.012)
        k.cyl(Al,(.097,u,.27),(.097,u,.281),.004)
    k.box(G,high+.007,0,.498,.059,.179,.012)
    k.box(K,high+.039,.236,.435,.106,.087,.025)
    k.bar(K,(high,.134,.448),(high,.244,.446),.018)

def right_bank(k,s,p,b,rng,team):
    """Retain the rack, turned to the right-hand flank of the box."""
    import competition_kit as ck,modular_rack as rack
    if p.get('hardware',{}).get('type')=='green_visor':
        from district_hardware import transverse
        return transverse(k,s,p,b,rng,team)
    side=ck.Assembly()
    g=p['working_shooter']
    local=dict(g,bearing_deg=180,outlets={key:[y,-x,z] for key,(x,y,z) in g['outlets'].items()})
    rack.basket(s,b,p['rack']['basket'])
    rack.upper(side,p['rack'],local,rng,team)
    ck.exit_wheels(side,local,guide=K)
    for mat,V in side.v.items():
        k.add(mat,[(-y,x,z) for x,y,z in V],side.f[mat])
    for t in (-1,1):
        v=t*.335
        k.bar(B,(-.342,v,.176),(-.342,v,.495),.024)
        k.bar(B,(-.342,v,.495),(.343,v,.495),.022)
        k.bar(K,(.353,v,.161),(.329,v,.472),.031)
        k.bar(K,(.354,v,.19),(.386,.287*t,.31),.027)
        k.gear(.367,t*.298,.342,.025,K)
    k.box('tinted',-.345,0,.182,.013,.653,.29)
    k.box('abs',0,.339,.185,.666,.012,.29)
    for i in range(3):
        k.bar("rib_red",(-.138+i*.05,.348,.396),(-.06+i*.05,.348,.286),.019)
    for x in (-.31,.31):
        for z in (.201,.321,.452):k.cyl(B,(x,.342,z),(x,.352,z),.006)
    k.roller(-.344,.492,.014,B,.33)
    for z,r in ((.225,.032),(.328,.042)):
        s.roller(.385,z,r,K,.302,8,'abs')
    for v in (-.23,-.11,0,.11,.23):
        s.bar('abs',(.375,v,.333),(.306,v,.482),.022)
    return []

def black_panels(k,s,m,p,b,d):
    """8884 in Technology. Upright print panels and an independent folding pickup."""
    # Use only generic printed strokes and abstract shapes, never the source art.
    edge=d['end']; top=d['top']
    for sign in (-1,1):
        v=.345*sign
        shape=[(-.356,.196),(-.356,top), (edge,top), (edge,.231),(.077,.188)]
        if sign>0: # The far cheek is scalloped, showing the balls in the early burst.
            shape=[(-.356,.196),(-.356,.455),(-.19,.461),(.055,.406),(edge,top-.018),(edge,.19)]
        k.gusset(v,shape,'abs',sign)
        face=v+.009*sign
        k.bar(K,(-.348,face,.186),(-.348,face,shape[1][1]),.019)
        k.bar(K,(edge,face,.187),(edge,face,shape[2][1]),.018)
        k.bar(B,(-.34,face,.201),(.134,face,.201),.009)
        if sign<0:
            k.card((-.088,face,.378),(0,sign,0),.504,.329,'box',14)
            k.bar('fabricator',(-.349,face,top),(.167,face,top),.014)
            k.bar('fabricator',(-.18,face-.012,.177),(.094,face-.012,.393),.019)
            k.bar('newsprint',(-.239,face-.007,.256),(-.179,face-.007,.32),.017)
            k.bar('newsprint',(-.207,face-.007,.256),(-.147,face-.007,.32),.011)
            k.box('newsprint',-.296,face-.007,.325,.044,.004,.038)
            k.bar(B,(-.321,face-.004,.193),(-.321,face-.004,.532),.015)
            for x,z,w,h in [(-.184,.415,.155,.011),(-.092,.34,.116,.012),(-.162,.325,.054,.008),(.064,.236,.064,.011)]:
                k.box('newsprint',x,face-.004,z,w,.004,h)
        else:
            k.box('newsprint',-.24,face+.003,.242,.071,.005,.095)
            k.bar(B,(-.188,face,.462),(.046,face,.41),.017)
            k.bar(B,(.046,face,.41),(edge,face,top-.012),.019)
        for x,z in [(-.328,.216),(-.328,shape[1][1]-.019),(.149,.214),(.15,top-.037)]:
            k.cyl(B,(x,face,z),(x,face+.007*sign,z),.0045,8)
        # Tapered black textile siding in front of the fixed wall.
        k.sheet('shroud',[(edge,v,.231),(edge,v,top-.026),(.345,.316*sign,.468),(.4,.312*sign,.299)])
        k.bar(K,(edge,v,.489),(.392,sign*.311,.308),.022)
        k.bar(K,(.1,sign*.312,.21),(.391,sign*.312,.186),.021)
        k.gear(.4,sign*.328,.186,.028,'fabricator')
    # Rear face has two different light patches and one red cable loop.
    k.box('abs',-.356,0,.182,.014,.62,.196)
    k.bar('fabricator',(-.37,-.296,.379),(-.37,.309,.379),.024)
    k.box('newsprint',-.366,.196,.201,.006,.105,.126)
    k.box('newsprint',-.366,.15,.265,.006,.044,.071)
    k.card((-.369,-.103,.281),(-1,0,0),.243,.177,'box',33)
    for off in (0,.023):
        k.wire('rib_red',(-.37,-.196+off,.461),(-.37,-.247+off,.189),.035,.009)
    k.bar(B,(-.369,.296,.447),(-.369,.24,.384),.024)
    k.box('abs',-.36,.129,.382,.014,.305,.048)
    k.box('ink_screen',-.366,-.248,.182,.022,.094,.241)
    k.box(K,.362,0,.139,.008,.594,.139)
    k.bar('abs',(.37,-.31,.26),(.37,.31,.26),.022)
    for side in (-1,1):
        k.sheet('shroud',[(.368,side*.303,.25),(.366,side*.304,.412),(.272,side*.325,.498),(.266,side*.325,.304)])
        k.sheet('abs',[(edge,side*.344,.205),(edge,side*.344,.319),(.301,side*.321,.276),(.324,side*.32,.177)])
    # The central fabric edge droops. An open slot remains over the rollers.
    for j,u in enumerate(np.linspace(-1,1,25)):
        y=.31*u
        line=[(.367,y,.27+.024*u*u),(.364,y,.35+.047*u*u),(.358,y,.423+.065*u*u)]
        if j:
            for a in (0,1):k.sheet('shroud',[prev[a],line[a],line[a+1],prev[a+1]])
        prev=line
    k.roller(.37,.274,.006,B,.307)
