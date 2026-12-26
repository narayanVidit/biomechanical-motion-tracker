# Treadmill exports and reproducible checks

Each row below describes **one saved export**. Exports 4 and 5 are alternate reconstructions on the same timeline. Treating these as independent trials would double-count the recording. All five exports use 30 fps.

| Export | Reconstruction | Frames | Duration | Chest flag | Arm flag | Camera pose |
|---|---|---:|---:|---:|---:|---:|
| [1](coverage/export-1.json) | Camera + IMUs | 1,740 | 58.00 s | 1,740 | 1,740 | 1,045 |
| [2](coverage/export-2.json) | IMU-only | 3,678 | 122.60 s | 3,678 | 3,678 | 0 |
| [3](coverage/export-3.json) | IMU-only | 5,248 | 174.93 s | 5,206 | 5,181 | 0 |
| [4](coverage/export-4.json) | Camera + IMUs | 5,187 | 172.90 s | 5,179 | 5,155 | 5,187 |
| [5](coverage/export-5.json) | IMU-only | 5,187 | 172.90 s | 5,179 | 5,155 | 0 |

In export 1 the camera supplied a pose on 60.1% of the timeline. Both calibrated inertial streams supported every output frame. In export 3 the arm estimate was absent on 67 frames. Zero camera flags in IMU-only runs are expected because those runs do not call the pose detector.

The recording associated with export 1 contained 2,777 chest raw readings and 577 phone raw readings in 58.17 s, about **47.7 and 9.9 arrivals/s** respectively. The sync event at 25.1903084 s matches the recorder event and export metadata. A 30 fps animation can contain more arm estimates than raw phone measurements because the processor interpolates orientations. Distinguish sensor output rate, arrival rate, export frame rate and angular accuracy.

## Verify the counts

From the repository root, run

```powershell
python experiments/verify_coverage.py
python -m unittest discover -s tests -v
```

The [coverage folder](coverage) contains the original export timing metadata and one CSV per export. The CSVs retain only a sequential frame number and four boolean flags extracted from each `motion.json`. `chest_imu` and `arm_imu` identify frames supported by the corresponding orientation path. `video_pose` records the presence of a pose estimate and `phone_mag_yaw` records magnetic correction status. A true flag does not guarantee a correct estimate. The script recounts the flags, compares the first three totals with the timing metadata and fails on missing frames or invalid values.

The private source videos, session identifiers, raw vectors and detailed body trajectories are excluded. The summaries support verification of the counts. Reconstructing an original take from scratch would require the private inputs.

## Synthetic demo

With the [offline prerequisites](../software/capture/README.md) installed, use a new folder name for each run. From the repository root run

```powershell
python experiments/synthetic_take.py software/capture/takes/synthetic
Set-Location software/capture
.\Process.cmd --imu-only --take .\takes\synthetic --output .\edits\synthetic
```

The fixture contains eight seconds of idealized, aligned 50 Hz data for each segment and two known sync markers. Both move about the same axis with 3° and 33° amplitudes, so the peak relative swing is 30°. At the default 30 fps the expected output contains 240 frames with both IMU flags set and zero camera frames. Inspect `timing.json`, `imu_graphs.mp4` and `motion.json`. Blender also produces `motion.blend` when detected. The synthetic data exercises the software pipeline independently of the physical tracker.

## What remains to validate

| Question | Proposed measurement |
|---|---|
| Does a common torso rotation cancel? | Fix both sensors to one rigid fixture, rotate it about each axis and measure residual relative motion. |
| How close are the reported angles? | Use a reference fixture at known forward and lateral angles, repeat after remounting and report signed bias, MAE and RMSE per movement. |
| How fast does yaw drift? | Record stationary and return-to-neutral trials before and after repeated motions. Report start-to-end change and degrees per minute. |
| What does packet timing change? | Compare packet intervals, dropouts and reference-aligned angle errors under identical movements and different networks. |

These are proposed experiments. The existing exports establish functional capture and reconstruction. They do not quantify clinical accuracy, end-to-end latency or battery runtime.
