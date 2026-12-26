import java.io.IOException;
import java.net.*;
import java.nio.ByteBuffer;
import java.nio.channels.DatagramChannel;
import java.nio.charset.StandardCharsets;
import java.util.Enumeration;
import java.util.ArrayDeque;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.locks.LockSupport;
import javax.swing.JOptionPane;
import processing.data.JSONArray;
import processing.data.JSONObject;

volatile DatagramChannel channel;
InetSocketAddress tracker = new InetSocketAddress("192.168.4.1", 4210);
byte[] hello = "TSC_BLOCK_HELLO".getBytes(StandardCharsets.US_ASCII);

int lastHello = -1000, lastPacket = -5000, lastOpen = -2000;
String trackerState = "", networkError = "";
int calibrationProgress = -2;
float qw=1, qx=0, qy=0, qz=0, voltage=0;
final int PHONE_PORT=5057;
volatile DatagramChannel phoneChannel;
PhoneOrientation phone=new PhoneOrientation();
String phoneError="", laptopAddress="";
long phoneDatagrams=0, lastPhoneDatagram=0;
String phoneSender="";
long lastDirectPhone=0, phoneRateBase=0, phoneRateTime=0, maxPhoneGap=0;
float phoneRate=0;
long displayedGapMs=0;
final ArrayBlockingQueue<IncomingDatagram> incoming=new ArrayBlockingQueue<IncomingDatagram>(4096);
final AtomicLong receiverDrops=new AtomicLong();
volatile String directReceiveError="";
Thread udpReceiver;
int lastRelayStatus=-5000;
boolean relayListening=false;
long relayDatagrams=0;
int lastAddressCheck=-2000;
ShoulderTracker shoulder=new ShoulderTracker();
GuidedCalibration guided=new GuidedCalibration();
SensorPlots phonePlots=new SensorPlots();
SensorPlots chestPlots=new SensorPlots();

public void settings() { size(1440, 864, P3D); smooth(2); }

public void setup() {
  surface.setTitle("Biomechanical Motion Tracker | Stable UDP receiver");
  surface.setResizable(true);
  frameRate(60);
  textFont(createFont("SansSerif", 18));
  loadHumanoidAvatar();
  String config=sketchPath("tracker-ip.txt");
  if(new java.io.File(config).isFile()) {
    String[] saved=loadStrings(config);
    if(saved!=null && saved.length>0) setTrackerAddress(saved[0]);
  }
  try {
    DatagramChannel opened=java.nio.channels.spi.SelectorProvider.provider().openDatagramChannel(StandardProtocolFamily.INET);
    phoneChannel=opened;
    opened.setOption(StandardSocketOptions.SO_RCVBUF,262144);
    opened.configureBlocking(false);
    opened.bind(new InetSocketAddress(PHONE_PORT));
  } catch(IOException e) {
    phoneError="Cannot listen on UDP "+PHONE_PORT+". Close the old receiver.";
    if(phoneChannel!=null) { try {phoneChannel.close();} catch(IOException ignored) {} }
    phoneChannel=null;
  }
  udpReceiver=new Thread(new Runnable() {
    public void run() { receiveLoop(); }
  },"TSC UDP receiver");
  udpReceiver.setDaemon(true);
  udpReceiver.start();
}

class IncomingDatagram {
  final DatagramChannel socket;
  final SocketAddress sender;
  final String message;
  final long received;
  final boolean direct;
  IncomingDatagram(DatagramChannel socket,SocketAddress sender,String message,long received,boolean direct) {
    this.socket=socket; this.sender=sender; this.message=message; this.received=received; this.direct=direct;
  }
}

// Only this worker reads sockets. Sensor state and rendering remain on the
// Processing animation thread, avoiding concurrent access to calibration.
void receiveLoop() {
  ByteBuffer buffer=ByteBuffer.allocate(8192);
  while(!Thread.currentThread().isInterrupted()) {
    boolean activity=false;
    activity |= receiveBatch(phoneChannel,buffer,true);
    activity |= receiveBatch(channel,buffer,false);
    if(!activity) LockSupport.parkNanos(1000000L);
  }
}

boolean receiveBatch(DatagramChannel socket,ByteBuffer buffer,boolean direct) {
  if(socket==null || !socket.isOpen()) return false;
  boolean got=false;
  try {
    for(int i=0;i<128;i++) {
      buffer.clear();
      SocketAddress sender=socket.receive(buffer);
      if(sender==null) break;
      long received=System.nanoTime();
      got=true;
      buffer.flip();
      IncomingDatagram item=new IncomingDatagram(socket,sender,StandardCharsets.US_ASCII.decode(buffer).toString(),received,direct);
      if(!incoming.offer(item)) {
        // Prefer recent samples to a growing backlog. Loss remains visible.
        incoming.poll();
        receiverDrops.incrementAndGet();
        if(!incoming.offer(item)) receiverDrops.incrementAndGet();
      }
    }
    if(direct) directReceiveError="";
  } catch(IOException e) {
    if(direct && socket.isOpen()) directReceiveError="Phone UDP receive error";
  }
  return got;
}

void drainIncoming() {
  // Process arrivals in receive order, not at the graphics frame timestamp.
  for(int i=0;i<4096;i++) {
    IncomingDatagram item=incoming.poll();
    if(item==null) break;
    if(System.nanoTime()-item.received>2000000000L) {
      receiverDrops.incrementAndGet();
      continue;
    }
    if(item.direct && item.socket==phoneChannel && item.sender instanceof InetSocketAddress) {
      String source=((InetSocketAddress)item.sender).getAddress().getHostAddress();
      acceptPhoneDatagram(item.message,source,item.received);
    } else if(!item.direct && item.socket==channel && tracker.equals(item.sender)) {
      acceptTrackerDatagram(item.message,item.received);
    }
  }
}

void phoneNetworkTick() {
  if(millis()-lastAddressCheck>=3000) {
    lastAddressCheck=millis();
    laptopAddress=findTrackerNetworkAddress();
  }
  if(phoneChannel!=null) phoneError=directReceiveError;
  long now=System.nanoTime();
  if(phoneRateTime==0) phoneRateTime=now;
  if(now-phoneRateTime>=2000000000L) {
    phoneRate=(phoneDatagrams-phoneRateBase)*1e9f/(now-phoneRateTime);
    displayedGapMs=maxPhoneGap/1000000L;
    maxPhoneGap=0;
    phoneRateBase=phoneDatagrams;
    phoneRateTime=now;
    if(phoneDatagrams>0) println("Phone UDP: "+nf(phoneRate,1,1)+" packets/s | largest gap: "+displayedGapMs+" ms | FPS: "+nf(frameRate,1,1)+" | dropped queue packets: "+receiverDrops.get()+" | source: "+phoneSender);
  }
}

void acceptPhoneDatagram(String message,String source,long received) {
  boolean relay=source.equals("ESP32 relay");
  // Avoid feeding duplicate copies to the orientation filter.
  if(relay && lastDirectPhone!=0 && received-lastDirectPhone<2000000000L) return;
  if(!relay) lastDirectPhone=received;
  phoneDatagrams++;
  if(lastPhoneDatagram!=0 && received>lastPhoneDatagram)
    maxPhoneGap=Math.max(maxPhoneGap,received-lastPhoneDatagram);
  lastPhoneDatagram=received;
  phoneSender=source;
  int revision=phone.revision;
  phone.sample(message,received);
  if(phone.revision!=revision) {
    shoulder.clearPhone();
    phonePlots.clear();
  }
  if(phone.lastSample==received) {
    shoulder.add(shoulder.arm,phone.pose,received);
    phonePlots.add(received,phone.accel,phone.gyro,phone.packetWidth==9 ? phone.magnetic : null);
  }
}

void acceptTrackerDatagram(String message,long received) {
  if(message.startsWith("TSC_CAL_STATUS,")) {
    guided.receiveStatus(message,received);
  } else if(message.startsWith("TSC_IMU,")) {
    acceptChestSample(message,received);
  } else if(message.startsWith("TSC_GRAVITY,")) {
    String[] fields=message.split(",",-1);
    if(fields.length!=4) return;
    try {
      PVector gravity=new PVector(Float.parseFloat(fields[1]),Float.parseFloat(fields[2]),Float.parseFloat(fields[3]));
      float length=gravity.mag();
      if(Float.isFinite(length) && length>=0.95f && length<=1.05f) {
        shoulder.gravityReference=gravity.div(length);
        shoulder.gravityReceived=received;
      }
    } catch(NumberFormatException ignored) {}
  } else if(message.startsWith("HIMU,")) {
    acceptPhoneDatagram(message.substring(5),"ESP32 relay",received);
  } else if(message.startsWith("HIMU_STATUS,")) {
    String[] fields=message.split(",");
    if(fields.length!=3 || (!fields[1].equals("0") && !fields[1].equals("1"))) return;
    try {
      long count=Long.parseLong(fields[2]);
      if(count<0) return;
      relayDatagrams=count;
      relayListening=fields[1].equals("1");
      lastRelayStatus=millis()-(int)((System.nanoTime()-received)/1000000L);
    } catch(NumberFormatException ignored) {}
  } else acceptPacket(message,received);
}

void acceptChestSample(String message,long now) {
  String[] fields=message.trim().split(",",-1);
  if(fields.length!=7) return;
  float[] axes=new float[6];
  try {
    for(int i=0;i<axes.length;i++) {
      axes[i]=Float.parseFloat(fields[i+1]);
      if(!Float.isFinite(axes[i])) return;
    }
  } catch(NumberFormatException ignored) { return; }
  chestPlots.add(now,new PVector(axes[0],axes[1],axes[2]),new PVector(axes[3],axes[4],axes[5]),null);
}

String findTrackerNetworkAddress() {
  int trackerBits=ipv4Bits(tracker.getAddress());
  String bestAddress="";
  int bestPrefix=0;
  try {
    Enumeration<NetworkInterface> interfaces=NetworkInterface.getNetworkInterfaces();
    while(interfaces!=null && interfaces.hasMoreElements()) {
      NetworkInterface device=interfaces.nextElement();
      if(!device.isUp() || device.isLoopback()) continue;
      for(InterfaceAddress entry : device.getInterfaceAddresses()) {
        InetAddress address=entry.getAddress();
        int prefix=entry.getNetworkPrefixLength();
        if(!(address instanceof Inet4Address) || address.equals(tracker.getAddress()) || prefix<=bestPrefix || prefix>32) continue;
        int mask=-1 << (32-prefix);
        if((ipv4Bits(address)&mask)==(trackerBits&mask)) {
          bestAddress=address.getHostAddress();
          bestPrefix=prefix;
        }
      }
    }
  } catch(SocketException ignored) {}
  return bestAddress;
}

int ipv4Bits(InetAddress address) {
  int bits=0;
  for(byte octet : address.getAddress()) bits=(bits<<8) | (octet&255);
  return bits;
}

boolean setTrackerAddress(String input) {
  String[] octets=input.trim().split("\\.",-1);
  if(octets.length!=4) return false;
  byte[] address=new byte[4];
  try {
    for(int i=0;i<address.length;i++) {
      if(!octets[i].matches("[0-9]{1,3}")) return false;
      int value=Integer.parseInt(octets[i]);
      if(value>255 || (i==0 && (value==0 || value>=224))) return false;
      address[i]=(byte)value;
    }
    tracker=new InetSocketAddress(InetAddress.getByAddress(address),4210);
  } catch(UnknownHostException ignored) { return false; }

  if(channel!=null) { try {channel.close();} catch(IOException ignored) {} }
  channel=null;
  lastHello=lastOpen=lastAddressCheck=millis()-2000;
  lastPacket=lastRelayStatus=millis()-5000;
  shoulder.clearChest();
  chestPlots.clear();
  guided.disconnect();
  networkError="";
  laptopAddress=findTrackerNetworkAddress();
  return true;
}

void networkTick() {
  try {
    if (channel==null) {
      if (millis()-lastOpen<1000) return;
      lastOpen=millis();
      DatagramChannel opened=java.nio.channels.spi.SelectorProvider.provider().openDatagramChannel(StandardProtocolFamily.INET);
      try {
        opened.setOption(StandardSocketOptions.SO_RCVBUF,262144);
        opened.configureBlocking(false);
        opened.bind(new InetSocketAddress(0));
        channel=opened;
      } catch(IOException ex) {
        opened.close();
        throw ex;
      }
    }
    if (millis()-lastHello>=1000) {
      channel.send(ByteBuffer.wrap(hello),tracker);
      sendTrackerCommand(shoulder.step<3 ? "TSC_CAL,ARM" : "TSC_CAL,LOCK");
      lastHello=millis();
    }
    String response=guided.nextResult(System.nanoTime());
    if(response!=null) sendTrackerCommand(response);
    networkError="";
  } catch(IOException e) {
    networkError=e.getMessage();
    if(channel!=null) { try {channel.close();} catch(IOException ignored) {} }
    channel=null;
  }
}

void sendTrackerCommand(String command) throws IOException {
  channel.send(ByteBuffer.wrap(command.getBytes(StandardCharsets.US_ASCII)),tracker);
}

void acceptPacket(String msg,long received) {
  String[] f=msg.trim().split(",");
  if(f.length!=7 || !f[0].equals("TSC1")) return;
  try {
    String state=f[1];
    int progress=-2;  // A plain CAL packet is supported by older firmware.
    if(state.startsWith("CAL:")) {
      progress=Integer.parseInt(state.substring(4));
      if(progress < -1 || progress > 100) return;
      state="CAL";
    }
    if(!state.equals("LIVE") && !state.equals("CAL") && !state.equals("IMU")) return;
    float w=Float.parseFloat(f[2]), x=Float.parseFloat(f[3]);
    float y=Float.parseFloat(f[4]), z=Float.parseFloat(f[5]);
    float v=Float.parseFloat(f[6]), n=sqrt(w*w+x*x+y*y+z*z);
    if(!Float.isFinite(n) || n<0.9f || n>1.1f || !Float.isFinite(v)) return;
    qw=w/n; qx=x/n; qy=y/n; qz=z/n; voltage=v;
    trackerState=state; calibrationProgress=progress; lastPacket=millis()-(int)((System.nanoTime()-received)/1000000L);
    if(state.equals("LIVE")) shoulder.add(shoulder.chest,new Quaternion(qw,qx,qy,qz),received);
    else if(!shoulder.chest.isEmpty()) shoulder.clearChest();
  } catch(NumberFormatException ignored) {}
}

public void draw() {
  drainIncoming();
  networkTick();
  phoneNetworkTick();
  drawDashboard(System.nanoTime());
}

String formatQuaternion(float w,float x,float y,float z) {
  return nf(w,1,3)+"   "+nf(x,1,3)+"   "+nf(y,1,3)+"   "+nf(z,1,3);
}

public void keyPressed() {
  if(key=='c' || key=='C') {
    shoulder.resetCalibration();
    guided.notice="";
    lastHello=millis()-1000;
  }
  if((key=='r' || key=='R') && phone.ready(System.nanoTime())) phone.neutral=phone.pose;
  if(key=='o' || key=='O') {
    phone.resetSensors();
    shoulder.clearPhone();
    phonePlots.clear();
  }
  if(key=='t' || key=='T') {
    String address=JOptionPane.showInputDialog("Enter the ESP32 Tracker IP from Arduino Serial Monitor",tracker.getHostString());
    if(address==null) return;
    if(setTrackerAddress(address)) saveStrings(sketchPath("tracker-ip.txt"),new String[]{tracker.getHostString()});
    else JOptionPane.showMessageDialog(null,"Enter an IPv4 address, for example 192.168.4.1.");
  }
}
