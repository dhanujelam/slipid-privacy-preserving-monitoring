# SLIPID / APT-CAM — Privacy-Preserving Emergency Detection System

![Privacy](https://img.shields.io/badge/Raw%20RGB%20Transmitted-0%20Bytes-brightgreen)
![Bandwidth](https://img.shields.io/badge/Bandwidth%20Saved-%3E90%25-blue)
![Pose](https://img.shields.io/badge/Pose-MediaPipe%2033%20Keypoints-purple)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

Edge-native, **Privacy-by-Design** emergency surveillance system that converts human figures into 33 anonymized skeletal coordinates in memory, **immediately discards raw RGB pixels**, and detects stair falls, distress gestures, and abnormal crowd density from mathematical coordinate streams alone.

> **Provenance Note:** This repository is a clean working implementation recreated from the submitted **SLIPID / APT-CAM (AegisNode) Hackathon Project Report** (`SRMPROJECT.pdf`). It supports both live webcam/RTSP input via MediaPipe Pose and an offline synthetic demo mode so every component can be run and inspected immediately.

---

## Architecture

```mermaid
flowchart LR
    CAM["Camera / Video / RTSP"] --> PG["PrivacyGate<br/>(Extract 33 Keypoints → Zero & Delete RGB)"]
    PG -->|"JSON coordinates only (0 B RGB)"| ME["MotionEngine<br/>(Y-Velocity, Accel, Torso Angle, Stability)"]
    ME --> WS["WebSocket Server<br/>(ws://127.0.0.1:8765)"]
    WS --> UI["HTML5 / Tailwind / Canvas<br/>Stick-Figure Dashboard"]
```

### Privacy Guarantee (`edge_node/privacy_gate.py`)
- Every frame passes through `PrivacyGate.process_and_discard(...)`, which executes pose extraction in RAM and **unconditionally zeroes (`frame.fill(0)`) and deletes** the raw buffer in a `finally:` block.
- `serialize_telemetry(...)` rejects any payload containing raw visual keys (`frame`, `image`, `rgb`).
- Tested on the 200-frame synthetic demo: **184.3 MB raw RGB discarded**, **0 B raw RGB transmitted**, **~96.0% estimated bandwidth reduction** vs. JPEG streaming.

---

## Repository Structure

| Path | Role |
|---|---|
| `edge_node/privacy_gate.py` | Zero-persistence RGB disposal gate & bandwidth proof tracker |
| `edge_node/motion_engine.py` | Vertical velocity, acceleration, torso tilt, posture stability, distress gesture & crowd-density engine |
| `edge_node/pose_extractor.py` | MediaPipe Pose wrapper (33 keypoints per person, webcam/video/RTSP) |
| `edge_node/demo_synthetic.py` | Synthetic 20 s scenario (walk → stair fall → distress waving → normal) |
| `edge_node/server.py` | `asyncio` WebSocket server streaming live or synthetic coordinate JSON |
| `dashboard/index.html`, `dashboard/app.js` | Dark-mode HTML5 + Tailwind + Canvas wireframe dashboard with built-in offline demo |

---

## Quick Start

### Option 1 — Instant Dashboard Preview (Zero Installs)
Simply open [`dashboard/index.html`](dashboard/index.html) in any browser — it launches directly in **Offline Synthetic Demo** mode showing the walking → stair fall → distress gesture sequence, torso angle, vertical velocity, and privacy metrics.

### Option 2 — Run the Python Logic Engine (Synthetic Verification)
```bash
python edge_node/demo_synthetic.py
```

### Option 3 — Live WebSocket + MediaPipe Pose Edge Node
```bash
pip install -r edge_node/requirements.txt

# Stream synthetic scenario over WebSocket:
python edge_node/server.py --demo

# Or run live on webcam 0:
python edge_node/server.py --source 0
```
Then click **Connect WS** in `dashboard/index.html`.

---

## License

MIT License — see [LICENSE](LICENSE).
