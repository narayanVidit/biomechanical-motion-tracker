"""Two-IMU receiver. Standard-library Python 3.9+."""
import json
import math
import selectors
import socket
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

IDENTITY = (1, 0, 0, 0)
UP = (0, 0, 1)
def norm(v): return math.sqrt(sum(x*x for x in v))
def scale(v, k): return tuple(x*k for x in v)
def cross(a,b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def inv(q): return (q[0], -q[1], -q[2], -q[3])
def mul(a,b):
    w,x,y,z=a
    t,i,j,k=b
    return (w*t-x*i-y*j-z*k,w*i+x*t+y*k-z*j,w*j-x*k+y*t+z*i,w*k+x*j-y*i+z*t)
def rotate(q,v): return mul(mul(q,(0,*v)),inv(q))[1:]
def axis(v, angle): return (math.cos(angle/2),*scale(v, math.sin(angle/2)))
def unit(v): return scale(v,1/norm(v))

class Sensor:
    def __init__(self, phone):
        self.phone=phone
        self.q=IDENTITY
        self.last=0
        self.order=None
        self.warm=deque(maxlen=8)
        self.still=deque(maxlen=8)
        self.ref=None
        self.mag=False
        self.history=deque(maxlen=120)
        self.width=0

    def feed(self,v,t):
        if self.phone:
            if len(v) not in (6,9): return
            groups=[tuple(v[i:i+3]) for i in range(0,len(v),3)]
        else:
            if len(v) not in (7,8): return
            groups=[scale(v[1:4],9.80665),scale(v[4:7],math.pi/180)]
        if self.width!=len(v) or (self.last and t-self.last>1):
            self.__init__(self.phone)
            self.width=len(v)
        if not self.order:
            sizes=[norm(g) for g in groups]
            order=sorted(range(len(groups)),key=sizes.__getitem__)
            if not (sizes[order[0]]<0.09 and 8.7<sizes[order[1]]<10.9 and
                    (len(order)==2 or 15<sizes[order[2]]<90)):
                self.warm.clear()
                return
            if self.warm and order!=self.warm[-1][0]: self.warm.clear()
            self.warm.append((order,groups[order[0]]))
            if len(self.warm)<8: return
            self.order=order
            self.bias=tuple(sum(j)/len(self.warm) for j in zip(*(g for _,g in self.warm)))
            x,y,z=unit(groups[order[1]])
            self.q=mul(axis((0,1,0),math.atan2(-x,math.hypot(y,z))),axis((1,0,0),math.atan2(y,z)))
        gyro,acc,*mag=self.order
        a=groups[acc]
        w=tuple(x-y for x,y in zip(groups[gyro],self.bias))
        stable=abs(norm(a)-9.80665)<1.1
        self.still.append(stable and norm(w)<0.08)
        dt=t-self.last if self.last else 0
        if stable:
            error=cross(unit(a),rotate(inv(self.q),UP))
            w=tuple(x+2*y for x,y in zip(w,error))
        if 0<dt<0.4 and norm(w)>1e-8:
            self.q=unit(mul(self.q,axis(unit(w),dt*norm(w))))
        self.mag=False
        if mag:
            field=rotate(self.q,groups[mag[0]])
            strength=norm(field)
            if 15<strength<90 and math.hypot(*field[:2])>0.12*strength:
                bearing=math.atan2(field[1],field[0])
                if self.ref is None and stable: self.ref=(bearing,strength)
                if self.ref and abs(strength/self.ref[1]-1)<0.25:
                    self.mag=True
                    error=self.ref[0]-bearing
                    if 0<dt<0.4:
                        self.q=unit(mul(axis(UP,math.atan2(math.sin(error),math.cos(error))*(-math.expm1(-dt/1.5))),self.q))
        self.last=t
        self.history.append((t,self.q))

sensors=[Sensor(False),Sensor(True)]
lock=threading.Lock()
neutral=[]
align=[]
def paired():
    if any(time.monotonic()-s.last>0.5 or not s.history for s in sensors): return None
    target=min(s.last for s in sensors)
    pair=[min(s.history,key=lambda item:abs(item[0]-target)) for s in sensors]
    return [q for _,q in pair] if abs(pair[0][0]-pair[1][0])<0.08 else None

def calibrate(step):
    pair=paired()
    if not pair or not all(len(s.still)==8 and all(s.still) for s in sensors):
        raise ValueError("Hold both units still with both streams connected.")
    if step=="neutral":
        neutral[:]=pair
        align.clear()
        return
    if not neutral: raise ValueError("Capture the upright pose first.")
    result=[]
    for q0,q in zip(neutral,pair):
        v=rotate(q0,rotate(inv(q),UP))
        if not 0.25<v[2]<0.97: raise ValueError("Bow forward about 30 degrees with your arm held against your torso.")
        result.append(axis(UP,-math.pi/2-math.atan2(v[1],v[0])))
    align[:]=result

def state():
    pair=paired()
    data=dict(live=[time.monotonic()-s.last<0.5 and bool(s.history) for s in sensors],
              magnetic=sensors[1].mag,stage=2 if align else int(bool(neutral)),
              raw=[s.q if s.history else None for s in sensors],segments=None)
    if pair and align:
        segments=[unit(mul(mul(mul(h,q),inv(q0)),inv(h))) for h,q,q0 in zip(align,pair,neutral)]
        rel=unit(mul(inv(segments[0]),segments[1]))
        data.update(segments=segments,relative=rel,elevation=math.degrees(math.acos(max(-1,min(1,rotate(rel,(0,0,-1))[2]*-1)))),
                    rotation=math.degrees(2*math.acos(min(1,abs(rel[0])))))
    return data

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,body,kind,status=200):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path=="/":
            self.send(Path(__file__).with_name("index.html").read_bytes(),"text/html; charset=utf-8")
        elif self.path=="/state":
            with lock: snapshot=state()
            self.send(json.dumps(snapshot).encode(),"application/json")
        else: self.send_error(404)
    def do_POST(self):
        if self.path not in ("/neutral","/bow"): return self.send_error(404)
        try:
            with lock: calibrate(self.path[1:])
            self.send(b"Captured","text/plain")
        except ValueError as e: self.send(str(e).encode(),"text/plain",409)

def receive(selector):
    while True:
        for key,_ in selector.select():
            buf,_=key.fileobj.recvfrom(2048)
            try:
                v=[float(f) for f in buf.decode("ascii").strip().split(",")]
                if not all(math.isfinite(x) and abs(x)<1e14 for x in v): continue
                with lock:
                    s=sensors[key.data]
                    previous=s.history
                    s.feed(v,time.monotonic())
                    if previous is not s.history:
                        neutral.clear()
                        align.clear()
            except (ValueError,UnicodeError): continue

if __name__=="__main__":
    selector=selectors.DefaultSelector()
    for i,port in enumerate((5058,5057)):
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try: sock.bind(("",port))
        except OSError: raise SystemExit(f"UDP {port} unavailable. Close Processing and the PowerShell receiver, then restart.")
        selector.register(sock,selectors.EVENT_READ,i)
    server=ThreadingHTTPServer(("127.0.0.1",8765),Handler)
    threading.Thread(target=receive,args=(selector,),daemon=True).start()
    print("Chest UDP 5058 | Arm UDP 5057 | http://127.0.0.1:8765",flush=True)
    webbrowser.open("http://127.0.0.1:8765")
    server.serve_forever()
