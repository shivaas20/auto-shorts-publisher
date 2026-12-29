"""Script generation via Gemini REST API: Hindi spoken narration + Hinglish/English on-screen captions."""

from __future__ import annotations

import json
import os
import random
import re
from dataclasses import asdict, dataclass
from typing import Any

import requests

from .config import ChannelConfig

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


@dataclass
class Scene:
    narration: str          # Spoken text (Hindi Devanagari for natural Edge-TTS voice)
    search_query: str       # Visual keywords in English for Pexels stock search
    label: str = ""         # Short Hinglish/English pill label
    caption: str = ""       # Written subtitle text in Hinglish or English (falls back to narration)

    @property
    def display_caption(self) -> str:
        return self.caption.strip() or self.narration.strip()


@dataclass
class VideoScript:
    topic: str
    title: str
    description: str
    hashtags: list[str]
    scenes: list[Scene]
    source: str = "fallback"

    @property
    def full_narration(self) -> str:
        return " ".join(s.narration.strip() for s in self.scenes if s.narration.strip())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


FALLBACK_SCRIPTS: list[VideoScript] = [
    VideoScript(
        topic="Kamre mein jaate hi kaam kyu bhool jaate hain (Doorway Effect)",
        title="Room Mein Jaate Hi Kaam Kyu Bhool Jaate Hain? #Shorts",
        description=(
            "Kabhi kitchen mein jaake turant blank ho gaye? Scientists ise 'Doorway Effect' "
            "kehte hain — aapka brain darwaze ko naya chapter samajhta hai!"
        ),
        hashtags=["#shorts", "#hindifacts", "#psychology", "#brainfacts", "#didyouknow"],
        scenes=[
            Scene(
                label="HOOK",
                narration="क्या आपके साथ भी ऐसा होता है कि आप किसी कमरे में जाते हैं और तुरंत भूल जाते हैं कि क्यों आए थे?",
                caption="Kya aapke saath bhi hota hai ki room mein jaate hi bhool jaate ho kyu aaye the?",
                search_query="person opening doorway home interior",
            ),
            Scene(
                label="SCIENCE",
                narration="साइंटिस्ट इसे डोरवे इफेक्ट कहते हैं, और इसका मतलब है कि आपका दिमाग बिल्कुल सही काम कर रहा है।",
                caption="Scientists ise Doorway Effect kehte hain, aur aapka brain bilkul sahi kaam kar raha hai.",
                search_query="human brain glowing neuron science",
            ),
            Scene(
                label="HOW IT WORKS",
                narration="जैसे ही आप दरवाजा पार करते हैं, आपका माइंड पुराना चैप्टर बंद करके एक नया मेमोरी टैब खोल देता है।",
                caption="Jaise hi aap door cross karte ho, mind purana chapter band karke new memory tab khol deta hai.",
                search_query="corridor hallway walking cinematic light",
            ),
            Scene(
                label="SIMPLE TRICK",
                narration="इसलिए पुराना काम बैकग्राउंड में चला जाता है। वापस याद करने के लिए बस दो कदम पीछे चले जाइए।",
                caption="Isliye purana thought background mein chala jaata hai. Yaad karne ke liye wapas piche jao!",
                search_query="thinking person looking back room window",
            ),
            Scene(
                label="FOLLOW",
                narration="ऐसे ही दिमाग हिला देने वाले हिंदी फैक्ट्स के लिए अभी फॉलो करें।",
                caption="Aise hi mind-blowing Hindi facts ke liye abhi FOLLOW karein!",
                search_query="night city bokeh neon vertical",
            ),
        ],
        source="fallback",
    ),
    VideoScript(
        topic="Einstein ke bina phone ka GPS kyu fail ho jayega",
        title="Einstein Ke Bina GPS Fail Kyu Ho Jayega? #Shorts",
        description=(
            "Agar Albert Einstein ki relativity theory na hoti, toh aapke phone ka GPS "
            "har roz lagbhag 10 kilometer galat location batata!"
        ),
        hashtags=["#shorts", "#hindifacts", "#science", "#techfacts", "#einstein"],
        scenes=[
            Scene(
                label="HOOK",
                narration="क्या आपको पता है, अल्बर्ट आइंस्टाइन के बिना आपके फोन का जीपीएस हर दिन गलत रास्ता दिखाता?",
                caption="Kya aapko pata hai, Einstein ke bina phone ka GPS roz galat rasta dikhata?",
                search_query="smartphone map navigation night car",
            ),
            Scene(
                label="SPACE FACT",
                narration="जीपीएस सैटेलाइट्स धरती से बीस हजार किलोमीटर ऊपर बहुत तेज घूमती हैं, जहां ग्रैविटी कम होती है।",
                caption="GPS satellites 20,000 km upar ghoomti hain, jahan gravity bahut kam hoti hai.",
                search_query="earth orbit satellite space dark",
            ),
            Scene(
                label="TIME SHIFT",
                narration="रिलेटिविटी की वजह से वहां लगी घड़ियां धरती की घड़ियों से रोज अड़तीस माइक्रोसेकंड तेज चलती हैं।",
                caption="Relativity ki wajah se wahan ki clocks roz 38 microseconds FAST chalti hain.",
                search_query="clock gears time lapse glowing",
            ),
            Scene(
                label="BIG IMPACT",
                narration="ये बहुत छोटा लगता है, लेकिन अगर इसे ठीक न करें तो आपका मैप रोज दस किलोमीटर भटक जाएगा।",
                caption="Agar ise fix na karein, toh map roz 10 KM galat location dikhayega!",
                search_query="city aerial view night traffic lights",
            ),
            Scene(
                label="FOLLOW",
                narration="अगली बार लोकेशन ढूंढते वक्त फिजिक्स को थैंक्यू बोलना। और ऐसे फैक्ट्स के लिए फॉलो करें।",
                caption="Next time location mile toh Physics ko thank you bolna! Follow for more.",
                search_query="earth sunrise from space vertical",
            ),
        ],
        source="fallback",
    ),
    VideoScript(
        topic="Airplane ki windows gol aur chhota hole kyu hota hai",
        title="Airplane Window Mein Ye Chhota Hole Kyu Hota Hai? #Shorts",
        description=(
            "Plane ki windows ke round corners aur chhota breather hole dono aapki safety "
            "aur cabin air pressure balance karne ke liye banaye jaate hain."
        ),
        hashtags=["#shorts", "#hindifacts", "#aviation", "#engineering", "#didyouknow"],
        scenes=[
            Scene(
                label="HOOK",
                narration="क्या आपने कभी प्लेन की खिड़की के नीचे वो छोटा सा छेद नोटिस किया है?",
                caption="Kya aapne kabhi airplane window ke neeche woh chhota hole notice kiya hai?",
                search_query="airplane window clouds sky view",
            ),
            Scene(
                label="DANGER",
                narration="पुराने जेट प्लेन की खिड़कियां चौकोर होती थीं, और उनके तेज कोनों पर प्रेशर बढ़कर मेटल चटकने लगता था।",
                caption="Purane planes ki square windows ke sharp corners par pressure badhne se cracks aate the.",
                search_query="commercial jet flying clouds dramatic",
            ),
            Scene(
                label="SMART DESIGN",
                narration="इसलिए इंजीनियरों ने गोल खिड़कियां बनाईं, ताकि एयर प्रेशर पूरे फ्रेम पर बराबर बंट जाए।",
                caption="Isliye engineers ne round windows banayi taaki air pressure evenly distribute ho.",
                search_query="aircraft fuselage engineering metal",
            ),
            Scene(
                label="THE HOLE",
                narration="और वह छोटा छेद कांच की दो परतों के बीच प्रेशर बैलेंस करता है और शीशे पर भाप नहीं जमने देता।",
                caption="Aur woh tiny hole air pressure balance karta hai aur glass fogging rokta hai.",
                search_query="condensation frost glass airplane sky",
            ),
            Scene(
                label="FOLLOW",
                narration="एक छोटा सा छेद पैंतीस हजार फीट पर आपकी जान बचाता है। और ऐसे सीक्रेट्स के लिए फॉलो करें।",
                caption="Ek chhota hole 35,000 feet par safety rakhta hai! Follow for more secrets.",
                search_query="sunset wing view airplane clouds",
            ),
        ],
        source="fallback",
    ),
]


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON response, tolerating accidental markdown code fences."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _normalize_hashtags(tags: list[str] | Any) -> list[str]:
    if not isinstance(tags, list):
        return ["#shorts", "#hindifacts", "#didyouknow"]
    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        clean = re.sub(r"[^a-zA-Z0-9_]", "", str(tag).lstrip("#").strip()).lower()
        if clean and clean not in seen:
            seen.add(clean)
            normalized.append(f"#{clean}")
    if "#shorts" not in normalized:
        normalized.insert(0, "#shorts")
    return normalized[:8]


def pick_topic(topics_pool: list[str], explicit_topic: str | None = None) -> str:
    if explicit_topic and explicit_topic.strip():
        return explicit_topic.strip()
    if topics_pool:
        return random.choice(topics_pool)
    return random.choice(FALLBACK_SCRIPTS).topic


def generate_script(
    topic: str,
    channel: ChannelConfig,
    api_key: str | None = None,
    model: str | None = None,
) -> VideoScript:
    """Generate a Hindi-spoken + Hinglish/English-captioned Shorts/Reels script via Gemini."""
    key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
    chosen_model = (model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")).strip()

    if not key:
        return _select_fallback(topic)

    target_words = max(55, min(115, int(channel.target_duration_seconds * 2.4)))
    prompt = f"""You are a viral short-form video scriptwriter for Indian YouTube Shorts and Instagram Reels.

Niche: {channel.niche}
Audience: {channel.audience}
Tone: {channel.tone}
Audio Language: {channel.audio_language}
On-Screen Caption Language: {channel.caption_style}
Topic: {topic}
Target length: ~{target_words} spoken Hindi words (~{channel.target_duration_seconds} seconds).

CRITICAL RULES:
- `narration` MUST be written in natural conversational **Hindi (Devanagari script)** so the Hindi TTS voice pronounces every word cleanly. Do NOT include emojis or stage directions.
- `caption` MUST be the matching **Hinglish or clean English (Latin script only, NO Devanagari)** so burned-in subtitles look crisp and modern on mobile.
- `title`, `description`, `label`, and `hashtags` MUST be in **Hinglish or English (Latin script)**.

Write a tight, scroll-stopping script with 5 scenes:
1. Hook (first 2-3 seconds, instant curiosity)
2. Setup / context
3. Core surprising fact
4. Proof / twist / practical takeaway
5. Crisp closing line + follow CTA

Return STRICT JSON matching this exact schema:
{{
  "title": "Catchy Hinglish or English title under 70 chars including #Shorts",
  "description": "1-2 sentence engaging Hinglish/English caption for YouTube & Instagram",
  "hashtags": ["#shorts", "#hindifacts", "#tag3", "#tag4", "#tag5"],
  "scenes": [
    {{
      "label": "SHORT 1-2 WORD ENGLISH LABEL",
      "narration": "प्राकृतिक हिंदी में बोलने वाली लाइन।",
      "caption": "Matching Hinglish or English on-screen subtitle line.",
      "search_query": "2-5 concrete English visual keywords for vertical Pexels stock footage"
    }}
  ]
}}
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.85,
            "responseMimeType": "application/json",
        },
    }
    url = GEMINI_ENDPOINT.format(model=chosen_model)

    try:
        resp = requests.post(url, params={"key": key}, json=payload, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = _extract_json(text)

        scenes: list[Scene] = []
        for item in parsed.get("scenes", []):
            narration = str(item.get("narration", "")).strip()
            caption = str(item.get("caption", "")).strip() or narration
            query = str(item.get("search_query", topic)).strip() or "abstract dark motion"
            label = str(item.get("label", "")).strip().upper()[:18]
            if narration:
                scenes.append(
                    Scene(narration=narration, caption=caption, search_query=query, label=label)
                )

        if len(scenes) < 2:
            raise ValueError("Gemini returned fewer than 2 valid scenes")

        title = str(parsed.get("title", topic)).strip()[:95]
        if "#short" not in title.lower():
            title = f"{title[:86]} #Shorts"

        return VideoScript(
            topic=topic,
            title=title,
            description=str(parsed.get("description", topic)).strip()[:400],
            hashtags=_normalize_hashtags(parsed.get("hashtags")),
            scenes=scenes,
            source=f"gemini:{chosen_model}",
        )
    except Exception as exc:
        print(f"[script_gen] Gemini call failed ({exc}); using built-in Hindi/Hinglish fallback script.")
        return _select_fallback(topic)


def _select_fallback(topic: str) -> VideoScript:
    topic_lower = topic.lower()
    for script in FALLBACK_SCRIPTS:
        if script.topic.lower() == topic_lower or any(
            w in script.topic.lower() for w in topic_lower.split() if len(w) > 4
        ):
            return script
    return random.choice(FALLBACK_SCRIPTS)
