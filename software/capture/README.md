# Motion capture and reconstruction

Use the Python recorder to save a motion session, synchronize it with video and reconstruct the movement in Blender. For a live view without recording, use the [Processing dashboard](../../docs/setup.md). Both receivers use the same chest firmware and HyperIMU settings. Run one receiver at a time.

## At the treadmill

1. Close Processing so the recorder can bind UDP port 5057. Join the same Wi-Fi or hotspot as the tracker. Keep the phone strapped to your right upper arm and the ESP32 unit strapped to your chest.
2. Double-click `Start_Record.cmd`. It reads the last tracker IP saved by the sibling Processing sketch, if present. To enter a different address, open PowerShell in this folder and run `.\Start_Record.cmd --tracker 192.168.4.1` with the IP shown by the tracker. [Set up HyperIMU](../../docs/hyperimu.md) with **Accelerometer** and **Gyroscope**. Add **Magnetometer** for magnetic field plots and optional heading correction. Send UDP to the laptop address shown in the dashboard on port `5057`.
3. Wait for both IMU streams and follow the calibration prompts. For each pose, press **Calibrate on the chest unit** and hold until the confirmation beep. The LED and buzzer pulse during capture. One long beep confirms a pose and advances the dashboard. Two short beeps mean to try that pose again. The three poses are upright and arm down, a forward bow with the arm held against the torso, and an upright forward arm raise. Return upright before the take.
4. Start your separate camera and click **Start recording** in the dashboard. Keep the camera recording continuously. Film from a fixed three-quarter angle with the head, hands, and shoes in the frame. Leave a clear upright, arms-down moment before the run for alignment.
5. Keep the laptop screen near one edge of the camera frame if practical. With the screen visible to the camera, click **Mark sync**. The screen flashes white with `sync 1`. Film the treadmill take, then get the screen in the camera frame and mark `sync 2` before stopping the camera and recorder. One visible flash fixes the start offset. Two visible flashes also correct linear clock drift over the clip.

Each take is under `takes`. Copy its whole folder along with the original camera video.

With either of the main chest firmware sketches, opening either viewer gives one brief LED pulse and chirp when it connects to the tracker. Flash that firmware once to enable the connection cue. Use one viewer at a time so it owns the phone UDP port and the tracker session.

| File | Contents |
| --- | --- |
| `imu_raw.csv` | Timestamped measured acceleration in m/s², gyro in rad/s, and phone magnetometer in µT. Chest magnetometer fields are blank. Acceleration includes gravity. |
| `orientations.csv` | Sensor and calibrated body quaternions in w, x, y, z order, along with the phone heading correction flag and chest battery. |
| `events.csv` | Numbered sync flash times on the same recording clock. |
| `session.json` | Mounting alignment, take duration, stream sample counts, and timebase information. |

CSV timestamps are nanoseconds from recording start, based on laptop packet receipt. They suit frame alignment for editing. Network jitter and the screen's refresh delay limit exact timing.

## After the take

1. Open the original recording in an editor that can step one frame at a time. Note the timestamp of the **first frame where each white screen flash appears** and the timestamp of a clear upright, arms-down pose. Use seconds from the start of that original video. `00:01:08.217` is `68.217` seconds.
2. Run `Process.cmd` from PowerShell. Substitute your paths and timestamps in this example. `--start` and `--end` are optional and let you export a short cut for testing. Choose a new output directory each time.

```powershell
.\Process.cmd --video "D:\Camera\run01.mp4" --take ".\takes\take_YYYYMMDD_HHMMSS_000000Z" `
  --sync 2.433=sync_1 --sync 68.217=sync_2 --neutral 3.2 `
  --start 5 --end 15 --output ".\edits\run01"
```

The recorder runs using standard-library Python. The offline launcher uses Python 3.13 if installed, or the Python bundled with Blender 5.2 at its default Windows location. It installs the pinned offline dependencies into this project if needed. The first run downloads Google's MediaPipe Full pose model if it isn't already under `models`. After setup, footage and CSV processing run locally with no internet connection. For a custom interpreter, set `$env:TSC_PYTHON313` to the path to a Python 3.13 executable.

### Treadmill animation from IMUs only

```powershell
.\Process.cmd --imu-only --take ".\takes\take_YYYYMMDD_HHMMSS_000000Z" --output ".\edits\run01_imu"
```

The calibrated IMUs drive torso tilt and the right upper arm. The animation holds the treadmill heading steady and uses the measured impact cadence to animate alternate strides. The legs, pelvis motion, left arm, and elbow bends are modeled. The rig opens at a jog preview when the take contains a sustained jog. The export includes `motion.blend`, `motion.json`, `timing.json`, and `imu_graphs.mp4`.

`--start` and `--end` refer to IMU recording seconds by default. To match a previous edit, pass the same `--sync` values and trim times. This reuses the sync clock from `events.csv` to place the animation and graphs on the previous timeline. The IMU-only export runs entirely from the take folder.

## Editing files

| Output | Use |
| --- | --- |
| `motion.blend` | Open in Blender and scrub the timeline. The gray mannequin has 15 bones with baked, editable keyframes. The scene includes a black background, a thin illuminated floor ring, a camera, and key, fill and rim lights. **Render → Render Animation** saves the 1080×1080 PNG sequence to `avatar_frames`. |
| `motion.json` | Portable per-frame joint transforms, timing, and source flags for further work. |
| `pose_overlay.mp4` | Original framing with the camera-estimated pose drawn over the image. |
| `imu_graphs.mp4` | Synchronized playback of chest acceleration/gyro and phone acceleration/gyro/magnetometer. |
| `timing.json` | Export frame rate, start time in the original video, sync parameters, and the number of frames supported by each source. |

Blender is detected on PATH or in its standard installation folder. Use `--blender "C:\path\to\blender.exe"` to select a different installation. If you process on a machine without Blender, build the project later using Blender 5.2 and the JSON:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup `
  --python-exit-code 2 --python ".\blender_import.py" -- ".\edits\run01\motion.json" ".\edits\run01\motion.blend"
```

The two generated MP4s and Blender frame 1 have the same start time and frame rate. Place the pose overlay and Blender render side by side, then cut to the graph clip at the same point on the timeline. The exports are silent. Use the original recording's audio, aligned to `video_start_s`, if you want it in the edit. To use another model, retarget the TSC armature's action to that model's rig.

The camera estimates head, arm and leg pose. The IMUs refine torso tilt and right upper-arm motion. Torso heading comes from the video when available, and the pelvis stays anchored for treadmill playback. A single camera can lose depth accuracy or briefly lose a limb behind the body or treadmill. Covered joints hold their last estimate until visible again. If an IMU restarts during a take, its raw sensor log can continue while the animation falls back to camera information. The result is intended for video reconstruction and visualization.

Model reference

- [MediaPipe Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?tab=Python)
