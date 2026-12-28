"""Physical details in metres, measured with intake along +x. The chassis and load are supplied by the kit."""
from division_hardware import axle,bar,brace,card,rails,lip,labels,wheels,arc,np,sides,K,F,T,Al,B,R,W,G,L,U
def shaft(k,x,z,r,rail,hub=K):
    k.roller(x,z,r,rail,.293)
    for a in sides:axle(k,x,.298*a,z,r*.86,hub)
def trace(k,x,y,z,w,n,mat=W):
    for j in range(n):card(k,x+(.5-j%2)*.011,y,z+j*.019,w*(.68+.14*(j%3)),.008,mat)
def mesh(k,y,l,r,h,n,mat=K):
    xx=np.linspace(l,r,n+1)
    for u,v in zip(xx,xx[1:]):
        brace(k,u,y,.19,v,h,.008,mat)
        brace(k,u,y,h,v,.19,.008,mat)
def hou_359(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.33
        rails(k,-.31,y,.162,-.072,h,3,Al)
        k.box(F,-.203,y,.19,.227,.014,.186)
        brace(s,-.082,y,h-.036,x,.214,.012,K)
        s.box('tinted',.106,y,.173,.436,.006,.236)
        axle(k,-.18,y,h-.11,.046)
    k.box(K,-.31,0,.196,.041,.51,.213)
    bar(k,-.308,h-.025,.315,Al)
    lip(s,x,.133,.029,T,8,F)
def hou_1671(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.337*a
        s.box('tinted',.053,y,.178,.55,.008,h-.183)
        mesh(s,y,-.219,x,h,3)
        brace(s,-.209,y,h,x,h-.013,.019,B)
        brace(k,-.326,y,.183,-.219,h,.028,F)
    k.box(F,-.335,0,.167,.016,.579,.234)
    shaft(k,-.287,h-.032,.041,T,Al)
    bar(s,x,h,.339,K,.022);lip(s,x,.14,.026,K)
def hou_287(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.329*a
        rails(s,-.061,y,.181,x,h-.021,3,B)
        brace(k,-.309,y,.171,-.27,h,.023,B)
        s.box('clear_guard',.105,y,.169,.43,.009,h-.182)
        card(s,.148,y+a*.015,.353,.276,.158,R)
        for z in (.32,.36,.4):brace(s,.027,y+a*.019,z-.029,.255,z+.018,.024,W)
    k.box(R,-.33,0,.169,.021,.624,.153)
    shaft(k,-.291,h-.041,.051,K)
    bar(s,x,h-.019,.339,Al);lip(s,x,.135,.026,F)
def hou_4362(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.332*a
        brace(k,-.327,y,.168,-.244,h,.04,K)
        brace(k,-.07,y,.168,-.244,h,.019,F)
        s.box('tinted',.055,y,.176,.58,.008,h-.185)
        brace(s,-.17,y,h-.037,x,.213,.023,K)
        k.box(K,-.307,y,.18,.111,.019,.279)
    for y in (-.223,0,.223):brace(k,-.338,y,.19,-.309,h,.025,Al)
    for j in range(3):k.roller(-.28,.271+j*.133,.049,K,.254,5,Al)
    bar(k,-.332,h,.322,B);lip(s,x,.18,.024,T)
def hou_5985(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.315
        s.box('clear_guard',.098,y,.184,.426,.005,h-.181)
        card(s,.063,y+.013*a,.332,.239,.173)
        trace(s,.063,y+.02*a,.286,.191,4,B)
        brace(k,-.321,y,.17,-.148,h,.028,R)
        brace(k,-.086,y,.17,-.23,h,.024,K)
        for u in [-.275,-.137]:
            k.cyl(R,(u,.19*a,.207),(u,.19*a,.386),.086,20)
            k.cyl(T,(u,.19*a,.385),(u,.19*a,.442),.091,20)
    lip(s,x,.135,.028,B,7,T)
def hou_7250(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=a*.316
        rails(k,-.227,y,.167,.056,h,2,Al)
        brace(k,-.288,y,.163,.037,h,.017,R)
        s.box('clear_guard',.13,y,.181,.432,.006,.212)
        brace(s,-.078,y,.18,x,.354,.019,B)
        axle(k,-.116,y,.265,.044,R)
    bar(k,-.231,h,.329,Al,.024)
    shaft(k,-.201,.292,.039,B,R)
    lip(s,x,.191,.024,K,6,R)

def details(k,s,m,p,b,d):
    x,h=b[1],d['height']
    if d['stage']<2:return
    t=d['type'][4:]
    hop_trim(t,x,h,k,s,d)
    gal_trim(t,x,h,k,s,d)
    if d['stage']>=3 and t=='6517':
        for a in sides:
            for j in range(4):
                trace(s,.071,a*.386,.257+.049*j,.167-.022*j,2)
                card(s,-.131,a*.388,.306+.03*j,.035,.014,W)
    if d['stage']>=3 and t=='1732':
        for a in sides:
            k.box(K,-.301,.24*a,.326,.134,.111,.118)
            axle(k,-.288,.307*a,.399,.045,Al)
    if d['stage']>=3 and t=='2102':
        for a in sides:
            brace(k,-.249,.369*a,h,.027,.173,.029,'lamp_ice')
    if t=='359':
        for a in sides:
            y=a*.353
            k.box(K,-.186,y,.18,.319,.014,.232)
            brace(k,-.026,y,.189,-.041,h,.018,Al)
            brace(s,-.06,y,h,x,h-.081,.013,F)
            s.box('tinted',.153,y,.174,.401,.016,.236)
            axle(k,-.185,y,h-.135,.058,F)
        k.box(F,-.335,0,.177,.043,.554,.23)
        bar(k,-.345,h-.057,.332,Al,.025)
        lip(s,x,.184,.031,F)
    if t=='1671':
        k.box(F,-.391,0,.177,.028,.619,.233)
        for j in range(4):bar(k,-.409,.193+j*.06,.29,K,.01)
        for y in [-.236,.236]:k.cyl(Al,(-.418,y,.328),(-.41,y,.328),.031,18)
        for j in range(3):bar(k,-.419,.211+.028*j,.081,W,.013)
        for a in sides:
            y=.345*a
            mesh(s,y,-.21,x,h,5,B)
            brace(s,x,y,.19,x,h,.024,K)
            axle(k,-.248,y,.411,.052,K)
        lip(s,x,.18,.023,K)
    if t=='287':
        for a in sides:
            y=a*.345
            brace(s,x,y,.132,x,h,.026,Al)
            brace(k,-.23,y,.158,-.3,h,.02,F)
            axle(k,-.267,y,.274,.042)
            brace(s,.019,y,.278,.268,.398,.021,W)
        k.box(F,-.349,0,.217,.064,.618,.161)
        bar(k,-.366,.293,.302,R,.02)
        bar(s,x,.199,.331,B)
        lip(s,x,.171,.026,F,9,Al)
    if t=='4362':
        for a in sides:
            y=.338*a
            s.box('tinted',.068,y,.174,.57,.011,.366)
            brace(s,-.061,y,h-.05,x,h-.037,.023,K)
            brace(s,x,y,.18,x,h-.037,.02,K)
            for z in [.254,.404,h-.051]:axle(k,-.247,y,z,.058)
            brace(k,-.38,.283*a,.192,-.376,h,.031,F)
        for z in [.227,.393,h-.034]:k.roller(-.346,z,.044,F,.266,6,B)
        bar(k,-.342,h,.306,Al,.032)
    if t=='5985':
        for a in sides:
            y=a*.365
            card(s,.127,y,.326,.244,.21)
            trace(s,.112,y+a*.007,.295,.184,4,F)
            k.cyl(B,(-.257,.18*a,.308),(-.257,.18*a,.34),.11,21)
            axle(k,-.268,a*.309,.294,.052,F)
            brace(s,x,y,.177,x-.039,h,.019,Al)
            k.box(W,-.323,a*.214,.376,.097,.118,.026)
        bar(s,x,.26,.334,Al)
        lip(s,x,.177,.029,F,9,K)
    if t=='7250':
        for a in sides:
            y=a*.333
            brace(k,-.144,y,.17,-.144,h,.021,Al)
            brace(k,-.245,y,.17,-.104,h,.015,R)
            axle(k,-.219,y,.245,.051,R)
            brace(s,x,y,.18,x,h-.034,.012,B)
            for u in (.138,.217):card(k,u,y,.098,.052,.021,W)
        bar(s,x,h-.034,.339,B,.016)
        k.roller(-.337,.294,.05,Al,.276,4,R)
        bar(k,-.33,.235,.341,F)
    if d['stage']<3:return
    if t=='359':
        for a in sides:
            y=a*.363
            k.box(F,-.16,y,.204,.305,.009,.211)
            brace(k,-.319,y,.178,-.321,h,.023,B)
            axle(k,-.242,y,.373,.044,K)
            trace(k,-.098,y+.01*a,.262,.118,3,B)
            k.cyl(K,(-.213,a*.226,.385),(-.213,a*.226,.498),.072,22)
        bar(s,x,.18,.329,K,.023)
    if t=='1671':
        k.box(K,-.416,0,.171,.012,.587,.239)
        for a in sides:
            k.cyl(B,(-.424,.216*a,.332),(-.42,.216*a,.332),.037,20)
            k.cyl(K,(-.427,.216*a,.332),(-.424,.216*a,.332),.029,20)
            for j in range(3):brace(s,x-.095*j,.351*a,.204,x-.19-.084*j,h,.009,F)
        for j in range(3):
            bar(k,-.426,.206+.056*j,.094,W,.009)
            for u in [-.074,.012,.06]:brace(k,-.427,u,.202+.056*j,-.427,.235+.056*j,.009,W)
    if t=='287':
        k.box(R,-.406,0,.176,.021,.6,.159)
        for j in range(5):
            k.box(B,-.419,(j-2)*.118,.307,.016,.052,.011)
        for a in sides:
            y=.37*a
            card(s,.126,y,.354,.219,.159,R)
            for j in range(6):brace(s,.032+j*.028,y+a*.008,.299,.092+j*.028,.408,.011,W)
            brace(k,-.233,y,.17,-.245,h,.019,K)
        bar(k,-.317,h,.325,B)
    if t=='4362':
        for a in sides:
            y=.324*a
            brace(k,-.398,y,.164,-.398,h,.034,F)
            s.box('tinted',.058,y,.188,.581,.01,.319)
            for j in range(4):k.gear(-.279,y,.208+.11*j,.041,F)
        for y in [-.24,0,.24]:brace(k,-.411,y,.19,-.411,h,.028,B)
        bar(k,-.406,h-.014,.319,Al,.026)
    if t=='5985':
        for a in sides:
            y=a*.364
            for j in range(3):card(s,.096+.052*j,y+.019*a,.331,.032,.067,B)
            k.cyl(K,(-.294,.196*a,.336),(-.294,.196*a,.425),.074)
            k.cyl(Al,(-.294,.196*a,.425),(-.294,.196*a,.434),.026)
            brace(s,.28,y,.2,x-.097,h,.014,B)
        bar(s,x,.398,.334,Al)
    if t=='7250':
        for a in sides:
            y=.341*a
            brace(k,-.22,y,.186,-.079,h,.013,Al)
            mesh(s,y,-.045,.255,.343,2,B)
            for z in [.209,.386]:axle(k,-.169,y,z,.03,U)
        bar(s,x,.246,.335,F,.028)
        k.roller(-.358,.37,.034,K,.286,4,U)

def hou_1732(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=a*.329
        s.box('clear_guard',.079,y,.187,.487,.008,h-.201)
        brace(s,-.11,y,h,x,h-.008,.021,B)
        brace(k,-.317,y,.171,-.138,h,.032,F)
        brace(k,-.087,y,.171,-.279,h-.076,.02,K)
        axle(k,-.242,y,h-.086,.062,Al)
    bar(s,x,h-.008,.334,K)
    lip(s,x,.132,.026,K,9,T)
    shaft(k,-.283,.302,.046,F)
def hou_494(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.336*a
        brace(k,-.299,y,.173,-.242,h,.043,R)
        brace(k,-.09,y,.18,-.258,h,.023,R)
        brace(k,-.283,y,h,-.02,h-.019,.028,R)
        brace(s,-.033,y,h-.019,x,h-.019,.023,K)
        s.box('clear_guard',.083,y,.176,.493,.008,.268)
        axle(s,x,y,.214,.06,U)
    shaft(k,-.248,h-.059,.05,K,R)
    bar(s,x,h-.028,.336,K)
    lip(s,x,.139,.033,R,10,U)
def hou_4143(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.344*a
        k.box(K,-.234,y,.163,.203,.016,.334)
        s.box('tinted',.079,y,.161,.486,.008,.293)
        brace(s,-.13,y,h-.029,x,h-.029,.024,F)
        axle(k,-.238,y,.387,.046,K)
    k.box(F,-.384,0,.177,.032,.661,.26)
    shaft(k,-.337,h-.015,.043,W,F)
    bar(s,x,h-.031,.338,F)
    lip(s,x,.13,.025,F)
def hou_1701(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.343*a
        rails(s,-.13,y,.174,x,h,2,F)
        mesh(s,y,-.13,x,h,6,F)
        brace(k,-.323,y,.171,-.277,h,.029,K)
        mesh(k,y,-.314,-.132,h,3)
    bar(s,x,h,.346,K,.026)
    for j in range(10):
        y=-.32+j*.063
        for q in [-1,1]:s.bar(F,(x,y,.18),(x,y+.065*q,h),.007)
    lip(s,x,.181,.021,F)
def hou_6517(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.345*a
        k.box(F,-.209,y,.16,.32,.012,h-.16)
        s.box(K,.122,y,.164,.449,.016,h-.164)
        trace(s,.067,y+a*.016,.26,.184,8,W)
    s.box(F,x,0,.164,.012,.681,h-.164)
    k.box(K,-.331,0,.17,.02,.646,.28)
    shaft(k,-.304,h-.026,.039,F)
    lip(s,x,.185,.018,K)
def hou_2102(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.332*a
        brace(k,-.318,y,.179,-.251,h,.044,K)
        brace(k,.022,y,.179,-.251,h,.049,W)
        s.box('tinted',.134,y,.185,.408,.006,.257)
        axle(k,-.252,y,h-.047,.049,U)
    shaft(k,-.283,h-.036,.052,R,U)
    bar(k,-.307,h+.014,.298,W,.022)
    lip(s,x,.188,.021,T,8,Al)
def hou_9572(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.328*a
        brace(k,-.32,y,.177,-.266,h,.031,F)
        brace(s,-.09,y,h-.036,x,.327,.018,B)
        rails(s,-.073,y,.171,x,h-.039,2,Al)
        s.box('tinted',.14,y,.174,.439,.007,.207)
        axle(k,-.238,y,.307,.061,F)
    bar(k,-.288,h,.333,W)
    shaft(k,-.287,h-.059,.047,K,Al)
    bar(s,x,.316,.325,K,.024);lip(s,x,.139,.026,T,9,B)
def hou_11242(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=a*.255
        brace(k,-.323,y,.169,-.235,h,.043,Al)
        brace(k,-.096,y,.17,-.264,h-.023,.026,F)
        brace(k,.184,y,.17,.046,h,.106,W)
        brace(k,.246,y,.17,.112,h,.021,B)
        axle(k,.058,y+.021*a,h-.103,.049,F)
        s.box('clear_guard',.222,y,.167,.251,.007,.192)
    for z in [.226,.329,.432,.535,.594]:bar(k,-.264,z,.276,Al,.021)
    bar(k,.034,h,.25,K)
    lip(s,x,.181,.018,B)
def hou_2582(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.344*a
        k.box(F,-.194,y,.172,.286,.013,.311)
        brace(s,-.115,y,.446,x,.289,.02,F)
        s.box('tinted',.157,y,.174,.362,.007,.211)
        brace(k,-.316,y,.191,-.228,h,.036,K)
    k.box(F,-.358,0,.165,.046,.621,.337)
    bar(k,-.387,h-.035,.312,R,.013)
    k.roller(-.208,.467,.048,F,.287,3,W)
    lip(s,x,.135,.031,K,4,F)
def hou_5895(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=a*.336
        brace(k,-.338,y,.18,-.173,h,.033,K)
        brace(s,-.098,y,h-.049,x,h-.101,.017,F)
        s.box('tinted',.134,y,.18,.44,.013,.238)
        k.box(K,-.194,y,.18,.219,.012,.218)
        axle(k,-.17,y,.348,.065,Al)
    bar(k,-.274,h,.338,K)
    bar(s,x,h-.115,.341,F,.023);lip(s,x,.134,.032,T,7,K)
def hou_7915(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.328*a
        rails(s,-.096,y,.17,x,h,2,B)
        brace(k,-.322,y,.176,-.301,h,.024,K)
        brace(k,-.003,y,.176,-.301,h,.018,F)
        s.box('clear_guard',.092,y,.189,.462,.008,.245)
    for j in range(4):bar(k,-.343,.22+j*.083,.323,F,.028)
    shaft(k,-.288,h-.023,.046,K,B)
    bar(s,x,h,.343,Al);lip(s,x,.184,.024,K,8,T)
def hou_2813(k,s,m,p,b,d):
    x,h=b[1],d['height']
    for a in sides:
        y=.335*a
        mesh(k,y,-.329,-.071,h,3,B)
        brace(s,-.037,y,h,x,h-.124,.024,K)
        brace(s,x,y,.185,x,h-.124,.024,F)
        s.box('clear_guard',.124,y,.179,.471,.009,.186)
        axle(k,-.272,y,h-.064,.044,K)
    bar(k,-.283,h,.339,W,.027)
    shaft(k,-.245,h-.042,.043,K,B)
    bar(s,x,.382,.344,K,.019)
    lip(s,x,.121,.021,Al,8,F)

def hop_trim(t,x,h,k,s,d):
    if t=='1732':
        for a in sides:
            y=a*.341
            brace(k,-.333,y,.166,-.329,h-.073,.031,K)
            k.box(F,-.163,y,.178,.212,.012,.224)
            mesh(k,y,-.307,-.089,h-.03,2,K)
            k.cyl(K,(-.269,.225*a,.19),(-.269,.225*a,.401),.073)
            axle(k,-.191,y,.37,.063,F)
            if d['stage']>=3:
                brace(s,x,y,.174,x-.074,h,.016,F)
                axle(k,-.237,y+.027*a,.426,.041,W)
                k.gear(-.275,y,.285,.053,B)
        k.box(F,-.352,0,.168,.087,.578,.154)
        bar(k,-.284,h,.309,Al)
    if t=='494':
        for a in sides:
            y=.305*a
            k.box(K,-.32,y,.173,.195,.022,.219)
            brace(k,-.343,y,.166,-.145,h,.038,R)
            axle(k,-.184,y,.406,.064,K)
            brace(s,x,y,.171,x-.079,h-.021,.022,R)
            if d['stage']>=3:
                brace(k,-.08,y,.27,-.181,h,.044,R)
                k.cyl(B,(-.374,.167*a,.199),(-.374,.167*a,.368),.072,23)
                k.cyl(K,(-.374,.167*a,.225),(-.374,.167*a,.313),.075,23)
                axle(s,x,.342*a,.243,.041,R)
        bar(s,x,h-.019,.342,F,.026)
        lip(s,x,.227,.041,R,8,U)
        bar(k,-.354,h-.157,.317,K,.031)
    if t=='4143':
        k.box(F,-.418,0,.17,.016,.647,.264)
        for y in [-.187,.025,.158]:
            for j in range(3):k.box(W,-.428,y,.261+.042*j,.007,.107-.019*j,.012)
        bar(k,-.396,.468,.283,W,.048)
        for a in sides:
            y=a*.357
            s.box('tinted',.123,y,.169,.428,.009,.286)
            axle(k,-.237,y,.416,.058)
            if d['stage']>=3:
                k.box(K,-.316,y,.171,.164,.014,.323)
                trace(k,-.325,y+.015*a,.244,.108,4,B)
                brace(s,x,y,.176,x,.479,.014,K)
        if d['stage']>=3:k.roller(-.356,.495,.031,Al,.31)
    if t=='1701':
        for a in sides:
            y=.352*a
            rails(s,-.16,y,.17,x,h,3,F)
            mesh(s,y,-.16,x,h,9,K)
            k.box(F,-.216,y,.17,.16,.012,.25)
            for z in np.linspace(.226,h-.028,6):brace(s,-.16,y,z,x,z,.006,F)
            if d['stage']>=3:
                axle(k,-.183,y,.361,.038,F)
                mesh(k,y,-.314,-.15,h-.012,4,K)
                trace(k,-.216,y+.007*a,.274,.108,5,W)
        bar(s,x,.202,.329,K,.067)
        for z in np.linspace(.215,h-.02,6):bar(s,x,z,.329,K,.007)
        for j in range(10):
            y=-.302+.061*j
            if d['stage']>=3:
                s.box(B,x+.034,y,.199,.006,.042,.018)
                s.bar(F,(x,y,.243),(x,y+.059,h),.008)
    if t=='6517':
        for a in sides:
            y=a*.367
            s.box(F,.025,y,.163,.674,.013,h-.158)
            trace(s,.042,y+a*.012,.254,.196,8,W)
            card(s,-.136,y+a*.012,.346,.073,.093)
            card(s,-.136,y+a*.016,.346,.049,.061,F)
            if d['stage']>=3:
                brace(s,-.261,y,h,x,h,.026,K)
                axle(k,-.257,y,.412,.037)
                trace(s,.231,y+.009*a,.27,.086,4,B)
        s.box(F,x+.022,0,.164,.018,.722,h-.156)
        k.box(F,-.398,0,.17,.018,.66,.323)
        bar(k,-.411,h-.057,.325,Al,.019)
        for j in range(3):bar(k,-.415,.187+.022*j,.112,W,.011)
    if t=='2102':
        for a in sides:
            y=a*.358
            brace(k,-.256,y,h,.041,.171,.045,W)
            brace(s,-.035,y,h,x,h-.145,.016,F)
            axle(k,-.259,y,.426,.048,U)
            if d['stage']>=3:
                k.box(F,-.278,y,.187,.127,.014,.174)
                brace(k,-.192,y,.178,-.222,h,.017,B)
                s.box('clear_guard',.147,y,.197,.368,.008,.204)
        for z in [.224,.306,.383]:bar(s,x,z,.316,B,.027)
        k.roller(-.341,.446,.053,R,.264)
        bar(k,-.332,.511,.281,W,.032)

def gal_trim(t,x,h,k,s,d):
    if t=='9572':
        for a in sides:
            y=a*.339
            brace(k,-.314,y,.168,-.319,h,.023,K)
            k.box(K,-.244,y,.176,.204,.012,.197)
            brace(k,-.241,y,h,-.042,.183,.022,F)
            if d['stage']>=3:
                axle(k,-.142,y,.366,.039,W)
                mesh(k,y,-.302,-.132,h-.033,2,B)
                trace(k,-.187,y+.017*a,.209,.115,2,B)
        for z in [.251,.363]:bar(s,x,z,.325,K,.023)
        k.roller(-.315,.387,.055,K,.291,5,B)
        bar(k,-.177,.48,.33,W)
    if t=='11242':
        for a in sides:
            y=.213*a
            brace(k,.174,y,.194,.087,h,.104,W)
            brace(k,.112,y,.19,.027,h,.027,K)
            brace(k,.194,y+.064*a,.172,.072,h,.017,F)
            k.box(K,.145,y,.35,.013,.094,.12)
            k.cyl(B,(.114,y,.473),(.148,y,.473),.046,26)
            k.cyl(F,(.148,y,.473),(.158,y,.473),.024,22)
            if d['stage']>=3:
                mesh(k,y,-.302,-.06,h-.047,3,F)
                axle(k,-.247,a*.286,h-.089,.063,W)
                for z in [.274,.349,.547]:axle(k,.094,.304*a,z,.026,B)
                k.box(K,-.299,y,.212,.043,.087,.316)
        bar(k,-.316,.621,.258,K,.036)
        if d['stage']>=3:
            for y in (-.093,.093):brace(k,-.326,y,.189,-.346,h,.026,K)
            k.roller(-.308,.514,.046,F,.196,6,T)
    if t=='2582':
        for a in sides:
            y=a*.341
            k.box(K,-.152,y,.181,.35,.026,.268)
            k.cyl(W,(-.163,.183*a,.328),(-.163,.183*a,.454),.074,21)
            brace(k,-.217,y,.455,.094,.34,.023,K)
            trace(k,-.256,y+.022*a,.254,.076,5,B)
            if d['stage']>=3:
                for j in range(3):axle(k,-.269+.095*j,y,.39,.041,W)
                k.box(R,-.274,.354*a,.431,.184,.009,.014)
                k.box(R,-.11,.354*a,.238,.018,.011,.089)
        bar(k,-.388,h,.29,K,.041)
        lip(s,x,.233,.035,F,7,K)
        if d['stage']>=3:
            bar(k,-.394,.409,.185,R,.011)
            bar(k,-.398,.409,.18,W,.005)
            k.roller(-.156,.459,.062,T,.291,3,W)
    if t=='5895':
        for a in sides:
            y=.338*a
            brace(k,-.343,y,.177,-.332,h,.028,F)
            mesh(k,y,-.319,-.019,h-.081,4,F)
            s.box(F,.117,y,.165,.414,.014,.119)
            brace(s,x,y,.173,x,h-.111,.022,K)
            if d['stage']>=3:
                axle(k,-.272,y,.274,.053,F)
                axle(k,-.22,y,.401,.047,B)
                brace(s,-.026,y,.18,x,h-.112,.011,Al)
        for z in [.188,.242,.314]:bar(s,x,z,.347,K,.026)
        k.roller(-.286,.351,.05,F,.283,4,Al)
    if t=='7915':
        for a in sides:
            y=.342*a
            brace(k,-.346,y,.171,-.34,h,.03,B)
            brace(s,x,y,.193,x,h,.026,K)
            s.box('tinted',.084,y,.179,.519,.011,.294)
            if d['stage']>=3:
                axle(k,-.284,y,.359,.058,B)
                k.box(K,-.189,y,.188,.157,.022,.248)
                brace(k,-.347,y,.193,-.13,h,.018,F)
        k.box(K,-.352,0,.181,.044,.613,.214)
        for y in np.linspace(-.257,.257,5):
            k.cyl(B,(-.383,y,.282),(-.367,y,.282),.041,18)
            k.cyl(K,(-.387,y,.282),(-.382,y,.282),.032,16)
        bar(k,-.356,h-.035,.313,F,.047)
        bar(k,-.355,h+.003,.334,B)
    if t=='2813':
        for a in sides:
            y=a*.354
            brace(k,-.329,y,.17,-.308,h,.02,B)
            brace(k,-.052,y,.17,-.203,h,.023,B)
            brace(s,-.057,y,h,x,.333,.019,F)
            mesh(s,y,.004,x,.306,3,K)
            if d['stage']>=3:
                k.gear(-.217,y,.323,.059,Al)
                k.gear(-.26,y,.245,.036,F)
                axle(k,-.25,y,.425,.043,K)
                brace(k,-.32,y,.439,-.091,.421,.034,Al)
        for y in np.linspace(-.25,.25,4):brace(k,-.355,y,.186,-.319,h,.019,Al)
        for z in [.193,.269,.328]:bar(s,x,z,.313,K,.017)
        bar(k,-.36,h,.342,Al,.033)
