HumanoidAvatar humanoid;

class HumanoidAvatar {
  final float height;
  final PVector center, torsoJoint, shoulderJoint;
  final float[] bindPositions, bindNormals, weights, positions, normals;
  final int[] faces, vertexColors;
  final int vertexCount;

  HumanoidAvatar(byte[] data) {
    ByteBuffer rig=ByteBuffer.wrap(data);
    if(rig.remaining()<52 || rig.getInt()!=0x54534331) throw new IllegalArgumentException("Invalid humanoid data header.");
    vertexCount=rig.getInt();
    int indexCount=rig.getInt();
    if(vertexCount<=0 || indexCount<=0 || indexCount%3!=0 || data.length!=52L+84L*vertexCount+4L*indexCount) {
      throw new IllegalArgumentException("Invalid humanoid mesh size.");
    }
    height=rig.getFloat();
    if(!Float.isFinite(height) || height<=0) throw new IllegalArgumentException("Invalid humanoid height.");
    center=readRigPoint(rig);
    torsoJoint=readRigPoint(rig);
    shoulderJoint=readRigPoint(rig);
    bindPositions=readRigValues(rig,vertexCount*9);
    bindNormals=readRigValues(rig,vertexCount*9);
    weights=readRigValues(rig,vertexCount*2);
    vertexColors=new int[vertexCount];
    for(int i=0;i<vertexCount;i++) vertexColors[i]=rig.getInt();
    faces=new int[indexCount];
    for(int i=0;i<indexCount;i++) {
      faces[i]=rig.getInt();
      if(faces[i]<0 || faces[i]>=vertexCount) throw new IllegalArgumentException("Invalid humanoid face index.");
    }
    positions=new float[3*vertexCount];
    normals=new float[3*vertexCount];
  }

  PVector shoulderInPose(Quaternion torsoPose) {
    return PVector.add(torsoJoint,torsoPose.rotateVector(PVector.sub(shoulderJoint,torsoJoint)));
  }

  void deform(ShoulderPose pose) {
    float[] torso=avatarRotation(pose.chest), arm=avatarRotation(pose.arm);
    PVector shoulderPosition=shoulderInPose(pose.chest);
    float[] trunk={torsoJoint.x,torsoJoint.y,torsoJoint.z};
    float[] socket={shoulderPosition.x,shoulderPosition.y,shoulderPosition.z};
    for(int i=0;i<vertexCount;i++) {
      int base=9*i, output=3*i;
      float torsoWeight=weights[2*i], armWeight=weights[2*i+1];
      // The bind mesh stores each joint group's weighted vertex contribution.
      for(int dim=0;dim<3;dim++) {
        positions[output+dim]=bindPositions[base+dim]
          + torsoWeight*trunk[dim] + rotatedComponent(torso,dim,bindPositions,base+3)
          + armWeight*socket[dim] + rotatedComponent(arm,dim,bindPositions,base+6);
        normals[output+dim]=bindNormals[base+dim]
          + rotatedComponent(torso,dim,bindNormals,base+3)
          + rotatedComponent(arm,dim,bindNormals,base+6);
      }
      float length=sqrt(sq(normals[output])+sq(normals[output+1])+sq(normals[output+2]));
      if(length>0.00001f) {
        normals[output]/=length;
        normals[output+1]/=length;
        normals[output+2]/=length;
      }
    }
  }
}

PVector readRigPoint(ByteBuffer rig) {
  return new PVector(rig.getFloat(),rig.getFloat(),rig.getFloat());
}

float[] readRigValues(ByteBuffer rig,int count) {
  float[] values=new float[count];
  for(int i=0;i<count;i++) values[i]=rig.getFloat();
  return values;
}

float[] avatarRotation(Quaternion q) {
  float w=q.w,x=q.x,y=q.y,z=q.z;
  return new float[]{
    1-2*(y*y+z*z), 2*(x*y-w*z),   2*(x*z+w*y),
    2*(x*y+w*z),   1-2*(x*x+z*z), 2*(y*z-w*x),
    2*(x*z-w*y),   2*(y*z+w*x),   1-2*(x*x+y*y)};
}

float rotatedComponent(float[] rotation,int row,float[] vector,int at) {
  int entry=row*3;
  return rotation[entry]*vector[at] + rotation[entry+1]*vector[at+1] + rotation[entry+2]*vector[at+2];
}

void loadHumanoidAvatar() {
  try {
    byte[] packed=loadBytes("avatar/humanoid.rig");
    if(packed!=null) humanoid=new HumanoidAvatar(packed);
  } catch(RuntimeException error) {
    println("Humanoid avatar: "+error.getMessage());
  }
}

void drawHumanoidAvatar(ShoulderPose pose) {
  if(humanoid==null) return;
  humanoid.deform(pose);
  pushStyle();
  pushMatrix();
  translate(347,477);
  rotateX(skeletonPitch);
  rotateY(skeletonYaw);
  scale(521/humanoid.height);
  // Anatomical X points right, Y points forward, and Z points up.
  rotateX(HALF_PI);
  PVector center=humanoid.center;
  translate(-center.x,-center.y,-center.z);

  ambientLight(106,110,115);
  lightSpecular(202,205,211);
  directionalLight(168,169,173,0.34f,-0.72f,-0.60f);
  lightSpecular(95,99,106);
  directionalLight(72,77,85,-0.8f,0.18f,-0.45f);
  noStroke();
  specular(86,87,90);
  shininess(25);
  int material=humanoid.vertexColors[humanoid.faces[0]];
  fill(material);
  beginShape(TRIANGLES);
  for(int index : humanoid.faces) {
    int vertexOffset=3*index;
    int vertexColor=humanoid.vertexColors[index];
    if(vertexColor!=material) {
      material=vertexColor;
      fill(material);
    }
    normal(humanoid.normals[vertexOffset],humanoid.normals[vertexOffset+1],humanoid.normals[vertexOffset+2]);
    vertex(humanoid.positions[vertexOffset],humanoid.positions[vertexOffset+1],humanoid.positions[vertexOffset+2]);
  }
  endShape();
  noLights();
  popMatrix();
  popStyle();
}
