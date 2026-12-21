"""Ontario's full-width top score bar. Geometry measured on Durham Q55.

Keep both end views at their native sizes and the field at 0..539.
Each number uses the small Ontario bar's digit shapes. Draw that cell
in its own colour, then scale it to the measured large format.
"""
from PIL import Image, ImageDraw
from frc_vision_scout import layout
import broadcast as B


def draw(job, state):
    ov = job['overlay']
    out = Image.new('RGBA', (1920, 1080))
    d = ImageDraw.Draw(out)
    white, ink, grey = B.WHITE, B.INK, B.GREY
    red, blue = (251, 48, 32), (0, 95, 180)
    cells = layout.SOURCE['large_top']

    def box(rect, color):
        d.rectangle(rect, fill=color)

    small = Image.new('RGB',(B.W, B.H))
    pen = ImageDraw.Draw(small)

    def digits(name, back, *items):
        area = layout.CANON[name]
        pen.rectangle(area,fill=back)
        for cx, body, kind, color in items:
            if body is not None:
                B._number(pen,cx,body,kind,color)
        x,y,u,v = cells[name]
        part = small.crop(area).resize((u-x,v-y), Image.Resampling.BICUBIC)
        if '_team' in name:
            # The bright strip above the row ends at y=55.
            part = part.crop((0,55-y,u-x,v-y))
            y = 55
        if name == 'timer':
            part = part.crop((0,0,1073-x,v-y))
        out.paste(part,(x,y))

    def label(x, y, body, width, h, fg, bg, style='bold'):
        f = B.font(style, 54)
        l,t,r,b = f.getbbox(body)
        layer = Image.new('RGB',(r-l,b-t),bg)
        ImageDraw.Draw(layer).text((-l,-t),body,font=f,fill=fg)
        out.paste(layer.resize((width,h),Image.Resampling.LANCZOS),(x-width//2,y-h//2))

    box((0,540,959,544),B.RED)
    box((955,540,959,1079),B.RED)
    box((960,540,1919,544),B.BLUE)
    box((960,540,964,1079),B.BLUE)
    box((0,0,1919,143),white)
    box((300,0,1619,41),ink)
    label(960,23,ov['label'],369,19,white,ink,'regular')
    if not job.get('bar_marks'):
        label(150,21,'FIRST AGE',208,28,ink,white,'italic')
        label(1770,21,'REBUILT',195,27,ink,white,'italic')
    for side, color, dark, middle, cx, start, ctrs in (
            ('red',red,(139,23,17),(105,20,10),727,0,[526,634,747]),
            ('blue',blue,(1,58,111),(1,44,86),1193,1313,[1219,1328,1437])):
        left = side == 'red'
        box((0 if left else 1073,42,846 if left else 1919,143),color)
        box((start,55,start+606,143),dark)
        box((start+203,55,start+403,80),middle)
        label(cx,70,side.upper(),60 if left else 78,15,white,color)
        for i, team in enumerate(ov['teams'][side]):
            digits(f'{side}_team{i+1}', middle if i==1 else dark, (ctrs[i],team,'team',white))
        digits(side+'_score', color, (839 if left else 1080.5,state[side+'_score'] or 0,'score',white))
        fuel, goal = state[side+'_fuel'] or 0, state[side+'_fuel_target']
        x = 62 if left else 1784
        box((x,91,x+74,132),white)
        for row in range(3):
            for i in range(row+1):
                cx = x + 37 + 18*i - 9*row
                cy = 103 + 9*row
                d.ellipse((cx-6,cy-3,cx+6,cy+3),fill=color)
        x = 138 if left else 1521
        box((x,91,x+260,132),color)
        digits(side+'_fuel',color,(154 if left else 1808,f'{fuel} / {goal}' if goal else fuel,'fuel',white))
        if state[side+'_arrow']:
            arrow = Image.new('RGB',(45,44),B.YELLOW)
            B._arrow(ImageDraw.Draw(arrow),0,0,44,43,right=not left)
            out.paste(arrow.resize((75,42)),(471 if left else 1374,91))
    timer = state['timer_s']
    if timer is not None:
        digits('timer',white,(961,f'{int(timer)//60}:{int(timer)%60:02d}','timer',ink))
    if state['shift_num'] is not None and state['shift_total']:
        count = state['shift_timer_s']
        box((975,43,1072,84),grey)
        digits('shift',white,(938,f"{state['shift_num']} / {state['shift_total']}",'shift',ink),
               (996,None if count is None else f":{int(count):02d}",'shift_timer',ink))
        patch = out.crop((975,54,1064,80)).convert('L').point(lambda n: n*grey[0]//255)
        out.paste(patch.convert('RGB'),(975,54))
    else:
        d.rounded_rectangle((944,56,975,71),4,fill=ink)
        box((956,52,962,57),ink)
        for x in (938,978):
            box((x,61,x+3,67),ink)
        for x in (952,965):
            d.ellipse((x,60,x+4,63),fill=white)
    if ov.get('featured_team'):
        for side,x in [('red',0),('blue',1313)]:
            for i,t in enumerate(ov['teams'][side]):
                if str(t)==str(ov['featured_team']):
                    d.rectangle((x+i*202,55,x+i*202+201,80),outline=(240,227,26),width=2)
    for where, icon in job.get('bar_marks',()):
        out.paste(icon,where)
    return out
