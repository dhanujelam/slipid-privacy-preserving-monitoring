"""
Synthetic 33-Keypoint Scenario Generator & Logic Verification Demo
------------------------------------------------------------------
Exercises MotionEngine + PrivacyGate without a webcam or MediaPipe installed.
Simulates a 20-second sequence: normal walking -> stair fall -> recovery ->
distress waving -> normal standing.
"""

from __future__ import annotations

import math
from typing import Dict, List

from motion_engine import MotionEngine
from privacy_gate import PrivacyGate


def _base_skeleton(cx: float = 0.5, hip_y: float = 0.56, tilt_deg: float = 0.0, hands_up: bool = False, phase: float = 0.0) -> List[Dict[str, float]]:
    """Build 33 MediaPipe-compatible normalized landmarks from a simple stick figure."""
    kps = [{"x": cx, "y": hip_y, "z": 0.0, "visibility": 0.99} for _ in range(33)]
    rad = math.radians(tilt_deg)
    sin_a, cos_a = math.sin(rad), math.cos(rad)

    def place_torso(dy: float, dx: float = 0.0):
        # Rotate offset (dx, dy) relative to hip center
        return (
            round(cx + dx * cos_a + dy * sin_a, 4),
            round(hip_y - dy * cos_a + dx * sin_a, 4),
        )

    def set_pt(idx: int, x: float, y: float):
        kps[idx] = {"x": round(x, 4), "y": round(y, 4), "z": 0.0, "visibility": 0.99}

    # Head & shoulders
    hx, hy = place_torso(0.28, 0.0)
    set_pt(0, hx, hy)
    set_pt(11, *place_torso(0.19, -0.065))
    set_pt(12, *place_torso(0.19, 0.065))

    # Elbows & wrists
    if hands_up:
        wave = 0.03 * math.sin(phase * 8.0)
        set_pt(13, *place_torso(0.27, -0.11))
        set_pt(14, *place_torso(0.27, 0.11))
        set_pt(15, *place_torso(0.37 + wave, -0.14))
        set_pt(16, *place_torso(0.37 - wave, 0.14))
    else:
        swing = 0.025 * math.sin(phase * 4.0)
        set_pt(13, *place_torso(0.10, -0.09))
        set_pt(14, *place_torso(0.10, 0.09))
        set_pt(15, *place_torso(0.01, -0.10 + swing))
        set_pt(16, *place_torso(0.01, 0.10 - swing))

    # Hips, knees, ankles
    set_pt(23, cx - 0.045, hip_y)
    set_pt(24, cx + 0.045, hip_y)
    stride = 0.03 * math.sin(phase * 4.0) if abs(tilt_deg) < 10 else 0.0
    set_pt(25, cx - 0.05 + stride, min(0.90, hip_y + 0.14))
    set_pt(26, cx + 0.05 - stride, min(0.90, hip_y + 0.14))
    set_pt(27, cx - 0.05 + stride * 1.4, min(0.95, hip_y + 0.28))
    set_pt(28, cx + 0.05 - stride * 1.4, min(0.95, hip_y + 0.28))
    return kps


def generate_frame(t: float) -> List[List[Dict[str, float]]]:
    t_mod = t % 20.0
    if t_mod < 5.0:
        # Normal walking
        cx = 0.35 + 0.06 * t_mod
        return [_base_skeleton(cx=cx, hip_y=0.54, tilt_deg=3.0, phase=t_mod)]
    elif t_mod < 6.2:
        # Rapid stair fall drop
        frac = (t_mod - 5.0) / 1.2
        return [_base_skeleton(cx=0.65 + 0.04 * frac, hip_y=0.54 + 0.27 * frac, tilt_deg=80.0 * frac, phase=t_mod)]
    elif t_mod < 10.0:
        # Lying on ground after fall
        return [_base_skeleton(cx=0.69, hip_y=0.81, tilt_deg=82.0, phase=t_mod)]
    elif t_mod < 15.0:
        # Distress gesture (both hands raised waving)
        return [_base_skeleton(cx=0.50, hip_y=0.56, tilt_deg=2.0, hands_up=True, phase=t_mod)]
    else:
        # Calm standing
        return [_base_skeleton(cx=0.50, hip_y=0.55, tilt_deg=1.0, phase=t_mod)]


def main() -> None:
    engine = MotionEngine()
    gate = PrivacyGate()
    for step in range(200):
        t = step * 0.1
        people = generate_frame(t)
        scene = engine.evaluate_scene(people, t)
        gate.stats.frames_processed += 1
        gate.stats.rgb_bytes_discarded += 640 * 480 * 3
        msg = gate.serialize_telemetry(scene)
        if step % 10 == 0 or scene["alerts"]:
            p0 = scene["persons"][0]
            if step % 10 == 0:
                print(
                    f"t={t:4.1f}s | status={p0['status']:<14} | angle={p0['metrics']['torso_angle_deg']:5.1f} deg "
                    f"| vy={p0['metrics']['vertical_velocity']:+.3f} | json={len(msg)} B"
                )
    print(
        f"\n[privacy proof] frames={gate.stats.frames_processed} | "
        f"raw_rgb_discarded={gate.stats.rgb_bytes_discarded / 1e6:.1f} MB | "
        f"raw_rgb_transmitted={gate.stats.rgb_bytes_transmitted} B | "
        f"est_bandwidth_reduction={gate.stats.reduction_pct():.1f}%"
    )


if __name__ == "__main__":
    main()
