import bpy,bmesh,sys,math,random,os
from pathlib import Path
from mathutils import Vector,Matrix,Quaternion
from math import sin,cos,pi,radians as rad
D=Path(__file__).resolve().parent
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
random.seed(8)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;r=s.render
r.engine='BLENDER_EEVEE';r.resolution_x=1920;r.resolution_y=1080;r.resolution_percentage=100
s.frame_start=1;s.frame_end=120;r.fps=24;r.fps_base=1
s.unit_settings.system='METRIC';s.unit_settings.scale_length=.001
s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast'
s.eevee.taa_render_samples=12;s.eevee.shadow_ray_count=3;s.eevee.shadow_step_count=6
s.eevee.use_fast_gi=True;s.eevee.fast_gi_method='AMBIENT_OCCLUSION_ONLY'
s.eevee.fast_gi_distance=9;s.eevee.fast_gi_thickness_near=1.4
s.eevee.fast_gi_ray_count=3;s.eevee.fast_gi_step_count=9;s.eevee.fast_gi_quality=.5
s.world=bpy.data.worlds.new('Soft studio return');s.world.color=(.165,.184,.23)
def col(label):
 c=bpy.data.collections.new(label);s.collection.children.link(c);return c
stage=col('00   /   Studio')
case=col('01   /   Enclosure  •  148 mm')
power=col('02   /   Power')
circuits=col('03   /   Electronics')
cables=col('04   /   Wiring')
fasteners=col('05   /   Fasteners')
current=stage
def rgb(c):return tuple(((int(c[j:j+2],16)/255+.055)/1.055)**2.4 for j in (0,2,4))
def material(n,c,metal=0,rough=.36):
 m=bpy.data.materials.new(n);m.diffuse_color=(*rgb(c),1);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=m.diffuse_color;p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
 return m
pla=material('Porcelain white   /   satin PLA','E3E6E8',.065,.32)
chrome=material('Machine finish   /   stainless','D9DFE6',.91,.21)
brass=material('Brass   /   heat-set insert','EAAF51',.83,.26)
gold=material('ENIG contacts','FCC364',.83,.22)
silver=material('RF shield   /   brushed nickel','B4BCC3',.83,.31)
tin=material('Solder','BFC5CC',.8,.26)
graphite=material('Graphite','181C24',.16,.34)
rubber=material('Soft black polymer','12141C',.04,.48)
ink=material('Silkscreen','F1F5F8',.03,.45)
pcb=material('Carbon solder mask','14232A',.28,.31)
copper=material('Copper pads','CA7744',.64,.25)
fr4=material('Phenolic perfboard','8E3D22',.18,.34)
blue=material('Cobalt PCB','13519D',.26,.31)
rose=material('18650   /   heather wrap','DB83C1',.16,.29)
red=material('Power leads','B91B2A',.06,.29)
azure=material('SDA   /   blue','167CC8',.05,.33)
orange=material('Signal   /   tangerine','DC6025',.05,.3)
violet=material('SCL   /   violet','653ACA',.12,.32)
lens=material('Diffused ruby lens','D4CCD1',.1,.17)
def link(name,data=None,parent=None,loc=(0,0,0),mat=None):
 o=bpy.data.objects.new(name,data);current.objects.link(o);o.parent=parent;o.location=loc
 if mat:o.data.materials.append(mat)
 if data is None:o.empty_display_size=4
 return o
def geom(n,vs,fs,m,p=None,at=(0,0,0)):
 data=bpy.data.meshes.new(n);data.from_pydata(vs,[],fs);data.update();return link(n,data,p,at,m)
def soften(o,b=0,ang=.5,weighted=False):
 if b:
  mod=o.modifiers.new('Light-catching edge','BEVEL');mod.width=b;mod.segments=3 if b>.13 else 2;mod.limit_method='ANGLE';mod.angle_limit=ang;mod.harden_normals=True
 if weighted:o.modifiers.new('Face normals','WEIGHTED_NORMAL').keep_sharp=True
 return o
def box(n,at,dims,m,p=None,b=.12):
 x,y,z=[v/2 for v in dims];v=[(i*x,j*y,k*z) for k in (-1,1) for j in (-1,1) for i in (-1,1)]
 o=geom(n,v,[(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)],m,p,at)
 return soften(o,min(b,min(dims)*.4))
def lathe(n,at,profile,m,p=None,num=48):
 vs=[];fs=[];rings=[]
 for radius,z in profile:
  if radius==0:rings.append([len(vs)]*num);vs.append((0,0,z))
  else:
   rings.append(list(range(len(vs),len(vs)+num)))
   vs.extend([(radius*cos(2*pi*i/num),radius*sin(2*pi*i/num),z) for i in range(num)])
 for lo,hi in zip(rings,rings[1:]):
  for i in range(num):
   j=(i+1)%num;f=tuple(dict.fromkeys((lo[i],lo[j],hi[j],hi[i])))
   if len(f)>2:fs.append(f)
 o=geom(n,vs,fs,m,p,at)
 for f in o.data.polygons:f.use_smooth=True
 return o
def cyl(n,at,r,h,m,p=None,b=.08,N=36,axis='z'):
 a=min(h*.3,r*.4,b);z=h/2
 o=lathe(n,at,[(0,-z),(r-a,-z),(r-a*.28,-z+a*.28),(r,-z+a),(r,z-a),(r-a*.28,z-a*.28),(r-a,z),(0,z)],m,p,N)
 if axis=='x':o.rotation_euler.y=pi/2
 if axis=='y':o.rotation_euler.x=-pi/2
 return o
def ring(n,at,ext,inner,h,m,p=None,N=40):
 z=h/2;a=min(.085,z*.45,(ext-inner)*.35)
 return lathe(n,at,[(inner,-z),(ext-a,-z),(ext,-z+a),(ext,z-a),(ext-a,z),(inner+a,z),(inner,z-a),(inner,-z)],m,p,N)
def wire(n,pts,w,m,parent,kind='BEZIER'):
 c=bpy.data.curves.new(n,'CURVE');c.dimensions='3D';c.resolution_u=12;c.bevel_depth=w;c.bevel_resolution=3;c.use_fill_caps=True
 k=c.splines.new(kind)
 if kind=='BEZIER':
  k.bezier_points.add(len(pts)-1)
  for a,v in zip(k.bezier_points,pts):
   a.co=v;a.handle_left_type='AUTO';a.handle_right_type='AUTO'
 else:
  k.points.add(len(pts)-1)
  for a,v in zip(k.points,pts):a.co=(*v,1)
 return link(n,c,parent,(0,0,0),m)
def mark(n,txt,at,size,m,p,rot=0):
 c=bpy.data.curves.new(n,'FONT');c.body=txt;c.align_x='CENTER';c.align_y='CENTER';c.size=size;c.resolution_u=4;c.offset=.008
 o=link(n,c,p,at,m);o.rotation_euler.z=rot;return o
def stl(name,mat,parent):
 bpy.ops.wm.stl_import(filepath=str(D.parent/'hardware'/'print'/'chest'/('Chest_'+name+'_148mm.stl')),use_scene_unit=False)
 o=bpy.context.object
 for c in list(o.users_collection):c.objects.unlink(o)
 case.objects.link(o);o.name='148 mm  /  '+name+'  [STL]';o.parent=parent;o.data.materials.append(mat)
 bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.remove_doubles(bm,verts=bm.verts[:],dist=.0005)
 bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
 for f in bm.faces:f.smooth=True
 for e in bm.edges:e.smooth=e.calc_face_angle(0)<.47
 bm.to_mesh(o.data);bm.free();o.data.update()
 return soften(o,.16,.52,True)
current=case
base=link('Chassis');lid=link('Faceplate')
stl('Base',pla,base);stl('Lid',pla,lid)
holes=[(-48.7,46.),(48.7,46.),(-58.,13.5),(58.,13.5),(-18.,-46.3),(18.,-46.3)]
for x,y in holes:
 ring('Heat set / M3',(x,y,43.95),2.11,1.45,4.85,brass,base)
 ring('Insert lip',(x,y,46.22),2.45,1.5,.33,brass,base)
led=lathe('5 mm LED',(0,0,59.38),[(0,-8),(2.48,-8),(2.48,-.6),(2.43,-.1),(2.24,.36),(1.85,.79),(1.24,1.08),(.64,1.21),(0,1.25)],lens,lid,64)
ring('LED collar',(0,0,52.4),3.25,2.47,.83,graphite,lid)
lednode=lens.node_tree.nodes.get('Principled BSDF');lednode.inputs['Emission Color'].default_value=(1,.012,.004,1)
for fr,val in [(1,0),(101,0),(105,16),(111,5),(120,6)]:
 inp=lednode.inputs['Emission Strength'];inp.default_value=val;inp.keyframe_insert(data_path='default_value',frame=fr)
def light(n,pt,to,w,h,energy,color):
 l=bpy.data.lights.new(n,'AREA');l.shape='RECTANGLE';l.size=w;l.size_y=h;l.energy=energy;l.color=color;l.use_shadow=True
 o=link(n,l,None,pt);o.rotation_euler=(Vector(to)-o.location).to_track_quat('-Z','Y').to_euler()
 return o
current=stage
light('01 / Long softbox',(-130,-100,250),(0,0,34),210,100,648000,(1,.94,.86))
light('02 / Blue edge',(125,160,125),(0,0,34),165,28,570000,(.50,.71,1.0))
light('03 / Vertical strip',(220,-75,84),(0,0,40),34,155,186000,(.78,.89,1.0))
light('04 / Rear strip',(-180,75,40),(0,0,23),45,170,270000,(.61,.76,1.))
pt=bpy.data.lights.new('Status light','POINT');pt.color=(1,.015,.008);pt.shadow_soft_size=2.35
link('Light spill',pt,lid,(0,0,62.9))
for fr,v in [(1,0),(101,0),(105,1320),(111,455),(120,520)]:pt.energy=v;pt.keyframe_insert(data_path='energy',frame=fr)
camera=link('Product camera',bpy.data.cameras.new('Macro lens'))
s.camera=camera;camera.data.clip_start=1;camera.data.clip_end=2400;camera.data.lens=64
back=material('Graphite seamless','101526')
nt=back.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputMaterial');em=nt.nodes.new('ShaderNodeEmission');tex=nt.nodes.new('ShaderNodeTexCoord');dist=nt.nodes.new('ShaderNodeVectorMath');dist.operation='DISTANCE';dist.inputs[1].default_value=(.37,.74,0)
cr=nt.nodes.new('ShaderNodeValToRGB');cr.color_ramp.elements[0].color=(.044,.071,.112,1);cr.color_ramp.elements[1].color=(.0006,.001,.0024,1);cr.color_ramp.elements[1].position=.73
a=cr.color_ramp.elements.new(.43);a.color=(.009,.014,.026,1)
nt.links.new(tex.outputs['Window'],dist.inputs[0]);nt.links.new(dist.outputs['Value'],cr.inputs['Fac']);nt.links.new(cr.outputs[0],em.inputs[0]);nt.links.new(em.outputs[0],out.inputs[0])
geom('Infinite backdrop',[(-1100,-1100,0),(1100,-1100,0),(1100,1100,0),(-1100,1100,0)],[(0,1,2,3)],back,camera,(0,0,-1450))
def camera_at(target,az,elev,roll,width):
 a,h=rad(az),rad(elev);v=Vector((cos(h)*sin(a),-cos(h)*cos(a),sin(h)))
 camera.location=Vector(target)+v*width*camera.data.lens/36
 camera.rotation_mode='QUATERNION';camera.rotation_quaternion=v.to_track_quat('Z','Y')@Quaternion((0,0,1),rad(roll))
def preview(tag):
 r.image_settings.media_type='IMAGE';r.image_settings.file_format='PNG';r.filepath=str(D/(tag+'.png'))
 bpy.ops.render.render(write_still=True)
if 'shell' in args:
 r.resolution_percentage=52;s.eevee.taa_render_samples=8
 s.frame_set(120);camera_at((0,0,29),22,53,2,276);preview('closed')
 lid.location.z=2400;s.frame_set(3);camera_at((0,0,22),0,80,0,268);preview('opened')
