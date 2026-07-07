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

The camera frame used by the visualization is:

```text
+X: right in the image
+Y: down in the image
+Z: forward from the camera into the scene
```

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

### How To Adjust Existing Matrices

To change how a trajectory is shown relative to the camera image, edit:

```yaml
camera:
  cam_to_base:
    rotation: ...
```

For example, if the right arm appears on the left side of the camera-frame plot,
the sign of camera X is probably wrong. Change `cam_to_base` so camera `+X`
maps to the base/world direction that visually points right in the video.

To change the RGB local TCP axes without changing the trajectory position, edit:

```yaml
arms:
  - key: right
    tcp_local_adapter:
      rotation: ...
```

The adapter is applied after parsing the raw/source TCP orientation. It should
usually be a 90-degree signed axis permutation such as:

```yaml
rotation:
  - [0.0, -1.0, 0.0]
  - [1.0, 0.0, 0.0]
  - [0.0, 0.0, 1.0]
```

After editing, regenerate:

```bash
python3 tools/generate_visualization.py
```

## Source Pose NPZ Format

Each source pose file contains one or more arm keys:

```text
<arm_key>_positions: float32 [T, 3]
<arm_key>_rotations: float32 [T, 3, 3]
```

`positions` and `rotations` should already be parsed into the dataset base/world
frame, before applying the A2D TCP local adapter.

The frame count `T` should match the camera clip frame count, or at least cover
the same sampled time window. If the camera clip has more frames than the pose
file, the TCP visualization uses the pose file length.

Example for a dual-arm clip:

```text
left_positions    float32 [40, 3]
left_rotations    float32 [40, 3, 3]
right_positions   float32 [40, 3]
right_rotations   float32 [40, 3, 3]
```

The `left` and `right` prefixes are the arm keys. They must match the YAML
`arms[].key` values:

```yaml
arms:
  - key: left
  - key: right
```

The pose file should store raw/source TCP rotations in the dataset base/world
frame, not camera-frame rotations and not already camera-transformed rotations.
The YAML is responsible for applying camera and TCP-local transforms.

## Adding A New Clip

To add a new dataset clip:

1. Put its camera video under `assets/clips/`.
2. Put its source TCP pose file under `data/source_poses/`.
3. Add one `clips:` entry in `config/clips.yaml`.
4. Run `python3 tools/generate_visualization.py`.

Minimum required files:

```text
assets/clips/camera_my_dataset.mp4
data/source_poses/my_dataset_source_pose.npz
```

Minimum YAML entry:

```yaml
- id: my_dataset
  title: My Dataset
  enabled: true
  camera_clip: assets/clips/camera_my_dataset.mp4
  source_pose: data/source_poses/my_dataset_source_pose.npz
  output_tcp_clip: outputs/tcp3d_my_dataset.mp4
  source_path: /optional/original/data/path
  camera_key: optional_camera_topic_or_field
  note: optional human-readable note
  camera:
    convention: "visual camera frame: +X right, +Y down, +Z forward"
    cam_to_base:
      rotation:
        - [0.0, 0.0, 1.0]
        - [-1.0, 0.0, 0.0]
        - [0.0, -1.0, 0.0]
    note: "example: cam X=-base Y, cam Y=-base Z, cam Z=base X"
  arms:
    - key: right
      name: right
      target_arm: right
      color: "#1f77b4"
      tcp_local_adapter:
        rotation:
          - [1.0, 0.0, 0.0]
          - [0.0, 1.0, 0.0]
          - [0.0, 0.0, 1.0]
```

For a single-arm source, use one arm key, for example `single`. The NPZ must then
contain:

```text
single_positions  float32 [T, 3]
single_rotations  float32 [T, 3, 3]
```

For a dual-arm source, use two keys, for example `left` and `right`, and provide
both sets of arrays.

## Quick Validation

After adding or editing a clip:

```bash
python3 tools/generate_visualization.py --only my_dataset
```

Then open `index.html` and check:

- The moving TCP trajectory matches the moving robot arm in the camera video.
- Left/right arms appear on the correct side of the first-person camera plot.
- The RGB local axes rotate in the same qualitative direction as the gripper.
- If only the local axes are wrong but the trajectory is right, edit
  `tcp_local_adapter`.
- If the trajectory appears mirrored or on the wrong side, edit `cam_to_base`.
