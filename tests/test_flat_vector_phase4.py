from PIL import Image

from visual.flat_vector.infographic.chart_animator import ChartAnimator
from visual.flat_vector.scene_composer import SceneComposer, SceneSpec


def test_chart_animator():
    ca = ChartAnimator()
    bar = ca.render_bar_chart((480, 280), ["A", "B", "C"], [10, 40, 25], progress=0.8, title="Test")
    assert isinstance(bar, Image.Image) and bar.size == (480, 280)

    ring = ca.render_progress_ring(200, value=72, max_value=100, progress=1.0)
    assert isinstance(ring, Image.Image) and ring.size == (200, 200)


def test_scene_composer_landscape_and_vertical():
    composer = SceneComposer()
    landscape = composer.compose_frame(
        SceneSpec(
            width=640,
            height=360,
            title_text="Why Brain Freeze Happens",
            highlight_words=["Freeze"],
            character_pose="pointing",
            character_expression="curious",
            chart_title="Temp Drop",
            chart_labels=["0s", "2s", "5s"],
            chart_values=[37, 22, 18],
        ),
        t=1.0,
        duration=3.0,
    )
    assert landscape.size == (640, 360) and landscape.mode == "RGBA"

    vertical = composer.compose_frame(
        SceneSpec(
            width=360,
            height=640,
            title_text="Wait for the Twist",
            character_pose="shocked",
            character_expression="shocked",
        ),
        t=1.0,
        duration=3.0,
    )
    assert vertical.size == (360, 640) and vertical.mode == "RGBA"
