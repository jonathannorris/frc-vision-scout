"""Mechanisms from Newton, Archimedes and Johnson. x points to the intake."""
from lakes_hardware import axle,brace,rails,K,Al,B,G,W,R,F,T,wheels,labels,arc,np,pi,U,L
sides=(-1,1)
def bar(k,x,z,w,mat=Al,t=.014):k.bar(mat,(x,-w,z),(x,w,z),t)
def card(k,x,y,z,dx,dz,ink=W):k.box(ink,x,y,z,dx,.005,dz)
def lip(s,x,z,r,mat,n=0,accent=Al):
    s.roller(x,z,r,mat,.309,n,accent) if n else s.roller(x,z,r,mat,.309)
def div_4400(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=.342*a
        brace(k,-.347,y,.17,-.312,h,.035,K)
        brace(k,-.098,y,.174,-.312,h,.022,Al)
        brace(s,-.112,y,h,x,h-.058,.014,R)
        s.box('tinted',.103,y,.186,.535,.006,.234)
        axle(k,-.239,y,.374,.064,F)
    k.roller(-.302,h-.043,.058,T,.261)
    k.roller(-.279,h-.168,.052,T,.249)
    lip(s,x+.009,.134,.03,K)
    bar(s,x,h-.061,.336,R)
def div_6352(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.317
        brace(k,-.284,y,.17,-.274,h,.047,K)
        brace(s,.244,y,.19,.127,h,.031,R)
        s.box('tinted',.05,y,.189,.533,.009,h-.19)
        for j in range(4):card(k,-.227,y+a*.023,.227+.118*j,.148,.065)
    for z in np.linspace(.235,h-.024,7):bar(k,-.335,z,.294,Al,.026)
    lip(s,x,.137,.024,T,11,G)
    k.roller(-.274,h,.029,Al,.286)
def div_4590(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=a*.345
        rails(k,-.325,y,.165,-.061,h,3,B)
        brace(s,-.16,y,h,x,h-.025,.013,Al)
        brace(s,x,y,.164,x,h-.025,.015,B)
        brace(k,-.305,y,.226,.02,h,.018,K)
        k.box(K,-.248,y,.171,.205,.016,.135)
    for u in (-.325,-.058):bar(k,u,h,.343)
    k.roller(-.307,.357,.051,T,.24)
    bar(s,x,h-.022,.348,B)
    lip(s,x+.01,.133,.03,K)
def div_695(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.329
        brace(k,-.336,y,.17,-.236,h,.038,W)
        brace(k,-.23,y,h,-.03,.175,.025,Al)
        brace(s,-.035,y,.178,x,h-.048,.018,B)
        axle(k,-.251,y,h-.021,.032,L)
    for y in (-.185,0,.185):k.cyl(T,(-.268,y-.087,h-.025),(-.268,y+.087,h-.025),.062,24)
    for j in range(4):bar(k,-.326,.21+j*.062,.304,B,.012)
    lip(s,x,.13,.025,K)
def div_6988(k,s,m,p,b,d):
    h=d['height']
    for a in sides:
        y=a*.259
        rails(k,-.316,y,.163,.27,h,4,Al)
        brace(k,-.26,y,.17,.217,h,.019)
        for x,z in ((-.235,.244),(-.193,.35),(-.297,.326)):
            k.cyl(W,(x,y,z),(x,y+.02*a,z),.088,13)
            k.cyl(K,(x,y+.02*a,z),(x,y+.027*a,z),.079,13)
    for y in np.linspace(-.234,.234,5):
        brace(k,.238,y,.172,.308,.332,.034,F)
        brace(k,.308,y,.332,.224,.397,.03,F)
    bar(k,.256,h,.292,Al)
    k.roller(-.232,h-.032,.058,T,.235,8,B)
def div_4561(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    k.box(K,-.038,0,h-.012,.601,.63,.014)
    for a in sides:
        y=a*.323
        brace(k,-.28,y,.18,-.296,h,.026,W)
        brace(s,-.111,y,h,x,.203,.018,Al)
        brace(s,x,y,.18,x,h,.014,Al)
        brace(s,-.141,y,h,x,h,.022,B)
    for y in (-.22,0,.22):
        k.cyl(K,(-.33,y,.17),(-.275,y,h),.041)
        for z in (.205,.318,.392):k.gear(-.305,y,z,.056,R)
    bar(s,x,.221,.32,Al,.032)
    lip(s,x+.006,.136,.029,K,7,W)
def div_1646(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=.336*a
        k.box(K,-.084,y,.185,.518,.015,h-.185)
        rails(k,-.334,y,.182,.166,h,3,K)
        for i,z in enumerate([.249,.281,.339,.388]):card(k,-.082,y+a*.011,z,[.304,.44,.23,.373][i],.011)
        brace(s,x,y,.152,x,h,.023,K)
        brace(s,.011,y,h,x,h,.018,K)
    for z in (.243,.351,h-.021):k.roller(-.31,z,.036,K,.256,3,R)
    bar(s,x,h,.337,K)
    lip(s,x,.133,.026,K)
def div_9771(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    s.extrude(R,[(-.028,-.299,h),(x,-.3,.217),(x,.3,.217),(-.028,.3,h)],(0,0,.009))
    for a in sides:
        y=.33*a
        brace(s,-.028,y,h,x,.204,.02,F)
        s.extrude(W,[(.084,y,.202),(.031,y,h),(x,y,.357),(x,y,.192)],(0,a*.007,0))
        k.roller(-.299,.299,.041,T,.24)
        brace(k,-.319,y,.218,-.185,h,.018,B)
    bar(s,-.028,h,.345,K,.027)
    lip(s,x,.147,.029,F,7,K)
def div_27(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.352*a
        for i,j,z,v in [(-.325,-.145,h,.18),(-.145,.035,.18,h),(-.325,.035,h,h)]:
            brace(k,i,y,z,j,v,.037,R)
        brace(k,-.091,y,.175,.162,.346,.027,R)
        brace(s,.18,y,.181,x,h,.016,B)
        s.box(U,.207,a*.29,h-.011,.272,.112,.022)
        axle(s,x-.026,y,.219,.077)
    for z in (.251,.358,.468):k.roller(-.318,z,.046,T,.269)
    bar(s,x,h,.336,F)
    lip(s,x,.14,.038,K)
def div_3572(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.339
        rails(k,-.331,y,.18,-.089,h-.103,3,B)
        brace(s,-.067,y,h,x,h-.018,.017,Al)
        brace(s,x,y,.171,x,h-.018,.02,Al)
        s.box('clear_guard',.14,y,.172,.437,.008,h-.192)
    k.box(R,-.208,0,.342,.283,.7,.035)
    k.box(B,-.19,0,.217,.286,.641,.029)
    bar(s,x,h-.017,.325,F)
    lip(s,x+.006,.143,.03,K,8,B)
def div_6907(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.338
        for i in range(4):
            z=.201+i*.082
            axle(k,-.24,y,z,.054,F)
            brace(k,-.331,y,z,-.103,z+.04,.014,K)
        brace(s,-.084,y,h,x,h-.071,.012,B)
        s.extrude('clear_guard',[(-.092,y,h),(x,y,h-.071),(x,y,.176),(-.092,y,.176)],(0,a*.009,0))
    for j in range(4):k.bar(R,(-.336,.119,.215+j*.075),(-.336,.312,.215+j*.075),.021)
    for y in [.236,.147]:
        brace(k,-.338,y,.181,-.338,h,.03,R)
    lip(s,x,.139,.035,T,9,G)
def div_1731(k,s,m,p,b,d):
    h=d['height'];x=b[1]
    for a in sides:
        y=a*.322
        brace(k,-.323,y,.173,-.341,h,.024,B)
        brace(k,-.327,y,.191,-.085,h,.042,K)
        brace(k,-.063,y,.204,-.224,h,.022,F)
        brace(s,-.046,y,h-.018,x,h-.044,.019,B)
        brace(s,x,y,.162,x,h-.044,.016,K)
    k.box(Al,-.226,0,h-.015,.241,.636,.021)
    k.roller(-.326,.317,.071,K,.268,3,W)
    for y in (-.15,.15):brace(k,-.368,y,.169,-.368,h,.019,Al)
    bar(s,x,h-.044,.334,F)
    lip(s,x,.14,.03,T)
def div_190(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.334*a
        k.box(K,-.225,y,.177,.214,.019,.223)
        rails(s,-.09,y,.176,x,h,3,K)
        s.box(R,.153,y,.179,.371,.012,.308)
        for i in range(3):card(s,.18,y+.012*a,.334+i*.036,.206,.017)
        brace(k,-.36,y,.189,-.28,h-.081,.03,K)
    for i in range(8):bar(s,x-.049*i,h,.342,R,.026)
    k.box(K,-.338,0,.179,.024,.64,.17)
    lip(s,x,.135,.027,F,9,T)
def div_2619(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.335*a
        rails(s,-.091,y,.18,x,h,2,F)
        brace(s,.032,y,.173,x,h,.013,Al)
        brace(k,-.282,y,.17,-.194,h,.044,R)
        s.box('clear_guard',.15,y,.179,.433,.006,.261)
    k.box(R,-.227,-.103,.18,.221,.409,.204)
    k.box(R,-.222,-.063,.365,.256,.438,.04)
    bar(s,x,h,.334,Al)
    lip(s,x+.012,.143,.032,R,9,K)
def div_2522(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.343*a
        brace(k,-.303,y,.184,-.078,.358,.017,Al)
        brace(k,-.087,y,.172,-.269,.321,.027,F)
        k.box(K,-.194,y,.166,.26,.019,.121)
        brace(s,-.051,y,.184,x,.217,.031,K)
        brace(s,x,y,.217,x,h-.028,.014,K)
        axle(s,x-.057,y,.216,.069)
    s.box(R,.048,-.327,.189,.122,.035,.176)
    bar(k,-.326,.251,.327,B,.021)
    bar(s,x,h-.016,.328,F)
    lip(s,x,.133,.034,T)
def div_422(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.339*a
        brace(k,-.313,y,.171,-.28,h-.026,.02,B)
        k.box(F,-.235,y,.173,.209,.016,.263)
        brace(s,-.09,y,h,x,h,.023,K)
        s.box('smoke_panel',.127,y,.169,.439,.01,.292)
        brace(s,x,y,.18,x,h,.026,F)
    k.box(R,-.248,0,.372,.234,.598,.068)
    s.roller(x,h-.046,.049,K,.315,10,F)
    lip(s,x,.136,.035,K,4,B)
def div_10396(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.346*a
        brace(k,-.267,y,.177,-.202,h,.023,K)
        brace(s,-.041,y,h,x,h,.017,Al)
        brace(s,x,y,.182,x,h,.021,B)
        s.box('clear_guard',.102,y,.181,.498,.008,.293)
        k.box(R,-.343,y,.152,.039,.032,.102)
        s.box(R,x-.021,y,.163,.034,.025,.079)
    s.box('clear_guard',x,0,.177,.006,.686,.304)
    bar(s,x,h,.346,Al)
    bar(k,-.297,.323,.322,K)
    lip(s,x,.182,.023,F)
def div_2638(k,s,m,p,b,d):
    x=b[1];h=d['height']
    for a in sides:
        y=.333*a
        s.box('clear_guard',.137,y,.178,.443,.01,.315)
        rails(s,-.082,y,.177,x,h-.044,3,F)
        brace(k,-.32,y,.167,-.248,h,.025,B)
        k.box(K,-.16,y,.188,.261,.014,.206)
        card(k,-.18,y+.018*a,.373,.19,.072)
    k.box(F,-.215,-.117,.329,.274,.367,.11)
    bar(k,-.326,.497,.342,Al,.021)
    bar(s,x,h-.047,.335,B)
    lip(s,x,.135,.031,T,7,F)
