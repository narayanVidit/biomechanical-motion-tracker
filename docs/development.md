# How the prototype evolved

[Project overview](../README.md) · [Mechanical revisions](../hardware/README.md) · [Trial evidence](../experiments/README.md)

## September–October 2026 · Choosing a measurement

The initial plan combined multiple body-mounted inertial sensors with a mask for respiratory sensing. Each new location added another enclosure, a wiring path and an alignment problem. The working demonstration focused on one question that could be tested with two instrumented segments, how the right upper arm rotates with respect to the chest. The [mask studies](../hardware/fusion/respiratory-concepts) preserve that earlier branch. No respiratory claims follow from the inertial trials.

## November · Fitting the wearable

The chest design progressed through component-layout studies, strap guides and a shield-shaped shell. A previous shield base spanned about 192 mm and exceeded the available 150 mm build envelope. The [148 mm chest pair](../hardware/print/chest) brought the largest dimension under the limit. White PLA prints exposed fit issues at the buzzer, tactile switches and threaded insert pockets. The project keeps the [older meshes](../hardware/revisions) so the changes remain inspectable.

The arm concept placed a separate MPU6050 inside a [strapped housing](../hardware/print/arm). The wired connection through the 3.5 mm cable and connector assembly proved unreliable. Moving the arm measurement to a phone with HyperIMU made it possible to test relative orientation without relying on the cable. The phone introduced a separate clock, a different sample rate and a mount that can slip.

## December · From two streams to a treadmill trial

The original bench sketches checked the sensor and rendered independent rotations. A single chest reading could describe torso motion, but torso turns also moved the arm sensor. The three calibration poses gave both sensors a common anatomical frame. LED pulses and buzzer cues let the wearer hold each pose while looking away from the laptop.

The next step was to preserve the data behind the live display. The recorder wrote raw vectors and calibrated orientations on the same laptop clock. A camera recorded independently. Flash events aligned the video with the sensor data for reconstruction. The [results](../experiments/README.md) preserve frame-level source availability without publishing faces or individual movement traces.

Abrupt motion exposed chest yaw drift. The offline camera path uses visible torso landmarks to obtain a heading reference. The IMU-only path holds treadmill heading steady and estimates a plausible stride from periodic acceleration. That distinction matters when interpreting the animation.

## After the demonstration · Enclosure access and networking

A closed enclosure made repeated USB access inconvenient. The [OTA build](../firmware/TSC_Tracker_OTA) adds wireless updates and a two-button recovery path. The USB-only firmware remains available as a baseline. When streams stalled on the home network, the mobile hotspot was more reliable in the project tests. The later Processing version separates UDP reception from rendering and exposes receive drops. These changes improve diagnosis, but the trials do not isolate the cause of each dropout.

## Earlier software experiments

| Source | What to inspect |
|---|---|
| [Raw MPU6050 test](../firmware/MPU6050_Raw_Test) | I²C register access before adding wireless transport |
| [Fast-motion sketch](../prototypes/TrackerFastMotion) and [Processing viewer](../prototypes/esp32) | Earlier `TSC_HELLO` protocol on UDP 4210. Its packets differ from the guided tracker |
| [PhoneCuboid](../prototypes/PhoneCuboid) | Isolated phone orientation on UDP 5057 |
| [Phone browser experiment](../prototypes/phone_imu) | Early HTTPS motion-event receiver with a local UDP 4211 bridge. Certificate and key files are excluded. The final system uses HyperIMU |
| [MotionRoom](../prototypes/MotionRoom) | Early browser dashboard with chest UDP 5058, phone UDP 5057 and local HTTP 8765 |

These prototypes are historical alternatives. Network-enabled Arduino sketches include their own configuration templates. The main workflow uses [the stable Processing sketch](../software/processing/TSC_Block_Stable) and [the capture tools](../software/capture) in separate sessions. Superseded bundles and machine-specific settings are omitted.

## Asset credits and reuse

The [Processing mannequin](../software/processing/TSC_Block_Stable/data/avatar/ATTRIBUTION.txt) and [capture rig](../software/capture/assets/ATTRIBUTION.txt) have project-specific provenance notes. The [anatomy meshes and material](../software/processing/TSC_Block_Stable/data/anatomy/ATTRIBUTION.txt) are adapted from BodyParts3D via OrganUI Skeleton under CC BY-SA 2.1 Japan. Their source, modifications and license remain alongside the files.

The optional camera workflow fetches the MediaPipe pose model when needed. Dependencies, third-party papers and installers are excluded. No repository-wide reuse license has been selected. Preserve the included asset notices.
