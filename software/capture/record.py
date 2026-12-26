"""Live TSC UDP recorder and browser dashboard. No third-party packages required."""
import argparse
from copy import copy
import csv
from datetime import datetime, timezone
import ipaddress
import json
import math
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import selectors
import socket
import threading
import time
import webbrowser

from imu import Mounting, PhoneFilter, inv, mul, norm, rotate, unit

HERE=Path(__file__).resolve().parent
QUAT=('w','x','y','z')
RAW_FIELDS=('t_ns','sensor','ax_ms2','ay_ms2','az_ms2','gx_rads','gy_rads','gz_rads','mx_ut','my_ut','mz_ut')
ORIENT_FIELDS=('t_ns','sensor',*(f'sensor_q{a}' for a in QUAT),*(f'body_q{a}' for a in QUAT),'mag_yaw','battery_v')


class Recording:
    def __init__(self, root, start_ns, calibration):
        stamp=datetime.now(timezone.utc)
        root.mkdir(parents=True,exist_ok=True)
        self.folder=root/stamp.strftime('take_%Y%m%d_%H%M%S_%fZ')
        self.folder.mkdir()
        self.origin=start_ns
        self.handles=[]
        self.counts={'chest_raw':0,'phone_raw':0,'chest_orientation':0,'phone_orientation':0}
        self.events=0
        self.last_flush=start_ns
        self.metadata={'schema':1,'started_utc':stamp.isoformat(),'clock':'host monotonic receipt time',
                       'body_axes':'X right, Y forward, Z up','quaternion_order':'wxyz','calibration':calibration}
        try:
            self.raw=self.writer('imu_raw.csv',RAW_FIELDS)
            self.orientation=self.writer('orientations.csv',ORIENT_FIELDS)
            self.event=self.writer('events.csv',('t_ns','event'))
            self.flush()
            self.save_metadata()
        except OSError:
            for handle in self.handles:
                handle.close()
            raise

    def writer(self,name,fields):
        handle=(self.folder/name).open('w',newline='',encoding='utf-8')
        self.handles.append(handle)
        out=csv.writer(handle)
        out.writerow(fields)
        return out

    def raw_sample(self, now, sensor, a, g, mag=None):
        self.raw.writerow((now-self.origin,sensor,*a,*g,*(mag if mag is not None else ('','',''))))
        self.counts[f'{sensor}_raw']+=1

    def orientation_sample(self, now, sensor, q, body, mag=None, voltage=None):
        self.orientation.writerow((now-self.origin,sensor,*q,*(body if body else ('',)*4),mag,voltage))
        self.counts[f'{sensor}_orientation']+=1

    def mark(self, now):
        self.events+=1
        name=f'sync_{self.events}'
        seconds=(now-self.origin)*1e-9
        self.event.writerow((now-self.origin,name))
        self.flush()
        return {'event':name,'seconds':seconds}

    def flush(self):
        for handle in self.handles:
            handle.flush()

    def save_metadata(self):
        temporary=self.folder/'session.tmp'
        temporary.write_text(json.dumps(self.metadata,indent=2),encoding='utf-8')
        temporary.replace(self.folder/'session.json')

    def finish(self, now):
        for handle in self.handles:
            handle.close()
        self.metadata.update(duration_s=(now-self.origin)*1e-9,samples=self.counts,sync_marks=self.events)
        self.save_metadata()


class GuidedCalibration:
    """Accept a pose only after the tracker acknowledges the physical button capture."""

    def __init__(self):
        self.token=0
        self.handled=0
        self.last_status=0
        self.notice=''
        self.clear_capture()

    def clear_capture(self):
        self.token=self.started=self.last_reply=0
        self.base=self.proposal=None
        self.result=''

    def receive(self, values, now, mount):
        if len(values)!=2 or values[1] not in ('READY','LOCKED','CAPTURE','SAVED','RETRY'):
            return mount
        token,status=int(values[0]),values[1]
        if not 0<=token<=0xffffffff:
            return mount
        self.last_status=now
        if status in ('READY','LOCKED'):
            if token==0:
                if self.token:
                    self.clear_capture()
                    self.notice='Tracker restarted. Press Calibrate to try the pose again.'
                self.handled=0
            return mount
        if status=='CAPTURE' and token and token!=self.token and token!=self.handled:
            self.clear_capture()
            self.token,self.started,self.base=token,now,mount
            self.notice='Hold still until the tracker beeps.'
        elif self.token and token==self.token and status in ('SAVED','RETRY'):
            if status=='SAVED' and self.proposal is not None and self.base is mount:
                mount=self.proposal
                self.notice='Calibration complete.' if mount.stage==3 else 'Pose saved. Move to the next pose.'
            else:
                self.notice='Pose not saved. Reposition and press Calibrate again.'
            self.handled=token
            self.clear_capture()
        return mount

    def reply(self, now, mount, histories, gravity):
        if not self.token:
            return None
        elapsed=now-self.started
        if elapsed>=12_000_000_000:
            self.handled=self.token
            self.clear_capture()
            self.notice='Tracker did not confirm the capture. Press Calibrate again.'
            return None
        if self.base is not mount or mount.stage==3:
            self.proposal=None
            self.result='RETRY'
        if not self.result and elapsed>=250_000_000:
            candidate=copy(mount)
            try:
                candidate.capture(histories,gravity,now,after=self.started+250_000_000)
            except ValueError as exc:
                self.notice=str(exc)
                if elapsed>=7_000_000_000:
                    self.result='RETRY'
            else:
                self.proposal=candidate
                self.result='OK'
                self.notice='Pose accepted. Wait for the long beep.'
        if not self.result or now-self.last_reply<150_000_000:
            return None
        self.last_reply=now
        return f'TSC_CAL_RESULT,{self.token},{self.result}'.encode('ascii')


class Receiver:
    def __init__(self, tracker, root):
        self.peer=(str(ipaddress.IPv4Address(tracker)),4210)
        self.laptop_ip=None
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
                route.connect(self.peer)
                self.laptop_ip=route.getsockname()[0]
        except OSError:
            pass
        self.root=root.resolve()
        self.lock=threading.Lock()
        self.done=threading.Event()
        self.phone=PhoneFilter()
        self.mount=Mounting()
        self.guided=GuidedCalibration()
        self.histories=[deque(maxlen=128),deque(maxlen=128)]
        self.gravity=None
        self.gravity_at=0
        self.last_chest_raw=0
        self.last_phone_udp=0
        self.voltage=None
        self.tracker_state='Waiting'
        self.recording=None
        self.recent=None
        self.issue=''

    def clear_alignment(self):
        self.mount=Mounting()
        self.guided.notice=''
        for history in self.histories:
            history.clear()

    def add_orientation(self, now, sensor, q):
        history=self.histories[sensor]
        if history and now-history[-1][0]>500_000_000:
            self.clear_alignment()
        history.append((now,q))
        if self.recording:
            self.recording.orientation_sample(now,('chest','phone')[sensor],q,self.mount.body(sensor,q),
                   int(self.phone.mag_active) if sensor else None,self.voltage if not sensor else None)

    def phone_packet(self, message, now):
        self.last_phone_udp=now
        previous=self.phone.last
        sample=self.phone.feed(message,now)
        if previous and not self.phone.last:
            self.clear_alignment()
        if sample is None:
            return
        q,a,g,m=sample
        self.add_orientation(now,1,q)
        if self.recording:
            self.recording.raw_sample(now,'phone',a,g,m)

    def tracker_packet(self, message, now):
        tag,_,payload=message.partition(',')
        values=payload.split(',')
        if tag=='HIMU' and now-self.last_phone_udp>750_000_000:
            # Direct phone packets take precedence over a relay carrying the same stream.
            direct=self.last_phone_udp
            try:
                self.phone_packet(payload,now)
            finally:
                self.last_phone_udp=direct
        elif tag=='TSC_GRAVITY' and len(values)==3:
            g=tuple(map(float,values))
            if .95<=norm(g)<=1.05:
                self.gravity=unit(g)
                self.gravity_at=now
        elif tag=='TSC_CAL_STATUS':
            self.mount=self.guided.receive(values,now,self.mount)
        elif tag=='TSC_IMU' and len(values)==6:
            raw=tuple(map(float,values))
            if all(math.isfinite(x) for x in raw):
                self.last_chest_raw=now
                if self.recording:
                    self.recording.raw_sample(now,'chest',raw[:3],raw[3:])
        elif tag=='TSC1' and len(values)==6:
            status=values[0]
            q=tuple(map(float,values[1:5]))
            voltage=float(values[5])
            if .9<=norm(q)<=1.1 and math.isfinite(voltage):
                self.voltage=voltage
                self.tracker_state=status
                if status=='LIVE':
                    self.add_orientation(now,0,unit(q))
                elif self.histories[0]:
                    self.clear_alignment()

    def live(self,now):
        return [bool(h and now-h[-1][0]<450_000_000) for h in self.histories]

    def fresh_gravity(self,now):
        return self.gravity if now-self.gravity_at<1_500_000_000 else None

    def can_arm(self,now):
        return not self.recording and self.mount.stage<3 and all(self.live(now)) and self.fresh_gravity(now) is not None

    def snapshot(self,now):
        live=self.live(now)
        body=None
        shoulder=None
        if all(live) and self.mount.stage==3:
            ta,qa=self.histories[1][-1]
            tc,qc=min(self.histories[0],key=lambda item:abs(item[0]-ta))
            if abs(tc-ta)<=80_000_000:
                body=[self.mount.body(0,qc),self.mount.body(1,qa)]
                q=unit(mul(inv(body[0]),body[1]))
                x,y,z=rotate(q,(0,0,-1))
                h=math.hypot(x,y)
                elevation=math.degrees(math.atan2(h,-z))
                if elevation<177:
                    f=elevation/h if h>1e-7 else 0
                    shoulder=[f*y,f*x,math.degrees(math.remainder(2*math.atan2(q[3],q[0]),2*math.pi))]
        rec=self.recording
        guidance=self.guided.notice
        if not self.guided.token and self.mount.stage<3:
            if not all(live):
                guidance='Waiting for both IMU streams.'
            elif now-self.guided.last_status>=2_500_000_000:
                guidance='Waiting for the tracker calibration controls.'
            elif not self.fresh_gravity(now):
                guidance='Waiting for the chest unit to finish its startup calibration.'
            elif not guidance:
                guidance='Get in position, then press Calibrate on the chest unit.'
        return {'live':live,'chest_raw':bool(self.last_chest_raw and now-self.last_chest_raw<1_000_000_000),
                'tracker_state':self.tracker_state,'battery':self.voltage,'magnetic':self.phone.mag_active,
                'stage':self.mount.stage,'prompt':Mounting.prompts[self.mount.stage] if self.mount.stage<3 else 'Calibration ready',
                'calibrating':bool(self.guided.token),'guidance':guidance,
                'body':body,'shoulder':shoulder,'tracker':self.peer[0],'laptop_ip':self.laptop_ip,
                'recording':rec.folder.name if rec else None,'elapsed':(now-rec.origin)*1e-9 if rec else None,
                'counts':rec.counts.copy() if rec else None,'recent':self.recent,'error':self.issue}

    def command(self, action, now):
        if action=='reset':
            if self.recording:
                raise ValueError('Stop the take before recalibrating.')
            self.clear_alignment()
        elif action=='start':
            if self.recording:
                raise ValueError('A take is already recording.')
            if not all(self.live(now)) or self.mount.stage!=3:
                raise ValueError('Connect both streams and complete the three calibration poses.')
            if not self.last_chest_raw or now-self.last_chest_raw>1_000_000_000:
                raise ValueError('Chest raw data is missing. Use the current TSC Tracker firmware.')
            cal={'neutral':self.mount.neutral,'sensor_to_body':self.mount.frames,'tracker':self.peer[0]}
            self.recording=Recording(self.root,now,cal)
            self.issue=''
            return {'take':self.recording.folder.name}
        elif action in ('mark','stop'):
            if not self.recording:
                raise ValueError('Start recording first.')
            if action=='mark':
                return self.recording.mark(now)
            self.stop(now)
        return {}

    def stop(self, now):
        rec,self.recording=self.recording,None
        if rec:
            self.recent=str(rec.folder)
            rec.finish(now)

    def run(self, selector, chest):
        last_hello=0
        last_arm=None
        while not self.done.is_set():
            now=time.monotonic_ns()
            try:
                with self.lock:
                    arm=self.can_arm(now)
                refresh=now-last_hello>=1_000_000_000
                if refresh:
                    chest.sendto(b'TSC_BLOCK_HELLO',self.peer)
                    last_hello=now
                if refresh or arm!=last_arm:
                    chest.sendto(b'TSC_CAL,ARM' if arm else b'TSC_CAL,LOCK',self.peer)
                    last_arm=arm
                for key,_ in selector.select(.05):
                    # Drain fairly while retaining each packet's own receipt timestamp.
                    for _ in range(64):
                        try:
                            data,source=key.fileobj.recvfrom(8192)
                        except (BlockingIOError, ConnectionResetError):
                            break
                        if key.data=='chest' and source!=self.peer:
                            continue
                        try:
                            t=time.monotonic_ns()
                            with self.lock:
                                callback=self.tracker_packet if key.data=='chest' else self.phone_packet
                                callback(data.decode('ascii').strip(),t)
                        except (ValueError,UnicodeError,OverflowError):
                            continue
                with self.lock:
                    now=time.monotonic_ns()
                    response=self.guided.reply(now,self.mount,self.histories,self.fresh_gravity(now))
                    if self.recording and now-self.recording.last_flush>=500_000_000:
                        self.recording.flush()
                        self.recording.last_flush=now
                if response:
                    chest.sendto(response,self.peer)
            except OSError as exc:
                with self.lock:
                    self.issue=str(exc)
                self.done.wait(.25)


def make_handler(receiver):
    files={'/':('dashboard.html','text/html; charset=utf-8'),'/rig.js':('rig.js','text/javascript'),
           '/mannequin.rig':('assets/mannequin.rig','application/octet-stream')}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self,body,kind,status=200):
            self.send_response(status)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):
                pass

        def reply(self,data,status=200):
            self.send(json.dumps(data).encode(),'application/json',status)

        def do_GET(self):
            if self.path=='/state':
                with receiver.lock:
                    state=receiver.snapshot(time.monotonic_ns())
                self.reply(state)
            elif self.path in files:
                filename,kind=files[self.path]
                self.send((HERE/filename).read_bytes(),kind)
            else:
                self.send_error(404)

        def do_POST(self):
            port=self.server.server_port
            if self.headers.get('Origin') not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}'):
                self.send_error(403)
                return
            action=self.path[1:]
            if action not in ('reset','start','mark','stop'):
                self.send_error(404)
                return
            try:
                with receiver.lock:
                    data=receiver.command(action,time.monotonic_ns())
                self.reply(data)
            except (ValueError,OSError) as exc:
                self.reply({'error':str(exc)},409)

    return Handler


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tracker',help='Tracker IPv4 address shown in Arduino Serial Monitor')
    parser.add_argument('--output',type=Path,default=HERE/'takes')
    parser.add_argument('--port',type=int,default=8766,help='Local browser dashboard port')
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    saved=HERE.parent/'processing/TSC_Block_Stable/tracker-ip.txt'
    tracker=args.tracker or (saved.read_text(encoding='utf-8-sig').strip() if saved.is_file() else None)
    if not tracker:
        tracker=input('Enter the tracker IPv4 address [192.168.4.1]: ').strip() or '192.168.4.1'
    try:
        receiver=Receiver(tracker,args.output)
        with selectors.DefaultSelector() as selector, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as chest, \
             socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as phone:
            chest.bind(('0.0.0.0',0))
            try:
                phone.bind(('0.0.0.0',5057))
            except OSError as exc:
                raise ValueError('UDP 5057 is busy. Close Processing or the previous phone receiver.') from exc
            for label,sock in (('chest',chest),('phone',phone)):
                sock.setblocking(False)
                selector.register(sock,selectors.EVENT_READ,label)
            with ThreadingHTTPServer(('127.0.0.1',args.port),make_handler(receiver)) as server:
                worker=threading.Thread(target=receiver.run,args=(selector,chest),daemon=True)
                worker.start()
                url=f'http://127.0.0.1:{server.server_port}'
                print(f'Open {url} | Tracker {tracker} | HyperIMU UDP 5057 | Saving to {receiver.root}',flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    receiver.done.set()
                    worker.join(2)
                    with receiver.lock:
                        receiver.stop(time.monotonic_ns())
    except (OSError,ValueError) as exc:
        parser.exit(1,f'{exc}\n')


if __name__=='__main__':
    main()
