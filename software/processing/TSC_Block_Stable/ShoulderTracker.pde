class MotionReading {
  final Quaternion orientation;
  final long received;

  MotionReading(Quaternion orientation, long received) {
    this.orientation=orientation;
    this.received=received;
  }
}

class ShoulderPose {
  final Quaternion chest, arm, relative;
  final float elevation, flexion, abduction, axialRotation;

  ShoulderPose(Quaternion chest, Quaternion arm) {
    this.chest=chest;
    this.arm=arm;
    relative=chest.inverse().times(arm).unit();
    PVector upperArm=relative.rotateVector(new PVector(0,0,-1));
    float horizontal=sqrt(sq(upperArm.x)+sq(upperArm.y));
    elevation=degrees(atan2(horizontal,-upperArm.z));

    if(elevation>=177) {
      // At 180 degrees of elevation, there is no unique shortest swing axis.
      flexion=abduction=axialRotation=Float.NaN;
    } else {
      float scale=horizontal>0.000001f ? elevation/horizontal : 0;
      flexion=scale*upperArm.y;
      abduction=scale*upperArm.x;

      // For relative = swing * twist, projecting onto the Z axis isolates
      // twist in the neutral arm frame. Positive Z rotates the right arm inward.
      float twiceHalfAngle=2*atan2(relative.z,relative.w);
      axialRotation=degrees(atan2(sin(twiceHalfAngle),cos(twiceHalfAngle)));
    }
  }
}

class ShoulderCapture {
  final int step, revision;
  final Quaternion chest, arm;

  ShoulderCapture(int step, int revision, Quaternion chest, Quaternion arm) {
    this.step=step;
    this.revision=revision;
    this.chest=chest;
    this.arm=arm;
  }
}

class ShoulderTracker {
  final ArrayDeque<MotionReading> chest=new ArrayDeque<MotionReading>();
  final ArrayDeque<MotionReading> arm=new ArrayDeque<MotionReading>();
  Quaternion neutralChest, neutralArm;
  Quaternion chestAlignment, armAlignment;
  PVector gravityReference, neutralChestUp, neutralArmUp;
  long gravityReceived=0;
  int step=0, revision=0;
  String feedback="";

  void add(ArrayDeque<MotionReading> stream, Quaternion orientation, long received) {
    if(!stream.isEmpty() && received-stream.getLast().received>550000000L) {
      long gap=received-stream.getLast().received;
      stream.clear();
      // Keep the neutral reference across short phone interruptions only.
      // Actual missing motion is not reconstructed from a delayed sample.
      if(step>0 && (stream!=arm || gap>2000000000L)) {
        resetCalibration();
        feedback="A stream restarted. Capture the neutral pose again.";
      }
    }
    stream.addLast(new MotionReading(orientation,received));
    while(stream.size()>128 || received-stream.getFirst().received>750000000L) stream.removeFirst();
  }

  void resetCalibration() {
    step=0;
    revision++;
    feedback="";
  }

  void clearChest() {
    chest.clear();
    gravityReference=null;
    gravityReceived=0;
    resetCalibration();
  }

  void clearPhone() {
    arm.clear();
    resetCalibration();
  }

  boolean fresh(ArrayDeque<MotionReading> stream, long now) {
    return !stream.isEmpty() && now-stream.getLast().received<450000000L;
  }

  boolean gravityReady(long now) {
    return gravityReference!=null && now-gravityReceived<1500000000L;
  }

  // Average a short stationary interval and treat q and -q as the same orientation.
  Quaternion stillPose(ArrayDeque<MotionReading> stream, long now, long after) {
    if(!fresh(stream,now)) return null;
    MotionReading newest=stream.getLast();
    long earliest=newest.received;
    long previous=0;
    float w=0,x=0,y=0,z=0;
    for(MotionReading sample : stream) {
      if(sample.received<after || newest.received-sample.received>550000000L) continue;
      if(previous!=0 && sample.received-previous>220000000L) return null;
      previous=sample.received;
      Quaternion q=sample.orientation;
      float dot=q.dot(newest.orientation);
      if(abs(dot)<cos(radians(5)/2)) return null;
      float sign=dot<0 ? -1 : 1;
      w+=sign*q.w; x+=sign*q.x; y+=sign*q.y; z+=sign*q.z;
      earliest=Math.min(earliest,sample.received);
    }
    if(newest.received-earliest<350000000L) return null;
    return new Quaternion(w,x,y,z).unit();
  }

  ShoulderCapture prepareCapture(long now, long after) {
    if(step==3) return null;
    if(!fresh(chest,now) || !fresh(arm,now)) {
      feedback="Waiting for both sensors. Check the chest and phone status above.";
      return null;
    }
    if(!gravityReady(now)) {
      feedback="Waiting for the chest gravity reference. Check that the updated firmware is running.";
      return null;
    }
    Quaternion c=stillPose(chest,now,after), a=stillPose(arm,now,after);
    if(c==null || a==null) {
      feedback="Collecting a steady sample. Hold the pose until the long beep.";
      return null;
    }
    feedback="";
    if(step==0) return new ShoulderCapture(step,revision,c,a);

    Quaternion chestMove=neutralChest.inverse().times(c).unit();
    Quaternion armMove=neutralArm.inverse().times(a).unit();
    float chestAngle=rotationDegrees(chestMove);
    if(step==2) return prepareArmRaise(c,a,chestAngle);

    float armAngle=rotationDegrees(armMove);
    if(abs(chestAngle-armAngle)>15) {
      feedback="The sensors moved by different amounts. Keep your upper arm against your torso.";
      return null;
    }
    if(chestAngle<12 || chestAngle>65 || armAngle<12 || armAngle>65) {
      feedback="Chest "+nf(chestAngle,1,0)+"°, arm "+nf(armAngle,1,0)+"° from upright. Aim for about 25–35°.";
      return null;
    }
    Quaternion chestFrame=alignmentFromUpAndRight(neutralChestUp,shortRotationAxis(chestMove).mult(-1));
    Quaternion armFrame=alignmentFromUpAndRight(neutralArmUp,shortRotationAxis(armMove).mult(-1));
    if(chestFrame==null || armFrame==null) {
      feedback="Bow forward from upright. Keep your chest facing straight ahead.";
      return null;
    }
    return new ShoulderCapture(step,revision,chestFrame,armFrame);
  }

  ShoulderCapture prepareArmRaise(Quaternion chestSample, Quaternion armSample, float chestAngle) {
    if(chestAngle>15) {
      feedback="Your chest is "+nf(chestAngle,1,0)+"° from upright. Stand upright and keep your torso still.";
      return null;
    }
    Quaternion torso=alignedRotation(chestSample,neutralChest,chestAlignment);
    Quaternion arm=alignedRotation(armSample,neutralArm,armAlignment);
    Quaternion relative=torso.inverse().times(arm).unit();
    float angle=rotationDegrees(relative);
    if(angle<40 || angle>120) {
      feedback="Arm moved "+nf(angle,1,0)+"°. Raise your right arm forward to about shoulder height.";
      return null;
    }
    PVector liftAxis=shortRotationAxis(relative);
    if(liftAxis.x<0.7f || abs(liftAxis.z)>0.55f) {
      feedback="Raise the arm straight out in front of you, keeping the elbow straight and thumb up.";
      return null;
    }
    PVector right=armAlignment.inverse().rotateVector(liftAxis);
    Quaternion refinedArm=alignmentFromUpAndRight(neutralArmUp,right);
    if(refinedArm==null) return null;
    return new ShoulderCapture(step,revision,chestAlignment,refinedArm);
  }

  boolean saveCapture(ShoulderCapture capture) {
    if(capture==null || capture.step!=step || capture.revision!=revision) return false;
    if(step==0) {
      neutralChest=capture.chest;
      neutralArm=capture.arm;
      neutralChestUp=neutralChest.inverse().rotateVector(gravityReference).normalize();
      neutralArmUp=neutralArm.inverse().rotateVector(new PVector(0,0,1)).normalize();
    } else { chestAlignment=capture.chest; armAlignment=capture.arm; }
    step++;
    feedback="";
    return true;
  }

  ShoulderPose livePose(long now) {
    if(step!=3 || !fresh(chest,now) || !fresh(arm,now)) return null;
    MotionReading phoneSample=arm.getLast(), closest=null;
    long bestDelay=80000001L;
    for(MotionReading sample : chest) {
      long delay=Math.abs(sample.received-phoneSample.received);
      if(delay<bestDelay) { bestDelay=delay; closest=sample; }
    }
    if(closest==null) return null;
    return new ShoulderPose(alignedRotation(closest.orientation,neutralChest,chestAlignment),
                            alignedRotation(phoneSample.orientation,neutralArm,armAlignment));
  }
}

Quaternion alignedRotation(Quaternion current, Quaternion neutral, Quaternion alignment) {
  return alignment.times(neutral.inverse()).times(current).times(alignment.inverse()).unit();
}

PVector shortRotationAxis(Quaternion q) {
  return new PVector(q.x,q.y,q.z).normalize().mult(q.w<0 ? -1 : 1);
}

float rotationDegrees(Quaternion q) {
  return degrees(2*acos(constrain(abs(q.w),0,1)));
}

Quaternion alignmentFromUpAndRight(PVector up, PVector rightHint) {
  // Body axes are X right, Y forward, Z up. Gravity fixes up;
  // a forward bow and forward arm raise give opposite rotation signs about X.
  float vertical=up.dot(rightHint);
  if(abs(vertical)>0.55f) return null;
  PVector right=PVector.sub(rightHint,PVector.mult(up,vertical)).normalize();
  PVector forward=up.cross(right);
  // These rows project vectors from the neutral sensor frame onto the body axes.
  float trace=right.x+forward.y+up.z;
  if(trace>0) {
    float s=2*sqrt(trace+1);
    return new Quaternion(s/4,(up.y-forward.z)/s,(right.z-up.x)/s,(forward.x-right.y)/s).unit();
  }
  if(right.x>forward.y && right.x>up.z) {
    float s=2*sqrt(1+right.x-forward.y-up.z);
    return new Quaternion((up.y-forward.z)/s,s/4,(right.y+forward.x)/s,(right.z+up.x)/s).unit();
  }
  if(forward.y>up.z) {
    float s=2*sqrt(1+forward.y-right.x-up.z);
    return new Quaternion((right.z-up.x)/s,(right.y+forward.x)/s,s/4,(forward.z+up.y)/s).unit();
  }
  float s=2*sqrt(1+up.z-right.x-forward.y);
  return new Quaternion((forward.x-right.y)/s,(right.z+up.x)/s,(forward.z+up.y)/s,s/4).unit();
}
