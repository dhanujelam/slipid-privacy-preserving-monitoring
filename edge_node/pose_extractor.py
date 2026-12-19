"""
MediaPipe Pose Extractor (33 Skeletal Keypoints + PrivacyGate)
---------------------------------------------------------------
Captures frames from a webcam, video file, or RTSP stream, runs MediaPipe Pose
in memory, and wipes every raw RGB buffer immediately via `PrivacyGate`.
"""

from __future__ import annotations

from typing import Dict, List

from privacy_gate import PrivacyGate


class MediaPipePoseExtractor:
    def __init__(self, source: int | str = 0, min_detection_conf: float = 0.5, min_tracking_conf: float = 0.5) -> None:
        import cv2
        import mediapipe as mp

        self._cv2 = cv2
        self._cap = cv2.VideoCapture(source)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open video source: {source}")

        self._pose = mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            enable_segmentation=False,
            min_detection_confidence=min_detection_conf,
            min_tracking_confidence=min_tracking_conf,
        )
        self.gate = PrivacyGate()

    def _extract(self, rgb_frame) -> List[Dict[str, float]]:
        result = self._pose.process(rgb_frame)
        if not result.pose_landmarks:
            return []
        return [
            {
                "x": round(lm.x, 4),
                "y": round(lm.y, 4),
                "z": round(lm.z, 4),
                "visibility": round(lm.visibility, 3),
            }
            for lm in result.pose_landmarks.landmark
        ]

    def read_keypoints(self) -> List[List[Dict[str, float]]]:
        ok, bgr_frame = self._cap.read()
        if not ok:
            return []
        rgb_frame = self._cv2.cvtColor(bgr_frame, self._cv2.COLOR_BGR2RGB)
        # Immediately zero out the BGR buffer too so zero raw copies remain
        bgr_frame.fill(0)
        del bgr_frame
        kps = self.gate.process_and_discard(rgb_frame, self._extract)
        return [kps] if kps else []

    def close(self) -> None:
        self._cap.release()
        self._pose.close()
