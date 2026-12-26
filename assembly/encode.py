from pathlib import Path
import bpy
D=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;r=s.render;r.fps=24;r.fps_base=1.
s.view_settings.view_transform='Standard'
r.resolution_x=1920;r.resolution_y=1080;r.resolution_percentage=100
seq=s.sequence_editor_create()
d=D/'frames'
import time,shutil
for _ in range(140):
 if (D/'wide'/'unit_0076.png').is_file():break
 time.sleep(2)
time.sleep(2)
for i in range(53,77):
 source=D/'wide'/('unit_%04d.png'%i)
 assert source.stat().st_size>10000
 shutil.copyfile(source,d/source.name)
assert all((d/('unit_%04d.png'%j)).is_file() for j in range(1,121))
v=seq.strips.new_image('Product',str(d/'unit_0001.png'),1,1)
for i in range(2,121):v.elements.append('unit_%04d.png'%i)
a=seq.strips.new_sound('Assembly',str(D/'mix.wav'),2,1)
s.frame_start=1;s.frame_end=120
r.image_settings.media_type='VIDEO';r.image_settings.file_format='FFMPEG'
ff=r.ffmpeg;ff.format='MPEG4';ff.codec='H264';ff.constant_rate_factor='HIGH'
if hasattr(ff,'custom_constant_rate_factor'):
 ff.constant_rate_factor='CUSTOM';ff.custom_constant_rate_factor=15
ff.ffmpeg_preset='GOOD';ff.audio_codec='AAC';ff.audio_bitrate=256
r.filepath=str(D/'Tracker_Assembly.mp4')
bpy.ops.render.render(animation=True)
