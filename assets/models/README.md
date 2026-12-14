# Hand landmarker model

`hand_landmarker.task` is Google's MediaPipe Hand Landmarker model. It is
loaded locally by `gesturechess/vision/hand_tracker.py`; no network access is
needed at runtime.

- Source: <https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task>
- Project: <https://developers.google.com/mediapipe/solutions/vision/hand_landmarker>
- License: Apache License 2.0 (MediaPipe)

The model is bundled so a fresh checkout can track hands without a separate
download step. If the file is missing or cannot be loaded, GestureChess shows
a warning and keeps the mouse controls working.
