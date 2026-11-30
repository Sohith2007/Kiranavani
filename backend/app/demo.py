"""Demo-mode sample interactions shown in the UI and used by docs."""

from __future__ import annotations

SAMPLE_TURNS: dict[str, list[dict]] = {
    "hi": [
        {
            "label": "बिल शुरू करें",
            "text": "रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध",
        },
        {"label": "पूरा भुगतान", "text": "पूरा cash मिला"},
        {"label": "खाता जमा", "text": "इमरान से पांच सौ रुपये cash मिले"},
        {"label": "बाकी देखें", "text": "रमेश कुमार का बाकी कितना है"},
        {"label": "स्टॉक देखें", "text": "फॉर्च्यून 1 लीटर कितना बचा है"},
        {"label": "आज की बिक्री", "text": "आज की बिक्री बताओ"},
    ],
    "te": [
        {
            "label": "బిల్లు మొదలుపెట్టండి",
            "text": "రమేష్ కుమార్ బిల్లులో రెండు కిలో సోనా మసూరి బియ్యం మరియు ఒక అమూల్ పాలు",
        },
        {"label": "పూర్తి చెల్లింపు", "text": "పూర్తి cash వచ్చింది"},
        {"label": "ఖాతా జమ", "text": "ఇమ్రాన్ నుంచి ఐదు వందల రూపాయలు cash వచ్చాయి"},
        {"label": "బాకీ చూడండి", "text": "రమేష్ కుమార్ బాకీ ఎంత"},
        {"label": "స్టాక్ చూడండి", "text": "ఫార్చ్యూన్ 1 లీటర్ ఎంత మిగిలింది"},
        {"label": "ఈరోజు అమ్మకాలు", "text": "ఈరోజు అమ్మకాలు చెప్పండి"},
    ],
    "en": [
        {
            "label": "Start a bill",
            "text": "Add two kilos of Sona Masoori rice and one Amul milk to Ramesh Kumar's bill",
        },
        {"label": "Full payment", "text": "Full cash received"},
        {"label": "Khata collection", "text": "Received five hundred rupees cash from Imran"},
        {"label": "Check balance", "text": "What is Ramesh Kumar's balance"},
        {"label": "Check stock", "text": "How much Fortune 1 litre is left"},
        {"label": "Today's sales", "text": "Tell me today's sales"},
    ],
}

SAMPLE_NOTES = {
    "hi": "बिना किसी API key के टाइप किए हुए नमूने चलते हैं। माइक के लिए Sarvam key चाहिए; नहीं होने पर टेक्स्ट बॉक्स इस्तेमाल करें।",
    "te": "ఏ API key లేకుండా టైప్ చేసిన నమూనాలు పనిచేస్తాయి. మైక్ కోసం Sarvam key కావాలి; లేకపోతే టెక్స్ట్ బాక్స్ వాడండి.",
    "en": "Typed samples work with no API keys. The microphone needs a Sarvam key; without it, use the text box.",
}
