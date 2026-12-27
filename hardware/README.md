# Hardware and fabrication

[Project overview](../README.md) · [Circuit diagram](#chest-unit-circuit) · [Firmware setup](../docs/setup.md) · [Assembly animation](../assembly/Tracker_Assembly.mp4)

The tracker pairs a chest module with a smartphone on the right upper arm. The separate arm enclosure belongs to an earlier design that used a wired sensor.

## The assembled prototype

| Powered chest unit | Inside the enclosure |
|:--:|:--:|
| ![White printed shell with six screws, black straps and a lit indicator](../docs/images/chest-unit-powered.webp) | ![ESP32 on perfboard above the battery with the lid lifted](../docs/images/chest-unit-interior.webp) |

Six screws hold the lid to the brass inserts in the base. With the lid lifted, the ESP32 is visible in the middle of the shell, the 18650 cell sits below it and the charging port faces the right edge.

## Print files

| Lid and assembled shell | Base and strap mounts |
|:--:|:--:|
| ![Render of the chest enclosure with the lid fitted](../docs/images/closed.png) | ![Render of the empty base with mounting bosses, inserts and strap slots](../docs/images/opened.png) |

*Blender renders of the 148 mm print meshes. The [assembly scene](../assembly/Tracker_Assembly.blend) uses illustrative electronics. The photographs above show the actual wiring.*

Open STL meshes in millimetres. The sizes below are bounding boxes of the exported triangles in their saved orientation. The base and lid nest, so adding their heights does not give the assembled thickness.

| Part | X × Y × Z (mm) | Use |
|---|---|---|
| [Chest base](print/chest/Chest_Base_148mm.stl) | 147.88 × 143.79 × 46.48 | Chest print set |
| [Chest lid](print/chest/Chest_Lid_148mm.stl) | 134.97 × 114.77 × 13.17 | Matching lid |
| [X guide](print/straps/Chest_Back_X_Guide_25mm.stl) | 84 × 84 × 4.5 | Back strap routing |
| [Cinch](print/straps/Chest_Strap_Cinch_25mm.stl) | 38 × 24 × 5 | Strap adjustment |
| [Arm body](print/arm/Tracker_Redesigned_M3x10_Body.stl) | 60.2 × 40 × 18.1 | Dedicated IMU concept |
| [Arm lid](print/arm/Tracker_Redesigned_M3x10_Lid.stl) | 48 × 40 × 7 | M3 × 10 revision |

The white PLA design had to fit a 150 × 150 × 150 mm build volume. At 147.88 mm, the base leaves little room for a brim. Check the slicer preview before printing. Trial-fit the button travel, buzzer cutout and inserts on a small test piece first. The original build had interference at these points. One measured insert had a 4.88 mm outside diameter and a 4 mm length, while its printed pocket measured roughly 3.71 mm across and 5.57 mm deep. Match the pocket to the actual insert specification before reprinting.

| 25 mm strap guide | Arm enclosure mounting holes |
|:--:|:--:|
| ![Four diagonal slots for crossed back straps](../docs/images/Chest_Back_X_Guide_25mm.png) | ![Screw clearance in the arm enclosure](../docs/images/Tracker_Screw_Clearance_Fusion.png) |

## CAD history

- [Chest Fusion archives](fusion/chest) include the early chest sensor, redesigned shield and back guide. Use the 148 mm STL pair above as the print reference because the editable designs vary in scale.
- [Arm Fusion archive](fusion/arm/Tracker_Redesigned_M3x10.f3d) shows the proposed wired arm sensor housing.
- [DXF profiles](dxf) contain the status lens and tracker accent inserts. Compare them against the selected enclosure revision before cutting.
- [Previous STL revisions](revisions) preserve the larger shells and alternative strap hardware. Several exceed the printer envelope.
- [Respiratory concept models](fusion/respiratory-concepts) explore a mask-mounted sensor. The treadmill experiment did not acquire airflow or breathing-rate data.

## Prototype parts

| Qty | Component | Function |
|---:|---|---|
| 1 | ESP32 DevKit V1 | Chest firmware, UDP, controls and optional OTA |
| 1 | MPU6050 | Three-axis acceleration and angular velocity at the chest |
| 1 | Android phone with HyperIMU | Right upper-arm acceleration, angular velocity and optional magnetic field |
| 1 each | 18650 cell (nominal 3.7 V, 2200 mAh), TP4056 module, 5 V boost converter and SPST switch | Prototype power subsystem |
| 2 each | Tactile switches, LEDs and 10 kΩ divider resistors | Calibration, feedback and battery voltage indication |
| 1 | Active buzzer with driver | Connection and calibration cues |
| As fitted | White PLA shells, 25 mm straps, fasteners, inserts and 3.5 mm TRRS modules | Mounting and earlier cable interfaces |

## Chest unit circuit

[Open the full-size circuit diagram](chest-circuit.svg) · [ESP32 pin map](#esp32-pin-map) · [Inside the prototype](#the-assembled-prototype)

The diagram reconstructs the wiring from the build notes and the [USB](../firmware/TSC_Tracker/TSC_Tracker.ino) and [OTA](../firmware/TSC_Tracker_OTA/TSC_Tracker_OTA.ino) sketches. Both sketches confirm the GPIO assignments. The charger pad layout, switch position, LED resistors and buzzer driver show the reference design. Check those details against the physical unit before wiring a copy.

![Chest unit schematic showing the 18650 supply, charger, boost converter, ESP32, MPU6050, indicators, buttons, ADC divider and transistor-driven buzzer](chest-circuit.svg)

Matching labels join wires across sections. The phone communicates over Wi-Fi and has no electrical connection to the chest unit.

### Reading the circuit

1. **Power.** U1 assumes a TP4056 module with separate cell protection and dedicated load pads. The cell connects to `B+` and `B−`. The load uses `OUT+` and `OUT−`. Keep `B−` separate from the load return so the protection circuit stays in the path. SW1 feeds both the boost converter and the voltage divider. All ground symbols share `OUT−` through the common return of the non-isolated converter.
2. **Sensor and controls.** U4 assumes a breakout that accepts 3.3 V at VCC. SDA and SCL each need a pull-up to 3.3 V. Check for resistors on the breakout first. AD0 low selects `0x68`. Each normally open button grounds its GPIO when pressed. Each LED has its own series resistor, with its cathode toward ground.
3. **Battery sense.** R3 and R4 measure the switched cell voltage **before** the boost converter. Their midpoint goes to GPIO 34. Two equal 10 kΩ resistors give 2.10 V at the ADC for a 4.20 V cell. C1 is an optional noise filter. Never connect the cell or the 5 V rail directly to GPIO 34.
4. **Buzzer.** GPIO 26 drives the base of Q1 through R5. The emitter goes to ground and the collector switches the negative lead of BZ1. Use a supply matching the actual buzzer rating for `V_BZ`. Check the transistor pinout and base drive against the load current. If a magnetic buzzer requires a flyback diode, fit D3 with the band toward `V_BZ`. The 1 kΩ values for R1, R2 and R5 come from the wiring plan.

### Before powering up

- Check the cell polarity, protection circuitry and charge current against the cell and module specifications. A TP4056 alone does not provide cell protection. Leave SW1 off while charging with the module shown.
- Check the boost output with a meter before connecting the ESP32. Verify which input on the specific DevKit accepts 5 V. Disconnect the boost supply from the board before powering it over programming USB.
- On a new board, run the [raw MPU6050 test](../firmware/MPU6050_Raw_Test/MPU6050_Raw_Test.ino). Look for `WHO_AM_I = 0x68` at 115200 baud. Then follow the [tracker setup](../docs/setup.md) for the full firmware. Flashing the test sketch replaces any existing tracker firmware.

For module identification, compare the [protected charger pad example](https://www.handsontec.com/dataspecs/module/18650-Lithium%20charger.pdf), [MPU6050 product specification](https://invensense.tdk.com/wp-www.invensense.com/wp-content/uploads/2015/02/MPU-6000-Datasheet1.pdf) and [Espressif DevKitC power options](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) with your own boards. DevKit V1 variants can differ from the DevKitC.

## ESP32 pin map

| GPIO | Signal | Firmware behavior |
|---:|---|---|
| 21, 22 | SDA, SCL | 100 kHz I²C to MPU6050 at `0x68` |
| 25 | Front LED | Connection state and pose-capture pulses |
| 27 | Side LED | Brightness while Battery is held, OTA progress |
| 26 | Buzzer control | Digital cue output to driver |
| 32, 33 | Calibrate, Battery | Active low, internal pull-ups, 25 ms debounce |
| 34 | Battery sense | Average of eight ADC millivolt readings, scaled for a 1:1 divider |

The reported battery voltage is twice the mean ADC voltage. The brightness mapping squares a clamped fraction between 3.50 V and 4.20 V. Treat it as an indication under load. The firmware has no calibrated state-of-charge model.

See [TSC_Tracker_OTA.ino](../firmware/TSC_Tracker_OTA/TSC_Tracker_OTA.ino) for the pin constants, IMU register writes and control state machine.
