# Biomechanical Motion Tracker

**How much of an arm swing comes from the shoulder, and how much comes from the torso turning with it?** This wearable estimates the orientation of the right upper arm relative to the chest. An ESP32 reads a chest-mounted MPU6050. A phone on the upper arm provides a second inertial stream through HyperIMU. Both streams reach a laptop over local Wi-Fi.

[Run the tracker](docs/setup.md) · [Explore the CAD](hardware/README.md) · [See the results](experiments/README.md) · [Watch the assembly](assembly/Tracker_Assembly.mp4)

| Assembled chest unit | Base and strap mounts |
|:--:|:--:|
| ![White chest enclosure with central indicator, fasteners and strap slots](docs/images/closed.png) | ![Open chest base with mounting bosses, inserts and strap slots](docs/images/opened.png) |

*Blender renders of the 148 mm enclosure. The [assembly scene](assembly/Tracker_Assembly.blend) uses the print meshes and illustrative internal components.*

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
| Electronics and fabrication | [Components, GPIO assignments, dimensions and design revisions](hardware/README.md) |
| Firmware | [ESP32 with OTA](firmware/TSC_Tracker_OTA), [USB-only baseline](firmware/TSC_Tracker) and [raw sensor test](firmware/MPU6050_Raw_Test) |
| Live visualization | [Processing sketch](software/processing/TSC_Block_Stable) and [guided setup](docs/setup.md) |
| Signal processing | [Coordinate frames, calibration, quaternion math and packet format](docs/methods.md) |
| Motion capture | [Recording, video synchronization, reconstruction and Blender workflow](software/capture/README.md) |
| Experiments | [Results, reproducible checks and validation plan](experiments/README.md) |
| Development | [Design decisions, failed approaches and earlier prototypes](docs/development.md) |
| Product visualization | [Blender scene, animation sources and assembly movie](assembly/README.md) |

## Project notes

**Vidit Narayan** · September–December 2026

The project work included enclosure design, a literature review, hardware integration, firmware, software and testing.

This repository documents an engineering prototype for motion visualization. Clinical use, respiratory measurement and validated joint-angle accuracy are outside the demonstrated scope. Private recordings and local network settings stay outside version control. See [asset credits and reuse](docs/development.md#asset-credits-and-reuse).
