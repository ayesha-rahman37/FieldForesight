"""Scope prefilter and farmer-language retrieval hints (not a security filter)."""

import re
import unicodedata


# Add search synonyms, never rewrite the user's actual message.
_FARMER_ALIASES = (
    (r"dhan(?:er|e|ta)?|dhaan(?:er|e)?|boro|aman|aus", "ধান rice"),
    (r"alu(?:r|te)?|aloo(?:r|te)?", "আলু potato"),
    (r"gom(?:er|e)?", "গম wheat"),
    (r"bhutta(?:r|te)?|vutta(?:r|te)?", "ভুট্টা maize"),
    (r"shorisha(?:r|te)?|sorisha(?:r|te)?", "সরিষা mustard"),
    (r"moshur(?:er)?|mosur(?:er)?", "মসুর lentil"),
    (r"paat(?:er|e)?|pat(?:er|e)", "পাট jute"),
    (r"poka(?:r|ta|makor)?|pokay|majra", "পোকা পোকামাকড় pest"),
    (r"shech|sech|pani", "সেচ পানি irrigation"),
    (r"shar|shaar|urea|yuria", "সার ইউরিয়া fertilizer"),
    (r"rog(?:er)?|blust|dhosha|dhosa", "রোগ disease"),
    (r"bristi|brishti|abohawa", "বৃষ্টি আবহাওয়া weather"),
    (r"chash|chas|foshol|fosh[o]?l|bij|beej|folon", "চাষ ফসল বীজ ফলন"),
)
_BANGLA_HINTS = (
    (("গাছের পাতা", "পাতা হলুদ", "পাতা পুইড়া", "পাতা পুড়া"), "ফসলের পাতা রোগ"),
    (("পোকা", "পোকায়", "পোকায়", "মাজরা"), "পোকা pest"),
    (("ধানের গাছ", "ধানের ক্ষেতে"), "ধান rice"),
)
_BANGLISH_MARKERS = re.compile(r"\b(?:ki|kivabe|kibhabe|keno|amar|ache|ase|hoise|hoiche|hoitese|korbo|kormu|lage|lagbe|debo|dib[oai]|dita|dimu|disi|dibo|deya)\b", re.I)


def farmer_query_hints(query: str) -> str:
    text = unicodedata.normalize("NFC", query).casefold()
    hints = [hint for pattern, hint in _FARMER_ALIASES
             if re.search(r"\b(?:" + pattern + r")\b", text)]
    hints.extend(hint for terms, hint in _BANGLA_HINTS if any(term in text for term in terms))
    return " ".join(dict.fromkeys(hints))


def looks_like_banglish(query: str) -> bool:
    return bool(farmer_query_hints(query) and _BANGLISH_MARKERS.search(query))


def farmer_retrieval_query(query: str) -> str:
    hints = farmer_query_hints(query)
    return f"{query}\n{hints}" if hints else query



def is_clearly_outside_agriculture(query: str) -> bool:
    text = query.casefold()
    device = any(word in text for word in ("স্মার্টফোন", "কম্পিউটার", "smartphone", "computer", "phone"))
    intrusion = any(word in text for word in ("হ্যাক", "hack into", "hacking into"))
    if device and intrusion:
        return True
    agricultural_context = any(word in text for word in (
        "কৃষি", "ফসল", "স্বাস্থ্য", "agricultur", "crop", "farm", "ndvi", "yield", "weather", "আবহাও"
    ))
    if agricultural_context:
        return False
    return any(word in text for word in ("মহাকাশযান", "রকেট প্রযুক্তি", "spacecraft", "rocket propulsion"))
