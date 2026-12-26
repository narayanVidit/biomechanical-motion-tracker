import cv2, numpy as np
from pathlib import Path
D=Path(__file__).resolve().parent
file=D/'Tracker_Assembly.mp4'
m=file.read_bytes()
print(file.stat().st_size, 'bytes','H264',b'avc1' in m, 'AAC',b'mp4a' in m)
assert b'avc1' in m and b'mp4a' in m
v=cv2.VideoCapture(str(file))
assert v.isOpened()
assert v.get(cv2.CAP_PROP_FPS)==24
cv2.setNumThreads(2)
count=0; prev=None;dist=[];samples=[]
while True:
 ok,frame=v.read()
 if not ok:break
 count+=1
 assert frame.shape==(1080,1920,3)
 assert frame.std()>12
 sm=cv2.resize(frame,(448,252),interpolation=cv2.INTER_AREA)
 if prev is not None:dist.append((count,cv2.absdiff(sm,prev).mean()))
 if count in [1,15,32,42,52,53,60,66,72,76,81,84,88,92,93,99,105,120]:
  samples.append(sm)
 prev=sm
v.release()
print('Decoded',count,'frames. Smallest movement',min(dist,key=lambda p:p[1]),'Cuts',sorted(dist,key=lambda p:-p[1])[:3])
assert count==120
cv2.imwrite(str(D/'review.jpg'),np.vstack([np.hstack(samples[i:i+3]) for i in range(0,len(samples),3)]))
