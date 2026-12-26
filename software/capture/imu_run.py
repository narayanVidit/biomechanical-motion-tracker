"""Reconstruct treadmill motion from logged body orientations and step cadence."""
import math

import numpy as np
from scipy import ndimage, signal
from scipy.spatial.transform import Rotation

from fusion import IDENTITY, UP, aim, unit

FORWARD = np.array([0., 1., 0.])


def gait_rhythm(sensors, times):
    """Track the shared impact rhythm of the chest and upper arm."""
    rate = 40
    grid = np.arange(times[0], times[-1] + 1 / rate, 1 / rate)
    if len(grid) < 4 * rate:
        raise ValueError('The IMU take needs at least four seconds for cadence estimation.')
    impacts = []
    band = signal.butter(3, (.75, 7), fs=rate, btype='bandpass', output='sos')
    for name in ('chest', 'phone'):
        stamps, readings, _ = sensors[name]
        good = np.isfinite(readings[:, :3]).all(axis=1)
        if good.sum() < 2:
            raise ValueError(f'No usable raw acceleration from the {name} IMU.')
        magnitude = np.linalg.norm(readings[good, :3], axis=1)
        stream = np.interp(grid, stamps[good], magnitude)
        impacts.append(signal.sosfiltfilt(band, stream))

    # A longer spectrum discriminates step cadence from swing harmonics. The
    # estimate advances every half second so the stride can follow pace changes.
    centers = np.arange(0, len(grid), rate // 2)
    frequencies = np.fft.rfftfreq(1024, 1 / rate)
    candidates = (frequencies >= 1.25) & (frequencies <= 3.6)
    noise_band = (frequencies >= .75) & (frequencies <= 7)
    estimates, confidence, strength = [], [], []
    for mid in centers:
        segment = np.array(impacts)[:, max(0, mid - 3 * rate):mid + 3 * rate]
        taper = np.hanning(segment.shape[1])
        power = np.abs(np.fft.rfft(segment * taper, n=1024, axis=1)) ** 2
        normalized = power / np.maximum(power[:, noise_band].sum(axis=1, keepdims=True), 1e-8)
        score = .76 * normalized[0, candidates] + .24 * normalized[1, candidates]
        peak = int(np.argmax(score))
        estimates.append(frequencies[candidates][peak])
        confidence.append(score[peak])
        short = impacts[0][max(0, mid - rate):mid + rate]
        strength.append(float(np.std(short)))

    estimates = ndimage.gaussian_filter1d(ndimage.median_filter(estimates, size=7), 2.1)
    rms = np.interp(grid, grid[centers], ndimage.gaussian_filter1d(strength, .9))
    periodic = np.interp(grid, grid[centers], ndimage.gaussian_filter1d(confidence, 1.3))
    active = np.clip((rms - .26) / .43, 0, 1) * np.clip((periodic - .021) / .034, 0, 1)
    active = ndimage.gaussian_filter1d(active, rate * .45)
    cadence = np.interp(grid, grid[centers], estimates)
    # A bank of narrow filters follows the impact phase without letting
    # occasional stronger harmonics abruptly take over the gait.
    frequencies = np.arange(1.3, 3.71, .20)
    reference = impacts[0] / max(np.percentile(np.abs(impacts[0]), 85), .1)
    reference += .25 * impacts[1] / max(np.percentile(np.abs(impacts[1]), 85), .1)
    phase_bank = []
    for rate_center in frequencies:
        narrow = signal.butter(2, (rate_center - .32, rate_center + .32), fs=rate,
                               btype='bandpass', output='sos')
        phase_bank.append(signal.hilbert(signal.sosfiltfilt(narrow, reference)))
    weights = np.exp(-.5 * ((cadence - frequencies[:, None]) / .17) ** 2)
    complex_phase = np.sum(weights * np.array(phase_bank), axis=0)
    phase = np.zeros(len(grid))
    phase[0] = np.angle(complex_phase[0])
    for i in range(1, len(grid)):
        error = np.angle(complex_phase[i] * np.exp(-1j * phase[i - 1]))
        correction = .035 * active[i] * np.clip(error, -1.2, 1.2)
        phase[i] = phase[i - 1] + 2 * np.pi * cadence[i] / rate + correction

    # Stride length, flight time and knee lift increase with both pace and
    # impact strength. Keep the quiet setup and pauses nearly stationary.
    jog = np.clip(.60 * (cadence - 1.80) / .44 + .55 * (rms - .66) / 1.25, 0, 1)
    return tuple(np.interp(times, grid, value) for value in (cadence, active, jog, phase / (4 * np.pi)))


def track_rotations(track, times):
    """Interpolate valid orientations and hold the pose during packet gaps."""
    if not len(track.times):
        raise ValueError('Both sensors need calibrated body quaternions in orientations.csv.')
    previous = Rotation.from_quat(track.q[0], scalar_first=True)
    quats, valid, magnetic = [], [], []
    for stamp in times:
        value, mag = track.get(stamp)
        if value is not None:
            previous = value
        valid.append(value is not None)
        magnetic.append(mag)
        quats.append(previous.as_quat())
    return Rotation.from_quat(quats), np.array(valid), np.array(magnetic)


def smooth_rotations(track, fps, seconds=.045):
    previous = track[0]
    result = [previous.as_quat()]
    alpha = -math.expm1(-1 / (fps * seconds))
    for current in track[1:]:
        delta = (previous.inv() * current).as_rotvec()
        previous = previous * Rotation.from_rotvec(alpha * delta)
        result.append(previous.as_quat())
    return Rotation.from_quat(result)


def foot_path(stride, jog):
    """Ankle path for a backward-moving belt and a forward recovery swing."""
    support = .66 - .23 * jog
    front, back = .19 + .11 * jog, -.16 - .15 * jog
    if stride < support:
        t = stride / support
        heel = .20 * max(0, 1 - t / .26) ** 2
        push = -.46 * jog * max(0, (t - .61) / .39) ** 2
        return front + (back - front) * t, 0., heel + push
    t = (stride - support) / (1 - support)
    easing = t * t * (3 - 2 * t)
    # Match belt speed at both contacts to avoid a visible foot snap.
    tangent = (back - front) / support * (1 - support)
    forward = back + (front - back) * easing + tangent * t * (1 - t) * (1 - 2 * t)
    lift = (.085 + .24 * jog) * math.sin(math.pi * t) ** 1.35 * (1.28 - .56 * t)
    pitch = -.46 * jog * (1 - t) ** 2 + .20 * t ** 2
    return forward, lift, pitch


def knee_position(hip, ankle, thigh, shin):
    direction = unit(ankle - hip)
    reach = np.linalg.norm(ankle - hip)
    along = (thigh * thigh - shin * shin + reach * reach) / (2 * reach)
    knee_bend = unit(FORWARD - np.dot(FORWARD, direction) * direction)
    return hip + along * direction + math.sqrt(max(0, thigh * thigh - along * along)) * knee_bend


class TreadmillRig:
    def __init__(self, bones):
        self.bones = bones
        self.heads = {b['name']: np.array(b['head']) for b in bones}
        self.directions = {b['name']: np.array(b['tail']) - self.heads[b['name']] for b in bones}
        # Approximate the shoe's heel and toe contact points relative to its ankle.
        self.sole = np.array([[0., -.073, -.11], [0., .154, -.11]])

    def pose(self, torso, upper_arm, stride, activity, jog):
        heads = self.heads
        directions = self.directions
        cycle = 2 * np.pi * stride
        bounce = activity * (.009 + .032 * jog) * (1 - math.cos(2 * cycle - .5))
        root = heads['pelvis'] + np.array([activity * .025 * math.sin(cycle), 0., bounce])
        hips = Rotation.from_euler('yz', activity * np.array([-.045 * math.sin(cycle),
                                                               -.10 * math.cos(cycle)]))
        deltas = {'pelvis': hips, 'chest': torso,
                  'head': Rotation.from_rotvec(.4 * torso.as_rotvec())}
        goals = {}
        for side, sign in [('R', 1), ('L', -1)]:
            thigh, shin, foot = (f'{name}.{side}' for name in ('thigh', 'shin', 'foot'))
            offset = hips.apply(heads[thigh] - heads['pelvis'])
            walk_phase = (stride + (0. if side == 'R' else .5)) % 1.
            forward, lift, pitch = foot_path(walk_phase, jog)
            shoe = Rotation.from_euler('x', activity * pitch)
            sole_height = -.11 - np.min(shoe.apply(self.sole)[:, 2])
            ankle = heads[foot] + np.array([0., activity * forward, activity * lift + sole_height])
            lengths = np.linalg.norm(directions[thigh]), np.linalg.norm(directions[shin])
            goals[side] = offset, ankle, lengths, shoe
            if activity > .02:
                # Keep the contact foot reachable by lowering the hips, so the
                # ankle never has to slide upward off the belt.
                horizontal = np.linalg.norm((root + offset - ankle)[:2])
                reach = sum(lengths) - .004
                max_height = math.sqrt(max(0., reach * reach - horizontal * horizontal))
                root[2] = min(root[2], ankle[2] - offset[2] + max_height)

            arm_name, forearm, hand = (f'{name}.{side}' for name in ('upper_arm', 'forearm', 'hand'))
            rest = directions[arm_name]
            if sign == 1:
                measured = upper_arm.apply(rest)
                pitch = math.atan2(measured[1], -measured[2])
                lateral = float(np.clip(measured[0] / np.linalg.norm(rest), .045, .80))
                pitch = float(np.clip(pitch, -1.15, 1.82))
                sagittal = math.sqrt(1 - lateral * lateral)
                arm_direction = np.array([lateral, sagittal * math.sin(pitch), -sagittal * math.cos(pitch)])
                arm_rotation = aim(measured, arm_direction) * upper_arm
            else:
                swing = activity * (.24 + .43 * jog) * math.cos(cycle - .03)
                arm_rotation = Rotation.from_euler('x', swing)

            # The measured upper arm carries the elbow. The two unsensed
            # forearms bend toward the torso's front in the local sagittal plane.
            upper = unit(arm_rotation.apply(rest))
            elbow = math.radians(8 + activity * (27 + 42 * jog))
            bend = unit(FORWARD - np.dot(FORWARD, upper) * upper)
            forearm_direction = math.cos(elbow) * upper + math.sin(elbow) * bend
            forearm_rotation = aim(arm_rotation.apply(directions[forearm]), forearm_direction) * arm_rotation
            deltas[arm_name] = torso * arm_rotation
            deltas[forearm] = torso * forearm_rotation
            deltas[hand] = deltas[forearm]

        for side, (offset, ankle, lengths, shoe) in goals.items():
            thigh, shin, foot = (f'{name}.{side}' for name in ('thigh', 'shin', 'foot'))
            hip = root + offset
            distance = np.linalg.norm(ankle - hip)
            if distance > sum(lengths) - .001:
                ankle = hip + (ankle - hip) * (sum(lengths) - .001) / distance
            knee = knee_position(hip, ankle, *lengths)
            deltas[thigh] = aim(directions[thigh], knee - hip)
            deltas[shin] = aim(directions[shin], ankle - knee)
            deltas[foot] = shoe

        positions, pose = {}, {}
        for bone in self.bones:
            name, parent = bone['name'], bone['parent']
            positions[name] = root if parent is None else (
                positions[parent] + deltas[parent].apply(heads[name] - heads[parent]))
            pose[name] = [*positions[name].tolist(), *deltas[name].as_quat(scalar_first=True).tolist()]
        return pose


def running_poses(sensors, times, fps, bones):
    cadence, activity, jog, strides = gait_rhythm(sensors, times)
    chest, chest_valid, _ = track_rotations(sensors['chest'][2], times)
    phone, phone_valid, magnetic = track_rotations(sensors['phone'][2], times)
    if not (chest_valid & phone_valid).any():
        raise ValueError('No overlapping calibrated chest and phone orientations in this period.')

    upper_arm = smooth_rotations(chest.inv() * phone, fps)
    # Recenter the avatar to its treadmill heading. The MPU6050 supplies tilt
    # and short yaw motion, while its slow gyro heading drift is discarded.
    axes = chest.apply(np.tile(FORWARD, (len(times), 1)))
    yaw = np.unwrap(np.arctan2(-axes[:, 0], axes[:, 1]))
    slow_heading = ndimage.gaussian_filter1d(yaw, fps * 1.1)
    heading = slow_heading + .55 * (yaw - slow_heading)
    torso = smooth_rotations(Rotation.from_rotvec(-heading[:, None] * UP) * chest, fps)

    # The chest impact frequency does not distinguish the left/right foot.
    # Align the animation's opposite arm/leg phase to measured right-arm swing.
    travel = upper_arm.apply(np.tile(np.array([0., 0., -1.]), (len(times), 1)))[:, 1]
    swing = travel - ndimage.gaussian_filter1d(travel, fps * .7)
    agreement = np.sum(activity * swing * np.cos(2 * np.pi * strides))
    if agreement > 0:
        strides += .5

    rig = TreadmillRig(bones)
    for i, (stride, amount, effort) in enumerate(zip(strides, activity, jog)):
        yield {
            'chest_imu': bool(chest_valid[i]),
            'arm_imu': bool(chest_valid[i] and phone_valid[i]),
            'phone_mag_yaw': bool(magnetic[i]),
            'cadence_spm': round(float(cadence[i] * 60), 1) if amount >= .35 else None,
            'gait_activity': round(float(amount), 3),
            'gait_jog': round(float(amount * effort), 3),
            'bones': rig.pose(torso[i], upper_arm[i], stride, amount, effort),
        }
