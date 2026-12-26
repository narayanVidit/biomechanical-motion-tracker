#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ArduinoOTA.h>

constexpr int SDA_PIN = 21;
constexpr int SCL_PIN = 22;
constexpr uint8_t MPU_ADDRESS = 0x68;  // Default address used in the working raw test.

// Copy secrets.example.h to secrets.h and configure it locally.
#include "secrets.h"
const char* HOTSPOT_NAME = USE_ORIGINAL_PHONE_HOTSPOT ? PHONE_HOTSPOT_NAME : HOME_WIFI_NAME;
const char* HOTSPOT_PASSWORD = USE_ORIGINAL_PHONE_HOTSPOT ? PHONE_HOTSPOT_PASSWORD : HOME_WIFI_PASSWORD;
const char* AP_NAME = "TSC Project";
static_assert(sizeof(OTA_PASSWORD) >= 9, "Use an OTA password of at least eight characters.");
static_assert(sizeof(AP_PASSWORD) >= 9 && sizeof(AP_PASSWORD) <= 64, "Use an 8 to 63 character AP password.");
constexpr uint16_t UDP_PORT = 4210;
constexpr uint16_t PHONE_UDP_PORT = 5057;

WiFiUDP udp;
WiFiUDP phoneUdp;
IPAddress viewerIP;
uint16_t viewerPort = 0;
uint32_t lastHelloMs = 0;
constexpr uint32_t VIEWER_LEASE_MS = 4000;
constexpr uint32_t VIEWER_CUE_MS = 220;
uint32_t viewerCueStarted = 0;
bool viewerCuePending = false, viewerCueActive = false;
bool phoneRelayListening = false;
uint32_t phoneDatagrams = 0;
uint32_t lastRelayStatusMs = 0;
bool stationUdpReady = false;
IPAddress stationAddress;
uint32_t lastStationAttempt = 0;
uint32_t lastUdpAttempt = 0;

enum GuidedCue { GuidedIdle, GuidedCapturing, GuidedSaved, GuidedRetry };
GuidedCue guidedCue = GuidedIdle;
uint32_t guidedToken = 0, guidedCueStarted = 0, lastGuidedStatus = 0;
uint32_t guidedLeaseAt = 0;
bool guidedViewer = false, guidedArmed = false;


uint8_t readRegisters(uint8_t reg, uint8_t *buffer, uint8_t count) {
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(reg);
  uint8_t error = Wire.endTransmission(false);
  if (error) return error;
  if (Wire.requestFrom(MPU_ADDRESS, count) != count) return 100;
  for (uint8_t i = 0; i < count; i++) buffer[i] = Wire.read();
  return 0;
}

int16_t signedWord(const uint8_t *p) {
  return static_cast<int16_t>((uint16_t(p[0]) << 8) | p[1]);
}

uint8_t writeRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission();
}

bool startMPU() {
  uint8_t id;
  uint8_t error = readRegisters(0x75, &id, 1);
  if (error) {
    Serial.printf("Cannot read MPU6050 at 0x68 (error %u)\n", error);
    return false;
  }
  Serial.printf("WHO_AM_I = 0x%02X (expected 0x68)\n", id);
  if (writeRegister(0x6B, 0x80)) {
    Serial.println("MPU6050 reset failed.");
    return false;
  }
  delay(100);
  if (writeRegister(0x6B, 0x01) ||  // Wake with the gyro clock.
      writeRegister(0x1A, 0x03) ||  // Low-pass filter at about 44 Hz.
      writeRegister(0x19, 9) ||     // 100 Hz output with the filter enabled.
      writeRegister(0x1B, 0x10) ||  // Gyroscope range +/-1000 deg/s.
      writeRegister(0x1C, 0x10)) {  // Accelerometer range +/-8 g.
    Serial.println("MPU6050 configuration failed.");
    return false;
  }
  delay(100);
  return true;
}

bool readMPU(float& ax, float& ay, float& az, float& gx, float& gy, float& gz) {
  uint8_t data[14];
  uint8_t error = readRegisters(0x3B, data, sizeof(data));
  if (error) {
    Serial.printf("Motion register read failed (error %u)\n", error);
    return false;
  }
  ax = signedWord(data) / 4096.0f;
  ay = signedWord(data + 2) / 4096.0f;
  az = signedWord(data + 4) / 4096.0f;
  gx = signedWord(data + 8) / 32.8f;
  gy = signedWord(data + 10) / 32.8f;
  gz = signedWord(data + 12) / 32.8f;
  static uint32_t lastPrint = 0;
  if (millis() - lastPrint >= 500) {
    lastPrint = millis();
    Serial.printf("Accel g: %.2f %.2f %.2f | Gyro deg/s: %.1f %.1f %.1f\n", ax, ay, az, gx, gy, gz);
  }
  return true;
}
void receiveViewerHello() {
  int packetSize = udp.parsePacket();
  if (packetSize <= 0) return;

  char request[64];
  int length = udp.read(request, sizeof(request) - 1);
  while (udp.available() > 0) udp.read();
  if (length != packetSize) return;

  request[length] = '\0';
  if (strcmp(request, "TSC_BLOCK_HELLO") == 0) {
    uint32_t now=millis();
    if (!viewerPort || viewerIP != udp.remoteIP() || viewerPort != udp.remotePort() ||
        now-lastHelloMs >= VIEWER_LEASE_MS) {
      guidedViewer = false;
      guidedCue = GuidedIdle;
      viewerCuePending = true;
    }
    viewerIP = udp.remoteIP();
    viewerPort = udp.remotePort();
    lastHelloMs = now;
    return;
  }
  if (!viewerPort || viewerPort != udp.remotePort() || viewerIP != udp.remoteIP() || millis()-lastHelloMs >= VIEWER_LEASE_MS) return;

  if (strcmp(request, "TSC_CAL,ARM") == 0 || strcmp(request, "TSC_CAL,LOCK") == 0) {
    guidedViewer = true;
    guidedArmed = strcmp(request, "TSC_CAL,ARM") == 0;
    guidedLeaseAt = millis();
    return;
  }

  const char prefix[] = "TSC_CAL_RESULT,";
  if (guidedCue != GuidedCapturing || strncmp(request, prefix, sizeof(prefix)-1) != 0) return;
  char *end;
  unsigned long token = strtoul(request+sizeof(prefix)-1, &end, 10);
  if (token != guidedToken || *end != ',') return;
  if (strcmp(end+1, "OK") == 0) guidedCue = GuidedSaved;
  else if (strcmp(end+1, "RETRY") == 0) guidedCue = GuidedRetry;
  else return;
  guidedCueStarted = millis();
}

void sendGuidedStatus(uint32_t now, const float* gravity) {
  if (now-lastGuidedStatus < 120) return;
  lastGuidedStatus = now;
  const char* status = guidedArmed ? "READY" : "LOCKED";
  switch (guidedCue) {
    case GuidedCapturing: status = "CAPTURE"; break;
    case GuidedSaved: status = "SAVED"; break;
    case GuidedRetry: status = "RETRY"; break;
    default: break;
  }
  if (udp.beginPacket(viewerIP,viewerPort)) {
    udp.printf("TSC_CAL_STATUS,%lu,%s",static_cast<unsigned long>(guidedToken),status);
    udp.endPacket();
  }
  if (gravity && udp.beginPacket(viewerIP,viewerPort)) {
    udp.printf("TSC_GRAVITY,%.6f,%.6f,%.6f",gravity[0],gravity[1],gravity[2]);
    udp.endPacket();
  }
}

void relayPhonePackets(bool viewerReady, uint32_t now) {
  // Limit the work per loop so phone traffic cannot monopolize the IMU sampler.
  if (phoneRelayListening) {
    for (int i = 0; i < 4; ++i) {
      int size = phoneUdp.parsePacket();
      if (size <= 0) break;
      ++phoneDatagrams;

      uint8_t payload[512];
      int length = phoneUdp.read(payload, sizeof(payload));
      while (phoneUdp.available() > 0) {
        uint8_t discard[64];
        if (phoneUdp.read(discard, sizeof(discard)) <= 0) break;
      }
      if (viewerReady && length == size && udp.beginPacket(viewerIP, viewerPort)) {
        // Reuse the already-bound chest socket so both streams come from UDP 4210.
        udp.print("HIMU,");
        udp.write(payload, length);
        udp.endPacket();
      }
    }
  }

  if (viewerReady && now - lastRelayStatusMs >= 1000) {
    lastRelayStatusMs = now;
    if (udp.beginPacket(viewerIP, viewerPort)) {
      udp.printf("HIMU_STATUS,%u,%lu", phoneRelayListening ? 1u : 0u,
                 static_cast<unsigned long>(phoneDatagrams));
      udp.endPacket();
    }
  }
}

bool startUdpListeners(IPAddress address) {
  if (!udp.begin(UDP_PORT)) {
    Serial.println("Chest UDP could not bind port 4210.");
    return false;
  }
  phoneRelayListening = phoneUdp.begin(PHONE_UDP_PORT) != 0;
  Serial.print("Tracker IP: ");
  Serial.println(address);
  Serial.println(phoneRelayListening ? "Optional HyperIMU relay ready on UDP 5057." : "HyperIMU relay could not bind UDP 5057.");
  return true;
}

bool updateWiFi(uint32_t now) {
  if (!JOIN_PHONE_HOTSPOT) return WiFi.softAPgetStationNum() > 0;

  IPAddress address = WiFi.localIP();
  bool hasAddress = WiFi.status() == WL_CONNECTED && address != IPAddress(0, 0, 0, 0);
  if (stationUdpReady && (!hasAddress || address != stationAddress)) {
    udp.stop();
    phoneUdp.stop();
    stationUdpReady = false;
    phoneRelayListening = false;
    viewerPort = 0;
  }
  if (!hasAddress) {
    if (now - lastStationAttempt >= 10000) {
      lastStationAttempt = now;
      Serial.println("Waiting for the phone hotspot. Check its name, password, and 2.4 GHz setting.");
      WiFi.reconnect();
    }
    return false;
  }
  if (!stationUdpReady && now - lastUdpAttempt >= 1000) {
    lastUdpAttempt = now;
    stationAddress = address;
    stationUdpReady = startUdpListeners(address);
  }
  return stationUdpReady;
}


constexpr int FRONT=25, SIDE=27, BUZZ=26, CAL=32, BAT=33, ADC_PIN=34;

// Minimal independent OTA service. It never changes the motion filter,
// viewer lease, UDP data streams, or calibration/button state.
bool recoveryOTA = false;
bool otaStarted = false;
IPAddress otaIP;
uint32_t lastOTAPoll = 0;

void configureOTA() {
  ArduinoOTA.setHostname("chest-tracker");
  ArduinoOTA.setPort(3232);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.onStart([]() {
    digitalWrite(BUZZ, LOW);
    analogWrite(FRONT, 255);
    analogWrite(SIDE, 0);
    Serial.println("Firmware upload started. Keep power on.");
  });
  ArduinoOTA.onProgress([](unsigned int done, unsigned int total) {
    if (total) analogWrite(SIDE, (uint32_t)((uint64_t)done * 255 / total));
  });
  ArduinoOTA.onEnd([]() {
    Serial.println("Firmware upload complete. Restarting.");
  });
  ArduinoOTA.onError([](ota_error_t error) {
    Serial.printf("OTA error %u\n", (unsigned)error);
    analogWrite(SIDE, 0);
  });
}

void serviceOTA() {
  // Poll at 100 Hz at most. OTA is independent of the viewer's UDP sockets.
  // A firmware transfer pauses tracking until it finishes or fails.
  uint32_t now = millis();
  if (now - lastOTAPoll < 10) return;
  lastOTAPoll = now;
  bool apMode = recoveryOTA || !JOIN_PHONE_HOTSPOT;
  IPAddress ip = apMode ? WiFi.softAPIP() : WiFi.localIP();
  bool connected = (apMode || WiFi.status() == WL_CONNECTED) &&
                   ip != IPAddress(0, 0, 0, 0);
  if (otaStarted && (!connected || ip != otaIP)) {
    ArduinoOTA.end();
    otaStarted = false;
  }
  if (connected && !otaStarted) {
    ArduinoOTA.begin();
    otaIP = ip;
    otaStarted = true;
    Serial.print("OTA chest-tracker available at ");
    Serial.println(ip);
  }
  if (otaStarted) ArduinoOTA.handle();
}

void startRecoveryOTA() {
  recoveryOTA = true;
  WiFi.mode(WIFI_AP);
  IPAddress ip(192, 168, 4, 1);
  if (!WiFi.softAPConfig(ip, ip, IPAddress(255,255,255,0)) ||
      !WiFi.softAP("Chest-Update", AP_PASSWORD)) {
    Serial.println("Recovery AP failed. Power-cycle to retry.");
    analogWrite(SIDE, 255);
    return;
  }
  Serial.println("Recovery mode: join Chest-Update. OTA IP 192.168.4.1.");
}


class Button {
  bool raw=false;
  uint32_t changed=0;
public:
  bool held=false;
  bool update(int pin, uint32_t now) {
    bool reading=digitalRead(pin)==LOW;
    if (reading!=raw) { raw=reading; changed=now; }
    if (held==raw || now-changed<25) return false;
    held=raw;
    return true;
  }
};
Button calKey, batKey;
bool imuOK=false, calibrating=true, linked=false;
bool manualCalibration=false, completionBeep=false;
uint32_t calibrationCueStart=0, completionBeepStart=0;
constexpr uint32_t CAL_PULSE_MS=100;
constexpr uint32_t CAL_COMPLETE_BEEP_MS=750;
uint32_t lastBattery=0, lastRetry=0, lastChirp=0, beepStart=0, beepLength=0;
uint32_t lastSampleUs=0, lastTx=0;
float volts=0;
constexpr int CAL_SAMPLES=200;
int stillCount=0;
bool calibrationOutOfRange=false;
float firstAccel[3], firstGyro[3];
float bias[3], gyroSum[3], gravitySum[3], gravityRef[3];
float latestAccel[3], latestGyro[3];
bool motionSamplePending=false;
float gravityMagnitude=1.0f;
float w=1,x=0,y=0,z=0;

void beep(uint32_t duration) {
  beepStart=millis(); beepLength=duration;
}

void resetWindow() {
  stillCount=0;
  for(int i=0;i<3;i++) gyroSum[i]=gravitySum[i]=0;
}

void startCalibration() {
  calibrating=true;
  calibrationOutOfRange=false;
  resetWindow();
  Serial.println("Hold the tracker still in the desired neutral pose.");
}

float distanceSquared(const float a[3], const float b[3]) {
  float dx=a[0]-b[0], dy=a[1]-b[1], dz=a[2]-b[2];
  return dx*dx+dy*dy+dz*dz;
}

void updateMotion(float dt) {
  float a[3],g[3];
  if(!readMPU(a[0],a[1],a[2],g[0],g[1],g[2])) {
    motionSamplePending=false;
    imuOK=false;
    startCalibration();
    return;
  }
  // Keep the measured sensor axes before the orientation filter modifies the gyro.
  for(int i=0;i<3;i++) {
    latestAccel[i]=a[i]*9.80665f;
    latestGyro[i]=g[i]*DEG_TO_RAD;
  }
  motionSamplePending=true;
  float norm=sqrtf(a[0]*a[0]+a[1]*a[1]+a[2]*a[2]);
  if(calibrating) {
    // Allow a steady sensor offset while rejecting changes in pose and angular rate.
    constexpr float zero[3]={0,0,0};
    calibrationOutOfRange=fabsf(norm-1)>0.25f || distanceSquared(g,zero)>12.0f*12.0f;
    if(calibrationOutOfRange) {
      resetWindow();
      return;
    }
    if(stillCount && (distanceSquared(a,firstAccel)>0.06f*0.06f ||
                      distanceSquared(g,firstGyro)>2.5f*2.5f)) resetWindow();
    if(stillCount==0) {
      for(int i=0;i<3;i++) { firstAccel[i]=a[i]; firstGyro[i]=g[i]; }
    }
    for(int i=0;i<3;i++) { gyroSum[i]+=g[i]; gravitySum[i]+=a[i]; }
    if(++stillCount<CAL_SAMPLES) return;
    float length=sqrtf(gravitySum[0]*gravitySum[0]+gravitySum[1]*gravitySum[1]+gravitySum[2]*gravitySum[2]);
    gravityMagnitude=length/stillCount;
    for(int i=0;i<3;i++) {
      bias[i]=gyroSum[i]/stillCount;
      gravityRef[i]=gravitySum[i]/length;
    }
    w=1; x=y=z=0; calibrating=false;
    if(manualCalibration) {
      manualCalibration=false;
      completionBeep=true;
      completionBeepStart=millis();
    } else if(linked && !beepLength) beep(150);
    Serial.println("Neutral pose saved.");
    return;
  }
  if(dt>0.05f) return;
  for(int i=0;i<3;i++) g[i]=(g[i]-bias[i])*DEG_TO_RAD;
  if(fabsf(norm-gravityMagnitude)<0.10f) {
    // Predicted gravity in the current sensor frame: transpose(R(q)) * neutral gravity.
    float u=gravityRef[0],v=gravityRef[1],s=gravityRef[2];
    float px=(1-2*(y*y+z*z))*u+2*(x*y+w*z)*v+2*(x*z-w*y)*s;
    float py=2*(x*y-w*z)*u+(1-2*(x*x+z*z))*v+2*(y*z+w*x)*s;
    float pz=2*(x*z+w*y)*u+2*(y*z-w*x)*v+(1-2*(x*x+y*y))*s;
    float gain=1.5f/norm;
    g[0]+=gain*(a[1]*pz-a[2]*py);
    g[1]+=gain*(a[2]*px-a[0]*pz);
    g[2]+=gain*(a[0]*py-a[1]*px);
  }
  float h=0.5f*dt, W=w,X=x,Y=y,Z=z;
  w+=h*(-X*g[0]-Y*g[1]-Z*g[2]);
  x+=h*( W*g[0]+Y*g[2]-Z*g[1]);
  y+=h*( W*g[1]+Z*g[0]-X*g[2]);
  z+=h*( W*g[2]+X*g[1]-Y*g[0]);
  float n=sqrtf(w*w+x*x+y*y+z*z);
  w/=n; x/=n; y/=n; z/=n;
}

void readBattery() {
  uint32_t total=0;
  for(int i=0;i<8;i++) total+=analogReadMilliVolts(ADC_PIN);
  volts=total*0.002f/8;
}

int batteryDuty() {
  // Visual indicator tuned to look dim at 3.70 V and bright at 4.20 V.
  float t=constrain((volts-3.50f)/0.70f,0.0f,1.0f);
  return lroundf(5+250*t*t);
}

void setup() {
  Serial.begin(115200);
  pinMode(CAL,INPUT_PULLUP); pinMode(BAT,INPUT_PULLUP);
  pinMode(FRONT,OUTPUT); pinMode(SIDE,OUTPUT); pinMode(BUZZ,OUTPUT);
  analogWrite(SIDE,0); analogWrite(FRONT,0);
  digitalWrite(BUZZ,HIGH);
  delay(160);
  digitalWrite(BUZZ,LOW);
  configureOTA();
  // Hold CAL and BAT while switching on to enter standalone OTA recovery.
  if (digitalRead(CAL) == LOW && digitalRead(BAT) == LOW) {
    delay(40);
    if (digitalRead(CAL) == LOW && digitalRead(BAT) == LOW) {
      startRecoveryOTA();
      return;
    }
  }
  analogSetPinAttenuation(ADC_PIN,ADC_11db);
  readBattery();
  Wire.begin(SDA_PIN,SCL_PIN,100000);
  if (JOIN_PHONE_HOTSPOT) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(HOTSPOT_NAME, HOTSPOT_PASSWORD);
    lastStationAttempt = millis();
    Serial.printf("Joining phone hotspot: %s\n", HOTSPOT_NAME);
  } else {
    WiFi.mode(WIFI_AP);
    IPAddress ap(192,168,4,1);
    if (!WiFi.softAPConfig(ap,ap,IPAddress(255,255,255,0)) ||
        !WiFi.softAP(AP_NAME,AP_PASSWORD) || !startUdpListeners(ap)) {
      Serial.println("Wi-Fi startup failed; retrying.");
      delay(1000); ESP.restart();
    }
    Serial.println("Join TSC Project and start the Processing viewer.");
  }
  imuOK=startMPU();
  startCalibration();
}

void loop() {
  if (recoveryOTA) {
    uint32_t phase = millis() % 1500;
    analogWrite(FRONT, (phase < 110 || (phase >= 230 && phase < 340)) ? 230 : 0);
    serviceOTA();
    delay(1);
    return;
  }
  serviceOTA();
  bool joined = updateWiFi(millis());
  if (joined) receiveViewerHello();
  uint32_t now=millis();
  bool justJoined=joined && !linked;
  if(joined!=linked) {
    linked=joined;
    beep(0); lastChirp=now;
    if(!linked) {
      viewerPort=0;
      viewerCuePending=viewerCueActive=false;
    }
  }
  if(!linked && now-lastChirp>=3000) { lastChirp=now; beep(45); }
  bool guidedConnected = linked && guidedViewer && now-guidedLeaseAt < 3500;
  if (guidedCue == GuidedCapturing && (!guidedConnected || now-guidedCueStarted >= 10000)) {
    guidedCue = GuidedRetry;
    guidedCueStarted = now;
  }
  if ((guidedCue == GuidedSaved || guidedCue == GuidedRetry) && now-guidedCueStarted >= 1800) guidedCue = GuidedIdle;
  if(calKey.update(CAL,now) && calKey.held) {
    if (guidedConnected) {
      if (guidedArmed && imuOK && !calibrating && guidedCue != GuidedCapturing &&
          (guidedCue == GuidedIdle || now-guidedCueStarted >= CAL_COMPLETE_BEEP_MS)) {
        if (++guidedToken == 0) ++guidedToken;
        guidedCue = GuidedCapturing;
        guidedCueStarted = now;
        beep(0);
      }
    } else {
      manualCalibration=true;
      completionBeep=false;
      calibrationCueStart=now;
      startCalibration();
    }
  }
  if(batKey.update(BAT,now)) {
    beep(batKey.held ? 75 : 35);
    if(batKey.held) { readBattery(); lastBattery=now; }
  }
  if(now-lastBattery>=250) { lastBattery=now; readBattery(); }
  analogWrite(SIDE,batKey.held ? batteryDuty() : 0);
  if(beepLength && millis()-beepStart>=beepLength) beep(0);
  if(!imuOK && now-lastRetry>=1500) {
    lastRetry=now;
    imuOK=startMPU();
    if(!imuOK) Serial.println("Check MPU6050 at 0x68 on GPIO21/22.");
  }
  uint32_t us=micros();
  uint32_t elapsed=us-lastSampleUs;
  if(imuOK && elapsed>=10000) {
    lastSampleUs=us;
    updateMotion(elapsed*1e-6f);
  }
  bool viewerReady = linked && viewerPort && now-lastHelloMs<VIEWER_LEASE_MS;
  if(viewerReady && now-lastTx>=20) {
    lastTx=now;
    char line[112];
    // Use an extended state token so earlier viewers still receive LIVE and IMU packets.
    char state[12];
    if(imuOK && calibrating) snprintf(state,sizeof(state),"CAL:%d",
                                     calibrationOutOfRange ? -1 : 100*stillCount/CAL_SAMPLES);
    else strcpy(state,imuOK ? "LIVE" : "IMU");
    snprintf(line,sizeof(line),"TSC1,%s,%.6f,%.6f,%.6f,%.6f,%.3f",state,w,x,y,z,volts);
    if(udp.beginPacket(viewerIP,viewerPort)) { udp.print(line); udp.endPacket(); }
    // A separate packet keeps the existing TSC1 orientation protocol compatible.
    if(imuOK && motionSamplePending) {
      motionSamplePending=false;
      snprintf(line,sizeof(line),"TSC_IMU,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f",
               latestAccel[0],latestAccel[1],latestAccel[2],latestGyro[0],latestGyro[1],latestGyro[2]);
      if(udp.beginPacket(viewerIP,viewerPort)) { udp.print(line); udp.endPacket(); }
    }
  }
  relayPhonePackets(viewerReady,now);
  if (viewerReady && guidedConnected) sendGuidedStatus(now,imuOK && !calibrating ? gravityRef : nullptr);
  if(justJoined) beep(220);
  uint32_t cueNow=millis();
  bool captureCue=guidedCue==GuidedCapturing;
  bool calibrationCue=captureCue || (manualCalibration && imuOK);
  uint32_t cueStart=captureCue ? guidedCueStarted : calibrationCueStart;
  bool pulseOn=((cueNow-cueStart)/CAL_PULSE_MS)%2==0;
  if(completionBeep && cueNow-completionBeepStart>=CAL_COMPLETE_BEEP_MS) completionBeep=false;
  uint32_t resultAge=cueNow-guidedCueStarted;
  bool savedTone=guidedCue==GuidedSaved && resultAge<CAL_COMPLETE_BEEP_MS;
  bool retryTone=guidedCue==GuidedRetry && (resultAge<90 || (resultAge>=180 && resultAge<270));
  // HELLO keepalives reuse the lease. Only a new session requests this cue.
  // Calibration and battery cues take precedence over the connection cue.
  bool viewerCueAllowed=viewerReady && guidedCue==GuidedIdle && !calibrationCue && !completionBeep && !beepLength;
  if(viewerCuePending && viewerCueAllowed) {
    viewerCuePending=false;
    viewerCueActive=true;
    viewerCueStarted=cueNow;
  }
  if(viewerCueActive && (!viewerCueAllowed || cueNow-viewerCueStarted>=VIEWER_CUE_MS)) viewerCueActive=false;

  int front=55;
  if(!linked) front=lroundf(10+225*(0.5f-0.5f*cosf(TWO_PI*(cueNow%1800)/1800.0f)));
  if(viewerCueActive) front=220;
  if(calibrationCue) front=pulseOn ? 220 : 0;
  analogWrite(FRONT,front);
  digitalWrite(BUZZ,(savedTone || retryTone || completionBeep || (calibrationCue ? pulseOn : (viewerCueActive || beepLength!=0))) ? HIGH : LOW);
  delay(1);
}
