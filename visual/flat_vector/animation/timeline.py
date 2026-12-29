from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from visual.flat_vector.animation.easing import apply_easing


@dataclass(frozen=True)
class Keyframe:
    time: float
    value: float
    easing: str = "ease_in_out"


@dataclass
class Track:
    name: str
    keyframes: List[Keyframe] = field(default_factory=list)

    def add(self, time: float, value: float, easing: str = "ease_in_out") -> "Track":
        self.keyframes.append(Keyframe(time=float(time), value=float(value), easing=easing))
        self.keyframes.sort(key=lambda kf: kf.time)
        return self

    def evaluate(self, t: float) -> float:
        if not self.keyframes:
            return 0.0
        if t <= self.keyframes[0].time:
            return self.keyframes[0].value
        if t >= self.keyframes[-1].time:
            return self.keyframes[-1].value

        for i in range(len(self.keyframes) - 1):
            a = self.keyframes[i]
            b = self.keyframes[i + 1]
            if a.time <= t <= b.time:
                span = b.time - a.time
                if span <= 0.0:
                    return b.value
                progress = apply_easing((t - a.time) / span, b.easing)
                return a.value + (b.value - a.value) * progress
        return self.keyframes[-1].value


class Timeline:
    """Deterministic multi-track keyframe timeline."""

    def __init__(self) -> None:
        self._tracks: Dict[str, Track] = {}

    def track(self, name: str) -> Track:
        if name not in self._tracks:
            self._tracks[name] = Track(name=name)
        return self._tracks[name]

    def evaluate(self, t: float) -> Dict[str, float]:
        return {name: tr.evaluate(t) for name, tr in self._tracks.items()}
