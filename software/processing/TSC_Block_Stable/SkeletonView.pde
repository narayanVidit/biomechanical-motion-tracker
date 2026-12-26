ShoulderPose calibrationPreview(int step) {
  Quaternion upright=new Quaternion(1,0,0,0);
  if(step==1) {
    float half=radians(-30)/2;
    Quaternion bow=new Quaternion(cos(half),sin(half),0,0);
    return new ShoulderPose(bow,bow);
  }
  if(step==2) return new ShoulderPose(upright,new Quaternion(cos(PI/4),sin(PI/4),0,0));
  return new ShoulderPose(upright,upright);
}

void drawDashboardCalibration(long now) {
  int muted=color(160,187,207), amber=color(252,191,101);
  dashboardText("Shoulder calibration",714,128,23,color(240,246,252));
  if(shoulder.step==3) {
    dashboardText("Waiting for matched sensor samples",714,184,15,muted);
    return;
  }

  String[] titles={"1 / 3  Upright neutral","2 / 3  Bow forward","3 / 3  Raise right arm forward"};
  String[] poses={
    "Stand upright, right arm at your side and thumb pointing forward.",
    "Keep your upper arm against your side. Bow forward about 25–35°.",
    "Stand upright and reach straight forward to shoulder height, thumb up. Keep your torso still."};
  dashboardText(titles[shoulder.step],714,166,19,color(231,240,247));
  fill(muted);
  textSize(15);
  text(poses[shoulder.step],714,181,290,82);

  String action="Press the tracker’s Calibrate button when in position.";
  String details="";
  if(!guided.connected(now)) {
    action="Waiting for the tracker’s calibration button.";
    details="If the chest is live, check that the updated tracker firmware is running.";
  } else if(!guided.active() && !shoulder.gravityReady(now)) {
    action="Waiting for the chest gravity reference.";
    details="Hold the chest unit still while it starts up.";
  } else if(guided.active()) {
    if(guided.result.equals("OK")) action="Pose accepted. Wait for the long beep.";
    else if(guided.result.equals("RETRY")) action="Capture timed out. Wait for two short beeps.";
    else action="Capturing  |  "+max(1,7-(int)((now-guided.started)/1000000000L))+" s left";
    details=shoulder.feedback;
  } else if(!guided.notice.isEmpty()) {
    details=guided.notice;
    if(!shoulder.feedback.isEmpty()) details+="\n"+shoulder.feedback;
  }
  fill(amber);
  textSize(17);
  text(action,714,272,290,69);
  fill(muted);
  textSize(15);
  text(details,714,343,290,105);
}
