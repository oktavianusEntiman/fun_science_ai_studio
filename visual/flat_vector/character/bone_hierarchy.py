from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class BoneTransform:
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0  # degrees
    scale_x: float = 1.0
    scale_y: float = 1.0


@dataclass
class BoneNode:
    name: str
    pivot: Tuple[float, float] = (0.0, 0.0)
    parent: Optional[str] = None
    z_index: int = 0
    transform: BoneTransform = field(default_factory=BoneTransform)


class BoneHierarchy:
    """Manages hierarchical SVG transforms and layer ordering for a 2D character rig."""

    def __init__(self) -> None:
        self._bones: Dict[str, BoneNode] = {}

    def add_bone(
        self,
        name: str,
        pivot: Tuple[float, float] = (0.0, 0.0),
        parent: Optional[str] = None,
        z_index: int = 0,
    ) -> BoneNode:
        node = BoneNode(name=name, pivot=pivot, parent=parent, z_index=z_index)
        self._bones[name] = node
        return node

    def get_bone(self, name: str) -> Optional[BoneNode]:
        return self._bones.get(name)

    def set_transform(
        self,
        name: str,
        x: float = 0.0,
        y: float = 0.0,
        rotation: float = 0.0,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        bone = self._bones.get(name)
        if bone is None:
            raise KeyError(f"Unknown bone: '{name}'")
        bone.transform = BoneTransform(
            x=x, y=y, rotation=rotation, scale_x=scale_x, scale_y=scale_y
        )

    def reset_transforms(self) -> None:
        for bone in self._bones.values():
            bone.transform = BoneTransform()

    def svg_transform_attr(self, name: str) -> str:
        """Build local SVG transform attribute around the bone pivot."""
        bone = self._bones[name]
        t = bone.transform
        px, py = bone.pivot
        return (
            f"translate({t.x:.2f} {t.y:.2f}) "
            f"translate({px:.2f} {py:.2f}) "
            f"rotate({t.rotation:.2f}) "
            f"scale({t.scale_x:.3f} {t.scale_y:.3f}) "
            f"translate({-px:.2f} {-py:.2f})"
        )

    def sorted_bone_names(self) -> List[str]:
        return [b.name for b in sorted(self._bones.values(), key=lambda n: n.z_index)]
