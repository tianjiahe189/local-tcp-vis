# A2D TCP Alignment Visualizer

This folder is a reusable visualization project for checking camera-frame TCP
alignment against the camera clip used for training.

Run:

```bash
pip install -r requirements.txt
python3 tools/generate_visualization.py
```

Then open:

```text
index.html
```

## Project Layout

- `config/clips.yaml`: all editable per-clip matrices and metadata.
- `assets/clips/*.mp4`: main camera clips.
- `data/source_poses/*.npz`: parsed TCP poses in each dataset base/world frame.
- `outputs/tcp3d_*.mp4`: generated camera-frame TCP visualization videos.
- `tools/generate_visualization.py`: renderer.

## Matrix Convention

`camera.cam_to_base.rotation` is a 3x3 row-major rotation matrix that maps
camera-frame vectors into the dataset base/world frame.

The renderer uses its transpose internally:

```text
p_camera = transpose(cam_to_base) @ p_base
R_camera = transpose(cam_to_base) @ R_aligned_base
```

`arms[].tcp_local_adapter.rotation` is right-multiplied onto the source TCP
local frame:

```text
R_aligned_base = R_source_base @ tcp_local_adapter
```

The adapter only changes local-axis semantics. It does not model tool-offset
translation.

## Source Pose NPZ Format

Each source pose file contains one or more arm keys:

```text
<arm_key>_positions: float32 [T, 3]
<arm_key>_rotations: float32 [T, 3, 3]
```

`positions` and `rotations` should already be parsed into the dataset base/world
frame, before applying the A2D TCP local adapter.

To add a new dataset clip:

1. Put its camera video under `assets/clips/`.
2. Put its source TCP pose file under `data/source_poses/`.
3. Add one `clips:` entry in `config/clips.yaml`.
4. Run `python3 tools/generate_visualization.py`.
