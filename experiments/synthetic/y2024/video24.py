"""Ontario cameras. Recover radiance of clipped practical lights and model
block updates without needing an earlier rendered picture."""
from __future__ import annotations

import functools
import cv2
import numpy as np

import synth_camera as SC


# Centre lines on the existing diffusers, in their rigid part coordinates.
# There is no strip on 8729. It picks up light from the other machines.
LINES = {
    "2056": [((-.265,s*.283,.276),(-.03,s*.283,.55)) for s in (-1,1)],
    "9785": [((.18,.25,.347),(.18,.25,.416))],
    "4678": [((-.036,s*.261,.207),(-.006,s*.261,.60)) for s in (-1,1)],
    "4476": [((x,s*y,.19),(u,s*y,h)) for s in (-1,1)
             for x,u,y,h in ((.321,.321,.25,.44),(.211,.17,.272,.455))],
    "4039": [((.282,s*.253,.15),(.337,s*.253,.198)) for s in (-1,1)]
}
BLUE = (.146,.31,1.)
VIOLET = (.64,.145,1.)
GREEN = (.096,1.,.47)
RED = (1.,.233,.132)
YELLOW = (1.,.88,.09)
AMBER = (1.,.38,.058)
ICE = (.77,.83,1.)

# Frame edges of the yellow request light at the source. The wide camera
# samples it for 3 or 4 pictures per flash. These times are independent
# of the instant that a note is declared held in the tracking data.
REQUEST = ((1408,1538,(1408,1414,1422,1429,1436,1442,1449,1457,1464,1470,1477,
                      1483,1490,1497,1504,1510,1517,1524,1531)),
           (2369,2407,(2369,2376,2382,2389,2396,2400)),
           (3176,3250,(3181,3187,3195,3202,3209,3215,3222,3228,3236,3243)))


def signal(bot, frame, channel):
    """Use only the states visible on that machine. For 4678 the hue
    changes even during a single possession. Time the longer colour runs
    to the programme, and use the arm and climb for the ready indication.
    """
    t, held = bot["team"], bool(bot["holds"])
    aiming = abs(bot["arm_deg"])>4.
    high = bot["z"]>.036
    i = frame-162
    if t=="4476":
        # The red-end feed sees the request pulses about two pictures
        # earlier than the programme camera. Adjust only the light cue.
        if channel==1:
            i += 2
        if bot["x"] > 13. and bot["y"] < 3.6:
            for start,end,pulses in REQUEST:
                if start <= i < end:
                    on = any(p <= i < p+(3 if p in (1429,1436,1449,1457,1464,1470,1477,1504,3181,3195) else 4)
                             for p in pulses)
                    return YELLOW, ((.546 if channel else .736) if on else .018)
        return (VIOLET if held and not aiming else BLUE), (1.06 if bot["lift_m"]>.09 or high else .92)
    if t=="4678":
        if i<90 or 450<=i<661:
            return BLUE,1.
        ready = any(a<=i<b for a,b in ((665,1010),(1485,1489),(1492,1550),(1640,1865),(2860,3000),
                                      (3180,3500),(3575,3700),(4050,4177),(4300,4606)))
        return (GREEN if ready or high else RED), (.78 if held or aiming else .67)
    if t=="2056":
        return (ICE if held or aiming else (1.,.29,.17)), (.79 if aiming or held else .51)
    if t=="9785":
        # Amber status beacon. In the unobstructed red view it repeats
        # every 12 pictures, steady between auto and driver control.
        # The leading edge drifts from phase 4 to 6 over the match.
        phase = (i-4-round(i/1550.))%12
        steady = 460<=i<545
        return AMBER, .93 if steady or phase<7 else .07
    return (AMBER if held or aiming else GREEN), (.95 if held else .79)


def rotate(h,p,r):
    ch,cp,cr = np.cos([h,p,r])
    sh,sp,sr = np.sin([h,p,r])
    return np.array([[ch*cp,ch*sp*sr-sh*cr,ch*sp*cr+sh*sr],
                     [sh*cp,sh*sp*sr+ch*cr,sh*sp*cr-ch*sr],
                     [-sp,cp*sr,cp*cr]])


class Exposure:
    """Per-camera view of the already solved rigid transforms."""
    def __init__(self,job,rows,index,view=None):
        self.frame = job["source_frames"][index]
        self.channel = ({"view_red":1,"view_blue":2}[view["name"]] if view else 0)
        self.cam = view["fitted"] if view else job["camera"]["fitted"]
        self.ratio = view["size"][1]/view["drawn"][1] if view else 1.
        self.sources = []
        self.reflections = []
        self.moves = []
        prev = rows[max(0,index-1)]["robots"]
        for bot,old in zip(rows[index]["robots"],prev):
            t = bot["team"]
            x,y,z = bot["x"],bot["y"],bot["z"]
            pos = np.array([x,y,z])
            q = self.project([[x,y,z+.39],[x,y,z+.89],[old["x"],old["y"],old["z"]+.39]])
            if not np.isfinite(q).all():
                continue
            size = np.linalg.norm(q[0]-q[1])*2
            if not (10<size<900 and -size<q[0,0]<(950 if view else 1920)+size and -size<q[0,1]<540+size):
                continue
            speed = np.linalg.norm(q[2]-q[0])+size*.38*abs(np.sin(bot["yaw"]-old["yaw"]))
            self.moves.append((q[0],size,speed))
            if t not in LINES:
                continue
            lines = np.asarray(LINES[t])
            if t=="4039":
                arm = job["keys"]["robot_"+bot["slot"]+"_arm"]
                bf = job["blender_frames"][index]
                _,ax,ay,az,rx,ry,rz = arm[bf-arm[0][0]]
                lines = lines @ rotate(rz,ry,rx).T+[ax,ay,az]
            points = lines.reshape(-1,3) @ rotate(bot["yaw"],bot["pitch"],bot["roll"]).T+pos
            uv = self.project(points)
            if np.isfinite(uv).all():
                color,power = signal(bot,self.frame,self.channel)
                self.sources.append((uv.reshape(-1,2,2),size,speed,np.array(color,"f"),power))

                # The return from the metal driver wall remains visible
                # during the intake signal, even when the robot is occluded.
                if t in ("4476","4678") and self.channel:
                    wall = 16.54 if self.channel==1 else 0.
                    if abs(x-wall)<4.:
                        points[:,0] = 2.*wall-points[:,0]
                        mirror = self.project(points)
                        if np.isfinite(mirror).all():
                            self.reflections.append((mirror.reshape(-1,2,2),t,size,np.array(color,"f"),power))

    def project(self,points):
        q = SC.project(self.cam,points)
        q[:,1] = (q[:,1]+.5)*self.ratio-.5
        return q

    def lamps(self,x):
        """Use the projected strip only as a search window. Occlusion,
        highlights, foreshortening and shutter integration come from Cycles.
        A clipped diode has a nearly white core with a coloured skirt.
        """
        h,w = x.shape[:2]
        for lines,team,size,color,power in self.reflections:
            a,b = np.maximum(0,np.floor(lines.min((0,1))-24).astype(int))
            c,d = np.minimum((w,h),np.ceil(lines.max((0,1))+24).astype(int))
            if c<=a or d<=b:
                continue
            roi = x[b:d,a:c]
            mask = np.zeros(roi.shape[:2],np.uint8)
            for start,end in np.rint(lines-[a,b]).astype(int):
                cv2.line(mask,start,end,255,round(.15*size+3.),cv2.LINE_AA)
            # Change only the coloured return that survived ray tracing.
            # Preserve the embossed metal texture beneath it.
            r,g,blue = cv2.split(roi)
            if team=="4476":
                tint = (blue-g)*np.clip((r-g+23.)/22.,0.,1.)
            else:
                tint = g-np.maximum(r,blue)
            gain = cv2.GaussianBlur(mask,(0,0),2.)/255.
            light = gain.astype("f")*np.clip((tint-10.)/160.,0.,1.)
            if light.max()<.05:
                continue
            roi -= (roi-roi.min(2,keepdims=True))*np.minimum(1.,light[...,None]*3.7)
            roi += power*(light[...,None]*(54.+105.*color)
                          +cv2.GaussianBlur(light,(0,0),4.)[...,None]*color*99.)
            np.minimum(roi,255.,out=roi)

        for lines,size,speed,color,power in self.sources:
            radius = np.clip(.032*size,2.,8.)
            pad = int(6*radius+9)
            a,b = np.maximum(0,np.floor(lines.min((0,1))-pad).astype(int))
            c,d = np.minimum((w,h),np.ceil(lines.max((0,1))+pad).astype(int))
            if c<=a or d<=b:
                continue
            roi = x[b:d,a:c]
            mask = np.zeros(roi.shape[:2],np.uint8)
            for start,end in np.rint(lines-[a,b]).astype(int):
                cv2.line(mask,start,end,255,round(.039*size+min(12.,.41*speed)+1.5),cv2.LINE_AA)
            cover = cv2.GaussianBlur(mask,(0,0),.78).astype("f")/255.
            peak = roi.max(2)
            # Reject non-emissive cloth, carpet, shadows and bright neutral rails.
            chroma = peak-roi.min(2)
            source = cover*np.clip((peak-168.)/67.,0,1)*np.clip((chroma+9.)/48.,0,1)
            if np.array_equal(color, np.asarray(YELLOW,"f")):
                # On the source approach the white-hot fixed diffuser in
                # Cycles also fills the yellow face between the strips.
                # Recover diffuse colour before adding the pulsed light.
                mask.fill(0)
                outline = cv2.convexHull(np.rint(lines.reshape(-1,2)-[a,b]).astype(np.int32))
                cv2.fillConvexPoly(mask,outline,255)
                face = cv2.GaussianBlur(cv2.dilate(mask,np.ones((5,5),np.uint8)),(0,0),2.).astype("f")/255.
                red,green,blue = cv2.split(roi)
                yellow = np.clip((np.minimum(red,green)-blue-10.)/47.,0.,1.)
                violet = np.clip((blue-green-31.)/91.,0.,1.)
                source = np.maximum(source*np.clip((blue-green+17.)/61.,0.,1.),face*violet)
                roi *= 1. - (face*yellow*np.clip((peak-95.)/105.,0.,1.))[...,None]*(.30 if self.channel else .22)
            if source.max()<.14:
                continue
            def blur(s):
                return cv2.GaussianBlur(source,(0,0),float(s))
            core = blur(max(.72,radius*.37))
            scatter = blur(radius)
            haze = blur(radius*2.65)
            # The short and long tails spill onto the adjacent structure
            # and the carpet, on top of actual light transport in the render.
            led = source[...,None]
            roi *= 1.-.92*led
            roi += power*led*(116.+color*224.)
            roi += power*((79.*core+192.*scatter+134.*haze)[...,None]*color)
            np.minimum(roi,255.,out=roi)

    def residual(self,y,sigma,rng):
        # Key pictures alternate at 152 and 98 frame intervals in the
        # reference. Hold detail between them except around moving objects.
        h,w = y.shape
        block = np.zeros(((h+7)//8,(w+7)//8),"f")
        for center,size,speed in self.moves:
            cv2.circle(block,tuple(np.rint(center/8).astype(int)),int(size*.088+1),
                       float(min(1.,speed*.13)), -1)
        update = cv2.resize(cv2.GaussianBlur(block,(0,0),1.3),(w,h))
        key = self.frame//250*2+int(self.frame%250>=152)
        fixed, levels = sensor(h,w,key,self.channel)
        free = rng.standard_normal(y.shape,dtype=np.float32)
        y += sigma*((.84-.53*update)*fixed+(.16+.74*update)*free)
        y += (.63-.41*update)*levels


@functools.lru_cache(maxsize=4)
def sensor(h,w,key,channel):
    rng = np.random.default_rng([2024,channel,key])
    detail = rng.standard_normal((h,w),dtype=np.float32)
    grid = rng.standard_normal(((h+7)//8,(w+7)//8),dtype=np.float32)
    return detail,np.repeat(np.repeat(grid,8,0),8,1)[:h,:w]


@functools.lru_cache(maxsize=1)
def bleachers():
    """Feather the rear banks out before the desks, rails and trusses."""
    y,x = np.mgrid[:80,:1920].astype("f")
    edge = np.interp(x[0], [0,100,144,206,225,320,385,490,645,710,800,880,941,1008,
                           1140,1260,1420,1530,1635,1678,1730,1810,1920],
                          [42,45,60,48,62,60,39,45,43,62,43,32,31,47,
                           36,47,48,57,52,34,43,26,24])
    extent = np.clip((edge[None,:]+3.-y)/12.,0.,1.).astype("f")
    # Two thin uprights and a crew member in front of the banks.
    for a in (570,858,911):
        extent *= np.minimum(1.,np.maximum(0.,(np.abs(x-a)-4.)/12.))
    rng = np.random.default_rng(740)
    shape = (4,65)
    periods = rng.uniform(10.5,32.,shape)
    return x,y,extent[...,None],periods,rng.random(shape),rng.uniform(-1.,1.,(512,*shape,2)).astype("f")


def audience(rgb,frame):
    """Small, asynchronous motions at the scale of a distant head.
    The table is indexed directly by picture. Change velocity and keep
    position continuous at every join. Never resample the playing field.
    """
    x,y,weight,period,phase,poses = bleachers()
    time = frame/period+phase
    index = time.astype(int)
    u = np.clip((time-index-.22)/.78,0.,1.)[...,None].astype("f")
    row,col = np.indices(index.shape)
    first = poses[index%len(poses),row,col]
    last = poses[(index+1)%len(poses),row,col]
    points = (first+(last-first)*u*u*(3-2*u))*np.array([4.75,3.55],"f")
    offset = cv2.resize(points,(1920,80),interpolation=cv2.INTER_CUBIC)*weight
    moved = cv2.remap(rgb[:80],x+offset[:,:,0],y+offset[:,:,1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    # The people high in the bank sit beyond the pool of work light at
    # the scorer's table. Keep small phone displays and rail tops bright.
    shade = 1.-.136*weight*np.clip((155.-moved.max(2,keepdims=True).astype("f"))/72.,0.,1.)
    rgb[:80] = (moved*shade+.5).astype(np.uint8)


def projector(view, field):
    """Relay this synthetic wide shot to the high screen in the red view.
    The visible quadrilateral stops at the speaker hood and station bar.
    """
    small = cv2.resize(field[67:529],(217,100),interpolation=cv2.INTER_AREA)
    src = np.float32([[0,0],[216,0],[216,99],[0,99]])
    dst = np.float32([[84,-29],[293,-9],[286,92],[66,83]])
    matrix = cv2.getPerspectiveTransform(src,dst)
    patch = cv2.warpPerspective(small,matrix,(294,82),borderMode=cv2.BORDER_REPLICATE)
    mask = np.zeros((82,294),np.uint8)
    cv2.fillPoly(mask,[np.int32([(81,0),(290,0),(287,37),(197,28),(103,71),(70,70)])],255)
    alpha = (cv2.GaussianBlur(mask,(3,3),.72).astype("f")/255.)[...,None]
    roi = view[:82,:294]
    roi[:] = np.clip(roi*(1-alpha)+alpha*(patch.astype("f")*1.17+[11,12,22]),0,255)
