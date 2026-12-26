class SensorPlotSample {
  final long time;
  final PVector[] values;

  SensorPlotSample(long time,PVector accel,PVector gyro,PVector mag) {
    this.time=time;
    values=new PVector[]{accel.copy(),gyro.copy(),mag==null ? null : mag.copy()};
  }
}

class SensorPlots {
  final long window=10000000000L;
  final ArrayDeque<SensorPlotSample> samples=new ArrayDeque<SensorPlotSample>();

  void clear() { samples.clear(); }

  void add(long now,PVector accel,PVector gyro,PVector mag) {
    // Graphs need only about one point per horizontal pixel. The full-rate
    // stream still reaches orientation and shoulder tracking.
    if(!samples.isEmpty() && now-samples.getLast().time<33000000L) return;
    samples.addLast(new SensorPlotSample(now,accel,gyro,mag));
    trim(now);
  }

  void trim(long now) {
    while(!samples.isEmpty() && (samples.size()>2048 || now-samples.getFirst().time>window)) samples.removeFirst();
  }

  boolean live(long now) {
    return !samples.isEmpty() && now-samples.getLast().time<1000000000L;
  }

  void chart(int sensor,String label,int top,float minimum,long now,boolean live,int[] inks,String emptyMessage) {
    final float left=1111, right=1448, gridTop=top+40, gridBottom=top+102;
    int muted=color(155,177,198);
    dashboardText(label,1068,top+12,16,color(226,237,246));
    float limit=minimum;
    for(SensorPlotSample sample : samples) {
      PVector v=sample.values[sensor];
      if(v!=null) limit=max(limit,max(abs(v.x),max(abs(v.y),abs(v.z))));
    }
    limit=ceil(limit/minimum)*minimum;

    noStroke();
    fill(18,29,42);
    rect(left,gridTop,right-left,gridBottom-gridTop,4);
    strokeWeight(1);
    stroke(48,65,83);
    for(int tick=0;tick<=5;tick++) {
      float x=lerp(left,right,tick/5.0f);
      line(x,gridTop,x,gridBottom);
    }
    for(int tick=0;tick<=2;tick++) {
      float y=lerp(gridTop,gridBottom,tick/2.0f);
      stroke(tick==1 ? color(76,97,118) : color(48,65,83));
      line(left,y,right,y);
      textAlign(RIGHT,BASELINE);
      dashboardText(nf(limit*(1-tick),1,0),left-6,y+4,11,muted);
      textAlign(LEFT,BASELINE);
    }
    dashboardText("-10 s",left,gridBottom+13,11,muted);
    textAlign(RIGHT,BASELINE);
    dashboardText("Now",right,gridBottom+13,11,muted);
    textAlign(LEFT,BASELINE);

    if(samples.isEmpty() || samples.getLast().values[sensor]==null) {
      dashboardText(emptyMessage,left+12,(gridTop+gridBottom)*0.5f+5,14,muted);
      return;
    }
    if(live) {
      PVector last=samples.getLast().values[sensor];
      dashboardText(nf(last.x,1,2),1116,top+33,13,inks[0]);
      dashboardText(nf(last.y,1,2),1224,top+33,13,inks[1]);
      dashboardText(nf(last.z,1,2),1332,top+33,13,inks[2]);
    }
    strokeWeight(1.6f);
    for(int axis=0;axis<3;axis++) {
      stroke(inks[axis]);
      SensorPlotSample previous=null;
      boolean started=false;
      noFill();
      for(SensorPlotSample sample : samples) {
        PVector v=sample.values[sensor];
        if(v==null) { if(started) endShape(); started=false; previous=null; continue; }
        float x=lerp(left,right,1-(now-sample.time)/(float)window);
        float value=axis==0 ? v.x : axis==1 ? v.y : v.z;
        float y=map(value,-limit,limit,gridBottom,gridTop);
        if(!started || (previous!=null && sample.time-previous.time>=450000000L)) {
          if(started) endShape();
          beginShape();
          started=true;
        }
        vertex(x,y);
        previous=sample;
      }
      if(started) endShape();
    }
  }
}

void drawSensorPlots(long now,boolean phoneLive) {
  phonePlots.trim(now);
  chestPlots.trim(now);
  int[] inks={color(106,219,230),color(251,193,98),color(190,160,250)};
  int strong=color(240,246,252), muted=color(160,187,207);
  dashboardText("Phone IMU plots",1068,128,23,strong);
  dashboardText("Last 10 s",1068,153,14,muted);
  dashboardText("X",1358,153,14,inks[0]);
  dashboardText("Y",1392,153,14,inks[1]);
  dashboardText("Z",1426,153,14,inks[2]);
  String waitingPhone="Waiting for phone samples";
  phonePlots.chart(0,"Acceleration  (m/s²)",164,10,now,phoneLive,inks,waitingPhone);
  phonePlots.chart(1,"Gyroscope  (rad/s)",286,1,now,phoneLive,inks,waitingPhone);
  phonePlots.chart(2,"Magnetometer  (µT)",408,50,now,phoneLive,inks,
                   phonePlots.samples.isEmpty() ? waitingPhone : "Enable Magnetometer in HyperIMU");

  strokeWeight(1);
  stroke(48,65,83);
  line(1068,538,1456,538);
  dashboardText("Chest IMU plots",1068,566,23,strong);
  boolean chestSamplesLive=chestPlots.live(now);
  String waitingChest="Waiting for chest IMU samples";
  chestPlots.chart(0,"Acceleration  (m/s²)",583,10,now,chestSamplesLive,inks,waitingChest);
  chestPlots.chart(1,"Gyroscope  (rad/s)",709,1,now,chestSamplesLive,inks,waitingChest);
}
