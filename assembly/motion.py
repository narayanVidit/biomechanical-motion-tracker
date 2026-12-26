def smooth(v):
 t=max(0,min(1,v));return t*t*(3-2*t)
def fall(o,height,start,end,turn=0):
 orig=o.location.z
 for f in range(start,end+1):
  t=(f-start)/(end-start)
  a=(1-t*t)**2
  o.location.z=orig+height*a;o.keyframe_insert('location',frame=f)
  if turn:o.rotation_euler.z=turn*a;o.keyframe_insert('rotation_euler',frame=f)
fall(tray,41,3,20)
fall(cell,72,7,29)
fall(board,52,6,31)
fall(esp,92,13,41)
fall(boost,89,8,35)
fall(imu,104,11,38)
fall(charge,62,4,25)
for i,c in enumerate(leads):
 for f,k in [(34+i%4,0),(47+i%4,1)]:
  c.data.bevel_factor_end=k;c.data.keyframe_insert('bevel_factor_end',frame=f)
fall(lid,126,53,76)
lid.location.z=580;lid.keyframe_insert('location',frame=52)
for i,o in enumerate(screws):
 e=[95,96,97,98,99,93][i]
 for f in range(53,e+1):
  z=0
  if f<=76:z=31+126*(1-((f-53)/23)**2)**2
  else:
   t=(f-76)/(e-76)
   z=31*(1-smooth(t))**1.37
  o.location.z=52.64+z;o.keyframe_insert('location',frame=f)
  o.rotation_euler.z=rad(i*42+295*min(1,(e-f)/14)+110*z/31);o.keyframe_insert('rotation_euler',frame=f)
 o.location.z=680;o.keyframe_insert('location',frame=52)
for f in range(1,121):
 if f<=52:
  t=(f-1)/51;u=smooth(t)
  camera_at((0,5-6*u,91-67*u),46-52*t,37+33*u,31-38*t,199+112*u)
 elif f<=76:
  t=(f-53)/23;u=smooth(t)
  camera_at((0,0,92-65*u),-39+21*t,22+15*u,61-28*t,433-104*u)
 elif f<=92:
  t=(f-77)/15
  camera_at((18,-46.3,64-10*t),21-28*t,16+15*t,-21+10*t,57-15*t)
 else:
  t=(f-93)/27;u=1-(1-t)**2
  camera_at((0,-3,26),-32+29*u,46+19*u,-13+12*u,361-46*u)
 camera.keyframe_insert('location',frame=f);camera.keyframe_insert('rotation_quaternion',frame=f)
for name,f in [('01   /   Integration',1),('02   /   Seal',53),('03   /   Fasten',77),('04   /   Reveal',93),('Power',105)]:s.timeline_markers.new(name,frame=f)
s.frame_set(1)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  v=area.spaces.active;v.region_3d.view_perspective='CAMERA';v.overlay.show_overlays=False;v.clip_end=2500
  v.shading.color_type='MATERIAL'
bpy.ops.object.select_all(action='DESELECT')
print('Objects',len(s.objects),[len(o.children) for o in screws],flush=True)
