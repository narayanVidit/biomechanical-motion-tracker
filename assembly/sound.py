import wave, numpy as np
from scipy.signal import butter,sosfilt
from pathlib import Path
sr=48000;mix=np.zeros((sr*5,2));rng=np.random.default_rng(18650)
def T(sec):return np.arange(round(sec*sr))/sr
def add(t0,x,pan=0):
 k=round(t0*sr);a=max(0,-k);b=min(len(x),len(mix)-k)
 if a<b:mix[k+a:k+b]+=x[a:b,None]*np.sqrt(np.array([1-pan,1+pan]))
def noise(t,lo,hi):
 n=sosfilt(butter(2,[lo,hi],btype='band',fs=sr,output='sos'),rng.standard_normal(len(t)))
 return n/n.std()
def sound(f,w,pitch,pan=0,metal=False):
 ft=(f-1)/24;t=T(.32)
 q=(1-np.exp(-7000*t))
 tick=noise(t,2100,12600)*np.exp(-t*520)*.44+noise(t,420,3100)*np.exp(-t*155)*.23
 for k,a,d in [(1,.69,.022),(2.12,.28,.015),(5.9,.14,.018),(8.12,.15,.028)]:
  tick+=a*np.sin(2*np.pi*pitch*k*t)*np.exp(-t/d)
 if metal:
  for k,a in [(2794,.19),(4754,.12),(8543,.05)]:tick+=a*np.sin(2*np.pi*k*t)*np.exp(-t/.057)
 add(ft,w*q*tick,pan)
 add(ft+.017,.22*w*tick[::-1][::-1],-.5*pan)
def air(start,end,w,pan=0,lo=160,hi=2200):
 t=T(end-start);z=t/t[-1];env=np.sin(np.pi*z)**2.5
 x=noise(t,lo,hi)*.13+noise(t,lo,lo*2)*.21+noise(t,hi,hi*2.2)*.019
 add(start,x*env*w,pan)
def strike(f,level,f0,decay):
 t=T(1.1);x=np.sin(2*np.pi*(f0*t+2.1*(1-np.exp(-43*t))))*(1-np.exp(-640*t))*np.exp(-t/decay)
 add((f-1)/24,x*level)
air(-.14,.75,.23,-.3,150,1800)
air(.19,1.26,.27,.27,95,1380)
air(.87,1.71,.27,-.1,160,1600)
for f,w,h,p in [(20,.24,247,-.46),(25,.15,530,.54),(29,.33,188,-.36),(31,.27,413,.13),(35,.22,470,-.22),(38,.19,670,.27),(41,.39,295,0)]:sound(f,w,h,p)
strike(29,.19,79,.089);strike(41,.25,70,.108)
air(1.43,2.14,.22,.12,600,3170)
for j in range(9):sound(44+j*.68,.046,850+j*109,.35*np.cos(j*1.15))
air(1.88,2.71,.33,-.22,85,1050)
air(2.29,3.2,.54,.22,66,620)
air(2.68,3.17,.21,.1,540,5160)
sound(76,.43,158);sound(76.1,.32,372,.24);strike(76,.49,53,.195)
air(3.1,3.65,.32,-.15,380,2600)
t=T(.378);n=t/t[-1];ph=2*np.pi*(t*315+t*t*371)
x=(.38*np.sin(ph)+.19*np.sin(ph*2.97)+.7*noise(t,1300,7100))*(.38+.62*np.cos(ph*.087)**6)
add(3.419,.114*x*np.sin(np.pi*n)**.77)
sound(92,.38,761,0,True);strike(92,.23,96,.108)
for i,f in enumerate([95,96,97,98,99]):
 sound(f,.14,730-47*i,(-1)**(i+1)*.55,True)
air(3.74,4.41,.19,-.16,155,1780)
# Tuned glass and a warm low transient under the indicator light
strike(104,.27,65.406,.205)
for freq,amp,fr,pan in [(1046.50,.121,103,-.14),(1567.98,.068,104.2,.20),(2093,.025,104.7,-.22),(523.25,.084,104,0)]:
 t=T(.81)
 add((fr-1)/24,amp*np.sin(2*np.pi*t*freq)*(1-np.exp(-200*t))*np.exp(-t/.211),pan)
# short early reflections
dry=mix.copy()
for delay,g in [(.023,.088),(.039,.074),(.069,.05),(.095,.021),(.126,.024),(.154,.015)]:
 k=round(delay*sr);mix[k:]+=dry[:-k,::-1]*g
mix[:1440]*=np.linspace(0,1,1440)[:,None];mix[-7000:]*=np.linspace(1,0,7000)[:,None]
mix=np.tanh(mix*1.48)*.9
print(np.max(abs(mix)),np.sqrt((mix**2).mean()))
with wave.open(str(Path(__file__).parent/'mix.wav'),'wb') as file:
 file.setparams((2,2,sr,0,'NONE','NONE'));file.writeframes((mix*32767).astype('<i2').tobytes())
