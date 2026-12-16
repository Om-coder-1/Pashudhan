"""Update and compile cow-photo UI translations (requires polib)."""
from pathlib import Path
import polib

COPY = {
    "Front View": ("सामने का दृश्य", "समोरील दृश्य"),
    "Left Side View": ("बाईं ओर का दृश्य", "डाव्या बाजूचे दृश्य"),
    "Right Side View": ("दाईं ओर का दृश्य", "उजव्या बाजूचे दृश्य"),
    "Rear View": ("पीछे का दृश्य", "मागील दृश्य"),
    "Take Photo": ("फोटो लें", "फोटो काढा"),
    "Choose from Gallery": ("गैलरी से चुनें", "गॅलरीतून निवडा"),
    "Replace photograph": ("फोटो बदलें", "फोटो बदला"),
    "Remove photograph": ("फोटो हटाएं", "फोटो काढून टाका"),
    "Photo added": ("फोटो जोड़ा गया", "फोटो जोडला"),
    "Save draft": ("मसौदा सहेजें", "मसुदा जतन करा"),
    "Cover photograph": ("मुख्य फोटो", "मुख्य फोटो"),
    "Default side view": ("डिफ़ॉल्ट पार्श्व दृश्य", "मूलभूत बाजूचे दृश्य"),
    "Optional additional photographs": ("वैकल्पिक अतिरिक्त फोटो", "ऐच्छिक अतिरिक्त फोटो"),
    "Additional photograph 1": ("अतिरिक्त फोटो 1", "अतिरिक्त फोटो 1"),
    "Additional photograph 2": ("अतिरिक्त फोटो 2", "अतिरिक्त फोटो 2"),
    "All 4 required photos added": ("सभी 4 आवश्यक फोटो जोड़े गए", "सर्व 4 आवश्यक फोटो जोडले"),
    "%s of 4 required photos added": ("4 आवश्यक फोटो में से %s जोड़े गए", "4 आवश्यक फोटोंपैकी %s जोडले"),
    "Add all four required photographs.": ("सभी चार आवश्यक फोटो जोड़ें।", "सर्व चार आवश्यक फोटो जोडा."),
    "Front view is clear.": ("सामने का दृश्य स्पष्ट है।", "समोरील दृश्य स्पष्ट आहे."),
    "Left side view is clear.": ("बाईं ओर का दृश्य स्पष्ट है।", "डाव्या बाजूचे दृश्य स्पष्ट आहे."),
    "Right side view is clear.": ("दाईं ओर का दृश्य स्पष्ट है।", "उजव्या बाजूचे दृश्य स्पष्ट आहे."),
    "Rear view is clear.": ("पीछे का दृश्य स्पष्ट है।", "मागील दृश्य स्पष्ट आहे."),
    "Photographs appear to show the same animal.": ("फोटो में एक ही पशु दिखाई देता है।", "फोटोंमध्ये एकच प्राणी दिसतो."),
    "Photographs are sufficiently clear for visual assessment.": ("दृश्य आकलन के लिए फोटो पर्याप्त स्पष्ट हैं।", "दृश्य तपासणीसाठी फोटो पुरेसे स्पष्ट आहेत."),
    "Photographs requiring replacement": ("बदलने के लिए आवश्यक फोटो", "बदलणे आवश्यक असलेले फोटो"),
    "Request changes": ("बदलाव का अनुरोध करें", "बदलांची विनंती करा"),
    "Unverified angle": ("असत्यापित कोण", "अप्रमाणित कोन"),
}

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    for index, language in enumerate(("hi", "mr")):
        for domain in ("django", "djangojs"):
            path = root / "locale" / language / "LC_MESSAGES" / (domain + ".po")
            catalog = polib.pofile(str(path))
            for source, translations in COPY.items():
                entry = catalog.find(source)
                if entry is None:
                    entry = polib.POEntry(msgid=source)
                    catalog.append(entry)
                entry.msgstr = translations[index]
            catalog.save()
            catalog.save_as_mofile(str(path.with_suffix(".mo")))
