# A2D TCP Alignment Visualizer

这是一个可复用的 TCP 坐标系可视化项目，用来检查某个数据集 clip 的主相机视频，和该 clip 对应的 TCP 轨迹、TCP local axis 在相机坐标系下是否对齐。

项目的核心设计是：**视频、原始 TCP pose、相机到 base 的变换、TCP local adapter 都拆开配置**。后续你可以只改 `config/clips.yaml` 里的矩阵，或者新增一个 clip 和一份 pose 文件，就重新生成同样风格的可视化结果。

## 快速运行

```bash
pip install -r requirements.txt
python3 tools/generate_visualization.py
```

然后打开：

```text
index.html
```

只重新生成某一个 clip：

```bash
python3 tools/generate_visualization.py --only droid
```

## 目录结构

- `config/clips.yaml`：每个 clip 的配置，包含 `cam_to_base` 和 `tcp_local_adapter`。
- `assets/clips/*.mp4`：主相机视频片段。
- `data/source_poses/*.npz`：已经解析好的原始 TCP pose，位于各数据集自己的 base/world 坐标系下。
- `outputs/tcp3d_*.mp4`：根据 YAML 重新生成的 TCP 3D 可视化视频。
- `tools/generate_visualization.py`：生成脚本。
- `index.html`：最终可视化页面。

## 坐标系约定

可视化里的 camera frame 约定是：

```text
+X：图像右方
+Y：图像下方
+Z：从相机镜头向前，进入画面深处
```

`camera.cam_to_base.rotation` 是一个 3x3 矩阵，表示：

```text
base/world 向量 = cam_to_base @ camera 向量
```

也就是说，它把 camera frame 里的向量映射到该数据集的 base/world frame。

生成器内部会使用它的转置：

```text
p_camera = transpose(cam_to_base) @ p_base
R_camera = transpose(cam_to_base) @ R_aligned_base
```

`arms[].tcp_local_adapter.rotation` 是 TCP local axis 的变换矩阵，右乘到 source TCP rotation 上：

```text
R_aligned_base = R_source_base @ tcp_local_adapter
```

注意：`tcp_local_adapter` 只改变 TCP local axis 的语义，比如把 source 的 local Y 当成 A2D 的 local Z。它不包含 tool offset 的平移修正。

## 如何调整现有数据集

如果轨迹在相机图里左右反了、上下反了、或者整体在不对的位置，通常需要改：

```yaml
camera:
  cam_to_base:
    rotation: ...
```

例如，如果视频里动的是右手，但 3D 可视化里 right TCP 出现在 left TCP 左边，通常说明 camera `+X` 的方向判断反了。应该调整 `cam_to_base`，让 camera `+X` 对应 base/world 里视觉上向右的方向。

如果 TCP 轨迹位置是对的，但 RGB local axis 的朝向或旋转方向不对，通常需要改：

```yaml
arms:
  - key: right
    tcp_local_adapter:
      rotation: ...
```

一般这里使用 90 度 / 180 度的 signed axis permutation，不建议随手写任意角度连续旋转。例如绕 source local Z 正方向旋转 90 度，可以写成：

```yaml
rotation:
  - [0.0, -1.0, 0.0]
  - [1.0, 0.0, 0.0]
  - [0.0, 0.0, 1.0]
```

改完以后重新生成：

```bash
python3 tools/generate_visualization.py
```

## 原始 Pose 文件格式

新增 clip 时需要提供一份 `.npz`，放在：

```text
data/source_poses/
```

每个 arm 需要两组数组：

```text
<arm_key>_positions: float32 [T, 3]
<arm_key>_rotations: float32 [T, 3, 3]
```

含义：

- `<arm_key>_positions`：每一帧 TCP position，位于该数据集自己的 base/world frame。
- `<arm_key>_rotations`：每一帧 source TCP rotation matrix，位于该数据集自己的 base/world frame。
- `T`：帧数，最好和 camera clip 对应的采样时间窗一致。

这份 `.npz` 中的 rotation 应该是**原始 source TCP local frame**，不要提前乘 A2D adapter，也不要提前转到 camera frame。生成器会根据 YAML 做这些事情。

单臂例子：

```text
single_positions  float32 [T, 3]
single_rotations  float32 [T, 3, 3]
```

双臂例子：

```text
left_positions    float32 [T, 3]
left_rotations    float32 [T, 3, 3]
right_positions   float32 [T, 3]
right_rotations   float32 [T, 3, 3]
```

这里的 `single`、`left`、`right` 就是 YAML 里的 `arms[].key`，必须一一对应：

```yaml
arms:
  - key: left
  - key: right
```

## 新增一个 Clip 需要准备什么

至少需要两类文件：

```text
assets/clips/camera_my_dataset.mp4
data/source_poses/my_dataset_source_pose.npz
```

然后在 `config/clips.yaml` 里新增一个 `clips:` 条目。

最小示例：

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

字段说明：

- `id`：唯一 id，会用于 HTML anchor 和输出文件命名。
- `camera_clip`：相机视频路径。
- `source_pose`：原始 TCP pose `.npz` 路径。
- `output_tcp_clip`：生成后的 TCP 3D 视频路径。
- `camera.cam_to_base.rotation`：camera frame 到 base/world frame 的 3x3 矩阵。
- `arms[].key`：必须匹配 `.npz` 里的 `<arm_key>_positions` 和 `<arm_key>_rotations` 前缀。
- `arms[].target_arm`：只是展示用，说明这个 source arm 对齐到 A2D 的 left/right/single。
- `arms[].tcp_local_adapter.rotation`：source TCP local frame 到 A2D TCP local frame 的 adapter。

## 新增后如何检查

只生成新增的 clip：

```bash
python3 tools/generate_visualization.py --only my_dataset
```

然后打开 `index.html` 看：

- 视频里动的机械臂，是否和 3D 轨迹里的对应 arm 一致。
- left/right 是否在第一视角可视化中处于正确左右位置。
- TCP 轨迹方向是否和视频里的运动方向一致。
- RGB local axis 的旋转方向是否和夹爪目测旋转方向一致。

判断规则：

- 如果轨迹整体镜像、左右反、上下反，优先改 `cam_to_base`。
- 如果轨迹位置对，但 RGB local axis 不对，优先改 `tcp_local_adapter`。
- 如果 left/right 标签反了，检查 `.npz` 的 arm key 和 YAML `arms[].key` 是否对应错了。
