# From sensor axes to shoulder motion

[Setup](setup.md) · [Firmware](../firmware/TSC_Tracker_OTA/TSC_Tracker_OTA.ino) · [Processing estimator](../software/processing/TSC_Block_Stable/ShoulderTracker.pde) · [Python estimator](../software/capture/imu.py)

## What the two sensors measure

A phone on the upper arm rotates when the wearer turns their whole body, even if the arm stays still against the ribs. The chest unit supplies a moving reference. Once the sensor frames are aligned, a rotation shared by both segments cancels in the relative orientation.

### Chest filter

The MPU6050 is configured for ±8 g and ±1000°/s with sensitivities of 4096 counts/g and 32.8 counts/(°/s). The digital low-pass filter is enabled with register `0x1A = 0x03`. The sample-rate divider is 9 for a nominal 100 Hz sensor output. The firmware polls at intervals of at least 10 ms and transmits the latest orientation and raw sample at intervals of at least 20 ms. The network therefore carries at most about 50 updates/s per chest stream.

At startup the firmware collects 200 stationary readings. The mean gyro reading estimates bias and the normalized acceleration sum sets a gravity reference. After subtracting bias, the filter integrates angular velocity. When the measured acceleration magnitude lies within 0.10 g of its stationary value, the cross product of measured and predicted gravity supplies proportional feedback.

$$
\boldsymbol\omega_c = \boldsymbol\omega - \mathbf b
 + k(\hat{\mathbf a}\times\hat{\mathbf g}_{pred}),\qquad
q_{k+1}=\operatorname{normalize}\left(q_k+\tfrac{\Delta t}{2}q_k\otimes[0,\boldsymbol\omega_c]\right)
$$

The gain is 1.5 inside the gate and zero outside it. Filter steps longer than 50 ms are skipped. The raw packet is captured before the filter modifies the gyro. Gravity constrains tilt, but rotating about vertical leaves gravity unchanged. This explains why heading drift can persist even when roll and pitch return close to their initial values.

### Phone filter

The phone sends acceleration in m/s² and angular rate in rad/s. Magnetic field in µT is optional. The receiver uses stationary magnitudes to infer channel order, estimates gyro bias and integrates a quaternion with gravity feedback. In the Python recorder, eight consistent startup packets are needed. With magnetic data, the filter checks field magnitude, horizontal component and consistency with the reference before applying a gradual heading correction. The `mag_yaw` field records whether correction is active. A phone magnetometer cannot independently measure the chest heading.

The [stable Processing receiver](../software/processing/TSC_Block_Stable/TSC_Block_Stable.pde) timestamps packets on a receiver thread and drains a bounded queue during drawing. [PhoneOrientation.pde](../software/processing/TSC_Block_Stable/PhoneOrientation.pde) can use valid sender intervals. The [recorder](../software/capture/record.py) uses the laptop's monotonic receipt clock for both streams. Network delay and jitter remain part of the timing uncertainty.

## Mounting calibration

Quaternions use scalar-first order `(w, x, y, z)`. Body axes are **X right, Y forward, Z up**. Each stationary pose averages sign-aligned unit quaternions so equivalent representations $q$ and $-q$ reinforce one another.

1. **Neutral** establishes a reference $q_{i,0}$ and up direction for each sensor.
2. **Forward bow** estimates a common right axis. Each segment must turn 12–65° and the two turn magnitudes must agree within 15°. The right-axis estimate is projected onto the plane perpendicular to up.
3. **Forward raise** checks that the chest remains within 15° of upright and the relative rotation is 40–120° with an appropriate axis. This refines the upper-arm alignment.

For a sensor with alignment rotation $A_i$, its calibrated segment rotation is

$$
Q_i=A_i\otimes q_{i,0}^{-1}\otimes q_i\otimes A_i^{-1}.
$$

Both receivers pair the latest phone orientation with a nearest chest orientation within 80 ms for the live shoulder estimate. With $Q_c$ and $Q_a$ in the same body frame,

$$
q_{rel}=Q_c^{-1}\otimes Q_a,\qquad
\mathbf u=R(q_{rel})[0,0,-1]^T .
$$

## Angle convention

Let $h=\sqrt{u_x^2+u_y^2}$ and let $\theta=\operatorname{atan2}(h,-u_z)$ expressed in degrees. The dashboard resolves this swing into the forward and lateral directions.

| Display | Computation | Positive direction |
|---|---|---|
| Elevation | $\theta$ | Away from arm-down |
| Flexion | $\theta u_y/h$ | Forward |
| Abduction | $\theta u_x/h$ | Rightward |
| Axial rotation | Wrapped $2\operatorname{atan2}(q_z,q_w)$ from $q_{rel}$, in degrees | Inward for the right arm |

Near neutral the two swing components go to zero. At elevation ≥177° the software suppresses the ambiguous decomposition. These values describe upper-arm movement relative to the thorax. The model uses a swing and twist convention, so substituting a generic yaw–pitch–roll sequence would change the result. The system has no separate scapular sensor.

## UDP and recording reference

| Direction | Payload | Interpretation |
|---|---|---|
| Laptop → ESP32, port 4210 | `TSC_BLOCK_HELLO` | Renew the active viewer's four-second lease |
| ESP32 → viewer | `TSC1,state,w,x,y,z,V` | State, orientation and battery voltage. Live pose uses `LIVE`, startup uses `CAL:n` and a missing sensor gives `IMU` |
| ESP32 → viewer | `TSC_IMU,ax,ay,az,gx,gy,gz` | Acceleration including gravity in m/s², angular rate in rad/s |
| ESP32 → viewer | `TSC_GRAVITY,x,y,z` | Unit gravity reference for mounting calibration |
| Laptop ↔ ESP32 | `TSC_CAL,ARM` or `TSC_CAL,LOCK`, `TSC_CAL_STATUS,id,state`, `TSC_CAL_RESULT,id,OK` or `RETRY` | Match a button capture to the corresponding proposal and device acknowledgement |
| HyperIMU → laptop, port 5057 | CSV, six or nine sensor values, optional timestamp | Phone sensor vectors |
| ESP32 → viewer | `HIMU, …` and `HIMU_STATUS, …` | Optional relayed phone stream and status |

The [capture guide](../software/capture/README.md) lists each file and unit. [fusion.py](../software/capture/fusion.py) maps camera time to recorder time with $t_r=a t_v+b$. One marker sets the offset with $a=1$. Two markers estimate both parameters. An implied scale outside 0.97–1.03 is rejected. The resampler uses shortest-arc quaternion interpolation and declines to bridge gaps over 250 ms. Endpoints have a 75 ms tolerance.

In camera-assisted reconstruction the camera supplies torso heading when available. Default IMU blending weights are 0.60 for torso tilt and 0.65 for right upper-arm direction. They are configuration choices, not accuracy scores. In [IMU-only mode](../software/capture/imu_run.py) acceleration periodicity drives an inferred treadmill gait. The rig cannot establish which foot struck the belt from the chest signal alone.
