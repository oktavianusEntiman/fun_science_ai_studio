"""Sentence-level English SRT subtitle generator synchronized to real scene audio timings."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List

from audio.audio_mixer import TimelineTimingEntry


@dataclass
class SubtitleCue:
    """Represents a single non-overlapping SRT subtitle entry."""

    index: int
    start_seconds: float
    end_seconds: float
    text: str


class SubtitleEngine:
    """Splits narration into readable 2-line captions aligned with scene audio durations."""

    def __init__(self, max_chars_per_line: int = 44, max_lines: int = 2) -> None:
        self.max_chars_per_line = max_chars_per_line
        self.max_lines = max_lines

    @staticmethod
    def format_srt_time(seconds: float) -> str:
        """Convert float seconds into SRT timestamp format HH:MM:SS,mmm."""
        clamped = max(0.0, seconds)
        total_ms = int(round(clamped * 1000))
        hrs = total_ms // 3_600_000
        mins = (total_ms % 3_600_000) // 60_000
        secs = (total_ms % 60_000) // 1000
        ms = total_ms % 1000
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"

    def _split_into_readable_chunks(self, narration: str) -> List[str]:
        """Break paragraph into sentence-level or clause-level readable caption blocks."""
        clean = re.sub(r"\[SCENE[^\]]*\]", "", narration)
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean:
            return []

        # Split primarily on sentence boundaries (. ! ?)
        raw_sentences = re.split(r"(?<=[.!?])\s+", clean)
        max_block_chars = self.max_chars_per_line * self.max_lines
        chunks: List[str] = []

        for sentence in raw_sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) <= max_block_chars:
                chunks.append(self._wrap_two_lines(sentence))
            else:
                # Split long sentences cleanly along word boundaries
                words = sentence.split()
                current: List[str] = []
                for word in words:
                    candidate = " ".join(current + [word])
                    if len(candidate) <= max_block_chars:
                        current.append(word)
                    else:
                        if current:
                            chunks.append(self._wrap_two_lines(" ".join(current)))
                        current = [word]
                if current:
                    chunks.append(self._wrap_two_lines(" ".join(current)))

        return chunks

    def _wrap_two_lines(self, block: str) -> str:
        """Wrap text balanced across at most 2 lines for clean YouTube readability."""
        if len(block) <= self.max_chars_per_line:
            return block
        words = block.split()
        best_split = len(words) // 2
        best_diff = 999
        for idx in range(1, len(words)):
            l1 = " ".join(words[:idx])
            l2 = " ".join(words[idx:])
            if len(l1) <= self.max_chars_per_line and len(l2) <= self.max_chars_per_line:
                diff = abs(len(l1) - len(l2))
                if diff < best_diff:
                    best_diff = diff
                    best_split = idx
        line1 = " ".join(words[:best_split])
        line2 = " ".join(words[best_split:])
        return f"{line1}\n{line2}" if line2 else line1

    def generate_cues(self, timings: List[TimelineTimingEntry]) -> List[SubtitleCue]:
        """Distribute subtitle timestamps proportionally across each scene's spoken audio."""
        cues: List[SubtitleCue] = []
        cue_idx = 1

        for entry in timings:
            chunks = self._split_into_readable_chunks(entry.narration_text)
            if not chunks:
                continue

            total_chars = sum(max(1, len(c.replace("\n", " "))) for c in chunks)
            spoken_duration = max(0.8, entry.audio_duration_seconds)
            cursor = entry.start_seconds

            for c_i, chunk in enumerate(chunks):
                weight = max(1, len(chunk.replace("\n", " "))) / float(total_chars)
                chunk_dur = spoken_duration * weight
                start_t = round(cursor, 3)
                end_t = round(min(entry.end_seconds - 0.03, cursor + chunk_dur), 3)
                if c_i == len(chunks) - 1:
                    end_t = round(min(entry.end_seconds - 0.02, entry.start_seconds + spoken_duration), 3)
                if end_t <= start_t:
                    end_t = round(start_t + 0.35, 3)

                cues.append(
                    SubtitleCue(
                        index=cue_idx,
                        start_seconds=start_t,
                        end_seconds=end_t,
                        text=chunk,
                    )
                )
                cue_idx += 1
                cursor = end_t + 0.01  # Guarantee zero overlap between consecutive subtitles

        return cues

    def write_srt(self, timings: List[TimelineTimingEntry], output_srt: Path) -> List[SubtitleCue]:
        """Generate synchronized SRT file on disk and return structured cues."""
        output_srt.parent.mkdir(parents=True, exist_ok=True)
        cues = self.generate_cues(timings)
        lines: List[str] = []
        for cue in cues:
            lines.append(str(cue.index))
            lines.append(
                f"{self.format_srt_time(cue.start_seconds)} --> {self.format_srt_time(cue.end_seconds)}"
            )
            lines.append(cue.text)
            lines.append("")
        output_srt.write_text("\n".join(lines), encoding="utf-8")
        return cues