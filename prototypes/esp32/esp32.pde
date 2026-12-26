import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.channels.DatagramChannel;
import java.nio.channels.spi.SelectorProvider;
import java.nio.charset.StandardCharsets;

DatagramChannel udp;
InetSocketAddress tracker = new InetSocketAddress("192.168.4.1", 4210);
ByteBuffer packet = ByteBuffer.allocate(256);
byte[] hello = "TSC_HELLO".getBytes(StandardCharsets.US_ASCII);
String networkError = "";

int lastHelloMs = -1000;
int lastPacketMs = -10000;

final float W = 235, D = 174, THICK = 14, R = 16, STEP = 1.0/180;
final float GRAVITY = 870;
PVector gravityEstimate = new PVector(0,0,1), measured = new PVector(), rate = new PVector();
boolean ready, validAccel, playing, practice;
float zeroPitch, zeroRoll, pitch, roll, lag, orbit = 0.34;
float heading, yaw;
int lastHeadingPacket = -1;
int lastFrame, hits, misses, best;
ArrayList<Orb> balls = new ArrayList<Orb>();
PVector side, down, front;
int[] paints = {#FC813F, #5ACBDD, #F4CC58};

void setup(){
  size(1060,700,P3D);
  smooth(4);
  surface.setTitle("Drop Court | MPU6050");
  frameRate(60);
  sphereDetail(30);
  textFont(createFont("SansSerif",18));
  basis();
  lastFrame=millis();
  try {
    udp = SelectorProvider.provider().openDatagramChannel();
    udp.configureBlocking(false);
    udp.bind(new InetSocketAddress(0));
    udp.connect(tracker);
  } catch (IOException error) {
    udp = null;
    networkError = "UDP setup error: " + error.getMessage();
  }
}

void receiveTrackerData() {
  if (udp == null) return;

  try {
    if (millis() - lastHelloMs >= 1000) {
      lastHelloMs = millis();
      udp.write(ByteBuffer.wrap(hello));
    }

    for (int i = 0; i < 32; i++) {
      packet.clear();
      if (udp.read(packet) <= 0) break;
      packet.flip();
      readSensor(StandardCharsets.US_ASCII.decode(packet).toString());
    }

    networkError = "";
  } catch (IOException error) {
    networkError = "Wi-Fi error: " + error.getMessage();
  }
}

void readSensor(String message) {
  String[] fields = split(trim(message), ',');
  if (fields.length != 7) return;

  float ax = PApplet.parseFloat(fields[1]);
  float ay = PApplet.parseFloat(fields[2]);
  float az = PApplet.parseFloat(fields[3]);
  float gx = PApplet.parseFloat(fields[4]);
  float gy = PApplet.parseFloat(fields[5]);
  float gz = PApplet.parseFloat(fields[6]);

  if (!Float.isFinite(ax) || !Float.isFinite(ay) || !Float.isFinite(az) ||
      !Float.isFinite(gx) || !Float.isFinite(gy) || !Float.isFinite(gz)) return;

  boolean reseed = millis()-lastPacketMs > 700 || !ready;
  lastPacketMs=millis();
  measured.set(ax,ay,az);
  float magnitude=measured.mag();
  validAccel=magnitude>0.78 && magnitude<1.22;
  if(validAccel){
    measured.div(magnitude);
    if(reseed){
      gravityEstimate.set(measured);
      if(!ready) centerPad();
      ready=true;
    }
  }
  rate.set(radians(gx),radians(gy),radians(gz));
  // Integrate between received samples only. A Wi-Fi outage carries no heading information.
  if (ready && !reseed && lastHeadingPacket >= 0) {
    float seconds = (lastPacketMs-lastHeadingPacket)*0.001;
    float horizontal = sq(gravityEstimate.y)+sq(gravityEstimate.z);
    if (seconds>0 && seconds<0.15 && horizontal>0.04) {
      float yawRate = (rate.y*gravityEstimate.y + rate.z*gravityEstimate.z)/horizontal;
      heading = wrapped(heading + yawRate*seconds);
    }
  }
  lastHeadingPacket = lastPacketMs;
}

float sensorRoll(){ return atan2(gravityEstimate.y,gravityEstimate.z); }
float sensorPitch(){ return atan2(-gravityEstimate.x, sqrt(sq(gravityEstimate.y)+sq(gravityEstimate.z))); }
void centerPad(){zeroPitch=sensorPitch();zeroRoll=sensorRoll(); heading=0; yaw=0; basis();}
float wrapped(float v){return atan2(sin(v),cos(v));}
PVector turnAboutVertical(PVector v){
  return new PVector(cos(yaw)*v.x + sin(yaw)*v.z, v.y, -sin(yaw)*v.x + cos(yaw)*v.z);
}
void basis(){
  // Columns of Ry(yaw) Rx(pitch) Rz(roll), shared by the renderer and collider.
  side=new PVector(cos(roll),cos(pitch)*sin(roll),sin(pitch)*sin(roll));
  down=new PVector(-sin(roll),cos(pitch)*cos(roll),sin(pitch)*cos(roll));
  front=new PVector(0,-sin(pitch),cos(pitch));
  side=turnAboutVertical(side); down=turnAboutVertical(down); front=turnAboutVertical(front);
}
void draw(){
  receiveTrackerData();
  int now=millis();
  float dt=constrain((now-lastFrame)*0.001,0,0.08);
  lastFrame=now;
  boolean live=ready && now-lastPacketMs<700;
  if(live){
    gravityEstimate.add(gravityEstimate.cross(rate).mult(dt)).normalize();
    if(validAccel) gravityEstimate.lerp(measured,1-exp(-3*dt)).normalize();
  }
  float px=practice ? map(mouseY,0,height,-0.52,0.52) : wrapped(sensorPitch()-zeroPitch);
  float rz=practice ? map(mouseX,0,width,-0.52,0.52) : wrapped(sensorRoll()-zeroRoll);
  if(live || practice){
    lag+=dt;
    while(lag>=STEP){
      float oldP=pitch, oldR=roll, oldYaw=yaw;
      float targetYaw = practice ? 0 : heading;
      yaw=wrapped(yaw+wrapped(targetYaw-yaw)*(1-exp(-19*STEP)));
      pitch=lerp(pitch,constrain(px,-0.62,0.62),1-exp(-19*STEP));
      roll=lerp(roll,constrain(rz,-0.62,0.62),1-exp(-19*STEP));
      basis();
      float wr=(roll-oldR)/STEP;
      PVector omega=new PVector((pitch-oldP)/STEP,-sin(pitch)*wr,cos(pitch)*wr);
      omega=turnAboutVertical(omega);
      omega.y+=wrapped(yaw-oldYaw)/STEP;
      if(playing) tick(omega);
      lag-=STEP;
    }
  } else lag=0;
  background(19,31,40);
  perspective(PI/3.2,width/(float)height,5,4000);
  camera(820*sin(orbit),-480,820*cos(orbit),0,-132,0,0,1,0);
  ambientLight(112,119,129);
  directionalLight(210,199,174,-0.45,0.8,-0.3);
  directionalLight(72,100,130,0.7,-0.2,0.8);
  scene();
  for(Orb b:balls) b.render();
  camera(); perspective(); noLights(); hint(DISABLE_DEPTH_TEST);
  fill(235,242,240); textAlign(LEFT,TOP); textSize(29); text("Drop Court",26,16);
  textSize(16); text("Bounces  "+hits+"     Best  "+best+"     Drops  "+misses+" / 5",27,57);
  textAlign(RIGHT,TOP); fill(163,224,201);
  text(practice?"Mouse practice":live?"MPU6050 connected":"Waiting for TSC-Tracker",width-26,23);
  textAlign(CENTER,BOTTOM); fill(242);
  String prompt=playing?"Keep the balls on the pad":misses>=5?"Round over   /   Space to restart":"Space to drop the first ball";
  if(!practice && !live) prompt=networkError.isEmpty()?"Connect to TSC-Tracker, or press M for mouse practice":networkError+"   /   M for practice";
  text(prompt,width/2,height-38);
  textSize(13);fill(175,195,205);text("R   Center sensor       M   Switch input       Drag horizontally   Orbit view",width/2,height-13);
  hint(ENABLE_DEPTH_TEST);
}
void block(float x,float y,float z,float w,float h,float d,int c){
  pushMatrix();translate(x,y,z);fill(c);box(w,h,d);popMatrix();
}
void scene(){
  noStroke();specular(55);shininess(15);
  block(0,224,0,2400,14,2400,#31404A);
  stroke(72,86,94);strokeWeight(1);
  for(int i=-900;i<=900;i+=90){
    line(i,216,-900,i,216,900);line(-900,216,i,900,216,i);
  }
  noStroke();block(0,203,0,156,25,120,#263239);
  block(0,108,0,41,175,41,#617781);
  pushMatrix();fill(82,97,105);sphere(32);popMatrix();
  pushMatrix();rotateY(yaw);rotateX(pitch);rotateZ(roll);
  block(0,0,0,W*2,THICK,D*2,#B7C6C7);
  block(0,-THICK/2+1,0,W*2-3,2,D*2-3,#226860);
  stroke(182,225,206);strokeWeight(2);noFill();
  float y=-THICK/2-0.4;
  beginShape();vertex(-W+12,y,-D+12);vertex(W-12,y,-D+12);vertex(W-12,y,D-12);vertex(-W+12,y,D-12);endShape(CLOSE);
  line(0,y,-D+12,0,y,D-12);line(-W+12,y,0,W-12,y,0);
  pushMatrix();translate(0,y,0);rotateX(HALF_PI);ellipse(0,0,86,86);popMatrix();
  // A front-edge marker makes turns visible even on a level pad.
  noStroke();fill(247,191,86);beginShape(TRIANGLES);
  vertex(-10,y-0.3,-D+29);vertex(10,y-0.3,-D+29);vertex(0,y-0.3,-D+13);endShape();
  // Vertical projection onto the tilted playing surface.
  for(Orb b:balls){
    float sy=(y-down.x*b.p.x-down.z*b.p.z)/down.y;
    PVector projected=new PVector(b.p.x,sy,b.p.z);
    float u=projected.dot(side),v=projected.dot(front);
    if(abs(u)<W-R && abs(v)<D-R && sy>b.p.y){
      pushMatrix();translate(u,y-0.5,v);rotateX(HALF_PI);noStroke();fill(9,31,31,100);
      float diameter=constrain(34-(sy-b.p.y)*0.045,10,34);
      ellipse(0,0,diameter,diameter);popMatrix();
    }
  }
  popMatrix();
}
class Orb{
  PVector p=new PVector(),v=new PVector(),spin=new PVector();
  float angle; int paint;
  Orb(int c){paint=c;drop();}
  void drop(){p.set(random(-W*.55,W*.55),-random(260,340),random(-D*.55,D*.55));v.set(0,0,0);spin.set(0,0,0);angle=0;}
  void render(){
    pushMatrix();translate(p.x,p.y,p.z);
    if(spin.magSq()>0.001){PVector axis=spin.copy().normalize();rotate(angle,axis.x,axis.y,axis.z);}
    noStroke();fill(paint);specular(125);shininess(28);sphere(R);
    noFill();stroke(77,55,44);strokeWeight(1.4);
    for(int k=0;k<2;k++){rotateY(HALF_PI);beginShape();
      for(int i=0;i<72;i++){float a=TWO_PI*i/72;vertex((R+.15)*cos(a),(R+.15)*sin(a),0);}endShape(CLOSE);}
    popMatrix();
  }
  void advance(PVector omega){
    v.y+=GRAVITY*STEP;p.add(PVector.mult(v,STEP));angle+=spin.mag()*STEP;
    float u=p.dot(side),h=p.dot(down),w=p.dot(front);
    PVector q=PVector.mult(side,constrain(u,-W,W));
    q.add(PVector.mult(down,constrain(h,-THICK/2,THICK/2)));
    q.add(PVector.mult(front,constrain(w,-D,D)));
    PVector n=PVector.sub(p,q);float dist=n.mag();
    if(dist>=R || dist<0.00001)return;
    n.div(dist);p.add(PVector.mult(n,R-dist));
    PVector rel=PVector.sub(v,omega.cross(q));float speed=rel.dot(n);
    if(speed>=0)return;
    PVector tangent=PVector.sub(rel,PVector.mult(n,speed));
    v.sub(PVector.mult(tangent,0.09));v.sub(PVector.mult(n,1.88*speed));
    spin.add(n.cross(tangent).mult(-0.09/R));spin.limit(30);
    if(n.dot(down)<-0.65 && speed < -65){hits++;best=max(best,hits);}
  }
}
void tick(PVector omega){
  for(Orb b:balls){
    b.advance(omega);
    if(b.p.y>214-R){
      misses++;
      if(misses>=5){playing=false;return;}
      b.drop();
    }
  }
  for(int i=0;i<balls.size();i++)for(int j=i+1;j<balls.size();j++){
    Orb a=balls.get(i),b=balls.get(j);PVector n=PVector.sub(b.p,a.p);float d=n.mag();
    if(d>=2*R || d<0.0001)continue;
    n.div(d);PVector shift=PVector.mult(n,(2*R-d)*0.5);
    a.p.sub(shift);b.p.add(shift);float approach=PVector.sub(b.v,a.v).dot(n);
    if(approach<0){PVector impulse=PVector.mult(n,-0.93*approach);a.v.sub(impulse);b.v.add(impulse);}
  }
  if(balls.size()<3 && hits>=8*balls.size())balls.add(new Orb(paints[balls.size()]));
}
void mouseDragged(){orbit+=(mouseX-pmouseX)*0.008;}
void keyPressed(){
  if(key=='r'||key=='R')centerPad();
  if(key=='m'||key=='M')practice=!practice;
  if(key==' ' && !playing && (practice || (ready && millis()-lastPacketMs<700))){
    hits=misses=0;balls.clear();balls.add(new Orb(paints[0]));playing=true;
  }
}
