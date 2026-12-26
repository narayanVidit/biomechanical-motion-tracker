#include <Wire.h>

// Default MPU6050 I2C address. No AD0 setting or address scan.
constexpr uint8_t MPU = 0x68;

uint8_t readRegisters(uint8_t reg, uint8_t *buffer, uint8_t count) {
  Wire.beginTransmission(MPU);
  Wire.write(reg);
  uint8_t error = Wire.endTransmission(false);
  if (error) return error;
  if (Wire.requestFrom(MPU, count) != count) return 100;
  for (uint8_t i = 0; i < count; i++) buffer[i] = Wire.read();
  return 0;
}

int16_t signedWord(const uint8_t *p) {
  return static_cast<int16_t>((uint16_t(p[0]) << 8) | p[1]);
}

bool ready = false;

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22, 100000);
}

void loop() {
  if (!ready) {
    uint8_t id = 0;
    uint8_t error = readRegisters(0x75, &id, 1);
    if (error) {
      Serial.printf("Cannot read MPU6050 at default 0x68 (error %u). Check power, GND, SDA=21, SCL=22.\n", error);
      delay(1000);
      return;
    }
    Serial.printf("WHO_AM_I = 0x%02X (MPU6050 expected 0x68)\n", id);
    Wire.beginTransmission(MPU);
    Wire.write(0x6B);
    Wire.write(0x01);  // Wake sensor.
    uint8_t wakeError = Wire.endTransmission();
    if (wakeError) {
      Serial.printf("Wake write failed (error %u)\n", wakeError);
      delay(1000);
      return;
    }
    delay(100);
    ready = true;
  }

  uint8_t data[14];
  uint8_t error = readRegisters(0x3B, data, sizeof(data));
  if (error) {
    Serial.printf("Motion register read failed (error %u)\n", error);
    ready = false;
    delay(500);
    return;
  }
  Serial.printf("Accel XYZ: %6d %6d %6d   Gyro XYZ: %6d %6d %6d\n",
                signedWord(data), signedWord(data+2), signedWord(data+4),
                signedWord(data+8), signedWord(data+10), signedWord(data+12));
  delay(200);
}
