from PIL import Image

from visual.flat_vector.animation.easing import EASING_FUNCTIONS, apply_easing
from visual.flat_vector.animation.timeline import Timeline
from visual.flat_vector.effects.kinetic_typography import KineticTypography


def test_easing_and_timeline_deterministic():
    for name in EASING_FUNCTIONS:
        assert apply_easing(0.0, name) == 0.0
        assert abs(apply_easing(1.0, name) - 1.0) < 1e-6

    tl = Timeline()
    tl.track("x").add(0.0, 0.0).add(1.0, 100.0, easing="linear")
    assert abs(tl.evaluate(0.5)["x"] - 50.0) < 1e-6


def test_kinetic_typography_render():
    kt = KineticTypography(font_size=48)
    img = kt.render_words(
        canvas_size=(640, 200),
        text="Curiosity with a Twist",
        t=1.2,
        duration=1.5,
        position=(320, 80),
        highlight_words=["Twist"],
        mode="pop_up",
    )
    assert isinstance(img, Image.Image)
    assert img.mode == "RGBA"
    assert img.size == (640, 200)
    assert img.getbbox() is not None
