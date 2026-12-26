class PhoneOrientation {
  Quaternion pose=new Quaternion(1,0,0,0), neutral=pose;
  long lastReceive, lastSample, lastSourceTime;
  int alternateWidth, alternateCount;
  final long REINITIALIZE_GAP=2000000000L;
  int packets, revision;
  int packetWidth, accelColumn, gyroColumn, magColumn;
  int matchingSamples, candidateOrder=-1;
  boolean orderLocked;
  PVector bias=new PVector();
  PVector accel=new PVector(), gyro=new PVector(), magnetic=new PVector();
  float referenceStrength, referenceBearing;
  String headingStatus="Hold the phone still";

  boolean receiving(long now) {
    return lastReceive!=0 && now-lastReceive<1000000000L;
  }

  boolean ready(long now) {
    return packets>0 && now-lastSample<500000000L;
  }

  void sample(String line, long now) {
    line=line.trim();
    // HyperIMU can end its CSV payload with either ';' or '#'.
    if (line.endsWith(";") || line.endsWith("#")) line=line.substring(0,line.length()-1);
    String[] fields=split(line,',');
    int first=0;
    long sourceTime=0;
    if (fields.length==7 || fields.length==10) {
      try {
        long stamp=Long.parseLong(fields[0].trim());
        if (stamp<100000000000L) return;
        // Epoch timestamp may be in milliseconds, microseconds, or nanoseconds.
        sourceTime=stamp<100000000000000L ? stamp*1000000L :
                   stamp<100000000000000000L ? stamp*1000L : stamp;
        first=1;
      } catch (NumberFormatException ignored) { return; }
    }
    int sensorValues=fields.length-first;
    if (sensorValues!=6 && sensorValues!=9) return;
    float[] v=new float[sensorValues];
    for (int i=0;i<v.length;i++) {
      v[i]=PApplet.parseFloat(fields[first+i].trim());
      if (!Float.isFinite(v[i]) || abs(v[i])>10000) return;
    }
    lastReceive=now;
    if (packets>0 && now-lastSample>REINITIALIZE_GAP) {
      resetSensors();
      packetWidth=sensorValues;
    }
    if(packetWidth==0) packetWidth=sensorValues;
    if(packetWidth!=sensorValues) {
      // One differently formatted frame must not erase sensor calibration.
      if(alternateWidth!=sensorValues) { alternateWidth=sensorValues; alternateCount=0; }
      if(++alternateCount<8) return;
      resetSensors();
      packetWidth=sensorValues;
    }
    alternateCount=0;
    if (!orderLocked && !identifySensors(v)) return;
    gyro.set(v[gyroColumn],v[gyroColumn+1],v[gyroColumn+2]);
    accel.set(v[accelColumn],v[accelColumn+1],v[accelColumn+2]);
    PVector rate=gyro.copy();
    rate.sub(bias);
    PVector gravity=accel.copy();
    float g=gravity.mag();
    boolean stable=g>7.8 && g<11.8;

    float dt=packets==0 ? 0 : (now-lastSample)*1e-9f;
    // Never invent rotation during a missing interval. Prefer sender timing
    // when packets arrive in a burst and carry a plausible timestamp.
    if(packets>0 && dt>0 && dt<0.5f && sourceTime>lastSourceTime && lastSourceTime>0) {
      float senderDt=(sourceTime-lastSourceTime)*1e-9f;
      if(senderDt>=0.0005f && senderDt<0.5f) dt=senderDt;
      else if(senderDt>=0.5f) dt=0;
    }
    if(dt>=0.5f || dt<0) dt=0;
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
          rate.add(gravity.div(g).cross(new PVector(up.x,up.y,up.z)).mult(2.0f));
        }
        float speed=rate.mag();
        if (speed>0.000001f) {
          float half=speed*dt/2, k=sin(half)/speed;
          pose=pose.times(new Quaternion(cos(half),rate.x*k,rate.y*k,rate.z*k)).unit();
        }
      }
    }
    if (sensorValues==9) {
      int m=magColumn;
      magnetic.set(v[m],v[m+1],v[m+2]);
      correctHeading(magnetic.x,magnetic.y,magnetic.z,dt,stable);
    } else headingStatus="Gyro yaw only (6 values)";
    lastSample=now;
    lastSourceTime=sourceTime;
    packets++;
  }

  void correctHeading(float mx,float my,float mz,float dt,boolean stable) {
    float strength=sqrt(mx*mx+my*my+mz*mz);
    headingStatus="Magnetic correction paused";
    if (!Float.isFinite(strength) || strength<15 || strength>90) return;
    Quaternion field=pose.times(new Quaternion(0,mx,my,mz)).times(pose.inverse());
    if (sq(field.x)+sq(field.y)<sq(0.12f*strength)) return;
    float bearing=atan2(field.y,field.x);
    if (referenceStrength==0) {
      if (!stable || gyro.copy().sub(bias).mag()>0.08f) return;
      referenceStrength=strength;
      referenceBearing=bearing;
    }
    if (abs(strength-referenceStrength)>0.25*referenceStrength) return;
    headingStatus="Magnetic yaw active";
    if (dt<=0 || dt>=0.5) return;
    float error=referenceBearing-bearing;
    float half=0.5f*atan2(sin(error),cos(error))*(1-exp(-dt/1.5f));
    // Left multiplication applies the correction about world vertical.
    pose=new Quaternion(cos(half),0,0,sin(half)).times(pose).unit();
  }

  void resetSensors() {
    revision++;
    orderLocked=false;
    matchingSamples=0;
    candidateOrder=-1;
    packets=0;
    lastSample=0;
    lastSourceTime=0;
    alternateCount=0;
    alternateWidth=0;
    referenceStrength=0;
    bias.set(0,0,0);
    pose=new Quaternion(1,0,0,0);
    neutral=pose;
    headingStatus="Hold the phone still to identify sensors";
  }

  boolean identifySensors(float[] v) {
    int accel=-1, gyro=-1, mag=-1;
    for (int i=0;i<v.length;i+=3) {
      float n=sqrt(sq(v[i])+sq(v[i+1])+sq(v[i+2]));
      if (n<0.08) {
        if (gyro>=0) { gyro=-1; break; }
        gyro=i;
      } else if (n>8.8 && n<10.8) {
        if (accel>=0) { accel=-1; break; }
        accel=i;
      }
    }
    boolean identified=gyro>=0 && accel>=0;
    if(identified && v.length==9) mag=9-accel-gyro;  // Remaining group at index 0, 3, or 6.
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
    return true;
  }
}

class Quaternion {
  final float w,x,y,z;
  Quaternion(float w,float x,float y,float z) { this.w=w; this.x=x; this.y=y; this.z=z; }
  Quaternion inverse() { return new Quaternion(w,-x,-y,-z); }
  float dot(Quaternion b) { return w*b.w+x*b.x+y*b.y+z*b.z; }
  PVector rotateVector(PVector v) {
    Quaternion rotated=times(new Quaternion(0,v.x,v.y,v.z)).times(inverse());
    return new PVector(rotated.x,rotated.y,rotated.z);
  }
  Quaternion unit() {
    float n=sqrt(w*w+x*x+y*y+z*z);
    return new Quaternion(w/n,x/n,y/n,z/n);
  }
  Quaternion times(Quaternion b) {
    return new Quaternion(w*b.w-x*b.x-y*b.y-z*b.z, w*b.x+x*b.w+y*b.z-z*b.y,
      w*b.y-x*b.z+y*b.w+z*b.x, w*b.z+x*b.y-y*b.x+z*b.w);
  }
}
