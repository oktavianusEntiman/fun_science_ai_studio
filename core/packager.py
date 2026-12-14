"""Packages all 12 required YouTube production deliverables into output/<slug>/."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from ai.research_engine import ResearchDossier
from ai.script_generator import VideoScript
from ai.seo_generator import SeoMetadataPackage
from ai.storyboard_generator import StoryboardPackage
from ai.title_generator import TitlePackage
from quality.qc_engine import QualityReport


REQUIRED_OUTPUT_FILES: List[str] = [
    "final_video.mp4",
    "thumbnail.png",
    "subtitles.srt",
    "script.md",
    "storyboard.json",
    "titles.json",
    "description.txt",
    "tags.txt",
    "chapters.txt",
    "sources.json",
    "asset_license_manifest.json",
    "quality_report.json",
]


class OutputPackager:
    """Writes manifest files and verifies that all 12 required deliverables exist in output/<slug>/."""

    @staticmethod
    def build_license_manifest(
        storyboard: StoryboardPackage,
        tts_backend: str,
        tts_voice: str,
        audio_license_records: List[dict],
    ) -> dict:
        assets = [
            {
                "asset_category": "script_and_research",
                "asset_name": "Original Educational Narration Script & Storyboard",
                "source": "Generated via Gemini API from original prompt",
                "license": "User-Owned Original Content (Commercial Use Permitted)",
                "commercial_use_permitted": True,
            },
            {
                "asset_category": "2d_visuals_and_characters",
                "asset_name": f"Original 2D Characters ({', '.join(c.name for c in storyboard.characters)}) & Infographics",
                "source": "Fun Science & Explainers AI Studio (Procedural Pillow/Matplotlib Engine)",
                "license": "Original Programmatic Artwork (100% Commercial Safe)",
                "commercial_use_permitted": True,
            },
            {
                "asset_category": "narration_tts",
                "asset_name": f"Local American English TTS ({tts_voice})",
                "source": tts_backend,
                "license": "Local Permissive Open-Source / OS TTS Voice (No Third-Party Clone)",
                "commercial_use_permitted": True,
            },
        ]
        assets.extend(audio_license_records)
        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "free_only_pipeline": True,
            "assets": assets,
        }

    @staticmethod
    def write_all_package_files(
        output_dir: Path,
        dossier: ResearchDossier,
        title_pkg: TitlePackage,
        script: VideoScript,
        storyboard: StoryboardPackage,
        seo: SeoMetadataPackage,
        license_manifest: dict,
        qc_report: QualityReport,
    ) -> List[str]:
        """Persist all structured metadata files and return list of missing files (empty if complete)."""
        output_dir.mkdir(parents=True, exist_ok=True)

        (output_dir / "sources.json").write_text(dossier.model_dump_json(indent=2), encoding="utf-8")
        (output_dir / "titles.json").write_text(title_pkg.model_dump_json(indent=2), encoding="utf-8")
        (output_dir / "script.md").write_text(script.full_markdown, encoding="utf-8")
        (output_dir / "storyboard.json").write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
        (output_dir / "description.txt").write_text(seo.description, encoding="utf-8")
        (output_dir / "tags.txt").write_text(", ".join(seo.tags), encoding="utf-8")
        (output_dir / "chapters.txt").write_text(
            "\n".join(f"{c.timestamp} {c.title}" for c in seo.chapters),
            encoding="utf-8",
        )
        (output_dir / "asset_license_manifest.json").write_text(
            json.dumps(license_manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (output_dir / "quality_report.json").write_text(
            qc_report.model_dump_json(indent=2),
            encoding="utf-8",
        )

        missing = [fname for fname in REQUIRED_OUTPUT_FILES if not (output_dir / fname).exists()]
        return missing