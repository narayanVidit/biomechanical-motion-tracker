import bpy
from pathlib import Path
D=Path(__file__).resolve().parent
target=str(D/'Tracker_Assembly.blend')
bpy.ops.wm.open_mainfile(filepath=target)
s=bpy.context.scene;r=s.render
ed=s.sequence_editor_create()
track=ed.strips.new_sound('Assembly   /   original sound design',str(D/'mix.wav'),1,1)
track.show_waveform=True
bpy.ops.file.pack_all()
assert track.sound.packed_file
r.image_settings.media_type='VIDEO';r.image_settings.file_format='FFMPEG'
ff=r.ffmpeg;ff.format='MPEG4';ff.codec='H264';ff.constant_rate_factor='HIGH'
if hasattr(ff,'custom_constant_rate_factor'):
 ff.constant_rate_factor='CUSTOM';ff.custom_constant_rate_factor=15
ff.ffmpeg_preset='GOOD';ff.audio_codec='AAC';ff.audio_bitrate=256
r.filepath='//renders/Assembly_';r.use_sequencer=True
s.frame_set(1)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=target)
bpy.ops.wm.open_mainfile(filepath=target)
s=bpy.context.scene
assert len(s.objects)>460 and len(s.timeline_markers)==5
assert bpy.data.sounds[0].packed_file
print('Embedded audio',bpy.data.sounds[0].packed_file.size,flush=True)
for i in [1,51,53,76,77,93,120]:
 s.frame_set(i)
 print(i,s.camera.location[:],s.objects['Faceplate'].location.z,flush=True)
