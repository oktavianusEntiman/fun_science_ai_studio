from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

from PIL import Image

from visual.flat_vector.character.bone_hierarchy import BoneHierarchy
from visual.flat_vector.character.expression_manager import ExpressionManager
from visual.flat_vector.character.pose_library import PoseLibrary
from visual.flat_vector.svg_renderer import SVGRenderer


@dataclass
class CharacterPalette:
    skin: str = "#FCD34D"
    shirt: str = "#3B82F6"
    pants: str = "#1E293B"
    shoes: str = "#0F172A"
    accent: str = "#F97316"
    hair: str = "#334155"


@dataclass
class CharacterSpec:
    character_id: str = "fizz"
    display_name: str = "Fizz"
    palette: CharacterPalette = field(default_factory=CharacterPalette)
    accessory: str = "glasses"  # glasses, badge, none


class CharacterRig:
    """Lineless flat vector 2D puppet rig rendered via SVGRenderer."""

    def __init__(
        self,
        spec: Optional[CharacterSpec] = None,
        renderer: Optional[SVGRenderer] = None,
    ) -> None:
        self.spec = spec or CharacterSpec()
        self.renderer = renderer or SVGRenderer(supersample=2)
        self.expressions = ExpressionManager()
        self.poses = PoseLibrary()
        self.hierarchy = self._build_hierarchy()

    def _build_hierarchy(self) -> BoneHierarchy:
        h = BoneHierarchy()
        h.add_bone("body", pivot=(200, 300), z_index=20)
        h.add_bone("upper_leg_l", pivot=(175, 360), parent="body", z_index=10)
        h.add_bone("upper_leg_r", pivot=(225, 360), parent="body", z_index=10)
        h.add_bone("upper_arm_l", pivot=(148, 240), parent="body", z_index=15)
        h.add_bone("forearm_l", pivot=(148, 295), parent="upper_arm_l", z_index=16)
        h.add_bone("upper_arm_r", pivot=(252, 240), parent="body", z_index=30)
        h.add_bone("forearm_r", pivot=(252, 295), parent="upper_arm_r", z_index=31)
        h.add_bone("head", pivot=(200, 210), parent="body", z_index=40)
        return h

    def apply_pose(self, pose_name: str, t: float = 0.0) -> None:
        self.hierarchy.reset_transforms()
        pose = self.poses.get_pose(pose_name, t=t)
        for bone_name, (x, y, rot, sx, sy) in pose.items():
            if self.hierarchy.get_bone(bone_name) is not None:
                self.hierarchy.set_transform(bone_name, x=x, y=y, rotation=rot, scale_x=sx, scale_y=sy)

    def _mouth_svg(self, mouth_type: str) -> str:
        if mouth_type == "smile":
            return '<path d="M 182 178 Q 200 194 218 178" fill="none" stroke="#1E293B" stroke-width="5" stroke-linecap="round"/>'
        if mouth_type == "frown":
            return '<path d="M 182 190 Q 200 176 218 190" fill="none" stroke="#1E293B" stroke-width="5" stroke-linecap="round"/>'
        if mouth_type == "open_o":
            return '<ellipse cx="200" cy="184" rx="11" ry="14" fill="#1E293B"/>'
        if mouth_type == "open_talk":
            return '<rect x="186" y="176" width="28" height="14" rx="7" fill="#1E293B"/>'
        if mouth_type == "smirk":
            return '<path d="M 185 184 Q 204 188 218 176" fill="none" stroke="#1E293B" stroke-width="5" stroke-linecap="round"/>'
        return '<line x1="184" y1="182" x2="216" y2="182" stroke="#1E293B" stroke-width="5" stroke-linecap="round"/>'

    def _accessory_svg(self) -> str:
        if self.spec.accessory == "glasses":
            return (
                '<circle cx="178" cy="150" r="18" fill="#FFFFFF" fill-opacity="0.22" stroke="#334155" stroke-width="4"/>'
                '<circle cx="222" cy="150" r="18" fill="#FFFFFF" fill-opacity="0.22" stroke="#334155" stroke-width="4"/>'
                '<line x1="196" y1="150" x2="204" y2="150" stroke="#334155" stroke-width="4"/>'
            )
        if self.spec.accessory == "badge":
            return f'<circle cx="222" cy="260" r="10" fill="{self.spec.palette.accent}"/>'
        return ""

    def build_svg(
        self,
        pose: str = "idle",
        expression: str = "happy",
        t: float = 0.0,
        blink: bool = False,
        talking: bool = False,
    ) -> str:
        self.apply_pose(pose, t=t)
        expr = self.expressions.get(expression, blink=blink, talking=talking)
        p = self.spec.palette

        body_tf = self.hierarchy.svg_transform_attr("body")
        head_tf = self.hierarchy.svg_transform_attr("head")
        leg_l_tf = self.hierarchy.svg_transform_attr("upper_leg_l")
        leg_r_tf = self.hierarchy.svg_transform_attr("upper_leg_r")
        arm_l_tf = self.hierarchy.svg_transform_attr("upper_arm_l")
        forearm_l_tf = self.hierarchy.svg_transform_attr("forearm_l")
        arm_r_tf = self.hierarchy.svg_transform_attr("upper_arm_r")
        forearm_r_tf = self.hierarchy.svg_transform_attr("forearm_r")

        eye_ry = max(1.5, 9.0 * expr.eye_scale_y)
        brow_y = 132.0 + expr.brow_offset_y

        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 500">
  <g transform="{body_tf}">
    <g transform="{leg_l_tf}">
      <rect x="160" y="350" width="30" height="75" rx="15" fill="{p.pants}"/>
      <rect x="150" y="418" width="46" height="22" rx="11" fill="{p.shoes}"/>
    </g>
    <g transform="{leg_r_tf}">
      <rect x="210" y="350" width="30" height="75" rx="15" fill="{p.pants}"/>
      <rect x="204" y="418" width="46" height="22" rx="11" fill="{p.shoes}"/>
    </g>
    <g transform="{arm_l_tf}">
      <rect x="134" y="232" width="28" height="70" rx="14" fill="{p.shirt}"/>
      <g transform="{forearm_l_tf}">
        <rect x="135" y="290" width="26" height="58" rx="13" fill="{p.skin}"/>
        <circle cx="148" cy="350" r="14" fill="{p.skin}"/>
      </g>
    </g>
    <rect x="150" y="220" width="100" height="145" rx="34" fill="{p.shirt}"/>
    <rect x="150" y="330" width="100" height="36" rx="12" fill="{p.pants}"/>
    {self._accessory_svg() if self.spec.accessory == "badge" else ""}
    <g transform="{arm_r_tf}">
      <rect x="238" y="232" width="28" height="70" rx="14" fill="{p.shirt}"/>
      <g transform="{forearm_r_tf}">
        <rect x="239" y="290" width="26" height="58" rx="13" fill="{p.skin}"/>
        <circle cx="252" cy="350" r="14" fill="{p.skin}"/>
      </g>
    </g>
    <g transform="{head_tf}">
      <circle cx="200" cy="150" r="64" fill="{p.skin}"/>
      <path d="M 140 140 Q 150 82 200 84 Q 252 82 260 140 Q 230 112 140 140 Z" fill="{p.hair}"/>
      <ellipse cx="178" cy="150" rx="8" ry="{eye_ry:.2f}" fill="#1E293B"/>
      <ellipse cx="222" cy="150" rx="8" ry="{eye_ry:.2f}" fill="#1E293B"/>
      <line x1="164" y1="{brow_y:.1f}" x2="192" y2="{brow_y:.1f}" stroke="{p.hair}" stroke-width="5" stroke-linecap="round" transform="rotate({expr.brow_left_angle:.1f} 178 {brow_y:.1f})"/>
      <line x1="208" y1="{brow_y:.1f}" x2="236" y2="{brow_y:.1f}" stroke="{p.hair}" stroke-width="5" stroke-linecap="round" transform="rotate({expr.brow_right_angle:.1f} 222 {brow_y:.1f})"/>
      {self._mouth_svg(expr.mouth_type)}
      {self._accessory_svg() if self.spec.accessory == "glasses" else ""}
    </g>
  </g>
</svg>"""

    def render(
        self,
        width: int = 400,
        height: int = 500,
        pose: str = "idle",
        expression: str = "happy",
        t: float = 0.0,
        blink: bool = False,
        talking: bool = False,
    ) -> Image.Image:
        svg = self.build_svg(pose=pose, expression=expression, t=t, blink=blink, talking=talking)
        return self.renderer.render_svg(svg, width=width, height=height)
