"""Project workspace creation, slugification, and checkpoint persistence."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


PRODUCTION_STAGES: List[str] = [
    "Initializing",
    "Researching Topic",
    "Generating Titles",
    "Writing Script",
    "Generating Storyboard",
    "Creating Visual Assets",
    "Generating Narration",
    "Creating Subtitles",
    "Rendering Video",
    "Generating Thumbnail",
    "Running Quality Checks",
    "Packaging Final Output",
]


def slugify_topic(topic: str) -> str:
    """Convert a video topic into a clean filesystem-safe directory slug."""
    cleaned = topic.strip().lower()
    cleaned = re.sub(r"[^a-z0-9\s-]", "", cleaned)
    cleaned = re.sub(r"[\s-]+", "_", cleaned).strip("_")
    return cleaned[:80] or "untitled_science_video"


class ProjectCheckpoint(BaseModel):
    """Serializable state saved after every major pipeline stage."""

    topic: str
    slug: str
    created_at: str
    updated_at: str
    current_stage_index: int = 0
    current_stage_name: str = "Initializing"
    completed_stages: List[str] = Field(default_factory=list)
    status: str = "initialized"  # initialized | running | paused | completed | failed
    last_error: Optional[str] = None
    artifacts: Dict[str, Any] = Field(default_factory=dict)


class ProjectManager:
    """Manages project directories, output folders, and stage checkpoints."""

    def __init__(self, projects_dir: Path, output_dir: Path) -> None:
        self.projects_dir = projects_dir
        self.output_dir = output_dir
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def create_or_load_project(self, topic: str) -> tuple[ProjectCheckpoint, Path, Path]:
        """Initialize a new project workspace or load an existing checkpoint."""
        slug = slugify_topic(topic)
        project_path = self.projects_dir / slug
        project_output_path = self.output_dir / slug
        project_path.mkdir(parents=True, exist_ok=True)
        project_output_path.mkdir(parents=True, exist_ok=True)

        checkpoint_file = project_path / "checkpoint.json"
        if checkpoint_file.exists():
            data = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            checkpoint = ProjectCheckpoint(**data)
            return checkpoint, project_path, project_output_path

        now = datetime.now(timezone.utc).isoformat()
        checkpoint = ProjectCheckpoint(
            topic=topic.strip(),
            slug=slug,
            created_at=now,
            updated_at=now,
        )
        self.save_checkpoint(checkpoint, project_path)
        return checkpoint, project_path, project_output_path

    def save_checkpoint(self, checkpoint: ProjectCheckpoint, project_path: Path) -> None:
        """Atomically persist checkpoint state to disk."""
        checkpoint.updated_at = datetime.now(timezone.utc).isoformat()
        checkpoint_file = project_path / "checkpoint.json"
        temp_file = project_path / "checkpoint.json.tmp"
        temp_file.write_text(checkpoint.model_dump_json(indent=2), encoding="utf-8")
        import time
        for _attempt in range(5):
            try:
                temp_file.replace(checkpoint_file)
                break
            except PermissionError:
                if _attempt == 4:
                    raise
                time.sleep(0.2 * (_attempt + 1))