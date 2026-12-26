current=fasteners
screws=[]
for i,(x,y) in enumerate(holes):
 p=link('M3 x 12   /   %02d'%(i+1),None,None,(x,y,52.64));screws.append(p)
 if i:
  bpy.context.view_layer.update()
  for o in screws[0].children:
   dup=o.copy();dup.data=o.data;current.objects.link(dup);dup.parent=p
  continue
 o=lathe('Pan head',(0,0,0),[(0,0),(2.54,0),(2.76,.1),(2.84,.31),(2.84,1.12),(2.80,1.29),(2.68,1.46),(2.46,1.61),(2.12,1.73),(1.66,1.84),(1.13,1.92),(.6,1.97),(0,1.98)],chrome,p,64)
 # Actual cross recess with tapered drive walls
 poly=[(-.39,-1.84),(.39,-1.84),(.39,-.66),(.66,-.39),(1.84,-.39),(1.84,.39),(.66,.39),(.39,.66),(.39,1.84),(-.39,1.84),(-.39,.66),(-.66,.39),(-1.84,.39),(-1.84,-.39),(-.66,-.39),(-.39,-.66)]
 v=[(a*k,b*k,h) for k,h in [(.72,.69),(1.13,2.5)] for a,b in poly]
 n=len(poly);f=[tuple(range(n-1,-1,-1)),tuple(range(n,n*2))]+[(j,(j+1)%n,n+(j+1)%n,n+j) for j in range(n)]
 cutter=geom('tool',v,f,chrome,p)
 bpy.context.view_layer.objects.active=o;bo=o.modifiers.new('Drive','BOOLEAN');bo.operation='DIFFERENCE';bo.object=cutter
 bpy.ops.object.modifier_apply(modifier=bo.name);bpy.data.objects.remove(cutter,do_unlink=True)
 for face in o.data.polygons:
  if face.center.xy.length<1.88: face.use_smooth=False
 soften(o,.035,.53)
 geom('Recess shadow',[(a*.72,b*.72,.695) for a,b in poly],[tuple(range(n))],graphite,p)
 cyl('Core',(0,0,-5.94),1.19,11.9,chrome,p,.16,36)
 v=[];f=[]
 for j in range(24*23+1):
  a=2*pi*j/24;h=-11.76+j/48
  for rr,dz in [(1.17,-.21),(1.49,-.036),(1.49,.027),(1.17,.21)]:v.append((rr*cos(a),rr*sin(a),h+dz))
  if j:
   for k in range(3):
    b=j*4+k;f.append((b-4,b,b+1,b-3))
 th=geom('Helix • 0.5 pitch',v,f,chrome,p)
 for face in th.data.polygons:face.use_smooth=True
