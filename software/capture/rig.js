// Draw the original TSC gray mannequin with its two sensor-driven segments.
async function createRig(canvas) {
  const gl=canvas.getContext('webgl2',{antialias:true});
  if(!gl)throw Error('WebGL 2 is unavailable. Try Edge or Chrome with hardware acceleration.');
  const response=await fetch('/mannequin.rig');
  if(!response.ok)throw Error('Mannequin asset failed to load.');
  const rig=new DataView(await response.arrayBuffer());
  if(rig.getUint32(0)!==0x54534331)throw Error('Invalid TSC mannequin asset.');
  const count=rig.getUint32(4),numIndices=rig.getUint32(8),height=rig.getFloat32(12);
  const center=[0,1,2].map(i=>rig.getFloat32(16+i*4));
  const trunk=[0,1,2].map(i=>rig.getFloat32(28+i*4));
  const socket=[0,1,2].map(i=>rig.getFloat32(40+i*4));
  const mesh=new Float32Array(count*10);
  const indices=new Uint32Array(numIndices);
  for(let i=0;i<count;i++) {
    const wt=rig.getFloat32(52+72*count+i*8),wa=rig.getFloat32(56+72*count+i*8);
    const material=rig.getUint32(52+80*count+i*4);
    const role=wa>.5?2:wt>.5?1:0;
    for(let j=0;j<3;j++) {
      mesh[i*10+j]=rig.getFloat32(52+(i*9+role*3+j)*4);
      mesh[i*10+3+j]=rig.getFloat32(52+36*count+(i*9+role*3+j)*4);
      mesh[i*10+6+j]=(material>>>(16-j*8)&255)/255;
    }
    mesh[i*10+9]=role;
  }
  for(let i=0;i<numIndices;i++)indices[i]=rig.getUint32(52+84*count+i*4);
  function shader(kind, source) {
    const program=gl.createShader(kind);
    gl.shaderSource(program,source);
    gl.compileShader(program);
    if(!gl.getShaderParameter(program,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(program));
    return program;
  }
  const program=gl.createProgram();
  gl.attachShader(program,shader(gl.VERTEX_SHADER,`#version 300 es
    layout(location=0) in vec3 vertex;
    layout(location=1) in vec3 normal;
    layout(location=2) in vec3 color;
    layout(location=3) in float role;
    uniform vec4 chest, arm;
    uniform vec3 trunk, socket, center;
    uniform vec4 camera;
    out vec3 shade, viewNormal;
    vec3 turn(vec4 q, vec3 v) { vec3 t=2.0*cross(q.yzw,v);return v+q.x*t+cross(q.yzw,t); }
    vec3 orbit(vec3 p) {
      float y=dot(p.xy,vec2(sin(camera.x),cos(camera.x)));
      float x=dot(p.xy,vec2(cos(camera.x),-sin(camera.x)));
      return vec3(x,p.z*cos(camera.y)+y*sin(camera.y),y*cos(camera.y)-p.z*sin(camera.y));
    }
    void main() {
      vec3 p=vertex,n=normal;
      if(role>1.5){p=trunk+turn(chest,socket-trunk)+turn(arm,p);n=turn(arm,n);}
      else if(role>0.5){p=trunk+turn(chest,p);n=turn(chest,n);}
      vec3 v=orbit(p-center);
      gl_Position=vec4(v.x*camera.z,v.y*camera.w,-v.z*.40,1.0);
      shade=color;viewNormal=orbit(n);
    }`));
  gl.attachShader(program,shader(gl.FRAGMENT_SHADER,`#version 300 es
    precision highp float;
    in vec3 shade, viewNormal;
    out vec4 pixel;
    void main(){
      vec3 n=normalize(viewNormal),key=normalize(vec3(-.42,.74,.64));
      vec3 halfVector=normalize(key+vec3(0,0,1));
      float diffuse=.46+.66*max(dot(key,n),0.0)+.23*max(dot(vec3(.8,.2,.55),n),0.0);
      float spec=.24*pow(max(dot(n,halfVector),0.0),25.0);
      pixel=vec4(shade*diffuse+spec,1.0);
    }`));
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const vao=gl.createVertexArray();gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,mesh,gl.STATIC_DRAW);
  for(let i=0;i<4;i++){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===3?1:3,gl.FLOAT,false,40,i*12);}
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(.082,.129,.176,1);
  for(const [name,value] of Object.entries({trunk,socket,center}))gl.uniform3fv(gl.getUniformLocation(program,name),value);
  const set4=Object.fromEntries(['chest','arm','camera'].map(name=>[name,gl.getUniformLocation(program,name)]));
  let yaw=.58, tilt=-.14, drag=null, rotations=null;
  function draw(pose) {
    rotations=pose;
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);
    if(!w||!h)return;
    const wd=Math.round(w*dpr),hd=Math.round(h*dpr);
    if(canvas.width!==wd||canvas.height!==hd){canvas.width=wd;canvas.height=hd;}
    gl.viewport(0,0,wd,hd);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const fit=1.65/height*Math.min(1,w/h);
    gl.uniform4f(set4.camera,yaw,tilt,fit*h/w,fit);
    gl.uniform4fv(set4.chest,pose?.[0]||[1,0,0,0]);
    gl.uniform4fv(set4.arm,pose?.[1]||[1,0,0,0]);
    gl.drawElements(gl.TRIANGLES,numIndices,gl.UNSIGNED_INT,0);
  }
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(drag){yaw+=(e.clientX-drag[0])*.012;tilt=Math.max(-.8,Math.min(.8,tilt+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];draw(rotations);}};
  canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
  new ResizeObserver(()=>draw(rotations)).observe(canvas);
  return draw;
}
