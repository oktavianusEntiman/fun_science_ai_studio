from __future__ import annotations

import json
import subprocess
import time
import wave
from pathlib import Path
from typing import Dict, List, Optional

from visual.flat_vector.engine import FlatVectorMotionEngine
from visual.flat_vector.pipeline import validate_video_with_ffprobe
from visual.flat_vector.scene_composer import SceneSpec


def _get_wav_duration(wav_path: Path) -> Optional[float]:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 3)
    except Exception:
        pass
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(wav_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return round(float(probe.stdout.strip()), 3)
    except Exception:
        return None


def _find_scene_audio(source_root: Path, project_dir: Path, scene_id: str, idx: int) -> Optional[Path]:
    candidates = [
        source_root / "audio" / f"{scene_id}.wav",
        project_dir / "audio" / f"{scene_id}.wav",
    ]
    for path in candidates:
        if path.exists() and path.stat().st_size > 0:
            return path
    return None


def _pick_pose_and_expression(scene: Dict[str, object], idx: int) -> tuple[str, str]:
    text = str(scene.get("narration", "") or scene.get("visual_direction", "")).lower()
    if any(k in text for k in ("shock", "surpris", "twist", "whoa", "mind")):
        return "talking", "surprised"
    if any(k in text for k in ("why", "how", "wonder", "mystery", "curious")):
        return "thinking", "curious"
    if any(k in text for k in ("fact", "data", "percent", "number", "chart")):
        return "pointing", "curious"
    return ("talking", "happy") if idx % 2 == 1 else ("pointing", "curious")


def _extract_headline(scene: Dict[str, object], idx: int) -> str:
    for key in ("title", "headline", "on_screen_text", "hook", "objective"):
        raw_val = scene.get(key)
        if not raw_val:
            continue
        if isinstance(raw_val, list):
            val = " ".join(str(x).strip() for x in raw_val[:1] if str(x).strip())
        else:
            val = str(raw_val).strip()
        if val:
            return " ".join(val.split()[:6])
    narration = str(scene.get("narration") or "").strip()
    if narration:
        return " ".join(narration.split()[:6]) + "..."
    return f"FizzleTheory Scene {idx}"


def render_storyboard_longform(
    storyboard_path: Path | str,
    project_dir: Path | str,
    fps: int = 30,
    crf: int = 19,
    width: int = 1920,
    height: int = 1080,
    resume: bool = True,
    max_scenes: Optional[int] = None,
    audio_source_dir: Optional[Path | str] = None,
) -> Dict[str, object]:
    """Render a multi-scene storyboard.json with per-scene audio sync, checkpoints, and FFmpeg concat."""
    sb_path = Path(storyboard_path)
    source_root = Path(audio_source_dir) if audio_source_dir else sb_path.parent
    if source_root.name.lower() == "storyboard":
        source_root = source_root.parent

    root = Path(project_dir)
    scenes_dir = root / "renders" / "scenes"
    final_dir = root / "final"
    reports_dir = root / "reports"
    for d in (scenes_dir, final_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)

    raw = json.loads(sb_path.read_text(encoding="utf-8"))
    scenes: List[Dict[str, object]] = raw.get("scenes", raw if isinstance(raw, list) else [])
    if max_scenes is not None:
        scenes = scenes[: max(1, int(max_scenes))]

    engine = FlatVectorMotionEngine(fps=fps, crf=crf)
    scene_files: List[Path] = []
    skipped = 0
    rendered = 0
    synced_audio_count = 0

    for idx, sc in enumerate(scenes, start=1):
        scene_id = str(sc.get("scene_id") or f"scene_{idx:02d}")
        out_mp4 = scenes_dir / f"{scene_id}_fv.mp4"

        if resume and out_mp4.exists() and out_mp4.stat().st_size > 0:
            scene_files.append(out_mp4)
            skipped += 1
            continue

        title = _extract_headline(sc, idx)
        audio_path = _find_scene_audio(source_root, root, scene_id, idx)
        wav_duration = _get_wav_duration(audio_path) if audio_path else None
        if audio_path:
            synced_audio_count += 1

        duration = wav_duration or float(sc.get("duration_seconds") or sc.get("duration") or 4.0)
        pose, expr = _pick_pose_and_expression(sc, idx)

        chart_title = "Key Insight" if idx % 2 == 1 else "Why It Happens"
        chart_labels = ["Hook", "Setup", "Twist"] if idx % 2 == 1 else ["Cause", "Effect", "Result"]
        chart_values = [35, 70, 95] if idx % 2 == 1 else [25, 60, 88]

        spec = SceneSpec(
            width=width,
            height=height,
            title_text=title[:64],
            highlight_words=["FizzleTheory", "Twist", "Science", "Why", "How"],
            character_pose=pose,
            character_expression=expr,
            character_talking=True,
            chart_title=chart_title,
            chart_labels=chart_labels,
            chart_values=chart_values,
        )
        t0 = time.time()
        print(f"[Scene {idx}/{len(scenes)}] Rendering {scene_id} ({duration:.1f}s)...", flush=True)
        engine.render_scene_mp4(out_mp4, spec, duration_sec=max(1.0, duration), audio_path=audio_path)
        print(f"[Scene {idx}/{len(scenes)}] Done {scene_id} in {time.time() - t0:.1f}s", flush=True)
        scene_files.append(out_mp4)
        rendered += 1

    concat_txt = scenes_dir / "concat_list.txt"
    concat_lines = [f"file '{p.resolve().as_posix()}'" for p in scene_files]
    concat_txt.write_text("\n".join(concat_lines), encoding="utf-8")

    final_mp4 = final_dir / "fizzle_theory_longform.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c", "copy",
            str(final_mp4),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    val = validate_video_with_ffprobe(final_mp4)
    report = {
        "storyboard": str(sb_path),
        "audio_source_dir": str(source_root),
        "total_scenes": len(scene_files),
        "rendered_scenes": rendered,
        "skipped_cached_scenes": skipped,
        "synced_audio_scenes": synced_audio_count,
        "final_mp4": str(final_mp4),
        "validation": val.__dict__,
    }
    (reports_dir / "render_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
