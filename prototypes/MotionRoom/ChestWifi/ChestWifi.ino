#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>

constexpr int SDA_PIN = 21;
constexpr int SCL_PIN = 22;
constexpr uint8_t MPU_ADDRESS = 0x68;  // AD0 connected to GND

constexpr uint8_t PWR_MGMT_1 = 0x6B;
constexpr uint8_t CONFIG = 0x1A;
constexpr uint8_t SMPLRT_DIV = 0x19;
constexpr uint8_t ACCEL_XOUT_H = 0x3B;
constexpr uint32_t SAMPLE_INTERVAL_MS = 10;

// Fill these in for a Wi-Fi network using a shared password.
#include "secrets.h"
constexpr uint16_t viewerPort = 5058;
WiFiUDP udp;
uint32_t lastSampleMs = 0;

bool writeRegister(uint8_t reg, uint8_t value);
bool startMPU();
int16_t readInt16();
bool readMPU(float& ax, float& ay, float& az, float& gx, float& gy, float& gz);

void setup();
void loop();
bool writeRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool startMPU() {
  if (!writeRegister(PWR_MGMT_1, 0x80)) return false;
  delay(100);

  // Select the gyro clock and wake the sensor.
  if (!writeRegister(PWR_MGMT_1, 0x01)) return false;
  delay(100);

  // Enable the digital low-pass filter and set the sample rate to 100 Hz.
  // Reset defaults leave the full-scale ranges at ±2 g and ±250 deg/s.
  return writeRegister(CONFIG, 0x03) &&
         writeRegister(0x1B, 0x10) &&  // gyro +/-1000 deg/s
         writeRegister(0x1C, 0x10) &&  // accel +/-8 g
         writeRegister(SMPLRT_DIV, 9);
}

int16_t readInt16() {
  uint16_t highByte = Wire.read();
  uint16_t lowByte = Wire.read();
  return static_cast<int16_t>((highByte << 8) | lowByte);
}

bool readMPU(float& ax, float& ay, float& az,
             float& gx, float& gy, float& gz) {
  Wire.beginTransmission(MPU_ADDRESS);
  Wire.write(ACCEL_XOUT_H);

  if (Wire.endTransmission(false) != 0 ||
      Wire.requestFrom(MPU_ADDRESS, static_cast<uint8_t>(14)) != 14) {
    return false;
  }

  ax = readInt16() / 4096.0f;
  ay = readInt16() / 4096.0f;
  az = readInt16() / 4096.0f;
  readInt16();  // Skip temperature.
  gx = readInt16() / 32.8f;
  gy = readInt16() / 32.8f;
  gz = readInt16() / 32.8f;
  return true;
}

void setup() {
  Serial.begin(115200);
  Wire.begin(SDA_PIN, SCL_PIN, 100000);

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);

  while (!startMPU()) {
    Serial.println("MPU6050 unavailable. Check SDA, SCL, power and AD0.");
    delay(1000);
  }

  Serial.println("MPU6050 ready.");
}

void loop() {


  uint32_t now = millis();
  if (WiFi.status() != WL_CONNECTED ||
      now - lastSampleMs < SAMPLE_INTERVAL_MS) {
    delay(1);
    return;
  }
  lastSampleMs = now;

  float ax, ay, az, gx, gy, gz;
  if (!readMPU(ax, ay, az, gx, gy, gz)) return;

  char packet[128];
  int length = snprintf(packet, sizeof(packet),
                        "%lu,%.4f,%.4f,%.4f,%.3f,%.3f,%.3f,1000",
                        static_cast<unsigned long>(now),
                        ax, ay, az, gx, gy, gz);

  if (length > 0 && length < static_cast<int>(sizeof(packet)) &&
      udp.beginPacket(viewerIP, viewerPort)) {
    udp.write(reinterpret_cast<const uint8_t*>(packet), length);
    udp.endPacket();
  }
}
