"""Create the synchronized camera overlay, sensor graphs and Blender motion data."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request

HERE=Path(__file__).resolve().parent
MODEL_URL='https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task'


def model_file(path):
    if not path.is_file():
        path.parent.mkdir(parents=True,exist_ok=True)
        print('Downloading the MediaPipe Full pose model...',flush=True)
        temporary=path.with_suffix('.download')
        with urllib.request.urlopen(MODEL_URL,timeout=45) as source, temporary.open('wb') as target:
            shutil.copyfileobj(source,target)
        temporary.replace(path)
    return str(path)


def find_blender():
    executable=shutil.which('blender')
    if executable:
        return Path(executable)
    folder=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation'
    candidates=sorted(folder.glob('Blender */blender.exe'),reverse=True)
    return candidates[0] if candidates else None


def video_frames(path,fps,start,end,rotation):
    """Sample a constant-rate editing timeline from the original presentation timestamps."""
    capture=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG)
    try:
        if not capture.isOpened():
            raise ValueError('Cannot open the camera video. Use an MP4 or MOV from the camera.')
        capture.set(cv2.CAP_PROP_ORIENTATION_AUTO,1 if rotation is None else 0)
        rate=capture.get(cv2.CAP_PROP_FPS) or fps
        origin=None
        source_index=0
        tick=0
        previous=None
        previous_time=None
        while True:
            valid,frame=capture.read()
            if not valid:
                break
            absolute=capture.get(cv2.CAP_PROP_POS_MSEC)*.001
            if origin is None:
                origin=absolute
            t=absolute-origin
            if not math.isfinite(t) or (previous_time is not None and t<=previous_time):
                t=source_index/rate if previous_time is None else previous_time+1/rate
            source_index+=1
            if previous is not None:
                cutoff=(previous_time+t)*.5
                while start+tick/fps<cutoff:
                    at=start+tick/fps
                    if end is not None and at>=end:
                        return
                    yield at,previous
                    tick+=1
            previous,previous_time=rotate_image(frame,rotation),t
        if previous is not None:
            while start+tick/fps<previous_time+0.5/rate:
                at=start+tick/fps
                if end is not None and at>=end:
                    break
                yield at,previous
                tick+=1
    finally:
        capture.release()


def rotate_image(image,turn):
    if turn==90:
        return cv2.rotate(image,cv2.ROTATE_90_COUNTERCLOCKWISE)
    if turn==180:
        return cv2.rotate(image,cv2.ROTATE_180)
    if turn==270:
        return cv2.rotate(image,cv2.ROTATE_90_CLOCKWISE)
    return image


class Mp4:
    def __init__(self,path,width,height,fps):
        self.writer=cv2.VideoWriter(str(path),cv2.CAP_FFMPEG,cv2.VideoWriter_fourcc(*'mp4v'),fps,(width,height))
        if not self.writer.isOpened():
            raise RuntimeError(f'Could not create the MP4 clip: {path}')

    def write(self,image):
        self.writer.write(image)

    def close(self):
        self.writer.release()


EDGES=((7,0),(8,0),(11,12),(11,13),(13,15),(15,19),(12,14),(14,16),(16,20),
       (11,23),(12,24),(23,24),(23,25),(25,27),(27,29),(29,31),(27,31),
       (24,26),(26,28),(28,30),(30,32),(28,32))
CHARTS=(('Chest · acceleration','m/s2','chest',0,10.),('Chest · gyroscope','rad/s','chest',1,1.),
        ('Phone · acceleration','m/s2','phone',0,10.),('Phone · gyroscope','rad/s','phone',1,1.),
        ('Phone · magnetometer','uT','phone',2,25.))
AXIS=((225,210,93),(97,185,246),(244,160,193))


def overlay(image,points,t):
    result=image.copy()
    if points:
        height,width=image.shape[:2]
        xy=[(round(p.x*width),round(p.y*height)) for p in points]
        for a,b in EDGES:
            if min(points[a].visibility,points[b].visibility)>=.45:
                cv2.line(result,xy[a],xy[b],(14,29,39),5,cv2.LINE_AA)
                cv2.line(result,xy[a],xy[b],(203,232,113),2,cv2.LINE_AA)
        for i in sorted({i for edge in EDGES for i in edge}):
            if points[i].visibility>=.45:
                cv2.circle(result,xy[i],4,(240,244,224),-1,cv2.LINE_AA)
    badge=f'Camera pose   {t:06.2f} s' if points else f'Pose unavailable   {t:06.2f} s'
    cv2.rectangle(result,(16,16),(300,53),(18,26,38),-1)
    text(result,badge,27,41,.59)
    return result


def text(image,label,x,y,scale=.5,color=(225,234,241)):
    cv2.putText(image,label,(x,y),cv2.FONT_HERSHEY_SIMPLEX,scale,color,1,cv2.LINE_AA)


class Graphs:
    def __init__(self,sensors,window,time_label='Video time'):
        self.sensors=sensors
        self.window=window
        self.time_label=time_label
        self.layout=np.full((720,1280,3),(28,21,15),dtype=np.uint8)
        text(self.layout,'TSC | IMU playback',30,39,.92)
        for i,letter in enumerate('XYZ'):
            text(self.layout,letter,1110+49*i,37,.65,AXIS[i])
        self.plots=[]
        for i,(label,unit,sensor,group,minimum) in enumerate(CHARTS):
            x,y=30+630*(i%2),67+212*(i//2)
            cv2.rectangle(self.layout,(x,y),(x+590,y+195),(47,34,23),-1)
            text(self.layout,label.replace(' · ',' / '),x+14,y+25,.62)
            text(self.layout,unit,x+490,y+25,.53,(194,181,164))
            t,data,_=sensors[sensor]
            values=data[:,group*3:group*3+3]
            finite=np.abs(values[np.isfinite(values)])
            limit=max(minimum,math.ceil(float(np.max(finite))/minimum)*minimum) if finite.size else minimum
            left,right=x+62,x+574
            top,bottom=y+46,y+164
            for tick in range(5):
                xx=round(left+(right-left)*tick/4)
                cv2.line(self.layout,(xx,top),(xx,bottom),(77,57,41),1)
            for tick in (0,1,2):
                yy=round(top+(bottom-top)*tick/2)
                cv2.line(self.layout,(left,yy),(right,yy),(98,75,54) if tick==1 else (77,57,41),1)
                text(self.layout,f'{limit*(1-tick):g}',x+9,yy+4,.42,(185,172,155))
            text(self.layout,f'-{window:g} s',left,bottom+20,.44,(194,181,164))
            text(self.layout,'Now',right-29,bottom+20,.44,(194,181,164))
            self.plots.append((left,right,top,bottom,t,values,limit))

    def frame(self,video_time,imu_time):
        image=self.layout.copy()
        cv2.rectangle(image,(660,491),(1250,686),(47,34,23),-1)
        text(image,self.time_label,681,535,.66)
        text(image,f'{video_time:08.3f} s',681,578,1.08,(232,238,217))
        text(image,f'IMU recording time  {imu_time:.3f} s',681,625,.63,(194,181,164))
        for left,right,top,bottom,t,values,limit in self.plots:
            lo,hi=np.searchsorted(t,[imu_time-self.window,imu_time],side='right')
            times=t[lo:hi]
            series=values[lo:hi]
            if not np.isfinite(series).any():
                text(image,'No samples in this window',left+12,(top+bottom)//2+5,.58,(194,181,164))
                continue
            xx=np.rint(right+(times-imu_time)*(right-left)/self.window).astype('int32')
            for axis in range(3):
                good=np.flatnonzero(np.isfinite(series[:,axis]))
                runs=np.split(good,np.flatnonzero((np.diff(good)>1)|(np.diff(times[good])>.25))+1)
                for run in runs:
                    if not run.size:
                        continue
                    yy=np.rint(top+(1-series[run,axis]/limit)*(bottom-top)/2).astype('int32')
                    coords=np.column_stack((xx[run],yy))
                    if len(run)>1:
                        cv2.polylines(image,[coords],False,AXIS[axis],2,cv2.LINE_AA)
                    else:
                        cv2.circle(image,tuple(coords[0]),2,AXIS[axis],-1)
        return image


def pose_stream(args,output):
    import mediapipe as mp

    probe_start=min(args.start,max(0,args.neutral-.25))
    # Keep the requested trim start on the output frame grid even when we
    # decode an earlier upright frame solely to align the camera axes.
    probe_steps=min(math.ceil((args.start-probe_start)*args.fps),math.floor(args.start*args.fps))
    probe_start=args.start-probe_steps/args.fps
    probe_end=None if args.end is None else max(args.end,args.neutral+.25)
    pose_tool=mp.tasks.vision
    options=pose_tool.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=model_file(args.model)),
                                             running_mode=pose_tool.RunningMode.VIDEO,num_poses=1)
    poses=[]
    neutral=[]
    writer=None
    last_ms=-1
    try:
        with pose_tool.PoseLandmarker.create_from_options(options) as model:
            for t,image in video_frames(args.video,args.fps,probe_start,probe_end,args.rotate):
                # Keep inference bounded while preserving the original orientation and aspect ratio.
                if max(image.shape[:2])>1920:
                    scale=1920/max(image.shape[:2])
                    image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
                image=image[:image.shape[0]//2*2,:image.shape[1]//2*2]
                rgb=cv2.cvtColor(image,cv2.COLOR_BGR2RGB)
                ms=max(last_ms+1,round(t*1000))
                last_ms=ms
                result=model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),ms)
                world=None
                if result.pose_world_landmarks:
                    world=np.array([[p.x,p.z,-p.y,p.visibility or 0] for p in result.pose_world_landmarks[0]])
                if world is not None and abs(t-args.neutral)<=.23 and torso(world) is not None:
                    neutral.append((abs(t-args.neutral), world))
                if t+1e-7<args.start or (args.end is not None and t>=args.end):
                    continue
                if writer is None:
                    writer=Mp4(output/'pose_overlay.mp4',image.shape[1],image.shape[0],args.fps)
                writer.write(overlay(image,result.pose_landmarks[0] if result.pose_landmarks else None,t))
                poses.append((t,world))
                if len(poses)%180==0:
                    print(f'Estimated pose through {t:.1f} s',flush=True)
    finally:
        if writer:
            writer.close()
    if not poses:
        raise ValueError('No video frames in the requested range.')
    if not neutral:
        raise ValueError('No usable full-body pose near --neutral. Choose a clearer upright frame.')
    return poses,min(neutral,key=lambda item:item[0])[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--imu-only',action='store_true',help='Build a treadmill gait from the IMUs, without camera input')
    parser.add_argument('--video',type=Path)
    parser.add_argument('--take',required=True,type=Path,help='The directory containing the IMU CSV files')
    parser.add_argument('--sync',default=[],action='append',metavar='VIDEO_SECONDS=EVENT')
    parser.add_argument('--neutral',type=float,help='Video time of an upright, arms-down frame')
    parser.add_argument('--output',required=True,type=Path,help='New directory for the editing files')
    parser.add_argument('--model',type=Path,default=HERE/'models/pose_landmarker_full.task')
    parser.add_argument('--blender',type=Path,help='Override the Blender executable used to build motion.blend')
    parser.add_argument('--fps',type=int,default=30,choices=(24,25,30,50,60))
    parser.add_argument('--rotate',type=int,choices=(0,90,180,270),help='Counter-clockwise override in degrees')
    parser.add_argument('--start',type=float,default=0.,help='Trim start in timeline seconds')
    parser.add_argument('--end',type=float,help='Trim end in timeline seconds')
    parser.add_argument('--chest-weight',type=float,default=.60,help='IMU contribution to torso tilt, 0 to 1')
    parser.add_argument('--arm-weight',type=float,default=.65,help='IMU contribution to right upper arm, 0 to 1')
    parser.add_argument('--graph-window',type=float,default=4.)
    args=parser.parse_args()
    if not args.imu_only and (args.video is None or args.neutral is None or not args.sync):
        parser.error('Camera processing requires --video, --sync and --neutral. For treadmill IMUs use --imu-only.')
    if args.imu_only and (args.video is not None or args.neutral is not None or args.rotate is not None):
        parser.error('--imu-only uses the recorded alignment. Omit --video, --neutral and --rotate.')
    numbers=[args.start,args.graph_window,args.chest_weight,args.arm_weight]
    if (not all(math.isfinite(x) for x in numbers) or args.start<0 or args.graph_window<=0 or
        (args.neutral is not None and (not math.isfinite(args.neutral) or args.neutral<0)) or
        (args.end is not None and (not math.isfinite(args.end) or args.end<=args.start)) or
        not all(0<=w<=1 for w in (args.chest_weight,args.arm_weight))):
        parser.error('Check the time range, positive graph window, and weights from 0 to 1.')
    try:
        return process(args)
    except (ValueError,OSError,RuntimeError) as exc:
        parser.exit(1,f'{exc}\n')


def process(args):
    clock,sensors=read_session(args.take,args.sync)
    if not args.imu_only and not args.video.is_file():
        raise ValueError(f'Video not found: {args.video}')
    bones=json.loads((HERE/'assets/rig_map.json').read_text(encoding='utf-8'))['bones']
    if args.imu_only:
        frames,metadata=process_imu(args,clock,sensors,bones)
        args.output.mkdir(parents=True,exist_ok=False)
    else:
        args.output.mkdir(parents=True,exist_ok=False)
        frames,metadata=process_camera(args,clock,sensors,bones)
    metadata.update(schema=1,fps=args.fps,video_start_s=frames[0]['video_s'],sync=clock,
                    chest_imu_frames=sum(frame['chest_imu'] for frame in frames),
                    arm_imu_frames=sum(frame['arm_imu'] for frame in frames),
                    video_pose_frames=sum(frame['video_pose'] for frame in frames))
    motion=args.output/'motion.json'
    motion.write_text(json.dumps({'metadata':metadata,'frames':frames},separators=(',',':'),allow_nan=False),encoding='utf-8')
    (args.output/'timing.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print(f"{len(frames)} frames | Camera pose {metadata['video_pose_frames']} | "
          f"Chest IMU {metadata['chest_imu_frames']} | Arm IMU {metadata['arm_imu_frames']}",flush=True)
    if args.imu_only:
        export_blender(args,motion)
    graphs=Graphs(sensors,args.graph_window,'Video time' if args.sync else 'Take time')
    graph_writer=Mp4(args.output/'imu_graphs.mp4',1280,720,args.fps)
    try:
        for frame in frames:
            graph_writer.write(graphs.frame(frame['video_s'],frame['imu_s']))
    finally:
        graph_writer.close()
    if not args.imu_only:
        export_blender(args,motion)
    print(f'Editing files are in {args.output.resolve()}',flush=True)


def process_camera(args,clock,sensors,bones):
    poses,neutral=pose_stream(args,args.output)
    fusion=Fusion(bones,neutral,args.chest_weight,args.arm_weight)
    frames=[]
    for t,points in poses:
        imu_time=clock['offset_s']+clock['scale']*t
        chest,_=sensors['chest'][2].get(imu_time)
        arm,magnetic=sensors['phone'][2].get(imu_time)
        frames.append({'video_s':t,'imu_s':imu_time,'video_pose':points is not None,
                       'chest_imu':chest is not None and args.chest_weight>0,
                       'arm_imu':chest is not None and arm is not None and args.arm_weight>0,
                       'phone_mag_yaw':magnetic,'bones':fusion.solve(points,chest,arm,t)})
    if not any(frame['chest_imu'] or frame['arm_imu'] for frame in frames) and (args.chest_weight or args.arm_weight):
        print('No calibrated IMU frames overlapped the clip. Check the sync times and CSVs.',flush=True)
    return frames,{'root':'fixed pelvis for treadmill','chest_weight':args.chest_weight,'arm_weight':args.arm_weight}


def process_imu(args,clock,sensors,bones):
    from imu_run import running_poses

    if args.output.exists():
        raise ValueError(f'Choose a new output directory. Already exists: {args.output}')
    offset,scale=clock['offset_s'],clock['scale']
    first_sample=(max(sensor[0][0] for sensor in sensors.values())-offset)/scale
    start=max(args.start,first_sample)
    if args.sync and 0<=first_sample-args.start<=.075:
        # Keep the frame grid of an existing edit across a sub-frame sensor offset.
        start=args.start
    end=(min(sensor[0][-1] for sensor in sensors.values())-offset)/scale
    if args.end is not None:
        end=min(end,args.end)
    if end-start<4:
        raise ValueError('The selected timeline needs four seconds of overlapping IMU data.')
    # Include the earlier recording when estimating cadence for a trimmed clip.
    history=min(start,max(first_sample,0.))
    lead=math.floor((start-history)*args.fps)
    grid=start+np.arange(-lead,math.ceil((end-start)*args.fps-1e-9))/args.fps
    times=offset+scale*grid
    print('Reconstructing treadmill gait from chest and phone IMUs...',flush=True)
    frames=[dict(frame,video_s=float(t),imu_s=float(imu_time),video_pose=False)
            for i,(t,imu_time,frame) in enumerate(zip(grid,times,running_poses(sensors,times,args.fps,bones)))
            if i>=lead]
    pace=np.array([frame['gait_jog'] for frame in frames])
    room=np.convolve(pace,np.ones(args.fps*4)/(args.fps*4),mode='same')
    preview=int(np.argmax(room))+1 if room.max()>.35 else 1
    markers={}
    active=[i+1 for i,frame in enumerate(frames) if frame['gait_activity']>.65]
    if active:
        markers['Treadmill motion']=active[0]
    if preview>1:
        markers['Jog preview']=preview
    return frames,{'source':'imu_only','root':'stationary treadmill with modeled pelvis movement',
                   'inferred_gait':True,'preview_frame':preview,'markers':markers}


def export_blender(args,motion):
    blender=args.blender or find_blender()
    if blender:
        subprocess.run([str(blender.resolve()),'--background','--factory-startup','--python-exit-code','2',
                        '--python',str(HERE/'blender_import.py'),'--',str(motion.resolve()),
                        str((args.output/'motion.blend').resolve())],check=True)
    else:
        print('Blender was not found. Use blender_import.py with motion.json as shown in README.md.',flush=True)


if __name__=='__main__':
    import sys
    if '-h' not in sys.argv and '--help' not in sys.argv:
        try:
            import cv2
            import numpy as np
            from fusion import Fusion, read_session, torso
        except ImportError as exc:
            sys.exit(f'{exc}. Use Python 3.13 and install requirements.txt first.')
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f'Blender exited with code {exc.returncode}. The motion JSON and clips are available for retry.')
