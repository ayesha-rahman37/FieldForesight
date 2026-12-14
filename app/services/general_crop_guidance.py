"""Non-alert crop reminders paraphrased from DAE/BAMIS crop information.

These editorial reminders have no trigger, forecast, fertilizer or pesticide
dosage. They must not be passed to the forecast-rule or alert engines.
"""
from typing import Optional

from pydantic import BaseModel, ConfigDict


class GeneralCropGuidance(BaseModel):
    model_config = ConfigDict(frozen=True)
    text_bn: str
    text_en: str
    source_name: str = "DAE / BAMIS"
    source_url: str


def _guidance(text_bn: str, text_en: str, url: str) -> GeneralCropGuidance:
    return GeneralCropGuidance(text_bn=text_bn, text_en=text_en, source_url=url)


_GUIDANCE = {
    "rice": _guidance(
        "ধানের শীষ বের হওয়া ও ফুল আসার সময় জমির পানির অবস্থা দেখুন। মাটি শুকিয়ে গেলে স্থানীয় কৃষি কর্মকর্তার সঙ্গে সেচের সময় ঠিক করুন।",
        "Check field water when rice is heading or flowering. If the field is drying out, confirm when to irrigate with your local agriculture officer.",
        "https://www.bamis.gov.bd/en/thresholds/1/all/76/",
    ),
    "maize": _guidance(
        "ভুট্টায় মোচা বের হওয়া ও দানা গঠনের সময় মাটির আর্দ্রতা দেখুন। সেচ দেওয়ার আগে জমিতে পানি জমে আছে কি না দেখুন।",
        "Check soil moisture in maize as cobs emerge and kernels form. Check for standing water before irrigating.",
        "https://www.bamis.gov.bd/en/croppnp/1/all/8/",
    ),
    "potato": _guidance(
        "আলুর কন্দ বড় হওয়ার সময় মাটির আর্দ্রতা নিয়মিত দেখুন। সেচের আগে মাটি ভেজা কি না দেখুন, যাতে অতিরিক্ত পানি না হয়।",
        "Check soil moisture regularly as potato tubers develop. Check whether the soil is still wet before adding water.",
        "https://www.bamis.gov.bd/en/thresholds/1/all/52/",
    ),
    "wheat": _guidance(
        "গমের দানা ভরার সময় জমির আর্দ্রতা পরীক্ষা করুন। সেচ দরকার কি না, মাটি দেখে স্থানীয় কৃষি কর্মকর্তার সঙ্গে ঠিক করুন।",
        "Check soil moisture in wheat during grain filling. Use the field conditions and local extension advice to decide whether irrigation is needed.",
        "https://www.bamis.gov.bd/en/croppnp/1/all/9/",
    ),
    "mustard": _guidance(
        "কয়েক দিন মেঘলা বা বৃষ্টির পর সরিষার জমি ঘুরে গাছের অবস্থা দেখুন। অস্বাভাবিক লক্ষণ দেখা গেলে ছবি তুলে স্থানীয় কৃষি কর্মকর্তাকে দেখান।",
        "Walk the mustard field after a spell of cloudy or rainy weather. Photograph unusual symptoms and ask your local agriculture officer to identify them.",
        "https://www.bamis.gov.bd/en/thresholds/1/all/44/",
    ),
    "lentil": _guidance(
        "মসুরে ফুল ও শুঁটি ধরার সময় বেশি গরম পড়লে গাছের অবস্থা দেখুন। ফুল বা ছোট শুঁটি ঝরলে লক্ষণটি স্থানীয় কৃষি কর্মকর্তাকে জানান।",
        "Check lentil plants if hot weather coincides with flowering or pod set. Report flower or young-pod drop to your local agriculture officer.",
        "https://www.bamis.gov.bd/en/thresholds/1/all/58/",
    ),
    "jute": _guidance(
        "পাটের চারা ছোট থাকতে বৃষ্টির পর জমিতে পানি দাঁড়িয়ে আছে কি না দেখুন। পানি জমলে নিষ্কাশনের নালা খোলা রাখুন।",
        "Check for standing water after rain while jute seedlings are young. Keep drainage channels clear if water pools.",
        "https://www.bamis.gov.bd/en/thresholds/1/all/10/",
    ),
}


def get_general_crop_guidance(crop: Optional[str]) -> Optional[GeneralCropGuidance]:
    """Known dashboard crops only; never infer a crop or its current stage."""
    return _GUIDANCE.get((crop or "").strip().casefold())
