import pytest

from app.services.general_crop_guidance import get_general_crop_guidance


@pytest.mark.parametrize(
    "crop,keyword",
    [
        ("Rice", "heading"), ("Maize", "cobs"), ("Potato", "tubers"),
        ("Wheat", "grain filling"), ("Mustard", "mustard"),
        ("Lentil", "pod set"), ("Jute", "seedlings"),
    ],
)
def test_supported_crops_have_bilingual_source_backed_guidance(crop, keyword):
    guidance = get_general_crop_guidance(f"  {crop.upper()} ")
    assert guidance is not None
    assert keyword in guidance.text_en
    assert any("\u0980" <= char <= "\u09ff" for char in guidance.text_bn)
    assert guidance.source_url.startswith("https://www.bamis.gov.bd/")
    assert guidance.source_name == "DAE / BAMIS"


@pytest.mark.parametrize("crop", [None, "", "unknown crop"])
def test_unsupported_crops_do_not_get_an_invented_reminder(crop):
    assert get_general_crop_guidance(crop) is None
