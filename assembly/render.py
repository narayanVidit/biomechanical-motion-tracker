s.eevee.taa_render_samples=12
r.image_settings.media_type='IMAGE';r.image_settings.file_format='PNG';r.image_settings.color_mode='RGB';r.image_settings.compression=14
r.filepath='//frames/unit_'
if (D/'mix.wav').exists():
 ed=s.sequence_editor_create();track=ed.strips.new_sound('Assembly   /   original sound design',str(D/'mix.wav'),1,1)
 bpy.ops.file.pack_all()
 r.use_sequencer=False
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(D/'Tracker_Assembly.blend'))
if 'final' in args:
 (D/'frames').mkdir(exist_ok=True)
 r.filepath=str(D/'frames'/'unit_')
 r.use_overwrite=False
 bpy.ops.render.render(animation=True)
