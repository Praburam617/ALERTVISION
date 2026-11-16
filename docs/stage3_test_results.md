# Stage 3 Test Results – Face Recognition

Environment: Windows 11, CPU only, MTCNN + FaceNet (InceptionResnetV1, VGGFace2 weights), laptop webcam.
Speed: face detection about 95-100 ms, embedding about 140-160 ms per run.

## Threshold tuning (LFW pairs; docs/face_threshold_tuning.csv)
Tuned on 200 train pairs (199 usable), reported on 200 separate test pairs (199 usable); balanced same/different pairs, fixed random seed.

| Measure | Train | Test |
|---|---|---|
| Same-person similarity, mean | 0.750 | 0.776 |
| Same-person similarity, 5th percentile | 0.539 | 0.613 |
| Different-people similarity, mean | 0.099 | 0.092 |
| Different-people similarity, maximum | 0.504 | 0.551 |

| Threshold | False accept (train / test) | False reject (train / test) |
|---|---|---|
| 0.45 | 1.0% / 3.0% | 2.0% / 1.0% |
| 0.55 | 0.0% / 1.0% | 7.1% / 3.0% |
| 0.60 | 0.0% / 0.0% | 11.1% / 5.0% |
| 0.65 | 0.0% / 0.0% | 21.2% / 8.0% |
| 0.70 | 0.0% / 0.0% | 32.3% / 22.0% |

Decision: match >= 0.65, uncertain >= 0.45. The train-only suggestion (match 0.55) produced 1 false accept among 99 test impostor pairs, so it was rejected. With 0 false accepts in 99 test pairs, the 95% upper bound on the false-accept rate is about 3% (rule of three), not 0%.

## Live webcam tests (one registered user, one registered family member)
| Test | Result |
|---|---|
| Registered user, normal light | similarity about 0.93, recognised |
| Registered user, bright light | about 0.77 |
| Registered user, dim light | about 0.65-0.70 (borderline at the old 0.70 threshold) |
| Partial face (half covered) | uncertain or unknown |
| Registered family member, good light | recognised |
| Registered family member, far or dark | uncertain |
| Two different people | similarity 0.129 |
| Same face registered under two names | uncertain (0.94), no name claimed; led to duplicate guard |
| Duplicate guard | refused re-registration, "already looks like prabu (0.87)" |

## Security and privacy checks
- Registry file is unreadable in a text editor; no face photos are stored.
- Encryption key is stored outside the project folder and not tracked by Git.
- Registration requires typed consent; consent time and text are stored.
- Identity deletion tested (manage_faces.py list/delete and unit tests); the duplicate profile was removed.

## Automated tests
19 pytest tests pass (Stage 2: 4; Stage 3: registry 9, recogniser 6).

## Known limitations
- LFW is mostly public figures with different conditions from a laptop webcam; thresholds are a baseline, not a guarantee.
- Only 99 test impostor pairs and one real different-person pair from our own webcam; false-accept rate is bounded (about 3%), not measured precisely.
- Pairs compare 1 image to 1 image; the live system takes the best of 5 stored samples, which slightly raises stranger scores.
- No liveness detection: a photo of a registered person was not tested and could fool the system.
- Face models can perform differently across demographic groups; not evaluated here.
- Lighting strongly lowers similarity (0.93 normal to about 0.65-0.70 dim); re-registering with varied lighting is the recommended remedy, not yet tested.
- Siblings or twins may trigger the duplicate guard.
- Windows file permissions for the key folder are set by a best-effort command and not independently verified.
## Live re-test at final thresholds (match 0.65, uncertain 0.45)
| Case | Label | Similarity |
|---|---|---|
| Registered user, normal light | match | 0.76 |
| Registered family member, good light | match | 0.80 |
| Registered user, dim light | uncertain | 0.49 |
| Unregistered face (actor's photo on a phone screen) | unknown | 0.35 |

Notes
- The earlier session readings (about 0.93 normal light, 0.65-0.70 dim light) were taken before the threshold change. Scores vary between sessions with pose, distance and lighting.
- The dim-light score of 0.49 is only 0.04 above the unknown cutoff. A slightly darker frame would read as "unknown" for a registered person, so alerts must not fire on a single frame. Stage 4 and Stage 7 need agreement across several frames.
- The phone-photo test shows an unregistered face is rejected. It is not a liveness test: a photo of a registered person was not tested, so spoofing remains a known limitation.