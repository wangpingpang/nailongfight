"""Five original looping cues and dry mechanical Foley. No samples or sound fonts."""
import array
import base64
import io
import math
import pathlib
import struct
import subprocess
import sys
import wave
from functools import lru_cache

RATE = 16000
TAU = 2*math.pi
# Each list is one composed two-bar question; chord roots change on its four repeats.
TRACKS = [
    ('铜管晨校',112,[0,5,2,7], [0,-1,4,7,-1,9,4,-1, 2,-1,5,9,7,4,2,-1],0),
    ('空拍灯阵',128,[2,0,7,5], [7,4,-1,2,0,4,7,-1, 9,-1,7,4,2,4,-1,0],1),
    ('倒挂秤盘',96,[5,0,3,7], [0,-1,-1,7,5,3,-1,-1, 0,3,-1,5,7,-1,3,-1],2),
    ('瓷片来信',103,[0,4,2,5], [12,-1,7,-1,9,-1,4,2, -1,7,5,-1,4,2,-1,0],3),
    ('潮沟夜巡',106,[2,5,0,7], [2,-1,5,-1,9,7,-1,5, -1,2,-1,0,5,-1,4,-1],4)
]

def frequency(midi):
    return 440*2**((midi-69)/12)

def pcm_wave(pcm):
    samples=array.array('h',(round(max(-.95,min(.95,x))*32767) for x in pcm))
    if sys.byteorder!='little': samples.byteswap()
    dest=io.BytesIO()
    with wave.open(dest,'wb') as out:
        out.setparams((1,2,RATE,0,'NONE','not compressed'))
        out.writeframes(samples.tobytes())
    return dest.getvalue()

@lru_cache(maxsize=540)
def note(midi,count,voice):
    f=frequency(midi); table=[]
    for n in range(count):
        t=n/RATE; p=TAU*f*t; z=n/count
        env=min(n/max(1,RATE*.008),1,(count-n)/max(1,RATE*.016))*math.exp(-(2.7 if voice==5 else 4.4)*z)
        if voice==0: sound=math.sin(p)+.26*math.sin(2*p)+.1*math.sin(4*p)
        elif voice==1: sound=math.sin(p+.8*math.sin(3*p)*math.exp(-6*z))+.12*math.sin(2*p)
        elif voice==2: sound=.85*math.sin(p)+.23*math.sin(3*p)+.10*math.sin(5*p)
        elif voice==3: sound=math.sin(p)+.17*math.sin(2.7*p)*math.exp(-4*z)
        elif voice==4: sound=.8*math.sin(p)+.22*math.sin(2*p+.5*math.sin(p/2))
        elif voice==5: sound=math.sin(p)+.12*math.sin(2*p)
        else: sound=math.sin(TAU*61*t+8*(1-math.exp(-55*t)))
        table.append(env*sound)
    return table

def write_tracks(destination):
    destination.mkdir(exist_ok=True,parents=True)
    for title,bpm,roots,phrase,voice in TRACKS:
        step=round(RATE*60/bpm/2)
        out=[0.]*(step*64)
        def add(start,melody,gain):
            for n,v in enumerate(melody):
                out[(start+n)%len(out)] += gain*v
        for k in range(64):
            root=roots[k//16]
            tone=phrase[k%16]
            if tone>=0:add(k*step,note(59+root+tone,round(step*(1.28 if k%4==0 else .9)),voice),.24)
            if k%4==0:add(k*step,note(35+root+(7 if k%8==4 else 0),round(step*2.25),5),.22)
            if k%4 in (1,3):
                add(k*step,note(52+root+(7 if k%4==1 else 4),round(step*.67),voice),.09)
            if k%4==0:add(k*step,note(38,round(RATE*.13),6),.19)
        wav=pcm_wave(out)
        dest=destination/f'room-{voice+1}.ogg'
        # The Ogg muxer's bitexact option pins the logical stream serial.
        subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','wav','-i','pipe:0',
                        '-map_metadata','-1','-flags:a','+bitexact','-fflags','+bitexact',
                        '-c:a','libvorbis','-q:a','3','-serial_offset',str(voice+1),str(dest)],input=wav,check=True)

@lru_cache
def effect(character,cue):
    # Vary resonator material by fighter; each action has its own envelope and interval.
    midis=[59,64,50,66,47,71,45,61,65,72,54,70,51,64,58,68,61,56]
    dur=[.075,.10,.135,.23,.26,.49,.08,.12,.045,.13,.19,.42,.15,.13,.18,.09,.17,.11][cue%18]
    freq=frequency(midis[cue%len(midis)]+character%7)
    samples=[]
    for n in range(round(RATE*dur)):
        t=n/RATE; z=t/dur
        f=freq*(1+(cue%4-1.5)*.24*z)
        p=TAU*f*t
        env=min(1,n/(RATE*.003),((dur-t)/.02))*math.exp(-4.6*z)
        samples.append((math.sin(p+.28*math.sin(p*(1.5+.17*character)))+.30*math.sin(p*2.02))*.34*env)
    return base64.b64encode(pcm_wave(samples)).decode()

if __name__=='__main__':
    write_tracks(pathlib.Path(__file__).with_name('tracks'))
