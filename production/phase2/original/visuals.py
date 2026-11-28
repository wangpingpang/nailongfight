"""Original kinetic instruments. All paths, coloring and poses are authored here."""
import base64
from math import sin, cos, pi
from html import escape

INK = '#203341'
PALE = '#f9edce'
ROLE_COLORS = ['#6bc5cc','#f58c6b','#a399dd','#f4b45d','#df7653','#7dbe9d']
ACTIONS = [
    ['idle','move','evade','escape'],['hit','down','getup','death'],
    ['basic1','basic2','basic3','block'],['skill1','skill2','ult','victory']]

def svg(width,height,body,box=None):
    return f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="{box or f"0 0 {width} {height}"}">{body}</svg>'

def uri(s):
    return 'data:image/svg+xml;base64,'+base64.b64encode(s.encode()).decode()

def path(d,fill,stroke=INK,w=3):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>'

def circ(x,y,r,fill,stroke=INK,w=3):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>'

def ell(x,y,rx,ry,fill,stroke=INK,w=3):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>'

def group(inner,tf=''):
    return f'<g transform="{tf}">{inner}</g>' if tf else f'<g>{inner}</g>'

def body_parts(i,color):
    light=PALE
    if i==0:  # A chattering two-arm metronome, with an asymmetrical pointer.
        b=path('M39 89 54 30 Q60 18 69 30 L91 89 85 96 42 96Z',color)+path('M49 84 59 42 65 38 81 83Z','#346775')
        tool=path('M64 82 77 28 M58 48 73 46','none',light,4)+circ(75,34,6,'#edab5c')+circ(64,80,5,light)
    elif i==1:  # Accordion barrel with folding pleats and an off-centre crank.
        b=path('M40 48 82 48 89 84 39 88Z',color)+path('M38 56 83 53 44 64 84 62 43 73 87 71 42 82','none','#7d4646',4)+ell(59,46,25,9,light)+path('M34 45 55 36 76 40','none',color,4)+path('M38 86 87 81 84 90 41 95Z',color)
        tool=path('M89 68 101 60 103 49','none',INK,4)+circ(103,48,5,light)
    elif i==2:  # Open survey lamp carried in a three-cornered frame.
        b=path('M36 89 47 45 65 24 83 46 93 87 65 98Z',color)+path('M45 81 53 47 64 38 75 47 84 80 65 89Z','#393d69')+path('M52 73 62 43 75 74 65 84Z',light)+path('M64 45 64 82','none',color,3)
        tool=path('M30 61 Q63 95 99 52','none',light,5)+circ(94,59,4,color)
    elif i==3:  # A long, horizontal locking caliper rolling on one large caster.
        b=path('M27 58 88 44 100 50 94 62 66 65 59 81 33 81Z',color)+path('M38 61 80 51 M48 65 83 56','none','#695349',3)+circ(51,85,17,'#52626c')+circ(51,85,9,light)+path('M72 52 72 35 81 31 82 51Z',light)
        tool=path('M91 52 103 51 110 34 115 37 111 58 92 64Z',color)
    elif i==4:  # Flywheel with exposed weighted vanes and a side compression ram.
        b=path('M30 44 51 28 81 29 92 45 92 82 77 96 45 96 29 81Z','#70434b')+circ(60,62,30,color)+circ(60,62,20,'#395461')
        for n in range(5):
            b+=group(path('M57 60 55 47 63 44 64 58Z',light,INK,1.8),f'rotate({n*72} 60 62)')
        b+=circ(60,62,5,light)
        tool=path('M85 59 97 56 104 63 103 76 89 76Z',color)+path('M94 61 100 61','none',light,3)
    else: # Glass tide reservoir, siphon and parallel capillary gauges.
        b=path('M42 91 Q31 82 36 61 L47 47 47 33 65 30 69 45 Q89 52 86 79 L80 89 59 96Z',color)+path('M42 71 Q53 66 61 72 T81 68 L78 83 58 89 45 84Z','#386c75')+path('M44 63 48 53','none',light,4)+circ(64,74,3,light,light,1)+circ(57,65,2,light,light,1)+path('M44 33 67 28 70 35 46 40Z',light)
        tool=path('M68 41 76 34 Q92 20 99 33 L98 58 90 58 90 36 Q86 32 78 45Z',color)+ell(94,58,8,4,light)
    return b,tool

def pose(i,action,j,alt=False):
    c='#17a6b0' if alt else ROLE_COLORS[i]
    base,tool=body_parts(i,c)
    shift,angle,bob,dx,end,lleg,rleg=0,0,0,0,0,0,0
    if action=='idle': bob=(0,-1,-2,-1)[j]; end=(0,1,0,-1)[j]
    elif action=='move':
        lleg=(6,1,-5,0)[j];rleg=-lleg; bob=(0,-3,-1,-3)[j];angle=(0,3,0,-3)[j]
    elif action in ('evade','escape','hit','whiff'):
        sign=-1 if action in ('evade','hit') else 1
        shift=sign*(2,9,11,3)[j];angle=sign*(3,14,17,3)[j];end=(2,-4,8,0)[j];bob=(0,2,3,0)[j]
    elif action in ('down','death','getup'):
        idx=3-j if action=='getup' else j
        angle=(-6,-26,-56,-68)[idx]; bob=(0,8,18,22)[idx];shift=(1,5,12,17)[idx]
    elif action=='block': end=(2,-7,-7,0)[j];angle=(0,-6,-6,0)[j]
    elif action=='victory': bob=(0,-4,-7,-1)[j];end=(1,-6,-9,0)[j]
    else:
        rank={'basic1':1,'basic2':2,'basic3':3,'skill1':2,'skill2':3,'ult':4}.get(action,1)
        dx=(0,-2,1.8,0)[j]*rank;angle=(0,-1.8,2.5,0)[j]*rank
        bob=(0,1,-1.4,0)[j]*rank;end=(0,-2,2.8,0)[j]*rank
        if action=='skill1' and i==0:shift=(-1,-4,-9,-3)[j]
        if action=='skill2' and i==1:bob=(0,-7,-13,1)[j]
    if action in ('down','death','getup'):
        bob-=(0,4,10,16)[idx]
    if action=='escape':
        shift-=(0,8,15,2)[j]
    if i==3 and action in ('basic2','basic3','skill2','ult') and j==2:
        shift-=11
    bonus=''
    if action in ('skill1','skill2','ult') and j==2:
        if i==0:bonus=path('M85 25 Q109 31 115 49 M89 32 Q103 36 108 46','none','#c7faff',2)
        elif i==1:bonus=path('M20 90 Q61 110 107 88 M28 98 Q60 110 99 96','none','#ffd7a0',3)
        elif i==2:bonus=path('M18 96 64 86 106 96 62 105Z','none','#fff1a7',2)
        elif i==3:bonus=path('M15 67 28 64 M12 75 26 71 M90 40 108 39','none','#ffe29b',3)
        elif i==4:bonus=path('M18 42 27 51 M11 58 24 62 M20 77 29 74','none','#ffd5a0',3)
        else:bonus=circ(104,53,5,'none','#c2f3db',2)+circ(114,43,3,'none','#c2f3db',2)
    feet=path(f'M48 89 Q47 99 {46+lleg} 102 L{42+lleg} 109 57 109 M69 90 73 99 {78+rleg} 104 83 107','none',INK,6)
    if i==3:feet=path('M66 91 79 92 84 98','none',INK,4)+circ(84,100,4,'#9baeb7')
    parts=feet+base+group(tool,f'translate({dx:.1f} {end:.1f}) rotate({end:.1f} 76 66)')
    if alt:parts+=path('M47 52 55 48 M49 59 57 55 M74 51 81 55','none','#ffce83',3)
    return bonus+group(parts,f'translate({shift:.1f} {bob:.1f}) rotate({angle:.1f} 62 87)')

def portrait(i,alt=False):
    return svg(160,160,group(pose(i,'idle',0,alt), 'translate(-2 -3) scale(1.28)'))

def sheet(i,actions,alt=False):
    cells=[]
    for row,a in enumerate(actions):
        for col in range(4):
            cells.append(f'<svg x="{128*col}" y="{128*row}" width="128" height="128" overflow="hidden">{pose(i,a,col,alt)}</svg>')
    return svg(512,128*len(actions),''.join(cells))

def floor_machine(i):
    color=['#d98664','#88b5a9','#c68c83','#daa561'][i]
    b=path('M29 83 37 55 65 40 86 48 96 75 82 90 46 94Z',color)
    b+=circ(48,88,8,'#3e5964')+circ(79,85,8,'#3e5964')+path('M49 67 71 60','none',PALE,5)
    if i%2: b+=path('M74 57 93 46 100 50 80 66Z',PALE)
    return svg(128,128,b)

def stage(i):
    skies=[('#486e76','#a3c3a9','#c5b99b'),('#756683','#f0b393','#b19989'),('#617a79','#c3d4af','#acaf94'),('#546687','#a7b9d0','#a3a5b4'),('#365568','#81abae','#889ca3')]
    top,base,ground=skies[i]
    b=f'<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{base}"/></linearGradient><linearGradient id="floor" x2="0" y2="1"><stop stop-color="{ground}"/><stop offset="1" stop-color="{top}"/></linearGradient></defs><rect width="960" height="415" fill="url(#sky)"/>'
    b+=circ(175+121*i,78,36,'#f6dfb4','none',0)
    b+=path('M0 186 93 139 185 177 265 117 364 145 449 111 566 153 660 125 715 152 818 115 960 157V220H0Z',top,'none',0)
    motifs=[]
    if i==0:
        for x in (55,178,709,837):
            motifs+=[path(f'M{x} 190 v-61 l13 -13 12 13 v61Z',ground),path(f'M{x+17} 133 v-30 q0-9 11-9 h21','none',INK,5)]
    elif i==1:
        for x,y in ((118,103),(278,83),(696,86),(860,111)):
            motifs+=[path(f'M{x} 0v{y}','none',INK,2),path(f'M{x-30} {y} l29 -15 29 15 -29 13Z',PALE),path(f'M{x} {y+11} v14','none',INK,2)]
    elif i==2:
        for x in (35,149,701,842):
            motifs.append(path(f'M{x} 182 v-38 l35 -44 48 44 v38Z',ground)+path(f'M{x+5} 142 l29 -34 35 34Z',PALE))
    elif i==3:
        for x,y in ((54,106),(149,77),(737,92),(848,65)):
            motifs.append(path(f'M{x} 192 v-{y} l15 -10 15 10 v{y}Z',ground)+path(f'M{x+7} 153 v-30 m8 27 v-38','none',PALE,2))
    else:
        for x in (78,250,676,851):
            motifs.append(path(f'M{x} 188 v-96 h53 m-23 0 v20','none',INK,5)+path(f'M{x+18} 116 l11 -10 13 10Z',PALE))
    b+=group(''.join(motifs))+path('M0 195 Q205 186 450 194 T960 194 V415 H0Z','url(#floor)','none',0)
    for y in (215,247,302,376):
        b+=path(f'M0 {y} Q460 {y-7} 960 {y}','none','#c9d0bb',1.5)
    for x in range(-400,1500,120):
        b+=path(f'M{480+(x-480)*.24:.1f} 195 L{x} 415','none',ground,1)
    return svg(960,415,b)
