# Install HyperIMU and connect the right-arm sensor

[Tracker setup](setup.md) · [Chest circuit](../hardware/README.md#chest-unit-circuit) · [Recording workflow](../software/capture/README.md)

HyperIMU turns the Android phone on the right upper arm into the second motion sensor. It sends the phone's readings directly to the laptop over **UDP on port 5057**. The ESP32 sends chest data separately.

## 1. Install the Android app

On a phone with an accelerometer and a gyroscope, open [HyperIMU on Google Play](https://play.google.com/store/apps/details?id=com.ianovir.hyper_imu) or scan the code below. Tap **Install**, then **Open**. The [developer's illustrated guide](https://ianovir.com/works/mobile/hyperimu/hyperimu-help/) shows the main screen and menu.

<a href="https://play.google.com/store/apps/details?id=com.ianovir.hyper_imu"><img src="images/hyperimu-play.svg" width="180" alt="Scan to open HyperIMU on Google Play"></a>

The Processing sketch and Python recorder both receive HyperIMU packets directly. You do not need a separate HyperIMU server.

## 2. Find the laptop address

Connect the phone, laptop and ESP32 to the same trusted Wi-Fi network or hotspot. On Windows, open PowerShell on the laptop and run `ipconfig`. Under the connected **Wireless LAN adapter Wi-Fi**, find **IPv4 Address**. Ignore the default gateway and any disconnected or virtual adapters.

| Where you enter the address | Which address to use |
|---|---|
| HyperIMU on the phone | **Laptop IPv4** from `ipconfig`, for example `192.168.1.42` |
| Processing or the Python recorder on the laptop | **ESP32 IPv4** from Serial Monitor at 115200 baud |

The example address will vary by network. Check it again after changing hotspots. The recorder's browser address, `127.0.0.1`, only works on the laptop itself.

## 3. Configure HyperIMU

Open the app's side menu. In **Sensor List**, clear the existing selections, then choose the sensors below. Use the regular accelerometer because the tracker uses gravity to identify the sensor axes.

| Sensor | Selection | What it measures |
|---|---|---|
| Accelerometer | **On** | Acceleration including gravity, in m/s² |
| Gyroscope | **On** | Angular velocity in rad/s |
| Magnetometer or Magnetic Field | Optional | Magnetic field in µT for phone heading correction and plots |
| Linear Acceleration, Gravity, Orientation, uncalibrated variants and other sensors | Off | Extra groups can prevent detection |

In **Settings**, enter the following values. If the protocol selector appears on the main screen, select UDP there.

| Setting | Value for this tracker |
|---|---|
| Protocol | **UDP** with comma-separated values (CSV) |
| Server IP address | The laptop's Wi-Fi IPv4 address |
| Server Port number | **5057** |
| Sampling Rate | Start with **20 ms** between samples, about 50 samples per second |
| Header and trailer extras | Turn off timestamp, MAC address, battery information, GPS and NMEA for the first test |
| Prequel Packet | Off |
| Stay awake | Optional during a recording |

Open **Packet Preview**. Look for six numbers, or nine if you enabled the magnetometer. Here are two examples for a stationary phone lying screen-up. Each line represents a different configuration.

```csv
0.00,0.00,9.81,0.00,0.00,0.00
0.00,0.00,9.81,0.00,0.00,0.00,20.00,1.00,-40.00
```

The first three numbers here are acceleration and the next three are angular velocity. The last three, when present, are magnetic field. The receivers can identify the groups in a different order while the phone is still. They also accept a leading Unix timestamp in milliseconds and a trailing `;` or `#`.

## 4. Start the stream and check it

1. Start **one** laptop receiver. For a live preview, run [TSC_Block_Stable.pde](../software/processing/TSC_Block_Stable/TSC_Block_Stable.pde) in Processing 4, Java mode. Press **T** and enter the ESP32 address. For a recording, close Processing and run [Start_Record.cmd](../software/capture/Start_Record.cmd) with Python 3 installed.
2. Return to HyperIMU's main screen. Tap the **central wheel** to start streaming. Rest the phone on a table for a couple of seconds. Both receivers need eight consistent, stationary packets to identify the sensor groups and estimate gyro bias.
3. In Processing, look for **Phone IMU → Live**. Slowly tilt the phone. The phone model should follow while the chest model stays still. Check that **Chest unit** also reads **Live**. In the Python recorder, check **Phone IMU** and **Chest orientation** under **IMU streams** instead.
4. Secure the phone between the **right shoulder and elbow** as shown in the [mounting illustration](images/chest-harness-render.png). Keep the phone fixed in the strap and complete the [three calibration poses](setup.md#capture-the-mounting-alignment). Recalibrate if either mount moves.
5. When finished, stop any active recording, then tap the HyperIMU wheel again to stop streaming.

## Troubleshooting

| What you see | What to check |
|---|---|
| **Waiting for UDP** while the chest is live | Confirm the wheel is running, UDP is selected and the destination is the laptop's current IPv4 on port 5057. Check that the private network allows traffic between devices and permits the receiver's inbound UDP traffic. |
| **Hold phone still** never clears | Lay it flat. Check for ordinary Accelerometer and Gyroscope readings in Packet Preview. The acceleration magnitude should be near 9.81 m/s² and the gyroscope near zero. Try just those two sensors first. |
| **Phone UDP port unavailable** | Close the other receiver or a previous recorder window. Restart the one you want to use. |
| **Stream paused** | Check Packet Preview for six or nine numeric fields, remove extra groups and keep the app in the foreground. After a long interruption, hold still and repeat calibration. |
| Motion looks wrong after changing the sensor list | Press **O** in Processing to identify the groups again. Keep the phone still, then press **C** to restart calibration. |
| Magnetic plot is empty | Enable the magnetometer if available. Six-value tracking works without it, but phone heading can drift. |

**Optional relay.** If the phone cannot reach the laptop directly, first confirm the ESP32 reports `Optional HyperIMU relay ready on UDP 5057.` in Serial Monitor. With the receiver connected to the tracker, change only the HyperIMU server IP to the ESP32 address. Keep port `5057` and use one route at a time. Port `4210` belongs to the tracker connection.

Use a trusted network because the motion packets travel over plain UDP. For the parsing rules, see [PhoneOrientation.pde](../software/processing/TSC_Block_Stable/PhoneOrientation.pde) and [PhoneFilter in imu.py](../software/capture/imu.py).
