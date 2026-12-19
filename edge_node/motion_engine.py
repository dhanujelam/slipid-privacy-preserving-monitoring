"""
Biomechanical Motion & Emergency Logic Engine
----------------------------------------------
Operates strictly on 33 normalized skeletal keypoints (MediaPipe Pose layout).
Computes vertical velocity (Y-axis), downward acceleration, torso inclination
angle, posture stability, distress gestures (sustained hands-up / wave), and
abnormal crowd density without any access to visual appearance data.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List

# MediaPipe Pose landmark indices
NOSE = 0
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_WRIST, RIGHT_WRIST = 15, 16
LEFT_HIP, RIGHT_HIP = 23, 24
LEFT_ANKLE, RIGHT_ANKLE = 27, 28


@dataclass
class EngineConfig:
    fall_velocity_thresh: float = 0.65      # normalized frame height / sec downward (+Y)
    fall_angle_thresh_deg: float = 52.0     # torso tilt from vertical
    fall_hold_s: float = 0.45               # sustain horizontal posture to suppress bending
    distress_hold_s: float = 1.0            # hands raised above shoulders
    crowd_alert_count: int = 8


@dataclass
class PersonState:
    person_id: int
    hip_y_hist: Deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=24))
    vel_y_hist: Deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=12))
    fall_since_s: float | None = None
    peak_down_vel: float = 0.0
    distress_since_s: float | None = None


def _midpoint(kps: List[Dict[str, float]], i: int, j: int) -> tuple[float, float]:
    return (
        0.5 * (kps[i]["x"] + kps[j]["x"]),
        0.5 * (kps[i]["y"] + kps[j]["y"]),
    )


def torso_angle_deg(kps: List[Dict[str, float]]) -> float:
    """Angle between torso axis (hip->shoulder) and image vertical axis (0 deg = upright)."""
    sx, sy = _midpoint(kps, LEFT_SHOULDER, RIGHT_SHOULDER)
    hx, hy = _midpoint(kps, LEFT_HIP, RIGHT_HIP)
    dx = sx - hx
    dy = hy - sy  # positive when upright (shoulder above hip in image coordinates)
    norm = math.hypot(dx, dy)
    if norm < 1e-5:
        return 0.0
    cos_theta = max(-1.0, min(1.0, dy / norm))
    return math.degrees(math.acos(cos_theta))


class MotionEngine:
    def __init__(self, config: EngineConfig | None = None) -> None:
        self.cfg = config or EngineConfig()
        self._persons: Dict[int, PersonState] = {}

    def analyze_person(self, person_id: int, kps: List[Dict[str, float]], ts_s: float) -> Dict[str, object]:
        st = self._persons.setdefault(person_id, PersonState(person_id=person_id))

        _, hip_y = _midpoint(kps, LEFT_HIP, RIGHT_HIP)
        _, sh_y = _midpoint(kps, LEFT_SHOULDER, RIGHT_SHOULDER)
        angle = torso_angle_deg(kps)

        # Compute vertical velocity (+Y is downward in normalized image coordinates)
        vel_y = 0.0
        accel_y = 0.0
        if st.hip_y_hist:
            prev_t, prev_y = st.hip_y_hist[-1]
            dt = max(1e-3, ts_s - prev_t)
            vel_y = (hip_y - prev_y) / dt
        st.hip_y_hist.append((ts_s, hip_y))

        if st.vel_y_hist:
            prev_vt, prev_v = st.vel_y_hist[-1]
            vdt = max(1e-3, ts_s - prev_vt)
            accel_y = (vel_y - prev_v) / vdt
        st.vel_y_hist.append((ts_s, vel_y))

        # Track recent peak downward speed
        if vel_y > self.cfg.fall_velocity_thresh:
            st.peak_down_vel = max(st.peak_down_vel, vel_y)
        else:
            st.peak_down_vel *= 0.92

        # Posture stability (std-dev of recent hip Y)
        ys = [y for _, y in st.hip_y_hist]
        mean_y = sum(ys) / len(ys)
        stability = math.sqrt(sum((y - mean_y) ** 2 for y in ys) / len(ys))

        # Fall detection: horizontal torso sustained OR fast downward drop + tilted torso
        if angle >= self.cfg.fall_angle_thresh_deg:
            if st.fall_since_s is None:
                st.fall_since_s = ts_s
        else:
            st.fall_since_s = None

        horizontal_dur = (ts_s - st.fall_since_s) if st.fall_since_s is not None else 0.0
        fall_detected = horizontal_dur >= self.cfg.fall_hold_s and (
            st.peak_down_vel >= self.cfg.fall_velocity_thresh * 0.65 or angle >= 68.0
        )

        # Distress gesture: both wrists clearly elevated above shoulders
        wrists_up = (
            kps[LEFT_WRIST]["y"] < sh_y - 0.05
            and kps[RIGHT_WRIST]["y"] < sh_y - 0.05
            and kps[LEFT_WRIST].get("visibility", 1.0) > 0.4
            and kps[RIGHT_WRIST].get("visibility", 1.0) > 0.4
        )
        if wrists_up:
            if st.distress_since_s is None:
                st.distress_since_s = ts_s
        else:
            st.distress_since_s = None
        distress_detected = (
            st.distress_since_s is not None and (ts_s - st.distress_since_s) >= self.cfg.distress_hold_s
        )

        if fall_detected:
            status = "FALL_ALERT"
        elif distress_detected:
            status = "DISTRESS_ALERT"
        elif angle >= self.cfg.fall_angle_thresh_deg * 0.8 or vel_y >= self.cfg.fall_velocity_thresh:
            status = "WARNING"
        else:
            status = "NORMAL"

        return {
            "id": person_id,
            "status": status,
            "keypoints": kps,
            "metrics": {
                "vertical_velocity": round(vel_y, 3),
                "vertical_accel": round(accel_y, 3),
                "torso_angle_deg": round(angle, 1),
                "posture_stability": round(stability, 4),
            },
        }

    def evaluate_scene(self, people_keypoints: List[List[Dict[str, float]]], ts_s: float) -> Dict[str, object]:
        persons = [self.analyze_person(i + 1, kps, ts_s) for i, kps in enumerate(people_keypoints)]
        crowd_count = len(persons)
        crowd_alert = crowd_count >= self.cfg.crowd_alert_count
        alerts = [p["status"] for p in persons if p["status"] in ("FALL_ALERT", "DISTRESS_ALERT")]
        if crowd_alert:
            alerts.append("CROWD_DENSITY_ALERT")
        return {
            "ts": round(ts_s, 3),
            "crowd_count": crowd_count,
            "crowd_alert": crowd_alert,
            "alerts": alerts,
            "persons": persons,
        }
