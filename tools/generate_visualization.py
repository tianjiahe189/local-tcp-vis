#!/usr/bin/env python3
"""Generate A2D TCP alignment visualization videos and HTML.

The project is intentionally data-driven:
  - config/clips.yaml stores camera-frame and TCP-local rotations.
  - data/source_poses/*.npz stores parsed TCP poses in each dataset base frame.
  - assets/clips/*.mp4 stores the corresponding camera clips.

The renderer applies:
  R_aligned_base = R_source_base @ tcp_local_adapter
  p_camera = R_base_to_camera @ p_base
  R_camera = R_base_to_camera @ R_aligned_base
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
LOCAL_DEPS = ROOT / ".python_deps"
if LOCAL_DEPS.exists():
    sys.path.insert(0, str(LOCAL_DEPS))

import imageio.v2 as imageio
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402


DEFAULT_CONFIG = ROOT / "config" / "clips.yaml"


def as_rotation(value, label: str) -> np.ndarray:
    arr = np.asarray(value, dtype=float)
    if arr.shape != (3, 3):
        raise ValueError(f"{label} must be a 3x3 matrix, got {arr.shape}")
    return arr


def base_to_camera_matrix(camera_cfg: dict) -> np.ndarray:
    if "base_to_camera" in camera_cfg:
        return as_rotation(camera_cfg["base_to_camera"]["rotation"], "base_to_camera.rotation")
    if "cam_to_base" in camera_cfg:
        return as_rotation(camera_cfg["cam_to_base"]["rotation"], "cam_to_base.rotation").T
    raise KeyError("camera config must contain cam_to_base or base_to_camera")


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_source_pose(path: Path, arm_key: str) -> tuple[np.ndarray, np.ndarray]:
    data = np.load(path, allow_pickle=False)
    positions = np.asarray(data[f"{arm_key}_positions"], dtype=float)
    rotations = np.asarray(data[f"{arm_key}_rotations"], dtype=float)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError(f"{path}:{arm_key}_positions must have shape [T,3]")
    if rotations.ndim != 3 or rotations.shape[1:] != (3, 3):
        raise ValueError(f"{path}:{arm_key}_rotations must have shape [T,3,3]")
    return positions, rotations


def transform_clip(clip: dict) -> list[dict]:
    source_path = ROOT / clip["source_pose"]
    r_base_to_camera = base_to_camera_matrix(clip["camera"])
    trajectories = []
    for arm in clip["arms"]:
        positions, rotations = load_source_pose(source_path, arm["key"])
        adapter = as_rotation(arm["tcp_local_adapter"]["rotation"], f"{clip['id']}:{arm['key']}")
        aligned = np.asarray([rot @ adapter for rot in rotations], dtype=float)
        trajectories.append(
            {
                "name": arm.get("name", arm["key"]),
                "target_arm": arm.get("target_arm", arm["key"]),
                "color": arm.get("color", "#1f77b4"),
                "positions": (r_base_to_camera @ positions.T).T,
                "rotations": np.asarray([r_base_to_camera @ rot for rot in aligned], dtype=float),
            }
        )
    return trajectories


def write_video(path: Path, frames: Iterable[np.ndarray], fps: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with imageio.get_writer(
        str(path),
        format="FFMPEG",
        mode="I",
        fps=fps,
        codec="libx264",
        quality=7,
        macro_block_size=2,
    ) as writer:
        for frame in frames:
            writer.append_data(np.asarray(frame, dtype=np.uint8))


def fig_to_rgb(fig) -> np.ndarray:
    fig.canvas.draw()
    rgba = np.asarray(fig.canvas.buffer_rgba())
    return rgba[..., :3].copy()


def equal_limits(ax, positions: np.ndarray) -> float:
    mins = positions.min(axis=0)
    maxs = positions.max(axis=0)
    center = (mins + maxs) / 2.0
    span = float(max((maxs - mins).max(), 0.16))
    radius = span * 0.65
    ax.set_xlim(center[0] - radius, center[0] + radius)
    ax.set_ylim(center[1] - radius, center[1] + radius)
    ax.set_zlim(center[2] - radius, center[2] + radius)
    try:
        ax.set_box_aspect((1, 1, 1))
    except Exception:
        pass
    return span


def draw_axes(ax, origin: np.ndarray, rotation: np.ndarray, length: float) -> None:
    for idx, color in enumerate(["red", "green", "blue"]):
        vec = rotation[:, idx] * length
        ax.quiver(*origin, *vec, color=color, linewidth=2.0, arrow_length_ratio=0.25)


def render_tcp_video(clip: dict, trajectories: list[dict], output_path: Path, cfg: dict) -> None:
    all_positions = np.concatenate([t["positions"] for t in trajectories], axis=0)
    frame_count = min(len(t["positions"]) for t in trajectories)
    fps = int(cfg.get("fps", 10))
    render_cfg = cfg.get("render", {})
    axis_scale = float(render_cfg.get("axis_length_scale", 0.13))
    min_axis = float(render_cfg.get("min_axis_length", 0.025))
    first_person = bool(render_cfg.get("first_person_camera_view", True))

    frames = []
    fig = plt.figure(figsize=(6.4, 6.0), dpi=120)
    ax = fig.add_subplot(111, projection="3d")
    for idx in range(frame_count):
        ax.clear()
        span = equal_limits(ax, all_positions)
        axis_len = max(span * axis_scale, min_axis)
        if first_person:
            ax.view_init(elev=-90, azim=-90)
        else:
            ax.view_init(elev=22, azim=-62)
        ax.set_title(f"{clip['title']} camera-frame TCP", fontsize=11)
        ax.set_xlabel("camera X / right")
        ax.set_ylabel("camera Y / down")
        ax.set_zlabel("camera Z / forward")
        ax.grid(True, linewidth=0.6, alpha=0.55)
        for traj in trajectories:
            p = traj["positions"]
            label = f"{traj['name']} -> {traj['target_arm']}"
            ax.plot(
                p[: idx + 1, 0],
                p[: idx + 1, 1],
                p[: idx + 1, 2],
                color=traj["color"],
                linewidth=2.0,
                label=label,
            )
            ax.scatter(p[idx, 0], p[idx, 1], p[idx, 2], color=traj["color"], s=24)
            draw_axes(ax, p[idx], traj["rotations"][idx], axis_len)
        ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()
        frames.append(fig_to_rgb(fig))
    plt.close(fig)
    write_video(output_path, frames, fps=fps)


def matrix_html(matrix: np.ndarray) -> str:
    rows = [[round(float(v), 6) for v in row] for row in matrix]
    return html.escape(json.dumps(rows, ensure_ascii=False))


def clip_card(clip: dict) -> str:
    camera = html.escape(clip["camera_clip"])
    tcp = html.escape(clip["output_tcp_clip"])
    title = html.escape(clip["title"])
    note = html.escape(str(clip.get("note", "")))
    source_path = html.escape(str(clip.get("source_path", "")))
    camera_key = html.escape(str(clip.get("camera_key", "")))
    cam_to_base = as_rotation(clip["camera"]["cam_to_base"]["rotation"], "cam_to_base.rotation")
    arm_rows = []
    for arm in clip["arms"]:
        adapter = as_rotation(arm["tcp_local_adapter"]["rotation"], "tcp_local_adapter.rotation")
        arm_rows.append(
            "<tr>"
            f"<td>{html.escape(arm.get('name', arm['key']))}</td>"
            f"<td>{html.escape(arm.get('target_arm', arm['key']))}</td>"
            f"<td><code>{matrix_html(adapter)}</code></td>"
            "</tr>"
        )
    return f"""
<section class="clip" id="{html.escape(clip['id'])}">
  <h2>{title}</h2>
  <div class="media-grid">
    <figure>
      <figcaption>Main camera clip</figcaption>
      <video controls preload="metadata" src="{camera}"></video>
    </figure>
    <figure>
      <figcaption>Generated camera-frame TCP visualization</figcaption>
      <video controls preload="metadata" src="{tcp}"></video>
    </figure>
  </div>
  <dl>
    <dt>Camera key</dt><dd><code>{camera_key}</code></dd>
    <dt>Source path</dt><dd><code>{source_path}</code></dd>
    <dt>Camera note</dt><dd>{html.escape(str(clip.get('camera', {}).get('note', '')))}</dd>
    <dt>Note</dt><dd>{note}</dd>
    <dt>cam_to_base</dt><dd><code>{matrix_html(cam_to_base)}</code></dd>
  </dl>
  <table>
    <thead><tr><th>Arm</th><th>Target</th><th>tcp_local_adapter</th></tr></thead>
    <tbody>{''.join(arm_rows)}</tbody>
  </table>
</section>
"""


def write_index(clips: list[dict], output_path: Path) -> None:
    cards = "\n".join(clip_card(clip) for clip in clips)
    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>A2D TCP Alignment Visualizer</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #202124;
      --muted: #60646c;
      --line: #d9dde3;
      --bg: #f6f7f9;
      --panel: #fff;
      --accent: #1f6feb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--ink);
      background: var(--bg);
    }}
    header {{
      padding: 26px 32px 18px;
      background: #fff;
      border-bottom: 1px solid var(--line);
      position: sticky;
      top: 0;
      z-index: 2;
    }}
    h1 {{ margin: 0 0 8px; font-size: 26px; letter-spacing: 0; }}
    h2 {{ margin: 0 0 14px; font-size: 20px; letter-spacing: 0; }}
    p {{ margin: 0; color: var(--muted); line-height: 1.55; max-width: 1120px; }}
    main {{ padding: 24px 32px 44px; max-width: 1440px; margin: 0 auto; }}
    .clip {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      margin: 0 0 18px;
    }}
    .media-grid {{
      display: grid;
      grid-template-columns: minmax(260px, .58fr) minmax(420px, 1fr);
      gap: 14px;
      align-items: start;
    }}
    figure {{ margin: 0; }}
    figcaption {{ color: var(--muted); font-size: 13px; margin: 0 0 6px; }}
    video {{
      width: 100%;
      max-width: 100%;
      background: #111;
      border: 1px solid var(--line);
      border-radius: 6px;
      display: block;
    }}
    dl {{
      display: grid;
      grid-template-columns: 150px 1fr;
      gap: 7px 12px;
      margin: 14px 0;
    }}
    dt {{ color: var(--muted); }}
    dd {{ margin: 0; overflow-wrap: anywhere; }}
    code {{
      background: #eef1f5;
      padding: 1px 4px;
      border-radius: 4px;
      font-size: 12px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      border-top: 1px solid var(--line);
      margin-top: 10px;
      font-size: 13px;
    }}
    th, td {{
      text-align: left;
      vertical-align: top;
      padding: 8px 10px;
      border-bottom: 1px solid var(--line);
    }}
    th {{ color: var(--muted); font-weight: 600; }}
    @media (max-width: 900px) {{
      header, main {{ padding-left: 16px; padding-right: 16px; }}
      .media-grid, dl {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>A2D TCP Alignment Visualizer</h1>
    <p>Generated from <code>config/clips.yaml</code>. Edit per-clip <code>cam_to_base</code> and <code>tcp_local_adapter</code>, then run <code>python3 tools/generate_visualization.py</code>.</p>
  </header>
  <main>
    {cards}
  </main>
</body>
</html>
"""
    output_path.write_text(html_text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--only", action="append", help="Render only the given clip id; can repeat.")
    parser.add_argument("--skip-videos", action="store_true")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    only = set(args.only or [])
    clips = [clip for clip in cfg["clips"] if clip.get("enabled", True)]
    if only:
        clips = [clip for clip in clips if clip["id"] in only]

    for clip in clips:
        trajectories = transform_clip(clip)
        output_path = ROOT / clip["output_tcp_clip"]
        if not args.skip_videos:
            render_tcp_video(clip, trajectories, output_path, cfg)
            print(f"wrote {output_path}")

    write_index([clip for clip in cfg["clips"] if clip.get("enabled", True)], ROOT / "index.html")
    print(f"wrote {ROOT / 'index.html'}")


if __name__ == "__main__":
    main()
