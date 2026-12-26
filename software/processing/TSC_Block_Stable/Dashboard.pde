final int DASH_W=1500, DASH_H=900;
float viewScale=1, viewLeft=0, viewTop=0;
float skeletonYaw=-0.68f, skeletonPitch=-0.25f;

void drawDashboard(long now) {
  boolean chestOnline=millis()-lastPacket<1000;
  boolean chestLive=chestOnline && trackerState.equals("LIVE");
  boolean phoneLive=phone.ready(now);
  ShoulderPose pose=shoulder.livePose(now);

  background(13,20,30);
  ortho();
  viewScale=min(width/(float)DASH_W,height/(float)DASH_H);
  viewLeft=(width-DASH_W*viewScale)/2;
  viewTop=(height-DASH_H*viewScale)/2;
  pushMatrix();
  translate(viewLeft,viewTop);
  scale(viewScale);

  hint(DISABLE_DEPTH_TEST);
  dashboardCard(24,90,647,761);
  dashboardCard(695,90,329,379);
  dashboardCard(695,488,329,363);
  dashboardCard(1048,90,428,761);

  hint(ENABLE_DEPTH_TEST);
  drawHumanoidAvatar(pose!=null ? pose : calibrationPreview(shoulder.step));
  ambientLight(102,112,129);
  directionalLight(193,201,215,-0.45f,0.45f,-0.76f);
  directionalLight(55,77,110,0.6f,-0.2f,0.6f);
  drawSensorModels(chestLive,phoneLive);
  noLights();
  hint(DISABLE_DEPTH_TEST);

  dashboardText("Biomechanical Motion Tracker",24,47,32,color(240,246,252));
  dashboardText("Chest unit battery",1220,31,14,color(161,181,200));
  dashboardText(chestOnline ? nf(voltage,1,2)+" V" : "— V",1220,62,29,color(114,224,206));
  dashboardText("Under load",1371,60,14,color(161,181,200));
  dashboardText("Motion capture",49,130,24,color(240,246,252));
  String stage=pose!=null ? "Live pose" : shoulder.step<3 ? "Calibration pose guide" : "Tracking paused";
  dashboardText(humanoid==null ? "Avatar data unavailable" : stage,49,161,15,color(160,187,207));
  dashboardText("Drag to orbit",49,821,15,color(160,187,207));
  dashboardText("Tracking chest and right upper arm",399,821,15,color(160,187,207));

  if(pose!=null) drawAnglePanel(pose);
  else drawDashboardCalibration(now);
  drawSensorPanel(chestOnline,chestLive,phoneLive,now,pose);
  drawSensorPlots(now,phoneLive);
  dashboardText("C  Restart calibration      T  Tracker IP      R  Recenter phone block      O  Reset phone",24,880,15,color(160,187,207));
  popMatrix();
}

void dashboardCard(float x,float y,float w,float h) {
  noStroke();
  fill(25,37,51);
  rect(x,y,w,h,13);
}

void dashboardText(String value,float x,float y,float size,int ink) {
  fill(ink);
  textSize(size);
  text(value,x,y);
}

void drawAnglePanel(ShoulderPose pose) {
  dashboardText("Shoulder angles",714,128,23,color(240,246,252));
  drawAngleTile("Flexion / extension",pose.flexion,"flexion","extension",147);
  drawAngleTile("Abduction / adduction",pose.abduction,"abduction","adduction",242);
  drawAngleTile("Internal / external rotation",pose.axialRotation,"internal","external",337);
  String detail="Relative to the chest";
  if(!Float.isFinite(pose.axialRotation)) detail="Lower the arm slightly to resolve angles.";
  dashboardText(detail,714,449,14,color(160,187,207));
}

void drawAngleTile(String label,float angle,String positive,String negative,int top) {
  noStroke();
  fill(35,51,68);
  rect(714,top,291,82,9);
  dashboardText(label,727,top+22,14,color(208,223,235));
  String number="—";
  if(Float.isFinite(angle)) number=nf(abs(angle),1,1)+"°";
  dashboardText(number,727,top+69,46,color(252,191,101));
  if(Float.isFinite(angle) && abs(angle)>=0.05f) {
    textAlign(RIGHT,BASELINE);
    dashboardText(angle>=0 ? positive : negative,990,top+64,15,color(233,203,154));
    textAlign(LEFT,BASELINE);
  }
}

void drawSensorModels(boolean chestLive,boolean phoneLive) {
  pushMatrix();
  translate(784,606);
  rotateX(-0.29f); rotateY(0.34f);
  if(chestLive) applyDashboardRotation(new Quaternion(qw,qy,qz,qx));
  noStroke();
  fill(chestLive ? color(63,169,169) : color(92,111,131));
  box(83,26,43);
  translate(0,0,22);
  fill(252,191,101);
  box(42,3,2);
  popMatrix();

  pushMatrix();
  translate(944,605);
  scale(1,-1,1);
  rotateX(-0.8f);
  if(phoneLive) applyDashboardRotation(phone.neutral.inverse().times(phone.pose));
  noStroke();
  fill(phoneLive ? color(82,151,225) : color(92,111,131));
  box(33,64,7);
  translate(0,20,4);
  fill(252,191,101);
  triangle(-4,-3,4,-3,0,4);
  popMatrix();
}

void applyDashboardRotation(Quaternion q) {
  float axis=sqrt(sq(q.x)+sq(q.y)+sq(q.z));
  if(axis>0.00001f) rotate(2*atan2(axis,q.w),q.x/axis,q.y/axis,q.z/axis);
}

void drawSensorPanel(boolean chestOnline,boolean chestLive,boolean phoneLive,long now,ShoulderPose pose) {
  int strong=color(240,246,252), muted=color(160,187,207), liveInk=color(114,224,206);
  dashboardText("Sensor blocks",714,526,23,strong);
  dashboardText("Chest unit",732,552,15,muted);
  dashboardText("Phone IMU",899,552,15,muted);
  String chestStatus=chestOnline ? "Check MPU6050" : "Waiting for chest";
  if(chestLive) chestStatus="Live";
  else if(chestOnline && trackerState.equals("CAL")) {
    chestStatus=calibrationProgress>=0 ? "Calibrating "+calibrationProgress+"%" : "Hold chest still";
  }
  dashboardText(chestStatus,732,664,14,chestLive ? liveInk : muted);
  String phoneStatus="Waiting for UDP";
  if(phoneLive) phoneStatus="Live";
  else if(phone.receiving(now) && !phone.orderLocked) phoneStatus="Hold phone still";
  else if(phoneDatagrams>0) phoneStatus="Stream paused";
  dashboardText(phoneStatus,899,664,14,phoneLive ? liveInk : muted);
  boolean relayReady=millis()-lastRelayStatus<2500 && relayListening;
  String diagnostic=phoneLive || !phone.orderLocked ? phone.headingStatus : "Phone stream interrupted";
  if(!phoneError.isEmpty() && !relayReady) diagnostic="Phone UDP port unavailable";
  if(!chestOnline && !networkError.isEmpty()) diagnostic="Tracker network error";
  dashboardText(diagnostic,714,684,14,muted);
  if(chestLive) dashboardText("Chest q  "+formatQuaternion(qw,qx,qy,qz),714,706,13,muted);
  if(phoneLive) {
    Quaternion q=phone.pose;
    dashboardText("Phone q  "+formatQuaternion(q.w,q.x,q.y,q.z),714,728,13,muted);
  }
  String direct=laptopAddress.isEmpty() ? "laptop Wi-Fi IP" : laptopAddress;
  dashboardText("Tracker  "+tracker.getHostString(),714,752,14,muted);
  boolean usingRelay=phoneSender.equals("ESP32 relay") && phone.receiving(now);
  String path=usingRelay ? tracker.getHostString() : direct;
  dashboardText("HyperIMU UDP  "+path+":"+PHONE_PORT,714,773,14,muted);
  dashboardText("UDP "+nf(phoneRate,1,0)+"/s | gap "+displayedGapMs+" ms | "+(usingRelay ? "Relay" : "Direct"),714,794,14,muted);
  if(receiverDrops.get()>0) dashboardText("Receiver drops: "+receiverDrops.get(),714,811,12,muted);
  if(pose!=null) {
    Quaternion q=pose.relative;
    dashboardText("Relative q  "+formatQuaternion(q.w,q.x,q.y,q.z),714,825,13,muted);
  }
}

public void mouseDragged() {
  float x=(mouseX-viewLeft)/viewScale, y=(mouseY-viewTop)/viewScale;
  if(x<24 || x>671 || y<176 || y>796) return;
  skeletonYaw+=(mouseX-pmouseX)/viewScale*0.009f;
  skeletonPitch=constrain(skeletonPitch+(mouseY-pmouseY)/viewScale*0.007f,-0.91f,-0.08f);
}
