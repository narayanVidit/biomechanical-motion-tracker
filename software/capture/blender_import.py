"""Build a baked, skinned TSC mannequin in Blender from motion.json."""
from array import array
import json
import math
from pathlib import Path
import struct
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE=Path(__file__).resolve().parent


def mesh_data(path):
    packed=path.read_bytes()
    magic,count,nindices,height,*reference=struct.unpack_from('>4sII10f',packed)
    if magic!=b'TSC1' or len(packed)!=52+84*count+4*nindices:
        raise ValueError('Invalid mannequin asset.')
    trunk,socket=reference[3:6],reference[6:9]
    weight_offset=52+72*count
    colors_offset=52+80*count
    vertices=[]
    colors=[]
    for i in range(count):
        base=struct.unpack_from('>9f',packed,52+36*i)
        a,b=struct.unpack_from('>2f',packed,weight_offset+8*i)
        xyz=[base[j]+base[3+j]+base[6+j]+a*trunk[j]+b*socket[j] for j in range(3)]
        vertices.append(xyz)
        colors.append(struct.unpack_from('>I',packed,colors_offset+4*i)[0])
    indices=struct.unpack_from(f'>{nindices}I',packed,52+84*count)
    return vertices,colors,list(zip(indices[::3],indices[1::3],indices[2::3]))


def make_rig(mapping):
    skeleton=bpy.data.armatures.new('TSC full body')
    rig=bpy.data.objects.new('TSC full-body rig',skeleton)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for b in mapping['bones']:
        bone=skeleton.edit_bones.new(b['name'])
        bone.head, bone.tail=b['head'],b['tail']
        if b['parent']:
            bone.parent=skeleton.edit_bones[b['parent']]
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.show_in_front=True
    vertices,colors,faces=mesh_data(HERE/'assets/mannequin.rig')
    model=bpy.data.meshes.new('TSC gray shells')
    model.from_pydata(vertices,[],faces)
    model.update()
    avatar=bpy.data.objects.new('TSC gray mannequin',model)
    bpy.context.collection.objects.link(avatar)
    materials={}
    for ink in sorted(set(colors)):
        rgb=[((ink>>shift)&255)/255 for shift in (16,8,0)]
        dark=max(rgb)<.28
        material=bpy.data.materials.new('Charcoal joints' if dark else ('Gray trim' if max(rgb)<.62 else 'Satin gray shells'))
        linear=[value/12.92 if value<=.04045 else ((value+.055)/1.055)**2.4 for value in rgb]
        material.diffuse_color=(*linear,1)
        material.use_nodes=True
        shader=material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value=(*linear,1)
        shader.inputs['Metallic'].default_value=.15 if dark else .33
        shader.inputs['Roughness'].default_value=.38 if dark else .29
        materials[ink]=len(model.materials)
        model.materials.append(material)
    for polygon,face in zip(model.polygons,faces):
        polygon.material_index=materials[colors[face[0]]]
        polygon.use_smooth=True
    groups={b['name']:avatar.vertex_groups.new(name=b['name']) for b in mapping['bones']}
    for part in mapping['mesh_parts']:
        start=part['start']
        groups[part['bone']].add(list(range(start,start+part['count'])),1.0,'REPLACE')
    modifier=avatar.modifiers.new('TSC motion rig','ARMATURE')
    modifier.object=rig
    avatar.parent=rig
    return rig,avatar


def apply_motion(rig, motion):
    rest={bone.name:bone.matrix_local.copy() for bone in rig.data.bones}
    paths={}
    for bone in rig.pose.bones:
        bone.rotation_mode='QUATERNION'
        paths[bone.name]=[(bone.path_from_id(prop),axis,array('f'))
                          for prop,width in [('location',3),('rotation_quaternion',4)]
                          for axis in range(width)]
    previous={}
    for index,frame in enumerate(motion['frames'],1):
        matrices={}
        for name,entry in frame['bones'].items():
            bone=rig.pose.bones[name]
            desired=Matrix.Translation(Vector(entry[:3])) @ Quaternion(entry[3:]).to_matrix().to_4x4() @ rest[name].to_3x3().to_4x4()
            matrices[name]=desired
            parent=bone.parent
            if parent:
                local=bone.bone.convert_local_to_pose(desired,rest[name],parent_matrix=matrices[parent.name],
                                                      parent_matrix_local=rest[parent.name],invert=True)
            else:
                local=bone.bone.convert_local_to_pose(desired,rest[name],invert=True)
            position,rotation,_=local.decompose()
            if name in previous and rotation.dot(previous[name])<0:
                rotation.negate()
            previous[name]=rotation.copy()
            for (_,_,points),value in zip(paths[name],(*position,*rotation)):
                points.extend((index,value))
    action=bpy.data.actions.new('TSC recorded full-body motion')
    slot=action.slots.new(id_type='OBJECT',name=rig.name)
    layer=action.layers.new('Motion')
    strip=layer.strips.new(type='KEYFRAME')
    bag=strip.channelbag(slot,ensure=True)
    for name,channels in paths.items():
        for path,axis,points in channels:
            curve=bag.fcurves.new(path,index=axis,group_name=name)
            curve.keyframe_points.add(len(points)//2)
            curve.keyframe_points.foreach_set('co',points)
            for key in curve.keyframe_points:
                key.interpolation='LINEAR'
            curve.update()
    animation=rig.animation_data_create()
    animation.action=action
    animation.action_slot=slot


def aim_at(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()


def stage_ring(scene):
    name='TSC floor ring'
    ring=scene.objects.get(name)
    if ring is None:
        curve=bpy.data.curves.new(name,'CURVE')
        curve.dimensions='3D'
        spline=curve.splines.new('POLY')
        count=128
        spline.points.add(count-1)
        for i,point in enumerate(spline.points):
            angle=math.tau*i/count
            point.co=(.62*math.cos(angle),.62*math.sin(angle),.008,1)
        spline.use_cyclic_u=True
        curve.bevel_depth=.0035
        curve.bevel_resolution=4
        ring=bpy.data.objects.new(name,curve)
        scene.collection.objects.link(ring)
    material=bpy.data.materials.get('TSC cool-white ring')
    if material is None:
        material=bpy.data.materials.new('TSC cool-white ring')
    color=(.38,.63,.9,1)
    material.diffuse_color=color
    material.use_nodes=True
    nodes=material.node_tree.nodes
    nodes.clear()
    emission=nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value=color
    emission.inputs['Strength'].default_value=1.35
    output=nodes.new('ShaderNodeOutputMaterial')
    material.node_tree.links.new(emission.outputs['Emission'],output.inputs['Surface'])
    ring.data.materials.clear()
    ring.data.materials.append(material)


def frame_scene(scene,side_view=False):
    camera=scene.camera
    if camera is None:
        camera=bpy.data.objects.new('Editing camera',bpy.data.cameras.new('Editing camera'))
        scene.collection.objects.link(camera)
    camera.location=(4.25,2.55,1.99) if side_view else (3.05,4.25,1.99)
    aim_at(camera,(0,0,.91))
    camera.data.type='ORTHO'
    camera.data.ortho_scale=2.34
    scene.camera=camera
    lights=(('Key',(2.25,3.05,3.40),630,2.8,(1.0,.96,.92)),
            ('Fill',(-2.60,1.85,1.82),165,3.1,(.82,.88,1.0)),
            ('Rim',(.15,-2.60,2.65),490,2.1,(.62,.79,1.0)))
    for name,position,energy,size,color in lights:
        lamp=scene.objects.get(name)
        if lamp is None:
            lamp=bpy.data.objects.new(name,bpy.data.lights.new(name,'AREA'))
            scene.collection.objects.link(lamp)
        lamp.location=position
        aim_at(lamp,(0,0,.96))
        lamp.data.energy=energy
        lamp.data.size=size
        lamp.data.color=color
    stage_ring(scene)
    world=bpy.data.worlds.get('TSC pure black') or bpy.data.worlds.new('TSC pure black')
    world.use_nodes=True
    world.node_tree.nodes.clear()
    background=world.node_tree.nodes.new('ShaderNodeBackground')
    background.inputs['Color'].default_value=(0,0,0,1)
    output=world.node_tree.nodes.new('ShaderNodeOutputWorld')
    world.node_tree.links.new(background.outputs['Background'],output.inputs['Surface'])
    scene.world=world
    scene.render.engine='BLENDER_EEVEE'
    scene.render.resolution_x=1080
    scene.render.resolution_y=1080
    scene.render.resolution_percentage=100
    scene.render.film_transparent=False
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.filepath='//avatar_frames/frame_'
    for screen in bpy.data.screens:
        for window in screen.areas:
            if window.type=='VIEW_3D':
                window.spaces.active.region_3d.view_perspective='CAMERA'
                window.spaces.active.overlay.show_overlays=False
                shading=window.spaces.active.shading
                shading.type='SOLID'
                shading.color_type='MATERIAL'
                shading.background_type='VIEWPORT'
                shading.background_color=(0,0,0)


def main():
    if '--' not in sys.argv or len(sys.argv[sys.argv.index('--')+1:])!=2:
        raise ValueError('Pass motion.json and output.blend after --.')
    source,target=map(Path,sys.argv[sys.argv.index('--')+1:])
    motion=json.loads(source.read_text(encoding='utf-8-sig'))
    metadata=motion['metadata']
    if not motion['frames'] or metadata['schema']!=1:
        raise ValueError('Invalid or empty TSC motion capture.')
    mapping=json.loads((HERE/'assets/rig_map.json').read_text(encoding='utf-8'))
    for obj in tuple(bpy.context.scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    rig,_=make_rig(mapping)
    apply_motion(rig,motion)
    scene=bpy.context.scene
    scene.render.fps=metadata['fps']
    scene.render.fps_base=1
    scene.frame_start,scene.frame_end=1,len(motion['frames'])
    scene['Video start seconds']=metadata['video_start_s']
    scene['TSC camera and IMU sync']=json.dumps(metadata['sync'])
    imu_only=metadata.get('source')=='imu_only'
    if imu_only:
        rig.animation_data.action.name='TSC IMU treadmill motion'
        scene['TSC motion source']='Chest and right upper-arm IMUs with inferred treadmill gait'
        for name,frame in metadata.get('markers',{}).items():
            scene.timeline_markers.new(name,frame=frame)
    frame_scene(scene,side_view=imu_only)
    scene.frame_set(metadata.get('preview_frame',1))
    target.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(target.resolve()))


if __name__=='__main__':
    main()
