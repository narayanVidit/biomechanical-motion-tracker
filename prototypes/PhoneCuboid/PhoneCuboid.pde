import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.channels.DatagramChannel;
import java.nio.charset.StandardCharsets;
import java.io.IOException;

final int PORT = 5057;
DatagramChannel udp;
ByteBuffer buffer = ByteBuffer.allocate(2048);
Quaternion pose = new Quaternion(1,0,0,0), neutral = pose;
long lastSample;
int packets;
int packetWidth, accelColumn, gyroColumn, magColumn;
int matchingSamples, candidateOrder=-1;
boolean orderLocked;
PVector bias=new PVector();
String orderLabel="";
float referenceStrength, referenceBearing;
String headingStatus = "Waiting for samples";
String problem = "";

void setup() {
  size(840, 600, P3D);
  surface.setTitle("Phone IMU cuboid");
  try {
    udp = java.nio.channels.spi.SelectorProvider.provider().openDatagramChannel();
    udp.configureBlocking(false);
    udp.bind(new InetSocketAddress(PORT));
  } catch (IOException e) {
    problem = "Cannot listen on UDP 5057: " + e.getMessage();
    udp = null;
  }
}

void draw() {
  try {
    for (int i=0; udp != null && i<64; i++) {
      buffer.clear();
      if (udp.receive(buffer)==null) break;
      buffer.flip();
      sample(StandardCharsets.US_ASCII.decode(buffer).toString());
    }
  } catch (IOException e) { problem = e.getMessage(); }
  background(23,32,42);
  pushMatrix();
  translate(width/2,height/2+20,0);
  scale(1,-1,1);
  rotateX(-0.98);
  Quaternion rel = neutral.inverse().times(pose);
  float axisLength = sqrt(rel.x*rel.x + rel.y*rel.y + rel.z*rel.z);
  if (axisLength > 0.00001) rotate(2*atan2(axisLength,rel.w),rel.x/axisLength,rel.y/axisLength,rel.z/axisLength);
  lights();
  stroke(100,200,198);
  fill(32,142,146);
  box(170,300,25);
  translate(0,113,13);
  noStroke();
  fill(255,193,64);
  triangle(-16,-12,16,-12,0,14);
  popMatrix();
  noLights();
  fill(242);
  textSize(18);
  String state = packets==0 ? "Waiting for HyperIMU" : System.nanoTime()-lastSample>750000000L ? "Stream paused" : "Phone connected";
  text(problem.isEmpty() ? state+"   |   UDP 5057   |   "+packets+" samples" : problem,20,32);
  text(headingStatus,20,57);
  text("R   Center pose       O   Recheck sensors       "+orderLabel,20,height-22);
}

void sample(String line) {
  String[] fields=split(trim(line),',');
  if (fields.length!=6 && fields.length!=9) return;
  float[] v=new float[fields.length];
  for (int i=0;i<v.length;i++) {
    v[i]=PApplet.parseFloat(fields[i]);
    if (!Float.isFinite(v[i])) return;
  }
  if (packetWidth!=fields.length) {
    resetSensors();
    packetWidth=fields.length;
  }
  if (!orderLocked && !identifySensors(v)) return;
  PVector rate=new PVector(v[gyroColumn],v[gyroColumn+1],v[gyroColumn+2]);
  rate.sub(bias);
  PVector gravity=new PVector(v[accelColumn],v[accelColumn+1],v[accelColumn+2]);
  float g=gravity.mag();
  boolean stable=g>7.8 && g<11.8;
  long now=System.nanoTime();
  float dt=packets==0 ? 0 : (now-lastSample)*1e-9f;
  if (packets==0) {
    if (!stable) return;
    float roll=atan2(gravity.y,gravity.z);
    float pitch=atan2(-gravity.x,sqrt(sq(gravity.y)+sq(gravity.z)));
    pose=new Quaternion(cos(pitch/2),0,sin(pitch/2),0).times(new Quaternion(cos(roll/2),sin(roll/2),0,0));
    neutral=pose;
  } else {
    if (dt>0 && dt<0.5) {
      if (stable) {
        Quaternion up=pose.inverse().times(new Quaternion(0,0,0,1)).times(pose);
        rate.add(gravity.div(g).cross(new PVector(up.x,up.y,up.z)).mult(2.0));
      }
      float speed=rate.mag();
      if (speed>0.000001) {
        float half=speed*dt/2, k=sin(half)/speed;
        pose=pose.times(new Quaternion(cos(half),rate.x*k,rate.y*k,rate.z*k)).unit();
      }
    }
  }
  if (fields.length==9) {
    int m=magColumn;
    correctHeading(v[m],v[m+1],v[m+2],dt,stable);
  } else headingStatus="Gyro yaw only (6 values)";
  lastSample=now;
  packets++;
}

void correctHeading(float mx,float my,float mz,float dt,boolean stable) {
  float strength=sqrt(mx*mx+my*my+mz*mz);
  headingStatus="Magnetic correction paused";
  if (!Float.isFinite(strength) || strength<15 || strength>90) return;
  Quaternion field=pose.times(new Quaternion(0,mx,my,mz)).times(pose.inverse());
  if (sq(field.x)+sq(field.y)<sq(0.12*strength)) return;
  float bearing=atan2(field.y,field.x);
  if (referenceStrength==0) {
    if (!stable) return;
    referenceStrength=strength;
    referenceBearing=bearing;
  }
  if (abs(strength-referenceStrength)>0.25*referenceStrength) return;
  headingStatus="Magnetic yaw active";
  if (dt<=0 || dt>=0.5) return;
  float error=referenceBearing-bearing;
  float half=0.5*atan2(sin(error),cos(error))*(1-exp(-dt/1.5));
  // Left multiplication applies the correction about world vertical.
  pose=new Quaternion(cos(half),0,0,sin(half)).times(pose).unit();
}

void keyPressed() {
  if (key=='r' || key=='R') neutral=pose;
  if (key=='o' || key=='O') resetSensors();
}

void resetSensors() {
  orderLocked=false;
  matchingSamples=0;
  candidateOrder=-1;
  packets=0;
  referenceStrength=0;
  bias.set(0,0,0);
  orderLabel="";
  pose=new Quaternion(1,0,0,0);
  neutral=pose;
  headingStatus="Hold the phone still to identify sensors";
}

boolean identifySensors(float[] v) {
  int accel=-1, gyro=-1, mag=-1;
  for (int i=0;i<v.length;i+=3) {
    float n=sqrt(sq(v[i])+sq(v[i+1])+sq(v[i+2]));
    if (n<0.08) gyro=i;
    else if (n>8.8 && n<10.8) accel=i;
    else if (n>=15 && n<=90) mag=i;
  }
  boolean identified=gyro>=0 && accel>=0 && (v.length==6 || mag>=0);
  int order=identified ? accel*10+gyro : -1;
  if (!identified || order!=candidateOrder) {
    matchingSamples=0;
    bias.set(0,0,0);
    candidateOrder=order;
  }
  headingStatus="Receiving data - hold phone still to identify sensors";
  if (!identified) return false;
  bias.add(v[gyro],v[gyro+1],v[gyro+2]);
  if (++matchingSamples<8) return false;
  bias.div(matchingSamples);
  accelColumn=accel;
  gyroColumn=gyro;
  magColumn=mag;
  orderLocked=true;
  String[] names=new String[v.length/3];
  names[accel/3]="Accel";
  names[gyro/3]="Gyro";
  if (mag>=0) names[mag/3]="Mag";
  orderLabel=join(names," / ");
  return true;
}

class Quaternion {
  final float w,x,y,z;
  Quaternion(float w,float x,float y,float z) { this.w=w; this.x=x; this.y=y; this.z=z; }
  Quaternion inverse() { return new Quaternion(w,-x,-y,-z); }
  Quaternion unit() {
    float n=sqrt(w*w+x*x+y*y+z*z);
    return new Quaternion(w/n,x/n,y/n,z/n);
  }
  Quaternion times(Quaternion b) {
    return new Quaternion(w*b.w-x*b.x-y*b.y-z*b.z, w*b.x+x*b.w+y*b.z-z*b.y,
      w*b.y-x*b.z+y*b.w+z*b.x, w*b.z+x*b.y-y*b.x+z*b.w);
  }
}
