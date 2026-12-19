"""
Privacy Gate — Zero-Persistence Raw RGB Frame Disposal
-------------------------------------------------------
Enforces SLIPID's Privacy-by-Design invariant: raw RGB camera frames exist
only transiently in RAM during pose extraction, are explicitly zeroed out
immediately afterwards, and are NEVER written to disk, logs, or network sockets.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List


@dataclass
class BandwidthStats:
    frames_processed: int = 0
    rgb_bytes_discarded: int = 0
    rgb_bytes_transmitted: int = 0  # MUST ALWAYS remain 0
    json_bytes_transmitted: int = 0

    def reduction_pct(self, assumed_jpeg_bytes_per_frame: int = 45_000) -> float:
        if self.frames_processed == 0:
            return 0.0
        baseline = self.frames_processed * assumed_jpeg_bytes_per_frame
        return max(0.0, (1.0 - (self.json_bytes_transmitted / max(1, baseline))) * 100.0)


class PrivacyGate:
    """Runs keypoint extraction on an RGB frame and wipes the frame buffer."""

    def __init__(self) -> None:
        self.stats = BandwidthStats()

    def process_and_discard(
        self,
        frame_buffer: Any,
        extractor_fn: Callable[[Any], List[Dict[str, Any]]],
    ) -> List[Dict[str, Any]]:
        """
        Execute `extractor_fn(frame_buffer)` and unconditionally wipe the buffer.
        Accepts numpy arrays (preferred) or any mutable buffer with `.fill` / `.nbytes`.
        """
        raw_bytes = int(getattr(frame_buffer, "nbytes", 0))
        try:
            keypoints = extractor_fn(frame_buffer)
        finally:
            if hasattr(frame_buffer, "fill"):
                frame_buffer.fill(0)
            del frame_buffer
            self.stats.frames_processed += 1
            self.stats.rgb_bytes_discarded += raw_bytes
        return keypoints

    def serialize_telemetry(self, payload: Dict[str, Any]) -> str:
        """Encode strictly non-visual JSON coordinates and update bandwidth metrics."""
        if "frame" in payload or "image" in payload or "rgb" in payload:
            raise ValueError("PrivacyGate violation: raw image keys are forbidden in telemetry.")
        encoded = json.dumps(payload, separators=(",", ":"))
        self.stats.json_bytes_transmitted += len(encoded.encode("utf-8"))
        return encoded
