import json
from pathlib import Path
from audio.tts_engine import LocalTTSEngine
from visual.flat_vector.storyboard_runner import render_storyboard_longform

sb_path = Path(r"output\everyday_physics_explained_the_surprising_science_explained\storyboard.json")
project_dir = Path(r"output\flat_vector_full_audio")
audio_dir = project_dir / "audio"
audio_dir.mkdir(parents=True, exist_ok=True)

data = json.loads(sb_path.read_text(encoding="utf-8"))
scenes = data.get("scenes", data if isinstance(data, list) else [])

tts = LocalTTSEngine()
print(f"TTS Backend aktif: {tts.active_backend}")

for idx, sc in enumerate(scenes, start=1):
    scene_id = str(sc.get("scene_id") or f"scene_{idx:02d}")
    text = str(
        sc.get("narration_segment")
        or sc.get("narration")
        or sc.get("voiceover")
        or ""
    ).strip()
    out_wav = audio_dir / f"{scene_id}.wav"
    if not text:
        print(f"[SKIP] {scene_id}: tidak ada teks narasi")
        continue
    if out_wav.exists() and out_wav.stat().st_size > 0:
        print(f"[CACHE] {out_wav.name} ({tts.get_wav_duration(out_wav):.2f}s)")
        continue
    res = tts.synthesize_text(text, out_wav)
    print(f"[OK] {out_wav.name} -> {res.duration_seconds:.2f}s")

print("\nMulai render ulang Long-form dengan audio tersinkron...")
report = render_storyboard_longform(
    storyboard_path=sb_path,
    project_dir=project_dir,
    fps=30,
    crf=19,
    width=1920,
    height=1080,
    resume=True,
    audio_source_dir=project_dir,
)
print("\n=== HASIL RENDER ===")
print(json.dumps(report, indent=2))
