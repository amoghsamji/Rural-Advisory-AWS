"""
The line under each scheme that says how current its terms are (from app.sources.status).
Translations still need review by native speakers.
"""
from typing import Any, Dict, Optional

from app.sources.status import CURRENT, EXPIRED, REVIEW_DUE, SOURCE_CHANGED, display_date

TEXT: Dict[str, Dict[str, str]] = {
    "as_of": {
        "english": "📅 Terms checked against the official source on {date}. Confirm at the office before you apply.",
        "hindi": "📅 शर्तें {date} को आधिकारिक स्रोत से जाँची गईं। आवेदन से पहले कार्यालय में पुष्टि करें।",
        "kannada": "📅 ನಿಯಮಗಳನ್ನು {date} ರಂದು ಅಧಿಕೃತ ಮೂಲದೊಂದಿಗೆ ಪರಿಶೀಲಿಸಲಾಗಿದೆ. ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮೊದಲು ಕಚೇರಿಯಲ್ಲಿ ದೃಢೀಕರಿಸಿ.",
        "telugu": "📅 నిబంధనలను {date}న అధికారిక మూలంతో సరిచూశాం. దరఖాస్తు చేసే ముందు కార్యాలయంలో నిర్ధారించుకోండి.",
        "marathi": "📅 अटी {date} रोजी अधिकृत स्रोताशी तपासल्या. अर्ज करण्यापूर्वी कार्यालयात खात्री करा.",
    },
    "review_due": {
        "english": "📅 Terms last checked on {date}; they may have changed since. Confirm at the office before you apply.",
        "hindi": "📅 शर्तें अंतिम बार {date} को जाँची गईं; तब से बदल सकती हैं। आवेदन से पहले कार्यालय में पुष्टि करें।",
        "kannada": "📅 ನಿಯಮಗಳನ್ನು ಕೊನೆಯದಾಗಿ {date} ರಂದು ಪರಿಶೀಲಿಸಲಾಗಿದೆ; ಅವು ಬದಲಾಗಿರಬಹುದು. ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ಮೊದಲು ಕಚೇರಿಯಲ್ಲಿ ದೃಢೀಕರಿಸಿ.",
        "telugu": "📅 నిబంధనలను చివరిసారిగా {date}న సరిచూశాం; అవి మారి ఉండవచ్చు. దరఖాస్తు చేసే ముందు కార్యాలయంలో నిర్ధారించుకోండి.",
        "marathi": "📅 अटी शेवटच्या {date} रोजी तपासल्या; त्या बदललेल्या असू शकतात. अर्ज करण्यापूर्वी कार्यालयात खात्री करा.",
    },
    "expired": {
        "english": ("⚠️ These terms were valid until {until}. When we last checked ({date}), no official notice continuing "
                    "the scheme had been published. Ask the {office} office whether applications are open, and on what terms."),
        "hindi": ("⚠️ ये शर्तें {until} तक मान्य थीं। हमारी पिछली जाँच ({date}) तक योजना जारी रखने की कोई आधिकारिक सूचना "
                  "प्रकाशित नहीं हुई थी। आवेदन खुले हैं या नहीं और किन शर्तों पर, यह {office} कार्यालय से पूछें।"),
        "kannada": ("⚠️ ಈ ನಿಯಮಗಳು {until} ರವರೆಗೆ ಮಾನ್ಯವಾಗಿದ್ದವು. ನಮ್ಮ ಕೊನೆಯ ಪರಿಶೀಲನೆಯವರೆಗೆ ({date}) ಯೋಜನೆಯ ಮುಂದುವರಿಕೆಯ "
                    "ಯಾವುದೇ ಅಧಿಕೃತ ಸೂಚನೆ ಪ್ರಕಟವಾಗಿರಲಿಲ್ಲ. ಅರ್ಜಿಗಳು ತೆರೆದಿವೆಯೇ ಮತ್ತು ಯಾವ ನಿಯಮಗಳಲ್ಲಿ ಎಂದು {office} ಕಚೇರಿಯಲ್ಲಿ ಕೇಳಿ."),
        "telugu": ("⚠️ ఈ నిబంధనలు {until} వరకు చెల్లుబాటులో ఉన్నాయి. మా చివరి తనిఖీ ({date}) నాటికి పథకం కొనసాగింపుపై "
                   "అధికారిక ప్రకటన వెలువడలేదు. దరఖాస్తులు తెరిచి ఉన్నాయా, ఏ నిబంధనలపై అని {office} కార్యాలయంలో అడగండి."),
        "marathi": ("⚠️ या अटी {until} पर्यंत लागू होत्या. आमच्या शेवटच्या तपासणीपर्यंत ({date}) योजना पुढे सुरू ठेवण्याची "
                    "अधिकृत सूचना प्रसिद्ध झाली नव्हती. अर्ज सुरू आहेत का आणि कोणत्या अटींवर, हे {office} कार्यालयात विचारा."),
    },
    "withheld": {
        "english": ("⚠️ The official page for this scheme changed on {date}. Its figures are withheld until we re-verify "
                    "them; ask the {office} office for the current terms."),
        "hindi": "⚠️ इस योजना का आधिकारिक पेज {date} को बदल गया। दोबारा सत्यापन तक आँकड़े नहीं दिखाए जा रहे; वर्तमान शर्तें {office} कार्यालय से पूछें।",
        "kannada": "⚠️ ಈ ಯೋಜನೆಯ ಅಧಿಕೃತ ಪುಟ {date} ರಂದು ಬದಲಾಗಿದೆ. ಮರುಪರಿಶೀಲನೆಯಾಗುವವರೆಗೆ ಅಂಕಿಅಂಶಗಳನ್ನು ತೋರಿಸುತ್ತಿಲ್ಲ; ಪ್ರಸ್ತುತ ನಿಯಮಗಳನ್ನು {office} ಕಚೇರಿಯಲ್ಲಿ ಕೇಳಿ.",
        "telugu": "⚠️ ఈ పథకం అధికారిక పేజీ {date}న మారింది. మళ్లీ ధృవీకరించే వరకు అంకెలు చూపడం లేదు; ప్రస్తుత నిబంధనలను {office} కార్యాలయంలో అడగండి.",
        "marathi": "⚠️ या योजनेचे अधिकृत पान {date} रोजी बदलले. पुन्हा पडताळणी होईपर्यंत आकडे दाखवले जात नाहीत; सध्याच्या अटी {office} कार्यालयात विचारा.",
    },
}

OFFICE = {"PMEGP": "DIC / KVIC", "MUDRA": "bank", "NSFDC": "SCA", "NBCFDC": "SCA", "NSTFDC": "SCA"}


def _t(key: str, lang: str) -> str:
    return TEXT[key].get(lang) or TEXT[key]["english"]


def freshness_line(status: Optional[Dict[str, Any]], lang: str) -> str:
    """One line for the scheme's status; empty when no status is attached."""
    if not status:
        return ""
    office = OFFICE.get(status["scheme"], "")
    verified = display_date(status.get("last_verified_on"))
    state = status["status"]
    if state == SOURCE_CHANGED:
        changed = (status.get("changed_sources") or [{}])[0].get("changed_on")
        return _t("withheld", lang).format(date=display_date(changed), office=office)
    if state == EXPIRED:
        return _t("expired", lang).format(until=display_date(status.get("valid_until")), date=verified, office=office)
    if state == REVIEW_DUE:
        return _t("review_due", lang).format(date=verified)
    if state == CURRENT:
        return _t("as_of", lang).format(date=verified)
    return ""
