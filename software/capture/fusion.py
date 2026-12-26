"""Align the camera and IMUs, then reconstruct an anchored full-body pose."""
import csv
import math
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

SENSOR_NAMES=('chest','phone')
QUAT=('w','x','y','z')
RAW_GROUPS=(('ax_ms2','ay_ms2','az_ms2'),('gx_rads','gy_rads','gz_rads'),('mx_ut','my_ut','mz_ut'))
UP=np.array([0.,0.,1.])
IDENTITY=Rotation.identity()


def read_session(folder, anchors):
    def rows(file):
        with (Path(folder)/file).open(encoding='utf-8-sig',newline='') as handle:
            return list(csv.DictReader(handle))

    raw,orient=rows('imu_raw.csv'),rows('orientations.csv')
    events={row['event']:int(row['t_ns'])*1e-9 for row in rows('events.csv')} if anchors else {}
    clock=recording_clock(anchors,events)
    sensors={}
    for sensor in SENSOR_NAMES:
        packets=[row for row in raw if row['sensor']==sensor]
        if not packets:
            raise ValueError(f'No {sensor} samples in imu_raw.csv.')
        timestamps=np.array([int(r['t_ns'])*1e-9 for r in packets]); order=np.argsort(timestamps,kind='stable')
        values=np.array([[float(r[name]) if r[name] else np.nan for names in RAW_GROUPS for name in names] for r in packets])
        qrows=[r for r in orient if r['sensor']==sensor and all(r[f'body_q{a}'] for a in QUAT)]
        qtime=np.array([int(row['t_ns'])*1e-9 for row in qrows]); qorder=np.argsort(qtime,kind='stable')
        qvalues=np.array([[float(row[f'body_q{a}']) for a in QUAT] for row in qrows]).reshape(-1,4)
        flags=np.array([r['mag_yaw']=='1' for r in qrows])
        sensors[sensor]=(timestamps[order],values[order],RotationTrack(qtime[qorder],qvalues[qorder],flags[qorder]))
    return clock,sensors


def recording_clock(anchors,events):
    if len(anchors)>2:
        raise ValueError('Use one sync flash, or two to correct camera clock drift.')
    if not anchors:
        return {'scale':1.,'offset_s':0.,'anchors':[]}
    try:
        pairs=sorted((float(a.split('=',1)[0]),events[a.split('=',1)[1]]) for a in anchors)
    except (IndexError,KeyError,ValueError) as exc:
        raise ValueError('Sync syntax: --sync 1.233=sync_1 (camera seconds = event in events.csv).') from exc
    video,session=pairs[0]
    if any(not math.isfinite(v) or v<0 for v,_ in pairs):
        raise ValueError('Video sync times must be finite and nonnegative.')
    slope=1.
    if len(pairs)==2:
        end_video,end_session=pairs[1]
        if end_video<=video or end_session<=session:
            raise ValueError('The two sync anchors must have distinct times in the same order.')
        slope=(end_session-session)/(end_video-video)
        if not .97<=slope<=1.03:
            raise ValueError('The anchors imply more than 3% clock drift. Check the first flash frames.')
    return {'scale':slope,'offset_s':session-slope*video,'anchors':pairs}


class RotationTrack:
    def __init__(self,times,quaternions,flags):
        self.times,self.q,self.flags=times,quaternions,flags

    def get(self,t):
        """Interpolate nearby samples, returning no estimate across a packet gap."""
        i=int(np.searchsorted(self.times,t))
        if not len(self.times):
            return None,False
        if i==0 or i==len(self.times):
            n=min(i,len(self.times)-1)
            if abs(self.times[n]-t)>.075:
                return None,False
            return Rotation.from_quat(self.q[n],scalar_first=True),bool(self.flags[n])
        lo,hi=self.times[i-1:i+1]
        if abs(hi-t)<1e-8:
            return Rotation.from_quat(self.q[i],scalar_first=True),bool(self.flags[i])
        if hi-lo>.25:
            return None,False
        q0,q1=self.q[i-1],self.q[i]
        part=(t-lo)/(hi-lo)
        # Shortest-arc SLERP, with normalized lerp for a tiny angle.
        cosine=float(np.dot(q0,q1))
        if cosine<0:
            q1=-q1
            cosine=-cosine
        if cosine>.9995:
            q=(1-part)*q0+part*q1
        else:
            angle=math.acos(max(0,min(1,cosine)))
            q=(math.sin((1-part)*angle)*q0+math.sin(part*angle)*q1)/math.sin(angle)
        return Rotation.from_quat(q,scalar_first=True),bool(self.flags[i-1] and self.flags[i])


def unit(v):
    n=np.linalg.norm(v)
    return v/n if n>1e-7 else None


def frame(right, up):
    up=unit(up)
    if up is None:
        return None
    x=unit(right-np.dot(right,up)*up)
    return Rotation.from_matrix(np.column_stack((x,np.cross(up,x),up))) if x is not None else None


def aim(before, after):
    start,finish=unit(before),unit(after)
    if start is None or finish is None:
        return IDENTITY
    cross=np.cross(start,finish)
    length=np.linalg.norm(cross)
    cosine=float(np.clip(np.dot(start,finish),-1,1))
    if length>1e-7:
        return Rotation.from_rotvec(cross*math.atan2(length,cosine)/length)
    if cosine>=0:
        return IDENTITY
    orthogonal=np.eye(3)[np.argmin(np.abs(start))]
    return Rotation.from_rotvec(unit(np.cross(start,orthogonal))*math.pi)


def torso(points):
    if not visible(points,11,12,23,24):
        return None
    return frame(points[12,:3]-points[11,:3],(points[11,:3]+points[12,:3]-points[23,:3]-points[24,:3])*.5)


def visible(points,*ids):
    return points is not None and all(points[i,3]>=.35 for i in ids)


def vector(points,a,b):
    return points[b,:3]-points[a,:3] if visible(points,a,b) else None


def choose_aim(rest, direction, fallback):
    return aim(fallback.apply(rest),direction)*fallback if direction is not None and unit(direction) is not None else fallback


class Fusion:
    def __init__(self,bones,neutral,chest_weight,arm_weight):
        self.bones=bones
        self.rest={b['name']:np.array(b['tail'])-np.array(b['head']) for b in bones}
        self.source_basis=torso(neutral)
        if self.source_basis is None:
            raise ValueError('Neutral frame needs visible shoulders and hips. Choose an upright frame before the run.')
        self.chest_weight=chest_weight
        self.arm_weight=arm_weight
        self.previous={}
        self.last_time=None

    def solve(self, video_points, chest, arm, video_time):
        points=None
        if video_points is not None:
            points=video_points.copy()
            points[:,:3]=self.source_basis.inv().apply(points[:,:3])
        previous=self.previous
        camera_chest=torso(points)
        chest_delta=camera_chest if camera_chest is not None else previous.get('chest',IDENTITY)
        if chest is not None:
            if camera_chest is not None:
                # Use the camera for torso heading to avoid depending on chest gyro yaw.
                # Weight its vertical axis with the IMU tilt in the calibrated body frame.
                camera_axes=camera_chest.as_matrix()
                up=(1-self.chest_weight)*camera_axes[:,2]+self.chest_weight*chest.apply(UP)
                corrected=frame(camera_axes[:,0],up)
                chest_delta=corrected if corrected is not None else camera_chest
            elif self.chest_weight>0:
                chest_delta=chest
        pelvis_delta=previous.get('pelvis',IDENTITY)
        if visible(points,23,24):
            hips=frame(points[24,:3]-points[23,:3],UP)
            if hips is not None:
                pelvis_delta=hips
        head_delta=previous.get('head',chest_delta)
        if visible(points,7,8,11,12):
            head=frame(points[8,:3]-points[7,:3],(points[7,:3]+points[8,:3]-points[11,:3]-points[12,:3])*.5)
            if head is not None:
                head_delta=head
        deltas={'pelvis':pelvis_delta,'chest':chest_delta,'head':head_delta}
        for side,ids in [('R',(12,14,16,20,24,26,28,32)),('L',(11,13,15,19,23,25,27,31))]:
            sh,el,wr,hand,hip,knee,ankle,toe=ids
            bones=(('upper_arm',sh,el),('forearm',el,wr),('hand',wr,hand),
                   ('thigh',hip,knee),('shin',knee,ankle),('foot',ankle,toe))
            for name,a,b in bones:
                full=f'{name}.{side}'
                view=vector(points,a,b)
                fallback=previous.get(full,chest_delta if name in ('upper_arm','forearm','hand') else pelvis_delta)
                target=self.rest[full]
                if full=='upper_arm.R' and chest is not None and arm is not None and self.arm_weight>0:
                    # Transfer a relative rotation, so phone world yaw is not used as a torso heading.
                    inertial=chest_delta*chest.inv()*arm
                    measured=inertial.apply(target)
                    direction=measured if view is None or unit(view) is None else \
                              self.arm_weight*unit(measured)+(1-self.arm_weight)*unit(view)
                    deltas[full]=choose_aim(target,direction,inertial)
                else:
                    deltas[full]=choose_aim(target,view,fallback)
        # Very short smoothing window suppresses landmark jitter without a long gait lag.
        blend=1. if self.last_time is None else -math.expm1(-(video_time-self.last_time)/.045)
        self.last_time=video_time
        if previous:
            for name,rotation in deltas.items():
                if name in previous:
                    change=(previous[name].inv()*rotation).as_rotvec()
                    deltas[name]=previous[name]*Rotation.from_rotvec(blend*change)
        self.previous=deltas
        positions={}
        pose={}
        for bone in self.bones:
            name,parent=bone['name'],bone['parent']
            rest_head=np.array(bone['head'])
            head=rest_head if parent is None else positions[parent][0]+deltas[parent].apply(rest_head-positions[parent][1])
            positions[name]=head,rest_head
            pose[name]=[*head.tolist(),*deltas[name].as_quat(scalar_first=True).tolist()]
        return pose
