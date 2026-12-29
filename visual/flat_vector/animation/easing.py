from __future__ import annotations

import math


def clamp01(t: float) -> float:
    return max(0.0, min(1.0, float(t)))


def linear(t: float) -> float:
    return clamp01(t)


def ease_in(t: float) -> float:
    x = clamp01(t)
    return x * x * x


def ease_out(t: float) -> float:
    x = clamp01(t)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out(t: float) -> float:
    x = clamp01(t)
    if x < 0.5:
        return 4.0 * x * x * x
    return 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0


def ease_out_back(t: float) -> float:
    x = clamp01(t)
    if x == 0.0:
        return 0.0
    if x == 1.0:
        return 1.0
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def bounce(t: float) -> float:
    x = clamp01(t)
    n1 = 7.5625
    d1 = 2.75
    if x < 1.0 / d1:
        return n1 * x * x
    if x < 2.0 / d1:
        x -= 1.5 / d1
        return n1 * x * x + 0.75
    if x < 2.5 / d1:
        x -= 2.25 / d1
        return n1 * x * x + 0.9375
    x -= 2.625 / d1
    return n1 * x * x + 0.984375


def elastic(t: float) -> float:
    x = clamp01(t)
    if x == 0.0:
        return 0.0
    if x == 1.0:
        return 1.0
    c4 = (2.0 * math.pi) / 3.0
    return (2.0 ** (-10.0 * x)) * math.sin((x * 10.0 - 0.75) * c4) + 1.0


EASING_FUNCTIONS = {
    "linear": linear,
    "ease_in": ease_in,
    "ease_out": ease_out,
    "ease_in_out": ease_in_out,
    "ease_out_back": ease_out_back,
    "bounce": bounce,
    "elastic": elastic,
}


def apply_easing(t: float, name: str = "ease_in_out") -> float:
    fn = EASING_FUNCTIONS.get((name or "ease_in_out").strip().lower(), ease_in_out)
    return fn(t)
