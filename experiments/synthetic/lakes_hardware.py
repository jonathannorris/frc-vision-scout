"""Event-profile hardware. Positive x is always the pickup. Dimensions in metres."""
from district_hardware import K,Al,B,G,W,R,F,T,wheels,labels,arc,np,pi
U='rib_red';L='orange_print'
def axle(k,x,y,z,r,mat=K):
    s=np.sign(y)
    k.cyl(mat,(x,y,z),(x,y+s*.016,z),r,24)
    k.cyl(Al,(x,y+s*.016,z),(x,y+s*.022,z),r*.38,16)
    k.cyl(K,(x,y+s*.022,z),(x,y+s*.026,z),r*.15,10)
def brace(k,x,v,z,y,h,r=.018,mat=Al):
    k.bar(mat,(x,v,z),(y,v,h),r)
def rails(k,x,v,z,y,h,steps,mat):
    for u in np.linspace(x,y,steps):brace(k,u,v,z,u,v*0+h,.014,mat)
    for t in (z,h):brace(k,x,v,t,y,t,.017,mat)
def cobalt(k,s,m,p,b,d):
    a,c,y,h,_=b
    top=d['top'];r=d['span'];stage=d['stage']
    for sign in [-1,1]:
        v=.336*sign
        s.extrude('tinted',[(a,v,.22),(c,v,.22),(c,v,h-.018),(a+.036,v,h+.015)],(0,.009*sign,0))
        brace(k,-.254,v,.182,-.211,top,.048,R)
        brace(k,-.307,v,.193,-.133,top-.042,.025,U)
        brace(k,-.31,v,.185,-.06,.322,.026,R)
        axle(k,-.209,v,top-.062,.038,B)
        axle(s,c,v,.213,.032,F)
        labels(k,-.029,v+sign*.021,.33,d["print"]*(1.94 if stage>=3 else 1.47),.274 if stage>=3 else .228,True)
        s.bar(F,(c,v,.2),(c,v,h-.01),.016)
        if stage>=2:
            s.box(F,c-.137,sign*.346,.244,.261,.007,.205)
            s.box("tinted",c+.011,0,.246,.009,.655,.201)
            s.box(K,c+.015,0,.222,.012,.655,.047)
            v=sign*r
            k.box(R,-.296,v,.163,.076,.069,top-.165)
            for y1 in (v,v*.53):
                brace(k,-.346,y1,.189,-.346,top-.052,.027,Al)
                for z in (.22,top-.067):axle(k,-.344,y1,z,.024,F)
            brace(k,-.27,v,.236,-.115,.502,.026,R)
            k.box('lamp_tail',-.339,v,top-.023,.03,.042,.014)
        if stage>=3:
            k.gear(-.177,.301*sign,.374,.054,R)
            for j in range(4):
                k.box(W,-.142+j*.067,sign*.366,.381,.055,.003,.023)
                s.cyl(Al,(a+j*.121,.344*sign,.202),(a+j*.121,.347*sign,.202),.008)
    k.roller(-.315,top-.034,.027,R,.243,6,B)
    k.roller(-.222,top+.001,.021,K,.24,4,R)
    wheels(s,c+.053,.161,.292,10,.034,T)
    s.roller(c+.015,.217,.012,Al,.315,5,K)
    s.box(F,c+.052,0,.113,.069,.657,.018)
    if stage>=2:
        k.box(R,-.325,0,.201,.025,.342,.232)
        if stage>=3:
            k.box(Al,-.355,0,.421,.029,.229,.067)
            for sign in (-1,1):
                k.gear(-.226,.354*sign,.458,.04,Al)
                k.bar(B,(-.351,.051*sign,.482),(-.351,.115*sign,.223),.018)
        for x in [-.153,0,.153]:
            k.box(B,-.342,x,.219,.009,.038,.208)
        for j in range(3):k.roller(-.129,.33+j*.064,.016,R,.24,5,K)
def awning(k,s,m,p,b,d):
    a,c,y,h,_=b
    c-=.047
    deck=d['deck'];v=d['stage']
    for sign in [-1,1]:
        yy=sign*.32
        brace(k,-.282,yy,.165,-.177,deck,.023,B)
        brace(k,-.296,yy,deck,-.11,.177,.017,F)
        rails(k,-.336,yy,.168,-.123,deck,4,F)
        for z in (.23,.286,.388):brace(k,-.318,yy,z,.025,z,.009,B)
        labels(k,-.174,sign*.346,.312,.32,.181,True)
        s.bar(K,(c+.084,yy,.178),(c+.04,yy,d['angle']+.115),.022)
        s.bar(B,(c+.087,yy,.169),(c-.349,yy,.334),.016)
        axle(s,c+.045,yy,.191,.036,F)
        if v>=2:
            s.box(K,c-.077,yy,.31,.293,.008,.155)
            k.bar(U,(-.322,yy,deck),(-.093,yy,deck+.019),.013)
            for i in range(3):
                k.gear(-.238+i*.052,sign*.36,.351+i*.012,.022,Al)
                k.cyl(K,(-.288+i*.076,yy,.201),(-.288+i*.076,yy,.296),.021,16)
            for j in range(5):brace(s,c-.15-j*.04,yy,.206,c+.067-j*.04,.34,.009,F)
        if v>=3:
            brace(k,-.154,yy,.322,-.264,deck+.074,.017,B)
            brace(s,c+.067,yy,.197,c-.027,.398,.014,Al)
            for j in range(4):axle(s,c-j*.053,yy,.262-j*.018,.014,K)
    s.extrude(K if v>=2 else F,[(c+.067,-.312,.178),(c+.067,.312,.178),(c+.04,.312,d['cover']),(c+.04,-.312,d['cover'])],(.008,0,.006))
    s.roller(c+.069,.175,.029,K,.305,4,T)
    s.roller(c+.018,.197,.012,B,.316)
    k.roller(-.341,.318,.019,F,.316,6,B)
    k.box(R,-.338,0,.171,.073,.091,.121)
    for z in [.229,.37,deck]:k.roller(-.311,z,.01,B,.317)
    if v>=2:
        for j in range(4):
            k.cyl(B,(-.313,.142-j*.095,.217),(-.313,.142-j*.095,.37),.009)
        k.roller(-.16,deck,.013,G,.276)
    if v>=3:
        k.box(K,-.346,0,.208,.014,.516,.224)
        for sign in (-1,1):
            labels(k,-.117,.358*sign,.311,.371,.214,True)
            brace(k,-.28,.338*sign,.445,-.144,.538,.019,U)
            brace(k,-.291,.332*sign,.524,.081,.489,.017,K)
            k.cyl(U,(-.255,.332*sign,.46),(-.255,.355*sign,.46),.022)
        for j in range(2):s.roller(c-.173,.419+j*.029,.013,F,.308)
def silver_faces(k,s,m,p,b,d):
    a,c,y,h,_=b
    for sign in [-1,1]:
        v=sign*.288
        k.extrude(Al,[(-.264,v,.177),(-.303,v,.466),(-.242,v,.517),(.045,v,.491),(.071,v,.185)],(0,.009*sign,0))
        for x,z,r in [(-.184,.339,d['hub']),(-.051,.427,.043),(-.139,.207,.031)]:axle(k,x,v+sign*.013,z,r)
        brace(k,-.21,v,.172,.23,.32,.022,F)
        if d['stage']>=2:
            k.bar(B,(.157,sign*.24,.166),(.22,sign*.247,.447),.024)
            for z in [.224,.45]:
                for u in [-.273,-.222,-.171,-.12]:axle(k,u,v+sign*.004,z,.009,B)
            k.gear(.069,sign*.26,.313,.038,K)
    k.box(W,-.348,0,.188,.013,d['plate']+.123,.225)
    for j in range(3):
        for i in range(4):k.box(B,-.358,(i-1.5)*.097,.218+.064*j,.005,.044+i*.009,.021)
    for j in range(d['rollers']):
        k.roller(.008-j*.053,.244+j*.072,.026,Al,.253,5,B)
    k.roller(-.201,.47,.043,B,.278,5,F)
    wheels(k,.332,.149,.195,7,.027,W)
    k.box(B,.355,0,.075,.104,.406,.016)
    if d['stage']>=3:
        for j in range(2):k.roller(.249,.199+j*.041,.015,F,.208,8,W)
        k.roller(-.134,.528,.012,Al,.287)
        for u in (-.047,.024,.084):
            k.roller(u,.415-u*.771,.027,Al,.225,7,B)
        for sign in [-1,1]:
            k.gear(-.217,sign*.318,.32,.078,K)
            k.bar(B,(.272,sign*.213,.133),(-.04,sign*.25,.451),.018)

def light_end(k,s,m,p,b,d):
    k.box(B,-.353,0,.182,.018,.578,.318)
    for side in [-1,1]:
        k.bar(Al,(-.372,side*.272,.187),(-.372,-side*.272,.468),.023)
        k.bar(Al,(-.372,side*.276,.182),(-.372,side*.276,.497),.023)
    for z in [.19,.31,.473]:k.roller(-.372,z,.009,Al,.277)
def blue_comb(k,s,m,p,b,d):
    from district_hardware import yellow_comb
    yellow_comb(k,s,m,p,b,d)
    for side in [-1,1]:
        k.bar(Al,(-.384,side*.162,.156),(-.384,-side*.162,.406),.012)
        k.box('lamp_ice',-.39,side*.187,.349,.016,.033,.047)

def crystal(k,s,m,p,b,d):
    a,c,y,h,_=b;stage=d['stage']
    for sign in (-1,1):
        v=sign*.309
        s.extrude('clear_guard',[(a,v,.183),(c+.062,v,.195),(c-.015,v,h-.053),(a,v,d['post'])],(0,.008*sign,0))
        k.bar(Al,(-.19,v,.194),(-.133,v,d['post']),.023)
        for j in range(3):
            x=-.282+j*.064
            axle(k,x,v,.269+j*.047,.025,B)
        k.bar(F,(-.248,v,.172),(-.098,v,.328),.013)
        if stage>=2:
            for j in range(4):
                brace(k,-.311,v,.182+j*.042,-.167,.217+j*.042,.012,B)
            axle(s,c,v,.174,.023,T)
            k.box(B,-.245,v,.16,.067,.017,.292)
            k.gear(-.177,v,.326,.043,F)
        if stage>=3:
            k.gear(-.242,v,.254,.042,B)
            k.bar(K,(-.242,v,.279),(-.168,v,.456),.009)
            brace(s,c+.062,v,.157,c-.066,.19,.016,B)
    s.roller(c+.027,.149,.027,B,d['nose'],6,K)
    s.roller(c,.191,.012,F,.298,5,B)
    for z in (.191,.24,.296,d['shaft']):k.roller(-.289,z,.016,Al,.29,3,B)
    if stage>=2:
        k.roller(-.218,.408,.018,F,.241,3,Al)
        k.roller(-.214,.466,.015,B,.256)
        k.box(B,-.241,0,.178,.019,.598,.197)
        k.box(K,-.252,0,.153,.071,.103,.136)
    if stage>=3:
        for z in (.217,.283,.352,.403):
            k.roller(-.313,z,.01,K,.274)
        for j in range(5):k.cyl(B,(-.192,j*.121-.25,.212),(-.206,j*.121-.25,.349),.008)
def perforated_gate(k,s,m,p,b,d):
    a,c,y,h,_=b;stage=d['stage'];width=d['foot']
    for sign in [-1,1]:
        v=sign*width
        s.box(F,.09,v,.188,.422,.01,.214)
        brace(s,a,v,.223,c,v*0+.223,.024,B)
        brace(s,a,v,d['rail'],c,d['rail'],.019,B)
        brace(k,-.311,v,.178,-.247,d['neck'],.035,Al)
        k.gear(-.24,v,.327,.04,K)
        k.box(B,-.263,sign*.206,.181,.147,.053,.29)
        if stage>=2:
            for x in (a,c,c-.17):brace(s,x,v,.15,x,.406,.018,F)
            brace(k,-.192,v,.165,.124,.181,.019,G)
            labels(k,-.221,sign*.351,.326,.136,.222)
            k.cyl(T,(-.203,v,.416),(-.203,sign*.35,.416),.029)
        if stage>=3:
            for j in range(4):
                axle(s,c-.156*j,v,d['rail'],.011,Al)
                brace(s,c-.182-j*.051,v,.172,c-.053-j*.051,.263,.012,F)
            k.gear(-.141,v,.341,.044,F)
    if p["intake"]["style"]=="fold":
        from competition_kit import Assembly
        joint,_=next(pair for pair in m if pair[0]['motion']=='fold')
        arm=Assembly()
        m[:]=[(joint,arm)]
        for sign in [-1,1]:
            v=sign*.307
            arm.bar(F,(0,v,0),(.301,v,0),.021)
            arm.bar(B,(.017,v,-.02),(.269,v,-.021),.009)
            axle(arm,.278,v,0,.029,F)
            arm.gear(.024,v,0,.033,K)
        arm.roller(.28,0,.024,F,.304,7,K)
        arm.roller(.017,0,.015,B,.307)
        for j in range(8):
            arm.box(G,.149,(j-3.5)*.074,-.028,.237,.068,.013)
        arm.box(F,.18,0,.007,.182,.602,.012)
        for j in range(3):
            for i in range(-3,4):
                arm.cyl(W if (i+j)%3 else B,(.121+j*.055,i*.081,.018),(.121+j*.055,i*.081,.023),.024,8)
        k.box(B,-.322,.062,.178,.019,.193,.29)
        labels(k,-.227,.223,.326,.183,.23)
        for j in range(3):k.roller(-.287,.201+j*.084,.015,F,.203,4,B)
        return
    s.roller(c+.043,.169,.02,K,.299,9,B)
    s.box(F,c+.028,0,.191,.007,.623,.178)
    for i in range(-3,4):
        for j in range(3):
            y=i*.081+.02*(j%2)
            s.cyl((W if (i+j)%3 else K),(c+.032,y,.217+.053*j),(c+.038,y,.217+.053*j),.024,8)
    for i in range(-3,4):
        k.box(G,-.322,i*.061,.214,.019,.048,.231)
    k.roller(-.32,d['neck']-.052,.03,K,.263,7,B)
    if stage>=2:
        k.box(G,-.362,0,.212,.019,.506,.218)
        for i in range(-3,4):brace(k,-.379,i*.069,.206,-.366,.418,.013,K)
        k.roller(-.351,.204,.022,Al,.259)
        k.box(F,-.327,0,.421,.046,.525,.061)
        k.roller(-.238,.39,.015,G,.321)
def cubicle(k,s,m,p,b,d):
    d0=d['half'];z=d['cap'];v=d['stage']
    k.box(F,0,0,.261,.469,.641,.017)
    for sign in (-1,1):
        for yy in (-d0,d0):
            x=sign*d0
            k.bar(K,(x,yy,.168),(x,yy,z),.027)
            k.bar(B,(sign*.313,yy,.156),(x,yy,.273),.014)
            k.box(W,x,yy,.359,.031,.032,z-.33)
            if v>=2:
                k.box(W,x,yy,.302,.051,.041,.039)
                axle(k,x,yy,.324,.019,B)
                k.cyl(K,(x*.77,yy*.71,z),(x*.77,yy*.71,z+.014),.012)
        k.box(W,0,sign*d0,z-.12,d0*2,.01,.106)
        k.box(W,sign*d0,0,z-.12,.01,d0*2,.106)
        for h in (z-.123,z):
            k.bar(W,(-d0,sign*d0,h),(d0,sign*d0,h),.018)
            k.bar(W,(sign*d0,-d0,h),(sign*d0,d0,h),.018)
        for j in range(d['slats']):
            u=-d0+.022+j*(2*d0-.04)/d['slats']
            k.bar(B,(u,sign*(d0+.01),z-.115),(u+.029,sign*(d0+.01),z-.02),.009)
            k.bar(B,(sign*(d0+.01),u,z-.115),(sign*(d0+.01),u+.029,z-.02),.008)
        if v>=2:
            for t in [-1,1]:
                k.bar(W,(sign*d0,0,z),(0,t*d0,z),.031)
            k.box(B,.0,sign*.249,.158,.424,.155,.115)
            k.box(B,.179*sign,0,.163,.043,.489,.106)
            k.box(W,0,sign*.207,.285,.35,.016,.075)
            k.box(W,.207*sign,0,.285,.016,.351,.075)
            k.bar(B,(.31,sign*.27,.167),(-.31,sign*.27,.167),.022)
        if v>=3:
            for j in range(6):
                k.bar(F,(-.155+j*.06,sign*(d0+.011),.302),(-.12+j*.06,sign*(d0+.011),.378),.011)
                k.bar(F,(sign*(d0+.011),-.155+j*.06,.302),(sign*(d0+.011),-.12+j*.06,.378),.011)
            k.cyl(K,(0,sign*.151,.277),(0,sign*.151,.357),.023)
            k.gear(.077,sign*d0,.322,.024,F)
            for x in [-.09,.09]:
                k.bar(K,(x,sign*d0,.174),(x,sign*d0,.319),.022)
                brace(k,x,sign*d0,.302,x+.053,.218,.014,W)
    k.box(W,0,0,z-.018,.17,.203,.016)
    k.cyl(K,(.034,.044,z),(.034,.044,z+.011),.04,18)
    k.cyl('lamp_tail',(-.04,-.062,z),(-.04,-.062,z+.026),.011,12)

def copper_drums(k,s,m,p,b,d):
    from sleeve import vinyl
    for label,center in [("76",-.307),("03",.307)]:
        for j,letter in enumerate(label):
            for strip in vinyl(letter,"sport",.245):
                k.sheet("vinyl",[(p["bumper_width_m"]/2+.006,center+(j-.5)*.062+(x-.5)*.059,.105+(u-.5)*.093) for x,u in strip])
    z,span,v=d["z"],d["span"],d["stage"]
    for sign in [-1,1]:
        y=sign*(span+.009)
        k.extrude(B,[(.025,y,.173),(.234,y,.174),(.209,y,z),(.046,y,z+.003)],(0,sign*.012,0))
        for j in range(3):axle(k,.123,y+sign*.014,.229+j*.089,.031,K)
        k.bar(Al,(-.252,sign*.325,.177),(.082,y,.335),.014)
        k.bar(B,(.157,y,.199),(.299,y,.126),.016)
        if v>=2:
            k.cyl('lamp_tail',(.112,y,z),(.112,y,z+.022),.013)
            k.gear(.133,y+sign*.026,.332,.042,F)
            k.bar(B,(.092,y,.442),(-.177,sign*.294,.25),.017)
            k.bar(K,(.23,y,.205),(.111,y,z),.017)
        if v>=3:
            for x in [-.24,-.111]:
                axle(k,x,sign*.322,.289,.02,B)
            k.gear(.157,y+sign*.019,.424,.028,R)
            labels(k,.128,sign*.299,.271,.125,.088,True)
            brace(k,-.303,sign*.329,.174,-.301,.399,.019,B)
    k.roller(.13,z,.042,R,span,7,K)
    for j in range(4):
        k.roller(.265-j*.025,.205+j*.072,.024,Al,span,6,K)
    for y in np.linspace(-span+.014,span-.014,6):
        k.bar(K,(.287,y,.194),(.157,y,z+.028),.024,.012)
        k.bar(K,(.157,y,z+.028),(.064,y,z+.026),.017)
    k.box(Al,.355,0,.067,.126,.428,.021)
    if v>=2:
        k.roller(.329,.115,.019,B,.218,7,W)
        k.roller(.001,.415,.024,K,.25,4,B)
    if v>=3:
        for j in range(5):
            k.cyl(R,(.111,span*.76-j*.085,z-.012),(.111,span*.76-j*.085,z+.016),.027)
        k.roller(d['drive'],.393,.027,B,span,7,K)
def stair(k,s,m,p,b,d):
    z,v,r=d['z'],d['stage'],d['width']
    for sign in (-1,1):
        y=r*sign
        brace(k,-.256,y,.158,-.206,z,.038,F)
        brace(k,-.142,y,.178,-.095,z-.026,.021,Al)
        axle(k,-.174,y,.267,.048,K)
        k.bar(Al,(-.236,y,z),(-.318,y,z+.064),.017)
        k.bar(B,(-.348,y,z+.066),(-.111,y,z+.066),.016)
        k.gear(-.212,y+sign*.023,z,.026,B)
        s.extrude('clear_guard',[(-.048,sign*.325,.177),(.291,sign*.325,.18),(.348,sign*.325,.447),(-.065,sign*.325,.396)],(0,sign*.008,0))
        if v>=2:
            brace(k,-.333,sign*.276,.21,.192,.21,.015,F)
            k.bar(B,(-.265,y,.31),(.309,sign*.261,.201),.021)
            k.box(F,-.242,sign*.155,.221,.073,.019,.137)
            for j in range(3):
                axle(k,-.133,y,.318+j*.05,.024,F)
        if v>=3:
            k.bar(K,(.284,sign*.259,.15),(.298,sign*.264,.329),.014)
            brace(k,-.14,y,.291,-.273,.484,.023,F)
            k.gear(-.245,y,.363,.037,K)
            labels(k,-.198,y+sign*.026,.298,.145,.081,True)
            k.gear(.284,sign*.266,.246,.031,Al)
            k.bar(B,(-.349,y,.205),(-.163,y,z-.04),.022)
    for j in range(3):
        k.roller(-.314+.052*j,z+.057-.067*j,.016,Al,r)
    s.roller(.305,.197,.019,G,.278,5,K)
    s.roller(.293,.247,.014,K,.29)
    k.box(K,-.179,0,.277,.152,.312,.067)
    if v>=2:
        k.roller(-.229,z+.019,.022,B,r)
        k.box(B,-.182,0,d['shelf'],.193,.307,.015)
        k.roller(-.146,z+.062,.015,B,r)
        k.roller(.315,.294,.018,Al,.28)
        for u in [-.13,-.198,-.262]:k.roller(u,.388,.017,F,r,4,K)
    if v>=3:
        k.cyl('lamp_tail',(-.336,.2,.259),(-.336,.2,.284),.017)
        for j in range(3):k.roller(.192,.177+j*.034,.014,F,.259,6,G)

def white_post(k,s,m,p,b,d):
    # Two white cheeks, open wire mouth and the hanging conveyor loops.
    a,c,y,h,_=b
    stage=d['stage'];span=d['span'];level=d['level']
    for sign in (-1,1):
        u=sign*span
        k.box(W,-.332,u*.545,.178,.016,.227,d['top']-.229)
        k.box(R,-.331,u*.86,.174,.062,.078,.072)
        k.box(K,-.343,u*.45,.234,.011,.039,.057)
        k.bar(B,(-.33,u,.166),(-.253,u,d['top']),.019)
        brace(k,-.299,u,.211,.137,level-.031,.017)
        brace(k,-.269,u,level,.136,level,.042,W)
        brace(s,c+.078,u,.188,c+.033,.396,.018,K)
        brace(s,c+.035,u,.389,a,.498,.013,K)
        s.gear(c+.043,u,.233,.038,K)
        s.box(R,-.104,u,.161,.095,.039,.07)
        if sign==1:k.roller(-.308,.343,.013,K,span)
        if stage>=2:
            labels(k,-.068,u+sign*.027,level-.033,.358,.089)
            labels(k,-.136,u+sign*.022,.273,.202,.11)
            k.bar(Al,(-.298,u,.23),(-.145,u,.48),.019)
            k.gear(-.237,u+sign*.014,.402,.055,Al)
            axle(k,-.224,u,.38,.033,F)
            k.box(R,-.243,u,.158,.146,.061,.071)
        if stage>=3:
            for j in range(4):
                k.box(F,-.343,u*.38+j*.026*sign,.336,.007,.014,.009)
                k.cyl(K,(-.207+j*.083,u,.443),(-.207+j*.083,u+sign*.037,.443),.006,8)
            if sign==1:k.roller(-.284,.485,.024,B,.21,6,K)
            k.box('lamp_tail',-.286,u,.427,.035,.04,.027)
    for j,t in enumerate(np.linspace(-.234,.234,6)):
        s.bar(K,(c+.065,t,.19),(c+.034,t,.363),.026,.011)
        if stage>=2:
            s.bar(K,(c+.037,t,.356),(c-.12,t,.319),.017)
            s.cyl(T,(c+.031,t-.012,.349),(c+.031,t+.012,.349),.019,12)
    wheels(s,c+.058,.141,.229,8,.042,T)
    s.roller(c+.065,.228,.016,B,span,7,K)
    s.roller(c+.032,.369,.013,K,span)
    if stage>=3:
        s.roller(c+.073,.189,.016,Al,.283)
        k.roller(-.232,.253,.031,F,.228,5,R)

def plain_aluminium(k,s,m,p,b,d):
    v=d['stage']; r=d['span']; z=d['panel']
    # Leave the ten-place tray clear even with both columns fully loaded.
    full=r>.32
    lip=.269 if full else .229
    low=.157 if full else .182
    k.box(B,lip+.007,0,low-.002,.011,2*r,z-low+.01)
    for sign in (-1,1):
        y=sign*r
        brace(k,-.227,y,.173,.247,.173,.023)
        k.bar(B,(lip,y,.166),(lip,y,z),.017)
        k.bar(Al,(-.141,y,.174),(-.147,y,d['height']),.026)
        k.extrude(B,[(-.154,y,low),(lip,y,low),(lip,y,z),(-.145,y,d['height'])],(0,.008*sign,0))
        axle(k,-.089,y,.342,.054,K)
        if v>=2:
            axle(k,.014,y,.294,.036,K)
            brace(k,-.223,y,.218,-.137,d['height'],.018,K)
            for x in (-.23,-.062,.12,.22):
                k.box(Al,x,y*.75,.112 if full else .156,.017,.161,.025)
                for t in (.219,z-.02):axle(k,x,y,t,.008,B)
        if v>=3:
            k.gear(-.123,y+sign*.014,.304,.031,B)
            k.bar(Al,(-.213,y,.147),(.266,y,.163),.018)
            k.cyl(K,(-.14,y,.391),(-.222,y,.384),.014)
            for u in (.205,z-.025):
                for x in (.105,.18):k.cyl(F,(x,y,u),(x,y+.013*sign,u),.005,8)
    k.roller(-.176,d['height']+.001,.017,Al,r,3,F)
    k.roller(lip,z-.006,.012,Al,r)
    wheels(s,.34 if full else .317,.165,.169,5,.027,T)
    if v>=2:
        face=lip+.016
        k.cyl(K,(face,.106,.291),(face+.007,.106,.291),.047,20)
        k.cyl(B,(face+.007,.106,.291),(face+.010,.106,.291),.015,16)
        k.box('lamp_amber',-.232,-.158,.365,.038,.036,.044)
        k.roller(-.205,.182,.018,B,r,4,K)
    if v>=3:
        k.roller(.074,.12,.016,Al,r,6,T)
        for x in (-.209,.272):
            for q in (-.295,.295):k.cyl(K,(x,q,.156),(x,q,.182),.026,16)

def white_bridge(k,s,m,p,b,d):
    r=d['span'];z=d['rail'];v=d['stage'];u=d['web']
    for sign in (-1,1):
        y=sign*r
        rails(k,-.307,y,.176,.311,z,2,W)
        brace(k,-.293,y,z,.291,z,.038,W)
        brace(k,-.299,y,.37,.252,.26,.048,W)
        k.extrude(W,[(.113,y,.169),(.296,y,.208),(.249,y,.356),(.078,y,.326)],(0,.014*sign,0))
        if v>=3:
            k.extrude(W,[(-.26,y,.338),(-.216,y,.183),(-.102,y,.187),(.009,y,.307)],(0,.014*sign,0))
            k.bar(K,(-.279,y,.422),(.17,y,.397),.009)
            k.bar(W,(.294,y,.186),(.294,y,z),.028)
        axle(k,u,y+sign*.013,.231,.051,K)
        k.gear(-.249,y+sign*.013,.311,.045,F)
        k.box('lamp_tail',-.279,y,.395,.043,.04,.055)
        if v>=2:
            brace(k,-.073,y,.169,-.144,.301,.023,B)
            k.bar(K,(-.192,y,.245),(-.157,y,.427),.019)
            k.gear(.126,y+.014*sign,.25,.026,B)
            k.box(F,.095,sign*.183,.153,.066,.089,.102)
            k.bar(B,(.326,y,.179),(.326,y,.459),.02)
        if v>=3:
            for x in [-.266,-.211,.123,.263]:axle(k,x,y,z-.01,.009,Al)
            k.box(W,.234,y,.244,.14,.032,.039)
            k.bar(B,(-.203,y,.194),(-.246,y,.412),.015)
            k.gear(.239,y,.397,.031,K)
    for x in (-.308,.311):
        k.bar(Al,(x,-r,z),(x,r,z),.02)
        k.roller(x,.207,.022,B,r)
    wheels(k,.318,.151,.24,6,.035,K)
    if v>=2:
        for x in (-.28,-.32):
            k.roller(x,.251,.018,G,.259,7,T)
        for height in [.237,.331,.403]:k.roller(.316,height,.017,B,r,5,F)
        k.box(W,.327,0,.323,.012,.117,.096)
    if v>=3:
        k.roller(-.313,.322,.014,K,r)
        for y in [-.165,.165]:
            k.cyl(B,(.33,y,.302),(.355,y,.302),.046,24)
            k.cyl(F,(.355,y,.302),(.358,y,.302),.024,18)
            brace(k,.19,y,.148,.284,.286,.017)

def metal_drive(k,s,m,p,b,d):
    for sign in (-1,1):
        y=.271*sign
        k.extrude(B,[(-.262,y,.159),(.108,y,.16),(.156,y,.393),(.05,y,.495),(-.233,y,.471)],(0,.015*sign,0))
        k.bar(Al,(.137,y,.225),(.004,y,.41),.027)
        k.gear(.022,sign*.302,.238,.067,K)
        axle(k,-.177,sign*.29,.293,.041,K)
        axle(k,.017,sign*.287,.38,.026,F)
        for j in range(4):
            k.cyl(K,(-.171+.069*j,y,.437),(-.171+.069*j,y+.018*sign,.437),.014,10)
    k.roller(-.311,.339,.016,F,.242,5,K)
    k.roller(-.311,.218,.016,F,.242,5,K)
def teal_sides(k,s,m,p,b,d):
    # This configuration feeds from the long side. Turn the existing
    # cradle on the deck. Its swivelling head still uses world aim.
    from district_kit import cradle
    from competition_kit import Assembly
    base=Assembly()
    bank=p.get('working_shooter',p['shooter'])
    pts={n:[y,-x,z] for n,(x,y,z) in bank['outlets'].items()}
    mount=dict(p,working_shooter=dict(bank,outlets=pts))
    for joint,head in cradle(base,mount,np.random.default_rng(1229)):
        x,y,z=joint['loc']
        joint['loc']=[-y,x,z]
        m.append((joint,head))
    for mat,vertices in base.v.items():
        k.add(mat,[(-y,x,z) for x,y,z in vertices],base.f[mat])
    teal='intake_blue'
    k.box(teal,-.028,-.255,.185,.396,.111,.077)
    k.box('lamp_ice',.221,-.239,.311,.021,.118,.018)
    k.gear(.235,-.267,.355,.043,teal)
    k.roller(-.243,.321,.023,teal,.278,6,K)
    k.box(B,-.311,-.189,.18,.016,.213,.129)
    for sign in [-1,1]:
        x=sign*.304
        s.extrude(B,[(x,-.045,.178),(x,.309,.177),(x,.301,.463),(x,.115,.473)],(.012*sign,0,0))
        s.box(W,x+.016*sign,.197,.251,.012,.184,.091)
        s.box(teal,x+.018*sign,.194,.426,.009,.225,.032)
        s.box(B,x,.169,.447,.027,.298,.024)
        s.bar(Al,(x,.32,.181),(x,.32,.471),.017)
        s.bar(B,(x,.044,.187),(x,.138,.451),.018)
        for j in range(3):s.box(F,x+.023*sign,.193,.266+j*.027,.004,.109+.013*j,.009)
        for h in [.222,.431]:
            s.cyl(K,(x,.29,h),(x+.024*sign,.29,h),.006)
    s.box('tinted',0,.317,.177,.605,.008,.261)
    s.box(Al,0,.326,.442,.635,.027,.032)
    s.box(B,0,.326,.176,.622,.027,.034)
    s.cyl(K,(.136,.321,.328),(.136,.341,.328),.101,30)
    s.cyl(W,(.136,.341,.328),(.136,.354,.328),.084,30)
    axle(s,.136,.354,.328,.066,teal)
    s.gear(-.129,.343,.316,.069,K)
    wheels(s,.369,.144,.189,6,.041,G)
    s.roller(.303,.175,.018,teal,.19,4,K)
def small_card(k,s,m,p,b,d):
    for sign in (-1,1):
        labels(k,-.216,sign*.29,.251,.174,.125)
        k.box(B,-.215,sign*.291,.282,.154,.014,.015)
        k.gear(-.227,.266*sign,.388,.033,B)
        k.bar(Al,(-.291,.264*sign,.162),(-.294,.264*sign,.456),.019)
