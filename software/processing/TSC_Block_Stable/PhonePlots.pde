class PhonePlotSample {
  final long time;
  final PVector[] values;

  PhonePlotSample(long time,PVector accel,PVector gyro,PVector mag) {
    this.time=time;
    values=new PVector[]{accel.copy(),gyro.copy(),mag==null ? null : mag.copy()};
  }
}

class PhonePlots {
  final long window=10000000000L;
  final ArrayDeque<PhonePlotSample> samples=new ArrayDeque<PhonePlotSample>();

  void clear() { samples.clear(); }

  void add(long now,PVector accel,PVector gyro,PVector mag) {
    samples.addLast(new PhonePlotSample(now,accel,gyro,mag));
    trim(now);
  }

  void trim(long now) {
    while(!samples.isEmpty() && (samples.size()>2048 || now-samples.getFirst().time>window)) samples.removeFirst();
  }

  void draw(long now,boolean live) {
    trim(now);
    int[] inks={color(106,219,230),color(251,193,98),color(190,160,250)};
    dashboardText("Phone sensor plots",1068,128,23,color(240,246,252));
    dashboardText("Last 10 s",1068,154,14,color(160,187,207));
    dashboardText("X",1358,154,14,inks[0]);
    dashboardText("Y",1392,154,14,inks[1]);
    dashboardText("Z",1426,154,14,inks[2]);
    chart(0,"Acceleration","m/s²",178,10,now,live,inks);
    chart(1,"Gyroscope","rad/s",396,1,now,live,inks);
    chart(2,"Magnetometer","µT",614,50,now,live,inks);
  }

  void chart(int sensor,String title,String unit,int top,float minimum,long now,boolean live,int[] inks) {
    final float left=1111, right=1448, gridTop=top+48, gridBottom=top+176;
    int muted=color(155,177,198);
    dashboardText(title+"  ("+unit+")",1068,top+12,17,color(226,237,246));
    float limit=minimum;
    for(PhonePlotSample sample : samples) {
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
    dashboardText("−10 s",left,gridBottom+17,11,muted);
    textAlign(RIGHT,BASELINE);
    dashboardText("Now",right,gridBottom+17,11,muted);
    textAlign(LEFT,BASELINE);

    if(samples.isEmpty() || samples.getLast().values[sensor]==null) {
      dashboardText(sensor==2 && !samples.isEmpty() ? "Enable Magnetometer in HyperIMU" : "Waiting for phone samples",left+12,gridTop+70,14,muted);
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
      PhonePlotSample previous=null;
      float previousX=0, previousY=0;
      for(PhonePlotSample sample : samples) {
        PVector v=sample.values[sensor];
        if(v==null) { previous=null; continue; }
        float x=lerp(left,right,1-(now-sample.time)/(float)window);
        float value=axis==0 ? v.x : axis==1 ? v.y : v.z;
        float y=map(value,-limit,limit,gridBottom,gridTop);
        if(previous!=null && sample.time-previous.time<450000000L) line(previousX,previousY,x,y);
        else point(x,y);
        previous=sample;
        previousX=x;
        previousY=y;
      }
    }
  }
}
