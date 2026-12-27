# From power-on to a live shoulder estimate

[Project overview](../README.md) · [Hardware](../hardware/README.md) · [Recording workflow](../software/capture/README.md)

For a first build, check the [chest circuit and power connections](../hardware/README.md#chest-unit-circuit) before plugging in USB. The [HyperIMU installation guide](hyperimu.md) covers the Android phone, network settings and a live sensor test.

## Choose the firmware

| Sketch | Intended use |
|---|---|
| [MPU6050_Raw_Test](../firmware/MPU6050_Raw_Test) | Bring up the chest IMU over I²C and inspect serial output. |
| [TSC_Tracker](../firmware/TSC_Tracker) | Original guided tracking firmware. Use USB for updates. |
| [TSC_Tracker_OTA](../firmware/TSC_Tracker_OTA) | Same chest telemetry and guided controls, plus wireless firmware updates for an enclosed ESP32. |

Use the Arduino IDE with the ESP32 board package and the board profile matching your DevKit. The sketches use the ESP32 core, Wire, WiFi, WiFiUDP and, for the wireless update build, ArduinoOTA. Keep each sketch inside its matching folder.

From the project root, prepare the OTA sketch with PowerShell. Run the copy once, before editing your private settings.

```powershell
Set-Location firmware\TSC_Tracker_OTA
if (!(Test-Path secrets.h)) { Copy-Item secrets.example.h secrets.h }
```

1. In `secrets.h`, set `HOME_WIFI_NAME` and `HOME_WIFI_PASSWORD` for the network you use. For the alternate network, fill in the `PHONE_HOTSPOT_` values and switch `USE_ORIGINAL_PHONE_HOTSPOT` to `true`.
2. Set private, distinct `AP_PASSWORD` and `OTA_PASSWORD` values. The former must contain 8–63 characters and the latter at least 8. Both are required for this build. Keep `JOIN_PHONE_HOTSPOT` true to join an existing network. False selects the ESP32 access point.
3. Open `TSC_Tracker_OTA.ino`. Use an OTA-capable partition scheme and USB for the first upload to a new board. Open Serial Monitor at 115200 baud. Watch for the tracker address and the neutral-pose message. Allow 200 steady readings for the initial gyro bias estimate. Movement can restart the window.
4. Later, select the `chest-tracker` network port in the IDE. Use the OTA password of the firmware currently running on the board. For the OTA recovery mode, hold **Calibrate** and **Battery** together during power-on, then connect to `Chest-Update` with the AP password. The recovery address is `192.168.4.1`. Power-cycle normally to return to tracking.

For the USB-only sketch, copy its own template and fill `HOTSPOT_NAME`, `HOTSPOT_PASSWORD` and `AP_PASSWORD`. The USB-only build removes OTA capability if flashed over the update service. Do not upload a sketch until its settings are correct for your device.

## Mount the chest unit

<p align="center">
  <a href="images/chest-harness-render.png"><img src="images/chest-harness-render.png" width="400" alt="Mannequin with the chest unit over the sternum and a smartphone on the right upper arm"></a>
</p>

Center the enclosure over the sternum with the indicator facing out. The upper straps pass over the shoulders and the side straps wrap around the torso. Check that the enclosure follows the chest when you turn. If the shell shifts independently, the tracker reads that movement as torso rotation.

## Connect the upper-arm sensor

1. Secure the phone on the right upper arm between shoulder and elbow. Keep both mounts fixed throughout the session.
2. Join the laptop, phone and ESP32 to the same trusted local network. [Install and configure HyperIMU](hyperimu.md) with Accelerometer (including gravity), Gyroscope and optionally Magnetometer. Send CSV over UDP to the **laptop's IPv4 address on port 5057**.
3. Open [TSC_Block_Stable.pde](../software/processing/TSC_Block_Stable/TSC_Block_Stable.pde) in Processing 4, Java mode. Keep the other tabs and the `data` folder beside it. Run the sketch and press **T** to enter the ESP32 address from Serial Monitor. Processing stores the address in a local `tracker-ip.txt`.
4. Tap the HyperIMU wheel to start streaming and keep the phone still while the receiver identifies the sensor groups. Check for live chest and phone signals. If the phone stays offline, see [connection checks and the optional ESP32 relay](hyperimu.md#troubleshooting).

For recording, close Processing and launch [Start_Record.cmd](../software/capture/Start_Record.cmd). The recorder reuses the saved address or prompts for one. Its default browser dashboard runs at `http://127.0.0.1:8766`. Repeat the three poses in whichever receiver owns the session.

## Capture the mounting alignment

Press the physical **Calibrate** button once in each pose and hold the pose through the cue. A long beep confirms acceptance. Two short beeps request another attempt.

| Step | Pose | What it establishes |
|---|---|---|
| 1 | Upright, arm relaxed at the side, thumb forward | Neutral orientations and vertical axes |
| 2 | Bow forward about 30° with the arm held against the torso | A common rightward axis for both sensor mounts |
| 3 | Upright, reach forward to shoulder height, elbow straight, thumb up | A check and refinement of the arm frame |

Return to neutral. A slow forward raise should mainly increase flexion. A sideways raise should mainly increase abduction. Bow with the arm held against the body and check that the relative estimate remains close to neutral. These are qualitative checks.

## Troubleshooting

| Symptom | First check |
|---|---|
| Chest never reaches LIVE | Check the serial output, address 0x68, wiring, stable power and the stationary startup window. |
| Chest live, phone waiting | Check the laptop destination, port 5057 and CSV sensor selection. Hold still. Close any other receiver. |
| Address changed after switching networks | Press **T** in Processing or launch `python record.py --tracker <address>` in the capture folder. |
| Repeated rejected bow | Keep the upper arm against the body and bow straight ahead. Both units should turn together. |
| Phone columns identified incorrectly | Press **O** in Processing, hold still, then repeat calibration. **C** restarts the guided sequence. **R** re-centers the phone preview only. |
| Drift after rapid motion | Recheck both straps, return to neutral and recalibrate. The chest has no absolute heading reference. |
| Saved pose lost after a disconnect | Verify both streams, then repeat alignment. A gap can invalidate the prior calibration. |

Keep the network private. The motion datagrams are plain UDP and the viewer lease is a routing mechanism. The OTA password protects the update service separately.
