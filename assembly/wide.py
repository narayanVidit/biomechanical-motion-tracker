from pathlib import Path
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
D=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(D/'Tracker_Assembly.blend'))
s=bpy.context.scene;r=s.render;c=s.camera
def smooth(t):return t*t*(3-2*t)
measure=[]
for f in range(53,77):
 s.frame_set(f);t=(f-53)/23;u=smooth(t)
 target=Vector((0,0,92-65*u))
 c.location=target+(c.location-target)*(1.18-.11*u)+c.rotation_quaternion@Vector((0,9-7*u,0))
 c.keyframe_insert('location',frame=f)
 bpy.context.view_layer.update()
 ps=[]
 for o in list(bpy.data.collections.get('05   /   Fasteners').objects)+[o for o in s.objects if '[STL]' in o.name]:
  if o.type=='MESH':
   points=[v.co for v in o.data.vertices] if '[STL]' in o.name else [Vector(x) for x in o.bound_box]
   ps.extend(world_to_camera_view(s,c,o.matrix_world@point).y for point in points)
 measure.append((f,round(min(ps),3),round(max(ps),3)))
print('Bounds',measure,flush=True)
s.frame_set(1)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(D/'Tracker_Assembly.blend'))
(D/'wide').mkdir(exist_ok=True)
s.frame_start=53;s.frame_end=76;r.filepath=str(D/'wide'/'unit_')
r.image_settings.media_type='IMAGE';r.image_settings.file_format='PNG';r.image_settings.color_mode='RGB';r.image_settings.compression=14;r.use_sequencer=False
bpy.ops.render.render(animation=True)
