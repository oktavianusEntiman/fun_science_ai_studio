from __future__ import annotations

import math
from typing import Dict, Tuple

# bone_name -> (x, y, rotation_deg, scale_x, scale_y)
PoseState = Dict[str, Tuple[float, float, float, float, float]]


class PoseLibrary:
    """Procedural motion library for reusable flat vector character poses."""

    SUPPORTED_POSES = (
        "idle",
        "breathing",
        "blinking",
        "walking",
        "running",
        "jumping",
        "waving",
        "pointing",
        "talking",
        "shocked",
        "confused",
        "excited",
        "sleeping",
        "thinking",
    )

    def get_pose(self, pose_name: str, t: float = 0.0) -> PoseState:
        name = (pose_name or "idle").strip().lower()
        s = math.sin(t * 2.0 * math.pi)
        c = math.cos(t * 2.0 * math.pi)

        state: PoseState = {}
        if name in ("idle", "blinking"):
            state["body"] = (0.0, 2.0 * s, 0.0, 1.0, 1.0)
            state["head"] = (0.0, 1.5 * s, 2.0 * c, 1.0, 1.0)
        elif name == "breathing":
            scale = 1.0 + 0.025 * s
            state["body"] = (0.0, -2.0 * s, 0.0, scale, 1.0 + 0.03 * s)
            state["head"] = (0.0, -3.0 * s, 0.0, 1.0, 1.0)
        elif name == "walking":
            swing = 24.0 * math.sin(t * 2.0 * math.pi * 1.6)
            bob = abs(math.sin(t * 2.0 * math.pi * 1.6)) * -6.0
            state["body"] = (0.0, bob, 2.0 * math.sin(t * 2.0 * math.pi * 1.6), 1.0, 1.0)
            state["upper_leg_l"] = (0.0, 0.0, swing, 1.0, 1.0)
            state["upper_leg_r"] = (0.0, 0.0, -swing, 1.0, 1.0)
            state["upper_arm_l"] = (0.0, 0.0, -swing * 0.7, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, swing * 0.7, 1.0, 1.0)
        elif name == "running":
            swing = 42.0 * math.sin(t * 2.0 * math.pi * 2.5)
            bob = abs(math.sin(t * 2.0 * math.pi * 2.5)) * -12.0
            state["body"] = (0.0, bob, 10.0, 1.0, 1.0)
            state["upper_leg_l"] = (0.0, 0.0, swing, 1.0, 1.0)
            state["upper_leg_r"] = (0.0, 0.0, -swing, 1.0, 1.0)
            state["upper_arm_l"] = (0.0, 0.0, -swing * 0.9, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, swing * 0.9, 1.0, 1.0)
        elif name == "jumping":
            jump_y = -abs(math.sin(t * math.pi * 2.0)) * 36.0
            state["body"] = (0.0, jump_y, 0.0, 1.0, 1.0)
            state["upper_arm_l"] = (0.0, 0.0, -135.0, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, 135.0, 1.0, 1.0)
            state["upper_leg_l"] = (0.0, 0.0, -18.0, 1.0, 1.0)
            state["upper_leg_r"] = (0.0, 0.0, 18.0, 1.0, 1.0)
        elif name == "waving":
            wave = 18.0 * math.sin(t * 2.0 * math.pi * 3.0)
            state["upper_arm_r"] = (0.0, 0.0, -120.0 + wave, 1.0, 1.0)
            state["forearm_r"] = (0.0, 0.0, -25.0 + wave * 0.8, 1.0, 1.0)
        elif name == "pointing":
            state["upper_arm_r"] = (0.0, 0.0, -82.0, 1.0, 1.0)
            state["forearm_r"] = (0.0, 0.0, -5.0, 1.0, 1.0)
            state["head"] = (0.0, 0.0, -6.0, 1.0, 1.0)
        elif name == "talking":
            bob = 2.0 * math.sin(t * 2.0 * math.pi * 2.2)
            state["head"] = (0.0, bob, 3.0 * math.sin(t * 2.0 * math.pi * 1.1), 1.0, 1.0)
            state["upper_arm_l"] = (0.0, 0.0, 12.0 + 6.0 * s, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, -16.0 - 6.0 * s, 1.0, 1.0)
        elif name == "shocked":
            state["body"] = (0.0, -8.0, 0.0, 1.04, 1.04)
            state["upper_arm_l"] = (0.0, 0.0, 48.0, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, -48.0, 1.0, 1.0)
        elif name == "confused":
            state["head"] = (0.0, 0.0, 14.0, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, -70.0, 1.0, 1.0)
            state["forearm_r"] = (0.0, 0.0, -85.0, 1.0, 1.0)
        elif name == "excited":
            bounce = -abs(math.sin(t * 2.0 * math.pi * 2.4)) * 16.0
            state["body"] = (0.0, bounce, 0.0, 1.0, 1.0)
            state["upper_arm_l"] = (0.0, 0.0, -140.0 + 12.0 * s, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, 140.0 - 12.0 * s, 1.0, 1.0)
        elif name == "sleeping":
            state["head"] = (0.0, 6.0, 18.0, 1.0, 1.0)
            state["body"] = (0.0, 4.0, 6.0, 1.0, 1.0 + 0.02 * s)
        elif name == "thinking":
            state["head"] = (0.0, 2.0, -8.0, 1.0, 1.0)
            state["upper_arm_r"] = (0.0, 0.0, -52.0, 1.0, 1.0)
            state["forearm_r"] = (0.0, 0.0, -95.0, 1.0, 1.0)

        return state
