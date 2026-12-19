"""
SLIPID / APT-CAM Edge Telemetry Server
--------------------------------------
Streams strictly anonymized 33-keypoint JSON telemetry over WebSocket (`ws://localhost:8765`).
Supports `--demo` (synthetic scenario, no webcam/MediaPipe needed) or `--source 0` (live camera).
"""

from __future__ import annotations

import argparse
import asyncio
import time

from demo_synthetic import generate_frame
from motion_engine import MotionEngine
from privacy_gate import PrivacyGate


async def stream_loop(ws_host: str, ws_port: int, demo: bool, source: str) -> None:
    import websockets

    engine = MotionEngine()
    gate = PrivacyGate()
    extractor = None
    if not demo:
        from pose_extractor import MediaPipePoseExtractor
        src = int(source) if source.isdigit() else source
        extractor = MediaPipePoseExtractor(source=src)
        gate = extractor.gate

    clients = set()

    async def handler(ws):
        clients.add(ws)
        try:
            await ws.wait_closed()
        finally:
            clients.discard(ws)

    start = time.monotonic()
    print(f"[server] WebSocket telemetry listening on ws://{ws_host}:{ws_port} (mode={'DEMO' if demo else 'LIVE'})")
    print("[server] Open ../dashboard/index.html in a browser to view the anonymized skeleton monitor.")
    async with websockets.serve(handler, ws_host, ws_port):
        try:
            while True:
                ts = time.monotonic() - start
                if demo:
                    people = generate_frame(ts)
                    gate.stats.frames_processed += 1
                    gate.stats.rgb_bytes_discarded += 640 * 480 * 3
                else:
                    people = extractor.read_keypoints()

                scene = engine.evaluate_scene(people, ts)
                scene["privacy"] = {
                    "raw_rgb_transmitted_bytes": gate.stats.rgb_bytes_transmitted,
                    "raw_rgb_discarded_mb": round(gate.stats.rgb_bytes_discarded / 1e6, 2),
                    "bandwidth_reduction_pct": round(gate.stats.reduction_pct(), 1),
                }
                payload = gate.serialize_telemetry(scene)

                if clients:
                    await asyncio.gather(*(c.send(payload) for c in list(clients)), return_exceptions=True)
                await asyncio.sleep(0.05)  # 20 Hz telemetry
        finally:
            if extractor is not None:
                extractor.close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true", help="Run synthetic 33-keypoint scenario")
    p.add_argument("--source", default="0", help="Camera index or video/RTSP path")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    asyncio.run(stream_loop(args.host, args.port, args.demo, args.source))


if __name__ == "__main__":
    main()
