from PIL import Image

from visual.flat_vector.character.bone_hierarchy import BoneHierarchy
from visual.flat_vector.character.character_rig import CharacterRig, CharacterSpec
from visual.flat_vector.character.expression_manager import ExpressionManager
from visual.flat_vector.character.pose_library import PoseLibrary


def test_bone_hierarchy_and_expressions():
    h = BoneHierarchy()
    h.add_bone("body", pivot=(200, 300), z_index=1)
    h.add_bone("head", pivot=(200, 200), parent="body", z_index=2)
    h.set_transform("head", x=5, y=-3, rotation=12)
    assert "rotate(12.00)" in h.svg_transform_attr("head")
    assert h.sorted_bone_names() == ["body", "head"]

    em = ExpressionManager()
    assert len(em.list_expressions()) >= 8
    blink_expr = em.get("happy", blink=True, talking=True)
    assert blink_expr.eye_scale_y < 0.2
    assert blink_expr.mouth_type == "open_talk"


def test_pose_library_and_character_rig_render():
    rig = CharacterRig(CharacterSpec(character_id="fizz", display_name="Fizz"))
    for pose_name in PoseLibrary.SUPPORTED_POSES:
        svg = rig.build_svg(pose=pose_name, expression="curious", t=0.25)
        assert "<svg" in svg and "</svg>" in svg

    img = rig.render(width=240, height=300, pose="waving", expression="excited", t=0.5)
    assert isinstance(img, Image.Image)
    assert img.mode == "RGBA"
    assert img.size == (240, 300)
