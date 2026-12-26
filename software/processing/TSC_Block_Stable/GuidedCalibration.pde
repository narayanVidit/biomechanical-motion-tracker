class GuidedCalibration {
  long token=0, handledToken=0, started=0, lastStatus=0, lastResultSent=0;
  int captureRevision;
  ShoulderCapture proposal;
  String result="", notice="";

  boolean connected(long now) {
    return lastStatus!=0 && now-lastStatus<2500000000L;
  }

  boolean active() { return token!=0; }

  void disconnect() {
    token=handledToken=lastStatus=0;
    result=notice="";
    proposal=null;
  }

  void receiveStatus(String message, long now) {
    String[] fields=message.split(",",-1);
    if(fields.length!=3) return;
    try {
      long event=Long.parseLong(fields[1]);
      switch(fields[2]) {
        case "READY":
        case "LOCKED":
          if(event==0) handledToken=0;
          break;
        case "CAPTURE":
          if(event>0 && event!=token && event!=handledToken) {
            token=event;
            started=now;
            captureRevision=shoulder.revision;
            proposal=null;
            result=notice="";
          }
          break;
        case "SAVED":
        case "RETRY":
          if(active() && event==token) {
            if(fields[2].equals("SAVED") && shoulder.saveCapture(proposal)) {
              notice=shoulder.step==3 ? "Calibration complete" : "Pose saved. Move to the next pose.";
            } else notice="Pose not saved. Reposition and press the button again.";
            handledToken=token;
            token=0;
            proposal=null;
            result="";
          }
          break;
        default: return;
      }
      lastStatus=now;
    } catch(NumberFormatException ignored) {}
  }

  String nextResult(long now) {
    if(!active()) return null;
    if(now-started>=12000000000L) {
      handledToken=token;
      token=0;
      proposal=null;
      result="";
      notice="Tracker did not confirm the capture. Press the button to retry.";
      return null;
    }
    if(captureRevision!=shoulder.revision || shoulder.step==3) {
      proposal=null;
      result="RETRY";
    }
    if(result.isEmpty() && now-started>=250000000L) {
      proposal=shoulder.prepareCapture(now,started+250000000L);
      if(proposal!=null) result="OK";
      else if(now-started>=7000000000L) result="RETRY";
    }
    if(result.isEmpty() || now-lastResultSent<150000000L) return null;
    lastResultSent=now;
    return "TSC_CAL_RESULT,"+token+","+result;
  }
}
