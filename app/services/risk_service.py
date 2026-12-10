import os
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.data.district_coordinates import normalize_region_name
from app.models.risk_threshold import RiskThreshold
from app.models.crop_variety import CropVariety
from app.models.ndvi_cache import NDVICache
from app.models.agri_alert import AgriAlert


# Regional agricultural climate zones in Bangladesh
SALINE_BELT_REGIONS = ["Khulna", "Barishal", "Satkhira", "Patuakhali", "Barguna", "Bagerhat", "Bhola"]
DROUGHT_PRONE_REGIONS = ["Rajshahi", "Rangpur", "Dinajpur", "Bogura", "Naogaon", "Kushtia", "Pabna"]
HAOR_FLOOD_REGIONS = ["Sylhet", "Sunamganj", "Netrokona", "Kishoreganj", "Habiganj", "Moulvibazar"]


_BN_DIGIT_TRANS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def _bn_number(value: float) -> str:
    """Format a number with 2 decimals using Bangla digits."""
    return f"{value:.2f}".translate(_BN_DIGIT_TRANS)


def _default_pest_alert_enabled() -> bool:
    """Config flag for the unconditional default pest alert (block 7).

    Default OFF: that alert claimed a weather cause with no weather or
    crop condition behind it. Set RISK_ENABLE_DEFAULT_PEST_ALERT=true
    to re-enable the legacy behaviour.
    """
    return os.environ.get("RISK_ENABLE_DEFAULT_PEST_ALERT", "false").strip().lower() in (
        "1", "true", "yes", "on",
    )


def _ndvi_max_age_days() -> int:
    """Max age (days) of an NDVI cache row to count as fresh/live.

    Configurable via NDVI_MAX_AGE_DAYS (default 7). Older rows are
    treated as unavailable here; the NDVI API labels them estimate.
    """
    try:
        return int(os.environ.get("NDVI_MAX_AGE_DAYS", "7"))
    except ValueError:
        return 7


def _ndvi_min_days_since_sowing() -> int:
    """Minimum days since sowing before district NDVI may influence risk.

    Configurable via NDVI_MIN_DAYS_SINCE_SOWING (default 30): before the
    canopy closes, district NDVI does not describe the farmer's young
    crop, so it must not enter the risk score or advisory wording.
    """
    try:
        return int(os.environ.get("NDVI_MIN_DAYS_SINCE_SOWING", "30"))
    except ValueError:
        return 30


def calculate_risk_and_alerts(
    crop: str,
    region: str,
    variety_code: str,
    predicted_yield: float,
    lower_bound: float,
    upper_bound: float,
    cropping_type: str = "single",
    db: Optional[Session] = None,
    rainfall_adjustment_percent: float = 0.0,
    temperature_adjustment_percent: float = 0.0,
    days_since_sowing: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Evaluates agricultural risk and threshold detection based on:
    1. Predicted yield vs crop risk thresholds in database
    2. Variety specific stress tolerances vs regional climate vulnerabilities
    3. Satellite NDVI canopy index for the target region
    4. Prediction uncertainty band (lower bound spread)
    """
    risk_score = 25.0  # Base healthy baseline
    risk_factors: List[str] = []
    alerts: List[Dict[str, Any]] = []

    # 1. Fetch Thresholds from DB or agronomic defaults
    yield_threshold = None
    if db:
        yield_threshold = (
            db.query(RiskThreshold)
            .filter(
                RiskThreshold.crop.ilike(crop.strip()),
                RiskThreshold.metric == "predicted_yield_min",
            )
            .first()
        )

    # Defaults if DB doesn't have custom record
    low_thresh = yield_threshold.low_threshold if yield_threshold else 4.2
    med_thresh = yield_threshold.medium_threshold if yield_threshold else 3.4
    high_thresh = yield_threshold.high_threshold if yield_threshold else 2.8

    # Yield deficit evaluation
    if predicted_yield < high_thresh:
        risk_score += 45.0
        risk_factors.append(f"পূর্বাভাসকৃত ফলন চরম সীমার নিচে ({predicted_yield:.2f} < {high_thresh:.2f} টন/হেক্টর)")
        alerts.append({
            "id": "alert-yield-critical",
            "category": "yield",
            "level": "high",
            "title": f"চরম ফলন ঘাটতি ঝুঁকি ({crop})",
            "title_bn": f"চরম ফলন ঘাটতি ঝুঁকি ({crop})",
            "title_en": f"Critical Yield Deficit Risk ({crop})",
            "description": f"{region} অঞ্চলে {crop} ফসলের পূর্বাভাসকৃত ফলন {_bn_number(predicted_yield)} টন/হেক্টর, যা সতর্কতা সীমা {_bn_number(high_thresh)} টন/হেক্টরের নিচে। দ্রুত মাটি পরীক্ষা ও নিবিড় পরিচর্যা প্রয়োজন।",
            "description_bn": f"{region} অঞ্চলে {crop} ফসলের পূর্বাভাসকৃত ফলন {_bn_number(predicted_yield)} টন/হেক্টর, যা সতর্কতা সীমা {_bn_number(high_thresh)} টন/হেক্টরের নিচে। দ্রুত মাটি পরীক্ষা ও নিবিড় পরিচর্যা প্রয়োজন।",
            "description_en": f"Forecast yield in {region} is {predicted_yield:.2f} t/ha, below the alert limit {high_thresh:.2f} t/ha.",
            "action_bn": "অবিলম্বে উপ-সহকারী কৃষি কর্মকর্তার পরামর্শে বিশেষ পুষ্টি ও সেচ ব্যবস্থাপনা গ্রহণ করুন।",
            "action_en": "Consult local sub-assistant agriculture officer immediately for emergency remediation.",
        })
    elif predicted_yield < med_thresh:
        risk_score += 25.0
        risk_factors.append(f"পূর্বাভাসকৃত ফলন মাঝারি সতর্কতার নিচে ({predicted_yield:.2f} < {med_thresh:.2f} টন/হেক্টর)")
        alerts.append({
            "id": "alert-yield-moderate",
            "category": "yield",
            "level": "medium",
            "title": "মাঝারি ফলন সতর্কতা",
            "title_bn": "মাঝারি ফলন সতর্কতা",
            "title_en": "Moderate Yield Alert",
            "description": f"{region} অঞ্চলে পূর্বাভাসকৃত ফলন {_bn_number(predicted_yield)} টন/হেক্টর, সতর্কতা সীমা {_bn_number(med_thresh)} টন/হেক্টরের নিচে। কাঙ্ক্ষিত ফলন অর্জনে পরিমিত সার ও সময়মতো আগাছা পরিষ্কার করা আবশ্যক।",
            "description_bn": f"{region} অঞ্চলে পূর্বাভাসকৃত ফলন {_bn_number(predicted_yield)} টন/হেক্টর, সতর্কতা সীমা {_bn_number(med_thresh)} টন/হেক্টরের নিচে। কাঙ্ক্ষিত ফলন অর্জনে পরিমিত সার ও সময়মতো আগাছা পরিষ্কার করা আবশ্যক।",
            "description_en": f"Forecast yield in {region} is {predicted_yield:.2f} t/ha, below the alert limit {med_thresh:.2f} t/ha. Timely weeding and top-dressing required.",
            "action_bn": "শতক প্রতি অতিরিক্ত ২৫০ গ্রাম পটাশ ও ইউরিয়া প্রয়োগ নিশ্চিত করুন।",
            "action_en": "Ensure balanced top-dressing of nitrogen and potash per decimal.",
        })

    # 2. Uncertainty Band (Lower bound gap)
    if predicted_yield > 0:
        spread_pct = ((predicted_yield - lower_bound) / predicted_yield) * 100.0
        if spread_pct > 18.0:
            risk_score += 15.0
            risk_factors.append(f"আবহাওয়া অনিশ্চয়তা বা সম্ভাব্য অস্থিরতা ({spread_pct:.1f}% নিম্নমুখী ঝুঁকি)")
            alerts.append({
                "id": "alert-uncertainty-spread",
                "category": "climate",
                "level": "medium",
                "title": "আবহাওয়া ও জলবায়ু অনিশ্চয়তা ঝুঁকি",
                "title_bn": "আবহাওয়া ও জলবায়ু অনিশ্চয়তা ঝুঁকি",
                "title_en": "Climate & Downside Uncertainty Alert",
                "description": f"আঞ্চলিক জলবায়ু ও বৃষ্টিপাতের তারতম্যের কারণে ফলনে {lower_bound:.2f} টন/হেক্টর পর্যন্ত নিম্নমুখী বিচ্যুতি ঘটতে পারে।",
                "description_bn": f"আঞ্চলিক জলবায়ু ও বৃষ্টিপাতের তারতম্যের কারণে ফলনে {lower_bound:.2f} টন/হেক্টর পর্যন্ত নিম্নমুখী বিচ্যুতি ঘটতে পারে।",
                "description_en": f"Historical weather variance implies potential downward deviation to {lower_bound:.2f} ton/ha.",
                "action_bn": "আবহাওয়ার পূর্বাভাস নিয়মিত পর্যবেক্ষণ করুন এবং আকস্মিক বৃষ্টি বা খরার পূর্বে সুরক্ষা নিন।",
                "action_en": "Monitor local weather forecasts closely before scheduling pesticide or fertilizer sprays.",
            })

    # 3. Variety Parameter Integration & Geographic Vulnerabilities
    variety_obj = None
    if db:
        variety_obj = (
            db.query(CropVariety)
            .filter(
                CropVariety.crop.ilike(crop.strip()),
                (CropVariety.variety_code.ilike(variety_code.strip()) | CropVariety.name_en.ilike(f"%{variety_code.strip()}%")),
            )
            .first()
        )

    variety_type = variety_obj.variety_type if variety_obj else ("Local" if "local" in variety_code.lower() else "HYV")
    stress_tolerance = variety_obj.stress_tolerance if variety_obj else "Standard"

    if variety_type == "Local":
        risk_score += 5.0
        risk_factors.append(f"স্থানীয় জাতের ফলন সক্ষমতা সীমিত ({variety_code})")

    # Salinity mismatch alert
    is_coastal = any(r.lower() in region.lower() for r in SALINE_BELT_REGIONS)
    if is_coastal and stress_tolerance != "Saline":
        risk_score += 20.0
        risk_factors.append(f"উপকূলীয় লবণাক্ত অঞ্চলে সাধারণ জাতের আবাদ ({variety_code})")
        alerts.append({
            "id": "alert-salinity-vulnerability",
            "category": "variety",
            "level": "high",
            "title": "উপকূলীয় মাটির লবণাক্ততা ঝুঁকি",
            "title_bn": "উপকূলীয় মাটির লবণাক্ততা ঝুঁকি",
            "title_en": "Coastal Salinity Mismatch Alert",
            "description": f"{region} একটি লবণাক্ত প্রবণ অঞ্চল। নির্বাচিত জাতটি ({variety_code}) উচ্চ লবণাক্ততা প্রতিরোধী না হওয়ায় শিকড় ক্ষতিগ্রস্ত হতে পারে।",
            "description_bn": f"{region} একটি লবণাক্ত প্রবণ অঞ্চল। নির্বাচিত জাতটি ({variety_code}) উচ্চ লবণাক্ততা প্রতিরোধী না হওয়ায় শিকড় ক্ষতিগ্রস্ত হতে পারে।",
            "description_en": f"{region} experiences seasonal soil salinity. Non-tolerant variety may suffer osmotic stress.",
            "action_bn": "ব্রি ধান৬৭ বা লবণাক্ত সহনশীল জাত নির্বাচন করুন এবং মিষ্টি পানির সেচ নিশ্চিত করুন।",
            "action_en": "Switch to certified salt-tolerant variety (e.g. BRRI dhan67) and irrigate with fresh water.",
        })

    # Drought mismatch alert
    is_drought_zone = any(r.lower() in region.lower() for r in DROUGHT_PRONE_REGIONS)
    if is_drought_zone and stress_tolerance != "Drought" and crop.lower() in ["rice", "wheat"]:
        risk_score += 15.0
        risk_factors.append("বরেন্দ্র/উত্তরাঞ্চলের খরা প্রবণ অঞ্চলে সেচ সংকট ঝুঁকি")
        alerts.append({
            "id": "alert-drought-irrigation",
            "category": "moisture",
            "level": "medium",
            "title": "মাটির আর্দ্রতা ঘাটতি ও সেচ সতর্কতা",
            "title_bn": "মাটির আর্দ্রতা ঘাটতি ও সেচ সতর্কতা",
            "title_en": "Moisture Deficit & Irrigation Alert",
            "description": f"{region} অঞ্চলে ভূগর্ভস্থ পানির স্তর দ্রুত নামতে পারে। ফুল আসার সময় পানির অভাব হলে দানা চিটা হতে পারে।",
            "description_bn": f"{region} অঞ্চলে ভূগর্ভস্থ পানির স্তর দ্রুত নামতে পারে। ফুল আসার সময় পানির অভাব হলে দানা চিটা হতে পারে।",
            "description_en": "Barind/Northern belt prone to water table stress. Water shortage during flowering causes unfilled grains.",
            "action_bn": "এডব্লিউডি (AWD - পর্যায়ক্রমে ভিজানো ও শুকানো) পদ্ধতিতে সাশ্রয়ী সেচ নিশ্চিত করুন।",
            "action_en": "Adopt Alternate Wetting and Drying (AWD) irrigation technology.",
        })

    # Flash flood / Haor alert removed — replaced by dynamic Haor alert
    # from app/services/haor_alert_service.py, integrated via /api/risk/alerts.

    # 4. Satellite NDVI Health check.
    # District NDVI is excluded entirely (score + alert + wording) when
    # the plan is younger than the configurable minimum days since sowing.
    ndvi_min_days = _ndvi_min_days_since_sowing()
    ndvi_excluded = days_since_sowing is not None and days_since_sowing < ndvi_min_days
    ndvi_val = None
    ndvi_computed_at = None
    ndvi_stale = False
    veg_status = "স্বাভাবিক"
    if db and not ndvi_excluded:
        try:
            canonical_region = normalize_region_name(region)
            ndvi_entry = (
                db.query(NDVICache)
                .filter(
                    (NDVICache.region_name.ilike(canonical_region))
                    | (NDVICache.region_name.ilike(region.strip()))
                )
                .order_by(NDVICache.computed_at.desc())
                .first()
            )
            if ndvi_entry and ndvi_entry.ndvi_value is not None:
                ndvi_computed_at = getattr(ndvi_entry, "computed_at", None)
                # Freshness gate: cache rows older than the configurable
                # window are treated as unavailable (estimate, not live).
                max_age_days = _ndvi_max_age_days()
                if ndvi_computed_at is not None:
                    age_days = (datetime.now(timezone.utc).replace(tzinfo=None) - ndvi_computed_at).days
                    if age_days > max_age_days:
                        ndvi_stale = True
                    else:
                        ndvi_val = ndvi_entry.ndvi_value
                        veg_status = ndvi_entry.vegetation_status or "স্বাভাবিক"
                else:
                    ndvi_val = ndvi_entry.ndvi_value
                    veg_status = ndvi_entry.vegetation_status or "স্বাভাবিক"
        except Exception as e:
            print(f"Warning: NDVI lookup error in risk_service: {e}")

    if ndvi_val is not None:
        if ndvi_val < 0.32:
            risk_score += 20.0
            risk_factors.append(f"স্যাটেলাইট চিত্রে ফসলের ক্যানোপি অত্যন্ত দুর্বল (NDVI {ndvi_val:.2f})")
            alerts.append({
                "id": "alert-ndvi-stunted",
                "category": "pest",
                "level": "high",
                "title": "দুর্বল ভেজিটেশন ও রোগবালাই ঝুঁকি (Satellite NDVI)",
                "title_bn": "দুর্বল ভেজিটেশন ও রোগবালাই ঝুঁকি (Satellite NDVI)",
                "title_en": "Low Vegetation Index & Pest/Disease Risk",
                "description": f"উপগ্রহ চিত্রে {region} অঞ্চলের শস্যক্ষেত্রে স্বাভাবিকের চেয়ে কম সবুজ পাতার ঘনত্ব (NDVI: {ndvi_val:.2f}) ধরা পড়েছে। পাতা পোড়া বা শিকড় পচা রোগ হতে পারে।",
                "description_bn": f"উপগ্রহ চিত্রে {region} অঞ্চলের শস্যক্ষেত্রে স্বাভাবিকের চেয়ে কম সবুজ পাতার ঘনত্ব (NDVI: {ndvi_val:.2f}) ধরা পড়েছে। পাতা পোড়া বা শিকড় পচা রোগ হতে পারে।",
                "description_en": f"Satellite imagery detects thin canopy cover (NDVI: {ndvi_val:.2f}) indicating stunted biomass or pest damage.",
                "action_bn": "জমির পাতা পরীক্ষা করে শীথ ব্লাইট বা ব্লাস্টের উপস্থিতি নিশ্চিত করুন এবং জিংক/সালফার প্রয়োগ করুন।",
                "action_en": "Inspect leaves for fungal blight/blast; supplement with micronutrient zinc and sulfur.",
            })

    # 5. Simulated Rainfall & Temperature Anomaly Evaluation
    temp_shift_c = temperature_adjustment_percent / 10.0
    if rainfall_adjustment_percent <= -20.0:
        risk_score += min(30.0, abs(rainfall_adjustment_percent) * 0.6)
        risk_factors.append(f"সিমুলেশন খরা পরিস্থিতি (বৃষ্টিপাত {rainfall_adjustment_percent:+.0f}%)")
        alerts.append({
            "id": "alert-sim-drought",
            "category": "moisture",
            "level": "high" if rainfall_adjustment_percent <= -35.0 else "medium",
            "title": f"বৃষ্টিপাত ঘাটতি ও খরা ঝুঁকি ({rainfall_adjustment_percent:+.0f}%)",
            "title_bn": f"বৃষ্টিপাত ঘাটতি ও খরা ঝুঁকি ({rainfall_adjustment_percent:+.0f}%)",
            "title_en": f"Simulated Rainfall Deficit Alert ({rainfall_adjustment_percent:+.0f}%)",
            "description": f"বৃষ্টিপাত {abs(rainfall_adjustment_percent):.0f}% কমে গেলে মাটির আর্দ্রতা দ্রুত হ্রাস পাবে এবং দানা গঠনে ব্যাঘাত ঘটবে।",
            "description_bn": f"বৃষ্টিপাত {abs(rainfall_adjustment_percent):.0f}% কমে গেলে মাটির আর্দ্রতা দ্রুত হ্রাস পাবে এবং দানা গঠনে ব্যাঘাত ঘটবে।",
            "description_en": f"A {abs(rainfall_adjustment_percent):.0f}% rainfall deficit causes severe root-zone moisture stress.",
            "action_bn": "সপ্তাহে অন্তত ২ বার সম্পূরক সেচ দিন এবং মালচিং পদ্ধতিতে মাটির রস সংরক্ষণ করুন।",
            "action_en": "Schedule supplementary irrigation twice weekly and apply mulching.",
        })
    elif rainfall_adjustment_percent >= 25.0:
        risk_score += min(25.0, rainfall_adjustment_percent * 0.5)
        risk_factors.append(f"অতিবৃষ্টি ও জলাবদ্ধতা ঝুঁকি (বৃষ্টিপাত {rainfall_adjustment_percent:+.0f}%)")
        alerts.append({
            "id": "alert-sim-flood",
            "category": "climate",
            "level": "high" if rainfall_adjustment_percent >= 40.0 else "medium",
            "title": f"অতিবৃষ্টি ও জলাবদ্ধতা সতর্কতা ({rainfall_adjustment_percent:+.0f}%)",
            "title_bn": f"অতিবৃষ্টি ও জলাবদ্ধতা সতর্কতা ({rainfall_adjustment_percent:+.0f}%)",
            "title_en": f"Excess Rainfall & Waterlogging Alert ({rainfall_adjustment_percent:+.0f}%)",
            "description": f"অতিরিক্ত বৃষ্টিপাতের ({rainfall_adjustment_percent:+.0f}%) কারণে শিকড় পচা ও ছত্রাকজনিত রোগের প্রাদুর্ভাব বাড়তে পারে।",
            "description_bn": f"অতিরিক্ত বৃষ্টিপাতের ({rainfall_adjustment_percent:+.0f}%) কারণে শিকড় পচা ও ছত্রাকজনিত রোগের প্রাদুর্ভাব বাড়তে পারে।",
            "description_en": f"Excess rainfall ({rainfall_adjustment_percent:+.0f}%) increases waterlogging and fungal root rot risk.",
            "action_bn": "জমির নিষ্কাশন নালা দ্রুত পরিষ্কার করুন এবং অতিরিক্ত পানি বের করে দিন।",
            "action_en": "Clear field drainage channels immediately to prevent standing water.",
        })

    if temp_shift_c >= 1.5:
        risk_score += min(28.0, temp_shift_c * 5.5)
        risk_factors.append(f"তাপমাত্রা বৃদ্ধি ও হিট স্ট্রেস ({temp_shift_c:+.1f}°C)")
        alerts.append({
            "id": "alert-sim-heat",
            "category": "climate",
            "level": "high" if temp_shift_c >= 3.0 else "medium",
            "title": f"তাপপ্রবাহ ও হিট শক ঝুঁকি ({temp_shift_c:+.1f}°C)",
            "title_bn": f"তাপপ্রবাহ ও হিট শক ঝুঁকি ({temp_shift_c:+.1f}°C)",
            "title_en": f"Heat Wave & Thermal Stress Alert ({temp_shift_c:+.1f}°C)",
            "description": f"তাপমাত্রা {temp_shift_c:+.1f}°সে বৃদ্ধি পেলে পরাগায়ন ব্যাহত হয় এবং চিটা ধানের/দানার হার বেড়ে যায়।",
            "description_bn": f"তাপমাত্রা {temp_shift_c:+.1f}°সে বৃদ্ধি পেলে পরাগায়ন ব্যাহত হয় এবং চিটা ধানের/দানার হার বেড়ে যায়।",
            "description_en": f"A +{temp_shift_c:.1f}°C temperature rise induces spikelet sterility and thermal stress.",
            "action_bn": "জমিতে ২-৩ ইঞ্চি পানি ধরে রাখুন এবং বিকেলে পটাশিয়াম নাইট্রেট স্প্রে করুন।",
            "action_en": "Maintain 2-3 inches of standing water and apply foliar potassium spray in late afternoon.",
        })

    # 6. Crawled Ground Incidents & News Alerts from n8n / Webhook
    if db:
        try:
            recent_news = (
                db.query(AgriAlert)
                .filter(
                    (AgriAlert.district.ilike(canonical_region))
                    | (AgriAlert.district.ilike(region.strip()))
                    | (AgriAlert.district == "National")
                )
                .order_by(AgriAlert.crawled_at.desc())
                .limit(2)
                .all()
            )
            for news in recent_news:
                is_high_risk = news.risk_tag in ["Fertilizer Shortage", "Weather Extreme", "Pest/Disease"]
                risk_inc = 15.0 if is_high_risk else 5.0
                risk_score += risk_inc
                risk_factors.append(f"সাম্প্রতিক ফিল্ড সংবাদ: {news.title} ({news.risk_tag})")
                alerts.append({
                    "id": f"alert-crawled-{news.id}",
                    "category": "market" if news.risk_tag == "Market Trend" else "pest" if news.risk_tag == "Pest/Disease" else "climate",
                    "level": "high" if is_high_risk else "medium",
                    "title": f"🚨 ফিল্ড সংবাদ সতর্কতা: {news.title}",
                    "title_bn": f"🚨 ফিল্ড সংবাদ সতর্কতা: {news.title}",
                    "title_en": f"🚨 Live Ground Incident Alert: {news.title}",
                    "description": news.summary or news.title,
                    "description_bn": news.summary or news.title,
                    "description_en": news.summary or news.title,
                    "action_bn": f"উৎস বিস্তারিত দেখুন: {news.source_url}",
                    "action_en": f"View source article: {news.source_url}",
                })
        except Exception as e:
            print(f"Warning: AgriAlert lookup error in risk_service: {e}")

    # 7. Crop-specific default pest alert if none generated yet.
    # OFF by default (RISK_ENABLE_DEFAULT_PEST_ALERT): this block adds an
    # alert with no weather/crop condition while its text claims a weather
    # cause. Kept in place behind the flag for possible future use.
    if _default_pest_alert_enabled() and not any(a["category"] == "pest" for a in alerts):
        pest_title_map = {
            "Rice": ("মাজরা পোকা ও নেক ব্লাস্ট পর্যবেক্ষণ", "Stem Borer & Neck Blast Vigilance"),
            "Wheat": ("গম ব্লাস্ট ও মরিচা রোগ সতর্কতা", "Wheat Blast & Rust Vigilance"),
            "Potato": ("লেট ব্লাইট (নাবি ধসা) রোগ সতর্কতা", "Late Blight Vigilance"),
            "Maize": ("ফল আর্মিওয়ার্ম পোকা আক্রমণ পর্যবেক্ষণ", "Fall Armyworm Alert"),
            "Mustard": ("জাবপোকা (এফিড) আক্রমণ সতর্কতা", "Mustard Aphid Alert"),
            "Jute": ("বিছা পোকা ও হলুদ মাকড় পর্যবেক্ষণ", "Jute Hairy Caterpillar Alert"),
        }
        title_bn, title_en = pest_title_map.get(crop, (f"{crop} সাধারণ বালাই সতর্কতা", f"{crop} Pest Vigilance"))
        alerts.append({
            "id": "alert-general-pest",
            "category": "pest",
            "level": "low",
            "title": title_bn,
            "title_bn": title_bn,
            "title_en": title_en,
            "description": "আবহাওয়ার পরিবর্তনের ফলে হালকা বালাইয়ের সম্ভাবনা রয়েছে। আলোর ফাঁদ ব্যবহার করুন।",
            "description_bn": "আবহাওয়ার পরিবর্তনের ফলে হালকা বালাইয়ের সম্ভাবনা রয়েছে। আলোর ফাঁদ ব্যবহার করুন।",
            "description_en": "Seasonal atmospheric humidity may harbor minor pest infestations. Install light traps.",
            "action_bn": "সপ্তাহে দুই দিন সকালে ফসল পরিদর্শন করুন এবং প্রয়োজনে জৈব বালাইনাশক ব্যবহার করুন।",
            "action_en": "Scout fields twice weekly in morning hours; use biological control where possible.",
        })

    # Final Risk Level Determination
    risk_score = min(max(round(risk_score, 1), 5.0), 98.0)
    if risk_score >= 65.0:
        risk_level = "high"
    elif risk_score >= 40.0:
        risk_level = "medium"
    else:
        risk_level = "low"

    # Honesty-gate fields (source_doc + live trigger_inputs per alert).
    _threshold_source = (
        f"risk_thresholds:{crop}:predicted_yield_min "
        "(seed app/scripts/seed_samir_data.py; no agronomic document recorded)"
    )
    for _alert in alerts:
        _aid = _alert.get("id", "")
        if _aid == "alert-yield-critical":
            _alert["source_doc"] = _threshold_source
            _alert["trigger_inputs"] = {
                "predicted_yield": predicted_yield, "alert_limit": high_thresh,
                "crop": crop, "region": region,
            }
        elif _aid == "alert-yield-moderate":
            _alert["source_doc"] = _threshold_source
            _alert["trigger_inputs"] = {
                "predicted_yield": predicted_yield, "alert_limit": med_thresh,
                "crop": crop, "region": region,
            }
        elif _aid == "alert-uncertainty-spread":
            _alert["source_doc"] = "prediction bounds (app/services/prediction_service.py get_prediction)"
            _alert["trigger_inputs"] = {
                "predicted_yield": predicted_yield,
                "lower_bound": lower_bound, "upper_bound": upper_bound,
            }
        elif _aid == "alert-salinity-vulnerability":
            _alert["source_doc"] = "app/services/risk_service.py SALINE_BELT_REGIONS (no agronomic document recorded)"
            _alert["trigger_inputs"] = {
                "region": region, "variety_code": variety_code,
                "stress_tolerance": stress_tolerance,
            }
        elif _aid == "alert-drought-irrigation":
            _alert["source_doc"] = "app/services/risk_service.py DROUGHT_PRONE_REGIONS (no agronomic document recorded)"
            _alert["trigger_inputs"] = {
                "region": region, "variety_code": variety_code,
                "stress_tolerance": stress_tolerance,
            }
        elif _aid == "alert-ndvi-stunted":
            _alert["source_doc"] = "NDVICache row (seeded app/scripts/load_data.py PRECOMPUTED_NDVI_DATA)"
            _alert["trigger_inputs"] = {
                "ndvi_value": ndvi_val,
                "ndvi_computed_at": ndvi_computed_at.isoformat() if ndvi_computed_at else None,
                "region": region,
            }
        elif _aid.startswith("alert-sim-"):
            _alert["source_doc"] = "user simulation sliders (scenario request)"
            _alert["trigger_inputs"] = {
                "rainfall_adjustment_percent": rainfall_adjustment_percent,
                "temperature_adjustment_percent": temperature_adjustment_percent,
            }
        elif _aid.startswith("alert-crawled-"):
            _alert["source_doc"] = _alert.get("action_en", "").replace("View source article: ", "") or "AgriAlert DB row"
            _alert["trigger_inputs"] = {"alert_id": _aid, "region": region}
        elif _aid == "alert-general-pest":
            _alert["source_doc"] = ""
            _alert["trigger_inputs"] = {}
        _alert.setdefault("verified", False)

    return {
        "risk_level": risk_level,
        "risk_score": risk_score,
        "risk_factors": risk_factors,
        "alerts": alerts,
        "ndvi_context": {
            "value": ndvi_val,
            "status": veg_status,
            "excluded_below_min_days": ndvi_excluded,
            "min_days_since_sowing": ndvi_min_days,
            "stale": ndvi_stale,
            "computed_at": ndvi_computed_at.isoformat() if ndvi_computed_at else None,
            "max_age_days": _ndvi_max_age_days(),
        },
    }
