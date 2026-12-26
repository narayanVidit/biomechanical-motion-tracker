"""Quaternion and mounting calibration shared by the TSC recorder."""
import math
from collections import deque

IDENTITY = (1., 0., 0., 0.)
UP = (0., 0., 1.)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def norm(a):
    return math.sqrt(dot(a, a))


def scale(a, value):
    return tuple(x*value for x in a)


def unit(a):
    return scale(a, 1/norm(a))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def inv(q):
    return (q[0], -q[1], -q[2], -q[3])


def mul(a, b):
    w,x,y,z=a
    t,i,j,k=b
    return (w*t-x*i-y*j-z*k, w*i+x*t+y*k-z*j, w*j-x*k+y*t+z*i, w*k+x*j-y*i+z*t)


def rotate(q, v):
    return mul(mul(q, (0., *v)), inv(q))[1:]


def axis(v, angle):
    return (math.cos(angle/2), *scale(v, math.sin(angle/2)))


def angle(q):
    return math.degrees(2*math.acos(min(1., abs(q[0]))))


def short_axis(q):
    return scale(unit(q[1:]), -1 if q[0]<0 else 1)


def aligned(q, neutral, frame):
    return unit(mul(mul(mul(frame, inv(neutral)), q), inv(frame)))


def basis_rotation(rows):
    # Select the largest quaternion component for numerical stability.
    a,b,c=rows
    diagonal=(1+a[0]+b[1]+c[2], 1+a[0]-b[1]-c[2], 1-a[0]+b[1]-c[2], 1-a[0]-b[1]+c[2])
    w,x,y,z=diagonal
    variants=((w,c[1]-b[2],a[2]-c[0],b[0]-a[1]),
              (c[1]-b[2],x,a[1]+b[0],a[2]+c[0]),
              (a[2]-c[0],a[1]+b[0],y,b[2]+c[1]),
              (b[0]-a[1],a[2]+c[0],b[2]+c[1],z))
    return unit(variants[max(range(4), key=diagonal.__getitem__)])


def alignment(up, right_hint):
    vertical=dot(up,right_hint)
    if abs(vertical)>0.55:
        raise ValueError('Keep the movement straight forward and try again.')
    right=unit(tuple(x-vertical*z for x,z in zip(right_hint,up)))
    return basis_rotation((right,cross(up,right),up))


class PhoneFilter:
    def __init__(self):
        self.width=0
        self.last=0
        self.q=IDENTITY
        self.order=None
        self.warm=deque(maxlen=8)
        self.ref=None
        self.mag_active=False

    def feed(self, message, now):
        fields=message.strip().rstrip(';#').split(',')
        if len(fields) in (7,10):
            if int(fields[0])<100000000000:
                return None
            fields=fields[1:]
        if len(fields) not in (6,9):
            return None
        values=tuple(map(float,fields))
        if not all(math.isfinite(x) and abs(x)<=10000 for x in values):
            return None
        groups=[values[i:i+3] for i in range(0,len(values),3)]
        if self.width!=len(values) or (self.last and now-self.last>500_000_000):
            self.__init__()
            self.width=len(values)
        if self.order is None:
            lengths=[norm(group) for group in groups]
            acc=[i for i,value in enumerate(lengths) if 8.8<value<10.8]
            gyro=[i for i,value in enumerate(lengths) if value<0.08]
            candidate=tuple(acc+gyro) if len(acc)==len(gyro)==1 else None
            if self.warm and candidate!=self.warm[-1][0]:
                self.warm.clear()
            if candidate is None:
                return None
            self.warm.append((candidate,groups[gyro[0]]))
            if len(self.warm)<8:
                return None
            self.order=candidate
            self.bias=tuple(sum(axis_values)/8 for axis_values in zip(*(w for _,w in self.warm)))
            x,y,z=unit(groups[acc[0]])
            self.q=mul(axis((0,1,0),math.atan2(-x,math.hypot(y,z))),axis((1,0,0),math.atan2(y,z)))
        ai,gi=self.order
        a,g=groups[ai],groups[gi]
        mag=groups[3-ai-gi] if len(groups)==3 else None
        rate=tuple(x-y for x,y in zip(g,self.bias))
        dt=(now-self.last)*1e-9 if self.last else 0.
        level=norm(a)
        stable=7.8<level<11.8
        if stable:
            correction=cross(scale(a,1/level),rotate(inv(self.q),UP))
            rate=tuple(x+2*y for x,y in zip(rate,correction))
        speed=norm(rate)
        if 0<dt<.5 and speed>1e-8:
            self.q=unit(mul(self.q,axis(scale(rate,1/speed),speed*dt)))
        self.mag_active=False
        if mag is not None:
            field=rotate(self.q,mag)
            strength=norm(field)
            if 15<strength<90 and math.hypot(*field[:2])>.12*strength:
                bearing=math.atan2(field[1],field[0])
                if self.ref is None and stable and norm(rate)<.08:
                    self.ref=(bearing,strength)
                if self.ref and abs(strength/self.ref[1]-1)<.25:
                    self.mag_active=True
                    if 0<dt<.5:
                        error=math.remainder(self.ref[0]-bearing,2*math.pi)
                        self.q=unit(mul(axis(UP,error*(-math.expm1(-dt/1.5))),self.q))
        self.last=now
        return self.q,a,g,mag


class Mounting:
    prompts=('Stand upright. Right arm down, thumb forward.',
             'Bow forward about 30° with your right upper arm held against your side.',
             'Stand upright. Reach forward at shoulder height, elbow straight, thumb up.')

    def __init__(self):
        self.stage=0
        self.neutral=None
        self.up=None
        self.frames=None

    @staticmethod
    def steady(history, now, after=0):
        if not history or now-history[-1][0]>450_000_000:
            raise ValueError('Waiting for both orientation streams.')
        latest,reference=history[-1]
        recent=[(t,q) for t,q in history if t>=after and latest-t<=550_000_000]
        if not recent or latest-recent[0][0]<350_000_000 or any(b[0]-a[0]>150_000_000 for a,b in zip(recent,recent[1:])):
            raise ValueError('Hold the pose still for half a second, then capture.')
        quats=[]
        for _,q in recent:
            similarity=dot(q,reference)
            if abs(similarity)<math.cos(math.radians(5)/2):
                raise ValueError('Hold the pose still for half a second, then capture.')
            quats.append(scale(q,1 if similarity>=0 else -1))
        return unit(tuple(map(sum,zip(*quats))))

    def capture(self, histories, gravity, now, after=0):
        q=tuple(self.steady(hist,now,after) for hist in histories)
        if self.stage==0:
            if gravity is None:
                raise ValueError('Waiting for the chest gravity reference. Finish its startup calibration.')
            self.neutral=q
            self.up=(rotate(inv(q[0]),gravity),rotate(inv(q[1]),UP))
        elif self.stage==1:
            moves=[unit(mul(inv(n),current)) for n,current in zip(self.neutral,q)]
            sizes=[angle(m) for m in moves]
            if not all(12<=v<=65 for v in sizes) or abs(sizes[0]-sizes[1])>15:
                raise ValueError('Bow about 30° and keep the upper arm against the torso.')
            self.frames=tuple(alignment(u,scale(short_axis(m),-1)) for u,m in zip(self.up,moves))
        elif self.stage==2:
            chest,arm=(aligned(cur,n,f) for cur,n,f in zip(q,self.neutral,self.frames))
            relative=unit(mul(inv(chest),arm))
            if angle(chest)>15 or not 40<=angle(relative)<=120:
                raise ValueError('Keep your torso upright and reach forward to shoulder height.')
            direction=short_axis(relative)
            if direction[0]<.7 or abs(direction[2])>.55:
                raise ValueError('Reach straight forward, with the elbow straight and thumb up.')
            arm_frame=alignment(self.up[1],rotate(inv(self.frames[1]),direction))
            self.frames=(self.frames[0],arm_frame)
        else:
            return
        self.stage+=1

    def body(self, sensor, q):
        if self.stage==3:
            return aligned(q,self.neutral[sensor],self.frames[sensor])
        return None
