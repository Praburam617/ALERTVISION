# Stage 4 Test Results – Video Processing

Environment: Windows 11, CPU only, laptop webcam (about 15 FPS), threaded capture + YOLOv8n (every 2nd frame) + FaceNet (every 3rd frame).

## Face gating experiment (60 s per cell, single run each)
| Setting | Nobody in view | Person in view | Close-up face |
|---|---|---|---|
| Face only when person seen = True | 15.0 FPS, p95 127 ms, 0.1 dropped/s | 14.6 FPS, p95 185 ms, 2.0 dropped/s | uncertain |
| Face only when person seen = False | 14.2 FPS, p95 168 ms, 0.8 dropped/s | 12.6 FPS, p95 229 ms, 4.0 dropped/s | match |

Decision: gating off. It costs about 2 FPS but keeps close-up faces recognisable.

## Other tests
| Test | Result |
|---|---|
| Automated tests | 31 passed (capture, reconnect, pipeline gating and error handling use fakes or a generated clip) |
| Memory | about 1.5 GB, stable over about 5 minutes (observation only) |
| Reconnect | simulated by video end-of-file; "CAMERA RECONNECTING" shown, reconnect counter increased |
| Clean release | pressed Q, "Stopped cleanly", camera reopened immediately |
| Errors during runs | errors counter stayed 0 |

## Known limitations
- Single 60 s run per condition; no repeats.
- IP/CCTV camera support is implemented but untested on a real camera.
- Reconnect tested with a file, not an unplugged camera.
- Part A on-screen FPS (9.0 with a person) differs from the later whole-run mean (14.6); cause not identified.
- Display stalls of about 0.2 s (p95) occur when both models run on the same frame.
- Inference shares the main thread with display; a separate inference thread was judged unnecessary for now.