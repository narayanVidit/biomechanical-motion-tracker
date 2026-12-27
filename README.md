# Biomechanical Motion Tracker

**How much of an arm swing comes from the shoulder, and how much comes from the torso turning with it?** This wearable estimates the orientation of the right upper arm relative to the chest. An ESP32 reads a chest-mounted MPU6050. A phone on the upper arm provides a second inertial stream through HyperIMU. Both streams reach a laptop over local Wi-Fi.

[Run the tracker](docs/setup.md) · [Circuit diagram](hardware/README.md#chest-unit-circuit) · [Install HyperIMU](docs/hyperimu.md) · [Explore the CAD](hardware/README.md) · [See the results](experiments/README.md) · [Watch the assembly](assembly/Tracker_Assembly.mp4)

<p align="center">
  <a href="docs/images/chest-unit-powered.webp"><img src="docs/images/chest-unit-powered.webp" width="32%" alt="Powered white chest unit with the red indicator lit and black straps attached"></a>
  <a href="docs/images/chest-unit-interior.webp"><img src="docs/images/chest-unit-interior.webp" width="32%" alt="Open prototype with the ESP32 on perfboard, wiring and the 18650 cell"></a>
  <a href="docs/images/chest-harness-render.png"><img src="docs/images/chest-harness-render.png" width="32%" alt="Gray human rig with the tracker centered over the sternum and a smartphone strapped to the right upper arm"></a>
</p>

*The photos show the powered prototype and its [electronics](hardware/README.md#the-assembled-prototype). The Blender render shows [both sensor positions](docs/setup.md#mount-the-chest-unit) on the chest and right upper arm.*

## What the prototype demonstrated

During a treadmill trial, the wearable and a separate camera recorded the same movement. A 58-second reconstruction at 30 fps used calibrated chest and arm estimates on **1,740 of 1,740 frames**. Camera pose was available on **1,045 frames**. These counts describe data availability. Joint-angle accuracy still needs a reference measurement.

The Processing dashboard shows sensor signals, 3D orientation and shoulder estimates. The Python recorder saves timestamped acceleration, angular velocity, orientations and sync events. Offline processing combines those recordings with optional video and creates a keyframed Blender mannequin. In IMU-only mode the stride and uninstrumented limbs are modeled.

```mermaid
flowchart LR
    C["Chest MPU6050"] -->|I2C| E["ESP32"]
    E -->|"UDP 4210"| L["Laptop"]
    P["Right arm phone"] -->|"HyperIMU UDP 5057"| L
    L --> A["Processing dashboard"]
    L --> B["Python recorder"]
    B --> D["Offline reconstruction"]
    V["Optional camera video"] --> D
    D --> G["Signal plots and pose overlay"]
    D --> H["Blender rig"]
```

Use one live receiver at a time. Both listen for the phone on the same UDP port.

## Try it without the hardware

Run these commands from the repository root with Python 3. The checks use the standard library.

```powershell
python -m unittest discover -s tests -v
python experiments/verify_coverage.py
```

The first command exercises calibration, relative rotations, packet timing, recording and sync markers. The second reproduces the [five export summaries](experiments/README.md) from per-frame flags. For a complete software demo, generate an [eight-second synthetic take](experiments/README.md#synthetic-demo) and run the offline pipeline.

## Project map

| Area | Start here |
|---|---|
| Electronics and fabrication | [Chest circuit and wiring checks](hardware/README.md#chest-unit-circuit) · [Components, pin map and CAD](hardware/README.md) |
| Right-arm sensor | [HyperIMU installation, network settings and live test](docs/hyperimu.md) |
| Firmware | [ESP32 with OTA](firmware/TSC_Tracker_OTA), [USB-only baseline](firmware/TSC_Tracker) and [raw sensor test](firmware/MPU6050_Raw_Test) |
| Live visualization | [Processing sketch](software/processing/TSC_Block_Stable) and [guided setup](docs/setup.md) |
| Signal processing | [Coordinate frames, calibration, quaternion math and packet format](docs/methods.md) |
| Motion capture | [Recording, video synchronization, reconstruction and Blender workflow](software/capture/README.md) |
| Experiments | [Results, reproducible checks and validation plan](experiments/README.md) |
| Development | [Design decisions, failed approaches and earlier prototypes](docs/development.md) |
| Product visualization | [Blender scene, animation sources and assembly movie](assembly/README.md) |

## Project notes

**Vidit Narayan** · September–December 2026

This repository documents an engineering prototype for motion visualization. Clinical use, respiratory measurement and validated joint-angle accuracy are outside the demonstrated scope. Private recordings and local network settings stay outside version control. See [asset credits and reuse](docs/development.md#asset-credits-and-reuse).
