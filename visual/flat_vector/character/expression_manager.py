from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class FacialExpression:
    name: str
    eye_scale_y: float = 1.0
    pupil_offset_y: float = 0.0
    brow_left_angle: float = 0.0
    brow_right_angle: float = 0.0
    brow_offset_y: float = 0.0
    mouth_type: str = "smile"  # smile, frown, open_o, open_talk, flat, smirk


EXPRESSIONS: Dict[str, FacialExpression] = {
    "neutral": FacialExpression("neutral", eye_scale_y=1.0, mouth_type="flat"),
    "happy": FacialExpression("happy", eye_scale_y=0.9, brow_offset_y=-3.0, mouth_type="smile"),
    "sad": FacialExpression(
        "sad", eye_scale_y=0.85, brow_left_angle=-16.0, brow_right_angle=16.0, brow_offset_y=2.0, mouth_type="frown"
    ),
    "surprised": FacialExpression(
        "surprised", eye_scale_y=1.25, brow_offset_y=-8.0, mouth_type="open_o"
    ),
    "angry": FacialExpression(
        "angry", eye_scale_y=0.8, brow_left_angle=20.0, brow_right_angle=-20.0, brow_offset_y=4.0, mouth_type="frown"
    ),
    "confused": FacialExpression(
        "confused", eye_scale_y=0.95, brow_left_angle=-12.0, brow_right_angle=14.0, brow_offset_y=-2.0, mouth_type="smirk"
    ),
    "curious": FacialExpression(
        "curious", eye_scale_y=1.1, brow_left_angle=-6.0, brow_right_angle=10.0, brow_offset_y=-5.0, mouth_type="smirk"
    ),
    "shocked": FacialExpression(
        "shocked", eye_scale_y=1.35, brow_offset_y=-10.0, mouth_type="open_o"
    ),
}


class ExpressionManager:
    """Resolves expression presets and blinking overrides for SVG characters."""

    def get(self, name: str, blink: bool = False, talking: bool = False) -> FacialExpression:
        key = (name or "neutral").strip().lower()
        expr = EXPRESSIONS.get(key, EXPRESSIONS["neutral"])
        eye_y = 0.12 if blink else expr.eye_scale_y
        mouth = "open_talk" if talking else expr.mouth_type
        return FacialExpression(
            name=expr.name,
            eye_scale_y=eye_y,
            pupil_offset_y=expr.pupil_offset_y,
            brow_left_angle=expr.brow_left_angle,
            brow_right_angle=expr.brow_right_angle,
            brow_offset_y=expr.brow_offset_y,
            mouth_type=mouth,
        )

    @staticmethod
    def list_expressions() -> list[str]:
        return sorted(EXPRESSIONS.keys())
