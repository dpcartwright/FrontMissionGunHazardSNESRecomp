#!/usr/bin/env python3
"""Audio against an emulator, per 2-second window (needs numpy).

  audiocmp.py OURS.wav REF.wav

OURS from gh-verify GH_WAV=P, REF from snesref SNESREF_WAV=P (any rate; resampled to
48 kHz). Prints the coarse lag, then per window: best waveform correlation within +-30 ms, log
spectrum similarity, and the RMS ratio. Silent windows print None.
"""
import sys
import wave

import numpy as np

def load(p):
    w=wave.open(p); r=w.getframerate(); a=np.frombuffer(w.readframes(w.getnframes()),np.int16).reshape(-1,2).astype(np.float64)
    m=a.mean(axis=1)
    if r!=48000:
        t=np.arange(0,len(m)/r,1/48000); m=np.interp(t,np.arange(len(m))/r,m)
    return m
o=load(sys.argv[1]); b=load(sys.argv[2])
# global lag from envelope xcorr over first 60 s
def env(x): 
    n=len(x)//480; return np.abs(x[:n*480]).reshape(n,480).mean(axis=1)
eo,eb=env(o),env(b); L=min(len(eo),len(eb))
best=max(range(-300,301),key=lambda k: np.dot(eo[max(0,k):L+min(0,k)],eb[max(0,-k):L-max(0,k)]) /1)
print("coarse lag (10ms units, ours vs ref):",best)
# per 2-second window: fine lag search +-20ms and correlation coefficient; also spectral distance
W=96000; res=[]
for s0 in range(0,min(len(o),len(b))-W-48000,W):
    x=o[s0:s0+W]
    if np.abs(x).mean()<50: res.append((s0/48000,None,None,None)); continue
    base=s0+best*480
    bestc=-2;bl=0
    for l in range(-1440,1441,8):
        y=b[base+l:base+l+W] if base+l>=0 and base+l+W<=len(b) else None
        if y is None: continue
        c=np.corrcoef(x,y)[0,1]
        if c>bestc: bestc,bl=c,l
    for l in range(bl-8,bl+9):
        y=b[base+l:base+l+W]
        c=np.corrcoef(x,y)[0,1]
        if c>bestc: bestc,bl=c,l
    y=b[base+bl:base+bl+W]
    X=np.abs(np.fft.rfft(x*np.hanning(W)));Y=np.abs(np.fft.rfft(y*np.hanning(W)))
    sd=np.corrcoef(np.log1p(X[::40]),np.log1p(Y[::40]))[0,1]
    rms=np.sqrt((x**2).mean())/max(1,np.sqrt((y**2).mean()))
    res.append((s0/48000,round(bestc,3),round(sd,3),round(rms,2)))
for r in res: print(*r)
