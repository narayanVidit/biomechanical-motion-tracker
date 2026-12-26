from pathlib import Path
folder=Path(__file__).resolve().parent
for module in ['stage','hardware','electronics','motion']:
 exec(compile((folder/(module+'.py')).read_text(encoding='utf-8'),module,'exec'))
if 'test' in args:
 r.resolution_percentage=30;s.eevee.taa_render_samples=5
 for fr in [1,15,27,38,51,53,64,70,76,77,82,85,88,92,93,106,120]:
  s.frame_set(fr);preview('p%03d'%fr);print('frame',fr,flush=True)
else:
 exec(compile((folder/'render.py').read_text(encoding='utf-8'),'render','exec'))
