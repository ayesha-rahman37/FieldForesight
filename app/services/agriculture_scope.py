"""Small prefilter for clearly unrelated requests, not an agriculture classifier."""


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
