# ===== v4 - GitHub Actions version (run from your site, or Actions tab -> Make video -> Run workflow) =====
# ffmpeg, fonts and pip packages are installed by .github/workflows/make-video.yml

import os, re, json, time, math, asyncio, base64, subprocess, textwrap, urllib.parse, getpass, wave
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

# ---------- INPUTS ----------
# Keys come from GitHub repo Secrets (Settings -> Secrets and variables -> Actions). Topic/language/voice come from the Run workflow form.
def secret(name, ask, required=True):
    v = os.environ.get(name, "").strip()
    if v: return v
    try:
        from google.colab import userdata
        v = userdata.get(name)
        if v: return v.strip()
    except Exception:
        pass
    if os.environ.get("GITHUB_ACTIONS"):
        if not required: return ""
        raise RuntimeError(f"Missing secret {name}: add it in repo Settings -> Secrets and variables -> Actions")
    return getpass.getpass(ask).strip()

NVIDIA_KEY = secret("NVIDIA_KEY", "Paste your NVIDIA API key (nvapi-...), or press Enter to use only Cloudflare: ", required=False)
NVIDIA_KEY_2 = secret("NVIDIA_KEY_2", "Paste your 2nd NVIDIA API key (backup), or press Enter to skip: ", required=False)
NVIDIA_KEYS = [k for k in (NVIDIA_KEY, NVIDIA_KEY_2) if k]   # if key 1 is refused or rate-limited, key 2 is tried
CF_ID = "31fdd1f22c348a91b6da9d4a4e9c3b64"   # Cloudflare Account ID (not a secret)
CF_TOKEN = secret("CF_TOKEN", "Paste your Cloudflare API token: ")
def ask(env, question, default=""):
    v = os.environ.get(env, "").strip()
    if v or os.environ.get("GITHUB_ACTIONS"):
        return v or default
    return input(question)

# ---------- SERIES (fully automatic channel plan: each daily slot runs one series, the next episode is found by itself) ----------
GOLU = ("Golu, a small cute cartoon monkey with light brown fur, big round shiny eyes, a red cap and a yellow t-shirt, "
        "same look in every picture")
# fixed, correct alphabet words (no AI guessing): (letter, word, English picture prompt). word "" = no common word starts with it
ALPHA = {
    "swar": [("अ", "अनार", "a red pomegranate cut open showing its red seeds"), ("आ", "आम", "a ripe yellow mango"),
             ("इ", "इमली", "brown tamarind pods"), ("ई", "ईख", "green sugarcane sticks"), ("उ", "उल्लू", "a cute owl sitting on a branch"),
             ("ऊ", "ऊन", "colourful balls of wool yarn"), ("ऋ", "ऋषि", "a kind old Indian sage with a white beard sitting calmly"),
             ("ए", "एड़ी", "a child's bare foot showing the heel"), ("ऐ", "ऐनक", "a pair of round spectacles"),
             ("ओ", "ओखली", "a stone mortar and pestle"), ("औ", "औरत", "a smiling Indian woman in a colourful saree"),
             ("अं", "अंगूर", "a bunch of green grapes"), ("अः", "", "")],
    "vyanjan": [("क", "कबूतर", "a grey pigeon"), ("ख", "खरगोश", "a white rabbit"), ("ग", "गमला", "a flower pot with red flowers"),
                ("घ", "घड़ी", "a round wall clock"), ("ङ", "", ""), ("च", "चम्मच", "a shiny steel spoon"), ("छ", "छतरी", "an open red umbrella"),
                ("ज", "जहाज़", "a big ship on the sea"), ("झ", "झंडा", "the flag of India waving"), ("ञ", "", ""),
                ("ट", "टमाटर", "a red tomato"), ("ठ", "ठेला", "a wooden vegetable hand cart"), ("ड", "डमरू", "a small damru hand drum"),
                ("ढ", "ढोलक", "a dholak drum"), ("ण", "", ""), ("त", "तरबूज़", "a watermelon cut open"), ("थ", "थरमस", "a thermos flask"),
                ("द", "दरवाज़ा", "a wooden door"), ("ध", "धनुष", "a toy wooden bow"), ("न", "नल", "a water tap with water flowing"),
                ("प", "पतंग", "a colourful kite flying in the sky"), ("फ", "फल", "a basket of fruits"), ("ब", "बतख़", "a yellow duck"),
                ("भ", "भालू", "a brown bear"), ("म", "मछली", "an orange fish in water"), ("य", "योग", "a child doing yoga on a mat"),
                ("र", "रथ", "a decorated wooden chariot"), ("ल", "लट्टू", "a colourful spinning top"), ("व", "वन", "a green forest with tall trees"),
                ("श", "शेर", "a lion"), ("ष", "षट्कोण", "a hexagon shaped tile"), ("स", "सेब", "a red apple"), ("ह", "हाथी", "an elephant"),
                ("क्ष", "क्षत्रिय", "a royal Indian king with a golden crown"), ("त्र", "त्रिकोण", "a triangle shaped slice of watermelon"),
                ("ज्ञ", "ज्ञानी", "a wise old man reading a book")],
    "abc": [("A", "Apple", "a shiny red apple"), ("B", "Ball", "a colourful ball"), ("C", "Cat", "a cute cat"), ("D", "Dog", "a happy puppy"),
            ("E", "Elephant", "an elephant"), ("F", "Fish", "an orange fish in water"), ("G", "Goat", "a white goat"), ("H", "Hat", "a red hat"),
            ("I", "Ice cream", "an ice cream cone"), ("J", "Jug", "a water jug"), ("K", "Kite", "a colourful kite flying in the sky"),
            ("L", "Lion", "a lion"), ("M", "Mango", "a ripe yellow mango"), ("N", "Nest", "a bird nest with eggs on a branch"),
            ("O", "Orange", "an orange fruit"), ("P", "Parrot", "a green parrot"), ("Q", "Queen", "a smiling queen with a golden crown"),
            ("R", "Rabbit", "a white rabbit"), ("S", "Sun", "a bright smiling sun in a blue sky"), ("T", "Tiger", "a tiger"),
            ("U", "Umbrella", "an open red umbrella"), ("V", "Van", "a small blue van"), ("W", "Watch", "a wrist watch"),
            ("X", "Xylophone", "a colourful xylophone"), ("Y", "Yak", "a furry yak on a mountain"), ("Z", "Zebra", "a zebra")],
}
SERIES_DEFS = {
    "abc":     dict(name="ABC with Golu", lang="en", fmt="short", style="cartoon", character=GOLU, alpha=["abc"], rate="+0%",
                    start_ep=3),   # episodes 1-2 were the old one-letter videos; from #3 on: about 6 letters per Short
    "swar":    dict(name="Hindi Swar", lang="hi", fmt="short", style="cartoon", character="", alpha=["swar"], rate="+0%"),
    "vyanjan": dict(name="Hindi Vyanjan", lang="hi", fmt="short", style="cartoon", character="", alpha=["vyanjan"], rate="+0%"),
    "varnamala_full": dict(name="Hindi Varnamala Full", lang="hi", fmt="long", style="cartoon", character="",
                           alpha=["swar", "vyanjan"], rate="+0%"),
    "abc_full": dict(name="ABC Full", lang="en", fmt="long", style="cartoon", character=GOLU, alpha=["abc"], rate="+0%"),
    "colours": dict(name="Colours & Shapes", lang="en", fmt="short", style="cartoon", character=GOLU,
                    items=["Red", "Blue", "Yellow", "Green", "Orange", "Purple", "Pink", "Brown", "Black", "White",
                           "Circle", "Square", "Triangle", "Star", "Heart", "Rectangle", "Oval", "Diamond"], overlay="{item}",
                    brief="Teach small kids the {kind} '{item}': name it clearly and show 4-5 everyday things that are {item} "
                          "(one thing per scene). End with a quick recap."),
    "kyun":    dict(name="Kyun Aur Kaise?", lang="hi", fmt="short", style="cartoon", character="",
                    niche="one curious 'why' or 'how' question kids ask (e.g. why is the sky blue, why do we sleep, how do birds fly), "
                          "answered simply and correctly for a 5-8 year old"),
    "aadat":   dict(name="Achhi Aadatein", lang="hi", fmt="short", style="cartoon", character=GOLU,
                    niche="one good habit for small kids (e.g. brushing teeth, washing hands, sharing toys, saying sorry, sleeping on time), "
                          "shown through a tiny story where Golu learns it"),
    "golu":    dict(name="Golu Ki Kahaniyan", lang="hi", fmt="long", style="cartoon", character=GOLU, genre="moral", minutes=3,
                    niche="an original moral story where Golu the monkey learns a lesson"),
    "bedtime": dict(name="Bedtime Story", lang="hi", fmt="short", style="cartoon", character="", rate="-12%", mood="calm",
                    niche="one calm, gentle bedtime story for small kids (moon, stars, sleepy animals, kind friends) that ends with everyone falling asleep",
                    rules="It is a soft, slow bedtime story told by a parent at night, ONE simple story (not a list). NO questions to the viewer, "
                          "NO clapping or 'ताली बजाओ', NO excitement, NO sound words, NO counting games, NO 'follow / share / subscribe'. "
                          "The last scene ends softly with everyone asleep and a gentle 'शुभ रात्रि'."),
    "jaanwar": dict(name="Jaanwar Ki Awaaz", lang="hi", fmt="short", style="cartoon", character="", sfx=True,
                    items=["cow", "dog", "cat", "lion", "elephant", "horse", "goat", "sheep", "duck", "rooster", "frog", "owl",
                           "monkey", "pig", "donkey", "crow", "parrot", "wolf", "bee", "cuckoo"],
                    brief="Teach small kids about the {item}: what it looks like, where it lives, what it eats and ONE fun fact. "
                          "Say the name of its sound once in words (e.g. 'कुत्ता भौं-भौं करता है', 'गाय बाँ-बाँ करती है'). "
                          "Two scenes must play its REAL sound: add \"sfx\": \"{item} sound\" to scene 2 and to the last scene, "
                          "and in those scenes say 'सुनो!' (listen) right before the sound.",
                    rules="Use only real, specific facts about this animal (what it eats, where it lives, how it helps people). "
                          "NO vague filler like 'उसका रंग अलग-अलग हो सकता है' or 'ये है उसका खास पॉइंट'."),
}
SERIES_DEFS["kyun"]["rules"] = "Give the real, correct scientific answer in very simple words, step by step. NO filler lines."
SERIES_DEFS["colours"]["rules"] = "Write natural English a mother would say to a 4 year old: short, correct, simple sentences."
_ser = ask("SERIES", "Series - abc, swar, vyanjan, varnamala_full, abc_full, colours, kyun, aadat, golu, bedtime, jaanwar, mix12 or none [none]: ", "").strip().lower()
if _ser == "mix12":   # 12 PM slot: animal sounds and why-questions on alternate days
    _ser = ["jaanwar", "kyun"][time.gmtime().tm_yday % 2]
if _ser == "jaanwar" and not (os.environ.get("FREESOUND_KEY", "").strip() or os.environ.get("GITHUB_ACTIONS") is None):
    print("no FREESOUND_KEY -> real animal sounds not possible, making 'Kyun Aur Kaise?' instead")
    _ser = "kyun"
SERIES = SERIES_DEFS.get(_ser)
SERIES_KEY = _ser if SERIES else ""
if SERIES:            # the series decides language, format and style (these override the form values)
    os.environ["VIDEO_LANG"] = SERIES["lang"]
    os.environ["IMAGE_STYLE"] = SERIES["style"]
    os.environ["VIDEO_FORMAT"] = SERIES["fmt"]
    if SERIES["fmt"] == "long":
        os.environ["STORY_GENRE"] = SERIES.get("genre", "moral")
        os.environ["LONG_MINUTES"] = str(SERIES.get("minutes", 3))
    print(f"series: {SERIES['name']}")
    TOPIC = ""
else:
    TOPIC = ask("TOPIC", "Video topic (leave empty = auto topic): ").strip()
AUTO_NICHE = os.environ.get("AUTO_NICHE", "").strip() or (
    "learning videos for kids aged 2-8: alphabet ABC in small parts, numbers, colors, shapes, animals and their sounds, "
    "fruits, vegetables, good habits, and short moral stories with cute animal characters"
    + (", Hindi varnamala (swar and vyanjan)" if os.environ.get("VIDEO_LANG", "").lower().startswith("h") else ""))
CHANNEL_NAME = os.environ.get("CHANNEL_NAME", "").strip() or "Kidzivora"   # shown as a © watermark on every video
_lang = os.environ["VIDEO_LANG"] if SERIES else ask("VIDEO_LANG", "Language - en or hi (hindi) [en]: ", "hi")
LANG = "hi" if _lang.strip().lower().startswith("h") else "en"
_voice = ask("VOICE_GENDER", "Voice - f (female), m (male), f_ai / m_ai (Indic Parler AI voice) [f]: ", "f")
VOICE_GENDER = "m" if _voice.strip().lower().startswith("m") else "f"
VOICE_ENGINE = "parler" if _voice.strip().lower().endswith("_ai") else "edge"   # parler = AI4Bharat Indic Parler-TTS (more natural, slower, needs HF_TOKEN)
_style = os.environ["IMAGE_STYLE"] if SERIES else ask("IMAGE_STYLE", "Picture style - real (realistic humans) or cartoon [real]: ", "real")
IMAGE_STYLE = "cartoon" if _style.strip().lower().startswith("c") else "real"
_fmt = os.environ["VIDEO_FORMAT"] if SERIES else ask("VIDEO_FORMAT", "Video type - short (9:16, about 60 sec) or long (16:9 story video) [short]: ", "short")
LONG = _fmt.strip().lower().startswith("l")
STORY_GENRE, LONG_MINUTES = "moral", 5
if LONG:
    _g = os.environ["STORY_GENRE"] if SERIES else ask("STORY_GENRE", "Story type - moral (kids learn a lesson), horror (kid-safe spooky), real (true story) or auto [moral]: ", "auto").strip().lower()
    if _g.startswith("a"):   # auto (daily long video): moral -> horror -> real, changing every day
        _g = ["moral", "horror", "real"][time.gmtime().tm_yday % 3]
    STORY_GENRE = "horror" if _g.startswith("h") else ("real" if _g.startswith("r") else "moral")
    if STORY_GENRE == "real" and IMAGE_STYLE == "real":
        IMAGE_STYLE = "cartoon"   # real people are shown as illustrations, never as fake photos
    try:
        LONG_MINUTES = max(2, min(10, int((os.environ["LONG_MINUTES"] if SERIES else ask("LONG_MINUTES", "Length in minutes (2-10) [5]: ", "5")).strip() or "5")))
    except ValueError:
        LONG_MINUTES = 5

# ---------- CONSTANTS ----------
SCENES = LONG_MINUTES * 9 if LONG else 7    # ~14 words per scene: 7 scenes = about 40 seconds, 9 scenes per minute for long stories
W, H, FPS = (1920, 1080, 25) if LONG else (1080, 1920, 25)
IMG_W, IMG_H = (1344, 768) if LONG else (768, 1344)
TRANS = 0.36          # seconds of cross-transition between scenes (also the voice lead-in); 0.36 s = exactly 9 frames, keeps picture and voice in sync
SR = 44100
OUT = Path("out"); OUT.mkdir(exist_ok=True)
VOICES = {("en","f"): "en-IN-NeerjaNeural", ("en","m"): "en-IN-PrabhatNeural",
          ("hi","f"): "hi-IN-SwaraNeural",   ("hi","m"): "hi-IN-MadhurNeural"}
VOICE_RATE = (SERIES or {}).get("rate", "+6%")    # "+0%" slower, "+12%" faster (bedtime stories use a slower voice)
FREESOUND_KEY = os.environ.get("FREESOUND_KEY", "").strip()
if not FREESOUND_KEY and not os.environ.get("GITHUB_ACTIONS"):
    try:
        from google.colab import userdata
        FREESOUND_KEY = (userdata.get("FREESOUND_KEY") or "").strip()
    except Exception:
        pass
OVERLAY_TEXT = ""     # big on-screen text drawn by the code (letter / colour name), set per episode
if SERIES_KEY == "jaanwar" and not FREESOUND_KEY:   # no sound library -> never say "Suno!" without a real sound
    print("no FREESOUND_KEY -> real animal sounds not possible, making 'Kyun Aur Kaise?' instead")
    SERIES_KEY, SERIES = "kyun", SERIES_DEFS["kyun"]
STYLES = {
    "real": ("photorealistic cinematic photograph, shot on 35mm lens, natural soft lighting, shallow depth of field, "
             "realistic skin texture and faces, true-to-life colors, high detail, sharp focus, vertical composition, "
             "no text, no letters, no logos, no watermark, not cartoon, not illustration, not 3d render"),
    "cartoon": "flat vector cartoon illustration, bold colors, simple shapes, clean background, main subject centered, vertical composition",
}
STYLE = STYLES[IMAGE_STYLE] if not LONG else STYLES[IMAGE_STYLE].replace("vertical composition", "wide horizontal composition")
STYLE_SHORT = {"real": "photorealistic cinematic photograph, natural lighting, 35mm lens",
               "cartoon": "cute colorful cartoon illustration, flat vector style"}[IMAGE_STYLE]
FONTS = ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
         "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
         str(Path("out") / "fonts" / "NotoSansDevanagari-Bold.ttf"),
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
SKIP = set()          # image services that failed with a real problem are skipped for the rest of the video
FAILS = {}            # temporary failures (timeout, busy) per service; a service is skipped only after 3 in a row
DEAD = set()          # text models that NVIDIA has retired (404/410) - not tried again in this run
SEED = int(time.time()) % 1000000   # one seed for every picture of this video (Pollinations only; Cloudflare and NVIDIA do not accept a seed)
CF_TEXT_MODELS = ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"]   # free backup for the script

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-1800:])
    return p.stdout

# ---------- 1. SCRIPT (NVIDIA free API) ----------
def write_script():
    if SERIES and SERIES.get("alpha"):
        return alpha_script()
    base = "https://integrate.api.nvidia.com/v1"
    hdr = {"Authorization": f"Bearer {NVIDIA_KEY}"}
    language = "Hindi (Devanagari script), simple everyday spoken Hindi - not formal or shuddh Hindi" if LANG == "hi" else "simple English"
    prompt = f"""You are a top short-video storyteller. Write a 40 second vertical video script about: "{TOPIC}".
Narration language: {language}.
RULES for narration:
- Scene 1 is a strong HOOK (a surprising question or bold line), not an introduction.
- Short, punchy sentences. Each scene 13-15 words (total about 95-105 words, so the video is about 40 seconds).
- Sound like a real Indian kids' YouTuber talking to a 4-7 year old, NOT like an AI or a textbook: warm, excited, everyday spoken words kids hear at home (in Hindi, common English words like colour, ball, school, bus are fine).
- Write the way a native speaker really talks: correct, natural grammar (in English never write odd lines like "Is your name starting with...").
- Vary every sentence: different openings, mix in questions ("बताओ तो...?" / "Can you guess...?"), sounds ("दहाड़! रोओओर!" / "Moo!"), tiny actions ("ताली बजाओ!" / "Clap with me!"), counting and one small surprise. Never start two scenes the same way.
- No filler or repeated praise: words like प्यारा/प्यारी, चमकीला, मज़ेदार, कितना, देखो (or cute, amazing, look) may appear at most ONCE in the whole script.
- Build a mini story: setup, tension or fun conflict, twist, takeaway.
- Last scene: one clear takeaway plus a call to action (follow / share / comment).
- If the topic is funny, be playful and use light humor. If it is informational, be clear and accurate with NO made-up statistics.
- Stay 100% on the topic. Every scene must be about the topic and nothing else.
- If the topic is a LEARNING LIST (letters, numbers, colors, shapes, animals, fruits, Hindi varnamala, etc.):
  stick to ONE subject only (only colours, or only animals...) - never mix colours, shapes and animals in one video;
  cover exactly the items/range named in the topic, IN ORDER, one item per scene (two items per scene only if there are more items than scenes);
  scene 1 can be a very short hook that already starts the list, the last scene is a quick recap + call to action;
  the narration says the item clearly and simply (e.g. "A for Apple! A... A... Apple!");
  the image_prompt shows EXACTLY what that scene's narration names (red colour -> a big red apple or red ball, not a random shape), big and clear in a simple bright kid-friendly setting (no letters);
  "character" must be an empty string "".
RULES for pictures:
{{PIC_RULES}}
- Use gentle words only (arguing, competing, surprised). Never use fight, battle, kill, blood, weapon.
- No text, letters or logos inside the pictures.
- "mood" is the background music style: exactly one of playful, calm, dramatic.
{{SERIES_LINE}}{{SFX_RULE}}Return ONLY valid JSON, no markdown:
{{"title": "...", "mood": "playful", "character": "...", "scenes": [{{"narration": "...", "image_prompt": "..."{{SFX_FIELD}}}}]}}
Use exactly {SCENES} scenes."""
    if IMAGE_STYLE == "real":
        pic = ('- "character": one line describing the main real-looking people (age, gender, skin tone, hair, face, clothes) so they look the same in every scene.\n'
               '- Each "image_prompt" is in English and describes a REAL PHOTO: the action, facial emotion, camera angle (close-up, wide shot, over-the-shoulder), real location and lighting (office, street, home, golden hour). Do NOT repeat the character line, it is added automatically.')
    else:
        pic = ('- "character": one line describing the main cartoon characters\' look (colors, faces, clothes) so they look the same in every scene.\n'
               '- Each "image_prompt" is in English: describe the action, emotion, camera angle and background. Do NOT repeat the character line, it is added automatically.')
    prompt = prompt.replace("{PIC_RULES}", pic)
    prompt = prompt.replace("{SERIES_LINE}", series_line()).replace("{SFX_RULE}", sfx_rule()).replace("{SFX_FIELD}", ', "sfx": ""' if FREESOUND_KEY else "")
    models = ["nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b"]   # old llama/nemotron models were retired by NVIDIA
    bad = ("guard", "safety", "embed", "reward", "vl", "parse", "retriev", "rerank", "clip", "nemoguard", "topic")
    try:
        r = requests.get(f"{base}/models", headers=hdr, timeout=30)
        ids = [m["id"] for m in r.json()["data"]]
        models += [m for m in ids if ("nemotron" in m.lower() or "instruct" in m.lower())
                   and not any(b in m.lower() for b in bad)]
    except Exception as e:
        print("could not list models:", e)
    if LONG:
        return write_long_script(models, pic)
    return llm_json(prompt, models, lambda d: d.get("scenes") and "narration" in d["scenes"][0] and "image_prompt" in d["scenes"][0])

# ---------- 1b. LONG STORY SCRIPT (outline first, then chapter by chapter so the story stays on track) ----------
import random
SETTINGS = ["a small village in Rajasthan", "a busy street in Mumbai", "a forest near the Himalayas", "a farm in Punjab",
            "a fishing village in Kerala", "a school in Lucknow", "a tea garden in Assam", "a riverside town in Bihar",
            "a hill station in Uttarakhand", "an old haveli in Jaipur", "a mango orchard in Uttar Pradesh", "a jungle in Madhya Pradesh"]
HEROES = ["a curious girl", "a shy boy", "a clever crow", "a little elephant", "a lazy lion cub", "a kind grandmother",
          "a naughty monkey", "a brave tortoise", "twin siblings", "a talking parrot", "a small puppy", "a young farmer"]
VALUES = ["honesty", "sharing", "courage", "kindness to animals", "hard work", "patience", "respecting elders",
          "teamwork", "saving water", "telling the truth", "not being greedy", "gratitude", "helping others", "self-belief"]
GENRE_RULES = {
    "moral": ("an ORIGINAL moral story for kids (do NOT retell Panchatantra, Akbar-Birbal or any famous story). "
              "Warm, simple, fun; one clear lesson kids learn; end with the moral said clearly."),
    "horror": ("a KID-SAFE spooky mystery story (like a mysterious sound, a friendly ghost, a dark old house). "
               "Mild suspense only: NO gore, blood, death, violence or truly scary images. The mystery gets a clever, "
               "comforting explanation and a lesson about courage. Pictures must look mysterious but cute, never frightening."),
    "real": ("a TRUE inspiring story from real history or real life (scientists, inventors, freedom fighters, sportspeople, "
             "kind ordinary heroes), told simply for kids. Use ONLY well-known documented facts; do NOT invent quotes, dates or numbers; "
             "if unsure, leave the detail out. Show real people only as illustrations, not photos."),
}

def write_long_script(models, pic):
    language = "Hindi (Devanagari script), simple everyday spoken Hindi - not formal or shuddh Hindi" if LANG == "hi" else "simple English"
    chapters = max(3, round(SCENES / 9))
    per = [SCENES // chapters + (1 if i < SCENES % chapters else 0) for i in range(chapters)]
    seed_hint = ""
    if STORY_GENRE != "real":
        seed_hint = (f"For uniqueness, use these ingredients (change them only if they clash with the topic): "
                     f"setting {random.choice(SETTINGS)}, main hero {random.choice(HEROES)}, value {random.choice(VALUES)}.")
    outline_prompt = f"""You are a top kids' story writer. Plan a {LONG_MINUTES}-minute YouTube story video.
{series_line()}
Topic / idea: "{TOPIC}"
Story type: {GENRE_RULES[STORY_GENRE]}
{seed_hint}
Narration language later: {language}.
Make it engaging: a strong opening hook, a problem, rising tension, a twist, a satisfying ending.
Return ONLY valid JSON, no markdown:
{{"title": "catchy title in {language}", "mood": "playful or calm or dramatic", "character": "one line describing the main characters' look so they look the same in every picture (English)",
 "chapters": [{{"name": "...", "summary": "2-3 sentences of what happens"}}]}}
Use exactly {chapters} chapters."""
    outline = llm_json(outline_prompt, models, lambda d: d.get("chapters") and d.get("title"))
    chapters = max(1, min(chapters, len(outline["chapters"])))   # spread all scenes over the chapters the AI really gave
    per = [SCENES // chapters + (1 if i < SCENES % chapters else 0) for i in range(chapters)]
    print(f"story: {outline['title']} ({chapters} chapters, {SCENES} scenes)")
    scenes = []
    for ci, ch in enumerate(outline["chapters"][:chapters]):
        k = per[ci] if ci < len(per) else 9
        recent = " ".join(s["narration"] for s in scenes[-3:])
        sfx_field = ', "sfx": ""' if FREESOUND_KEY else ""
        chap_prompt = f"""You are writing chapter {ci+1} of {chapters} of this kids' story video.
Story type: {GENRE_RULES[STORY_GENRE]}
Full outline: {json.dumps(outline, ensure_ascii=False)}
This chapter: {ch.get("name","")} - {ch.get("summary","")}
Story so far ends with: "{recent or '(this is the beginning)'}"
Write exactly {k} scenes that continue smoothly from the story so far.
Narration language: {language}. Each scene 14-17 words, like a grandparent telling a bedtime story: simple, vivid, with feelings, some dialogue between characters and sound words.
- Sound like a real Indian kids' YouTuber talking to a 4-7 year old, NOT like an AI or a textbook: warm, excited, everyday spoken words kids hear at home (in Hindi, common English words like colour, ball, school, bus are fine).
- Write the way a native speaker really talks: correct, natural grammar (in English never write odd lines like "Is your name starting with...").
- Vary every sentence: different openings, mix in questions ("बताओ तो...?" / "Can you guess...?"), sounds ("दहाड़! रोओओर!" / "Moo!"), tiny actions ("ताली बजाओ!" / "Clap with me!"), counting and one small surprise. Never start two scenes the same way.
- No filler or repeated praise: words like प्यारा/प्यारी, चमकीला, मज़ेदार, कितना, देखो (or cute, amazing, look) may appear at most ONCE in the whole script.
{"The last scene must end the story and say the lesson clearly, then ask kids to like and subscribe." if ci == chapters - 1 else "Do not end the story yet."}
RULES for pictures:
{pic}
- Use gentle words only. Never use fight, battle, kill, blood, weapon.
- No text, letters or logos inside the pictures.
{sfx_rule()}Return ONLY valid JSON, no markdown: {{"scenes": [{{"narration": "...", "image_prompt": "..."{sfx_field}}}]}}"""
        part = llm_json(chap_prompt, models, lambda d: d.get("scenes") and "narration" in d["scenes"][0] and "image_prompt" in d["scenes"][0])
        scenes += part["scenes"][:k]
        print(f"  chapter {ci+1}/{chapters}: {len(part['scenes'][:k])} scenes")
    return {"title": outline["title"], "mood": outline.get("mood", "calm"), "character": outline.get("character", ""), "scenes": scenes}

def series_line():
    if not SERIES: return ""
    s = (f"This is episode {EP} of the kids' series \"{SERIES['name']}\" on the channel {CHANNEL_NAME}. The title should be short and searchable. "
         f"Do NOT put the series name or an episode number in the title (they are added automatically).\n")
    if SERIES.get("rules"):
        s += f"SERIES RULES (these override the general rules above): {SERIES['rules']}\n"
    if SERIES.get("character"):
        s += f"The main character in every picture is {SERIES['character']}. Do not invent other main characters.\n"
    return s

def sfx_rule():
    if not FREESOUND_KEY: return ""
    return ('- Optional "sfx": a REAL sound effect to play right after that scene\'s narration, as 2-3 English search words '
            '(e.g. "cow moo", "door creak", "birds chirping", "rain"). Leave it "" in most scenes; use at most 3 in the whole video '
            'unless the series says otherwise. Never write the sound as words in the narration.\n')

def _parse_json(text):
    if isinstance(text, dict):
        return text
    text = re.sub(r"^```(?:json)?|```$", "", str(text).strip(), flags=re.M).strip()
    return json.loads(text[text.find("{"): text.rfind("}") + 1])

def llm_json(prompt, models, ok):
    # 1) NVIDIA models, 2) Cloudflare Workers AI backup (free, same CF_TOKEN as the pictures)
    last = None
    for kn, key in enumerate(NVIDIA_KEYS, 1):
      hdr = {"Authorization": f"Bearer {key}"}
      denied = 0
      for model in dict.fromkeys(models):
        if denied >= 3: break
        if model in DEAD: continue
        try:
            r = requests.post("https://integrate.api.nvidia.com/v1/chat/completions", headers=hdr, timeout=120,
                              json={"model": model, "temperature": 0.7, "max_tokens": 8000,   # reasoning models think first, so give room
                                    "messages": [{"role": "user", "content": prompt}]})
            if r.status_code in (404, 410):
                DEAD.add(model)
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]
            data = _parse_json(msg.get("content") or "")
            if not ok(data):
                raise ValueError("reply had no proper scenes")
            print(f"text made with {model} (NVIDIA key {kn})")
            return data
        except Exception as e:
            last = e
            print(f"  {model} failed, trying next ({str(e)[:80]})")
            if "401" in str(e) or "403" in str(e) or "429" in str(e):   # one model can be blocked; give up on this key after 3 refusals
                denied += 1
                if denied >= 3: print(f"  NVIDIA key {kn} refused 3 times -> trying next key / Cloudflare backup")
    for model in CF_TEXT_MODELS:
        try:
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/{model}",
                              headers={"Authorization": f"Bearer {CF_TOKEN}"}, timeout=180,
                              json={"messages": [{"role": "user", "content": prompt}], "max_tokens": 2500, "temperature": 0.7})
            r.raise_for_status()
            data = _parse_json(r.json()["result"]["response"])
            if not ok(data):
                raise ValueError("reply had no proper scenes")
            print("text made with Cloudflare", model)
            return data
        except Exception as e:
            last = e
            print(f"  cloudflare {model} failed ({str(e)[:80]})")
    raise RuntimeError(f"No model worked: {last}")

# ---------- 0. AUTO TOPIC (daily scheduled runs, or empty topic) ----------
def previous_titles():
    repo, tok = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not repo: return []
    h = {"Authorization": f"Bearer {tok}"} if tok else {}
    names = []
    for page in range(1, 21):   # read the whole history (up to 2,000 videos), newest first
        try:
            r = requests.get(f"https://api.github.com/repos/{repo}/releases?per_page=100&page={page}", headers=h, timeout=30)
            rows = r.json()
        except Exception:
            break
        if not isinstance(rows, list) or not rows:
            break
        names += [x.get("name", "") for x in rows if x.get("tag_name", "").startswith("video-")]
        if len(rows) < 100:
            break
    return names

EP = 0   # episode number of the current series (0 = not a series video)

def setup_series():
    # finds the next episode from earlier videos (GitHub Releases titles look like "... | ABC with Golu #6")
    global EP, TOPIC, OVERLAY_TEXT
    done = [t for t in previous_titles() if SERIES["name"] in t]
    pairs = [(t, int(m.group(1))) for t in done for m in [re.search(r"#(\d+)", t.split(SERIES["name"])[-1])] if m]
    done, nums = [p[0] for p in pairs] or done, [p[1] for p in pairs]
    EP = (max(nums) + 1) if nums else 1
    if SERIES.get("alpha"):          # alphabet series: fixed letters + words, no AI script (always correct)
        EP = max(EP, SERIES.get("start_ep", 1))
        TOPIC = alpha_topic()
    elif SERIES.get("items"):          # fixed order: A, B, C ... / Red, Blue ... / cow, dog ...
        items = SERIES["items"]
        item = items[(EP - 1) % len(items)]
        kind = "shape" if SERIES_KEY == "colours" and items.index(item) >= 10 else "colour"
        TOPIC = SERIES["brief"].format(item=item, low=item.lower(), kind=kind)
        rnd = (EP - 1) // len(items) + 1
        if rnd > 1:   # the list starts again: ask for new words / examples / facts, and show what was used before
            same = [t for t, n in zip(done, nums) if (n - 1) % len(items) == (EP - 1) % len(items)]
            TOPIC += (f" This is round {rnd} of the series: use completely DIFFERENT words, examples and facts than earlier rounds"
                      f" (earlier videos for {item}: {json.dumps(same[:10], ensure_ascii=False)}).")
        if SERIES.get("overlay"):
            OVERLAY_TEXT = SERIES["overlay"].format(item=item, low=item.lower() if SERIES_KEY == "abc" else "")
    else:                            # open series: the AI picks a new idea that was not done before
        TOPIC = auto_topic(SERIES["niche"], done)
    print(f"{SERIES['name']} - episode {EP}: {TOPIC[:90]}")

ALPHA_PER_SHORT = 6   # letters in one Short (about 35-40 seconds)

def alpha_letters():
    # Shorts: the next group of about 6 letters (the list starts again after the last group); long videos: every letter
    rows = [r for key in SERIES["alpha"] for r in ALPHA[key]]
    if LONG:
        return rows
    groups = math.ceil(len(rows) / ALPHA_PER_SHORT)
    base, extra = divmod(len(rows), groups)          # even groups, e.g. A-Z = 6,5,5,5,5
    g = (EP - SERIES.get("start_ep", 1)) % groups
    a = g * base + min(g, extra)
    return rows[a:a + base + (1 if g < extra else 0)]

def alpha_topic():
    rows = alpha_letters()
    return f"alphabet {rows[0][0]} to {rows[-1][0]}"

def alpha_script():
    # "अ! अ से अनार। अ... अ... अनार!" / "A! A for Apple. A, A, Apple!" - one letter per scene, big letter drawn by the code
    rows, hi = alpha_letters(), LANG == "hi"
    first, last = rows[0][0], rows[-1][0]
    kid_pic = "happy cartoon kids smiling and waving in a bright colourful classroom"
    scenes = [{"narration": (f"चलो, आज सीखते हैं {first} से {last} तक! मेरे साथ बोलो!" if hi
                             else f"Let's learn the letters {first} to {last}! Say them with me!"),
               "image_prompt": kid_pic, "overlay": f"{first} - {last}"}]
    for L, word, pic in rows:
        if word:
            say = f"{L}! {L} से {word}। {L}... {L}... {word}!" if hi else f"{L}! {L} for {word}. {L}, {L}, {word}!"
            if LONG:
                say += f" मेरे साथ बोलो, {L} से {word}!" if hi else f" Say it with me: {L} for {word}!"
        else:   # ङ ञ ण अः - no common word starts with these letters
            say = f"{L}! {L}... {L}... मेरे साथ बोलो, {L}!" if hi else f"{L}! {L}, {L}!"
            pic = "a cute cartoon child smiling and pointing up, plain bright background"
        scenes.append({"narration": say, "image_prompt": f"{pic}, big and clear in the centre, simple bright background",
                       "overlay": L})
    recap = (", ".join(f"{L} से {w}" for L, w, _ in rows if w) if hi else ", ".join(f"{L} for {w}" for L, w, _ in rows if w))
    scenes.append({"narration": (f"शाबाश! {recap}। रोज़ नया सीखने के लिए सब्सक्राइब करो!" if hi
                                 else f"Great job! {recap}. Subscribe to learn more every day!"),
                   "image_prompt": kid_pic, "overlay": f"{first} - {last}"})
    w1 = [r for r in rows if r[1]][:2]
    if LONG:
        title = (f"पूरी वर्णमाला: {first} से {last} तक | {w1[0][0]} से {w1[0][1]}" if hi
                 else f"A to Z Alphabet: {first} for {rows[0][1]} to {last} for {rows[-1][1]}")
    else:
        title = (", ".join(f"{L} से {w}" for L, w, _ in w1) + f" | {first} से {last}" if hi
                 else ", ".join(f"{L} for {w}" for L, w, _ in w1) + f" | Letters {first} to {last}")
    return {"title": title, "mood": "playful", "character": "", "scenes": scenes}

def clean_title(t):
    # the AI sometimes adds the series name / "Ep 1" itself -> remove it, the code adds "| Series #n" once
    if SERIES:
        t = re.sub(re.escape(SERIES["name"].rstrip("?")) + r"\??", "", t, flags=re.I)
    t = re.sub(r"(?i)\b(ep|episode)\.?\s*\d+|#\s*\d+", "", t)
    t = re.sub(r"\s*[|:\-–]\s*([|:\-–]\s*)+", " | ", t)
    return t.strip(" |:-–") or (TOPIC or "")[:60]

def auto_topic(niche=None, done=None):
    lang = "Hindi written in English letters (Hinglish)" if LANG == "hi" else "English"
    niche = niche or AUTO_NICHE
    done = previous_titles() if done is None else done
    prompt = f"""Suggest ONE fresh, catchy topic for a 60 second YouTube Short in this niche: {niche}.
It must be evergreen and positive, about ordinary people (no real famous people, no news, no politics, no religion).
It must be about ONE single subject (e.g. only fruits, only animal sounds, only numbers 1-10, or one small story) - never combine colours, shapes and animals in one video.
Write the topic in {lang}, max 12 words.
Do NOT repeat (or closely copy) any of these earlier topics: {json.dumps(done[:150], ensure_ascii=False)}
Return ONLY valid JSON: {{"topic": "..."}}"""
    data = llm_json(prompt, ["nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3-ultra-550b-a55b"],
                    lambda d: bool(str(d.get("topic", "")).strip()))
    return data["topic"].strip()

# ---------- 2. IMAGES (Cloudflare FLUX -> NVIDIA -> Pollinations -> colour placeholder) ----------
def placeholder(path, idx):
    cols = [(255,190,80),(120,200,255),(160,230,160),(255,150,170),(200,170,255)]
    Image.new("RGB", (1024, 1024), cols[idx % 5]).save(path)

def _save_b64(b64, path):
    path.write_bytes(base64.b64decode(b64))
    Image.open(path).verify()

def make_image(prompt, path, idx):
    full = f"{prompt}, {STYLE}"
    if CF_ID and CF_TOKEN and 'cf' not in SKIP:
        tries = [full,
                 f"{prompt[:180]}, {STYLE_SHORT}",
                 f"{TOPIC}, {STYLE_SHORT}"]
        for n, pr in enumerate(tries):
            try:
                r = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell",
                    headers={"Authorization": f"Bearer {CF_TOKEN}"}, json={"prompt": pr, "steps": 4}, timeout=120)
                if r.status_code in (401, 403):
                    print("  cloudflare token/permission problem:", r.text[:150]); SKIP.add("cf"); break
                if r.status_code == 429:
                    if n == 2:
                        print("  cloudflare daily free limit reached -> skipping Cloudflare for this video"); SKIP.add("cf")
                    time.sleep(5); continue
                if r.status_code != 200:
                    print(f"  cloudflare {r.status_code} (try {n+1}/3): {r.text[:150]}"); continue
                _save_b64(r.json()["result"]["image"], path); return
            except Exception as e:
                print(f"  cloudflare error (try {n+1}/3): {str(e)[:80]}")
    for kn, key in enumerate(NVIDIA_KEYS, 1):
        if f"nv{kn}" in SKIP: continue
        for attempt in range(2):   # one quick retry for timeouts / busy server
          try:
            body = {"prompt": full, "width": IMG_W, "height": IMG_H, "steps": 4}   # NVIDIA does not accept "seed"
            r = requests.post("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell",
                              headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
                              json=body, timeout=60)
            if r.status_code in (401, 403):
                print(f"  nvidia image key {kn} refused -> not using it again ({r.text[:80]})"); SKIP.add(f"nv{kn}"); break
            if r.status_code in (400, 422):
                print("  nvidia image said:", r.text[:200]); break
            if r.status_code == 429:
                time.sleep(8)
            r.raise_for_status()
            d = r.json()
            _save_b64(d.get("artifacts", [{}])[0].get("base64") or d.get("image"), path)
            FAILS[f"nv{kn}"] = 0; return
          except Exception as e:
            FAILS[f"nv{kn}"] = FAILS.get(f"nv{kn}", 0) + 1
            print(f"  nvidia image (key {kn}) try {attempt+1}/2 failed ({str(e)[:60]})")
            if FAILS[f"nv{kn}"] >= 6:
                print(f"  nvidia key {kn} keeps failing -> skipping it for this video"); SKIP.add(f"nv{kn}"); break
            time.sleep(3)
    if 'pl' not in SKIP:
        try:
            time.sleep(6)
            url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(full)
            r = requests.get(url, params={"width": IMG_W, "height": IMG_H, "nologo": "true", "seed": SEED}, timeout=60)
            r.raise_for_status()
            path.write_bytes(r.content); Image.open(path).verify(); FAILS["pl"] = 0; return
        except Exception as e:
            FAILS["pl"] = FAILS.get("pl", 0) + 1
            print(f"  pollinations failed ({str(e)[:50]})")
            if FAILS["pl"] >= 3:
                print("  pollinations keeps failing -> skipping it for this video"); SKIP.add("pl")
    print(f"  image {idx}: using colour placeholder")
    placeholder(path, idx)

# ---------- 3. VOICE (edge-tts, free) ----------
async def _tts(text, out, voice=None):
    import edge_tts
    voice = voice or VOICES[(LANG, VOICE_GENDER)]
    try:
        com = edge_tts.Communicate(text, voice, rate=VOICE_RATE, boundary="WordBoundary")
    except TypeError:   # older edge-tts gives word timings by default
        com = edge_tts.Communicate(text, voice, rate=VOICE_RATE)
    words = []
    with open(out, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                st = ch["offset"] / 1e7
                words.append((st, st + ch["duration"] / 1e7, ch["text"]))
    return words

PARLER = {}   # loaded once, only when the AI voice is chosen

def _parler_load():
    if not PARLER:
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
        dev = "cuda:0" if torch.cuda.is_available() else "cpu"
        if dev == "cpu":
            torch.set_num_threads(os.cpu_count() or 4)
        print(f"loading Indic Parler-TTS on {dev} (first time downloads ~3.5 GB)...")
        m = ParlerTTSForConditionalGeneration.from_pretrained("ai4bharat/indic-parler-tts").to(dev)
        PARLER.update(model=m, dev=dev, torch=torch,
                      tok=AutoTokenizer.from_pretrained("ai4bharat/indic-parler-tts"),
                      dtok=AutoTokenizer.from_pretrained(m.config.text_encoder._name_or_path))
    return PARLER

def _parler_tts(text, out):
    P = _parler_load()
    calm = (SERIES or {}).get("mood") == "calm"
    who = "Rohit" if VOICE_GENDER == "m" else "Divya"
    tone = ("a soft, calm and gentle tone at a slow pace, like a parent at bedtime" if calm else
            "a happy, warm and expressive tone at a moderate pace, like telling a story to small children")
    desc = f"{who} speaks in {tone}. Very clear audio with no background noise."
    d = P["dtok"](desc, return_tensors="pt").to(P["dev"])
    t = P["tok"](text, return_tensors="pt").to(P["dev"])
    with P["torch"].no_grad():
        g = P["model"].generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                prompt_input_ids=t.input_ids, prompt_attention_mask=t.attention_mask)
    pcm = g.cpu().numpy().squeeze()
    wav = Path(str(out) + ".wav")
    write_wav_rate(wav, pcm, P["model"].config.sampling_rate)
    run(["ffmpeg", "-y", "-i", str(wav), "-ar", str(SR), "-b:a", "192k", str(out)])

def write_wav_rate(path, mono, rate):
    pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes(pcm.tobytes())

def make_voice(text, out):
    # returns [(start_sec, end_sec, word), ...] for word-by-word captions (empty list = fall back to old captions)
    global VOICE_ENGINE
    if VOICE_ENGINE == "parler":
        try:
            t0 = time.time()
            _parler_tts(text, out)
            print(f"  AI voice made in {time.time() - t0:.0f} s")
            return []   # Parler gives no word timings -> captions in timed groups of 4 words
        except Exception as e:
            print("  AI voice failed -> using the normal voice for the rest of this video:", str(e)[:200])
            VOICE_ENGINE = "edge"
    # Microsoft's free voice sometimes sends no audio (busy server, or a symbol/emoji it cannot read):
    # retry with waits, then with the text cleaned, then with the other voice of the same language, then 1 s of silence
    clean = re.sub(r"[^\w\s\u0900-\u097F.,!?;:'\"()\-\u0964]", " ", text)
    clean = re.sub(r"\s+", " ", clean).strip() or "..."
    other = VOICES[(LANG, "m" if VOICE_GENDER == "f" else "f")]
    tries = [(text, None, 0), (text, None, 4), (clean, None, 8), (clean, None, 15), (clean, other, 5)]
    last = None
    for n, (t, v, wait) in enumerate(tries, 1):
        if wait:
            time.sleep(wait)
        try:
            with ThreadPoolExecutor() as ex:   # thread, because Colab already has a running event loop
                words = ex.submit(asyncio.run, _tts(t, out, v)).result()
            if Path(out).exists() and Path(out).stat().st_size > 1000:
                if n > 1:
                    print(f"  voice worked on try {n}" + (" (other voice)" if v else ""))
                return words
            raise RuntimeError("empty audio file")
        except Exception as e:
            last = e
            print(f"  voice try {n}/{len(tries)} failed: {str(e)[:100]}")
    print("  voice failed 5 times -> 1 second of silence for this scene so the video still finishes:", str(last)[:100])
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", "1", "-b:a", "64k", str(out)])
    return []

def audio_len(p):
    return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]).strip())

# ---------- 4. SCENE LAYERS (background, moving picture, timed captions) ----------
HINDI_FONT_URL = ("https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts/"
                  "NotoSansDevanagari/hinted/ttf/NotoSansDevanagari-Bold.ttf")

def ensure_hindi_font():
    # Hindi needs a Devanagari font, otherwise captions show empty boxes. Download it once if the system has none.
    if any(Path(fp).exists() and "Devanagari" in fp for fp in FONTS):
        return
    dst = OUT / "fonts" / "NotoSansDevanagari-Bold.ttf"
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = requests.get(HINDI_FONT_URL, timeout=60)
        r.raise_for_status()
        dst.write_bytes(r.content)
        ImageFont.truetype(str(dst), 20)
        print("downloaded Hindi font")
    except Exception as e:
        print("could not get Hindi font, Hindi captions may show boxes:", str(e)[:80])

def get_font(size, text=""):
    # Hindi text -> Devanagari font; English text -> DejaVu/Liberation (the Hindi font has no English letters)
    try:
        engine = ImageFont.Layout.RAQM   # joins Hindi letters (matras) correctly
    except Exception:
        engine = None
    hindi = any("\u0900" <= ch <= "\u097f" for ch in text)
    order = [fp for fp in FONTS if ("Devanagari" in fp) == hindi] + [fp for fp in FONTS if ("Devanagari" in fp) != hindi]
    for fp in order:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size, layout_engine=engine)
            except Exception:
                return ImageFont.truetype(fp, size)
    return ImageFont.load_default()

def split_chunks(text, n=4):
    words = text.split()
    return [" ".join(words[i:i+n]) for i in range(0, len(words), n)] or [text]

def caption_png(text, y_start, dst):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = get_font(78, text)
    lines = textwrap.wrap(text, width=17)[:2]
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=font)
        d.text(((W - tw) / 2, y_start + i * 100), ln, font=font, fill=(255, 224, 40, 255),
               stroke_width=9, stroke_fill=(0, 0, 0, 255))
    layer.save(dst)

def word_caption_png(words, hi, y_start, dst):
    # one group of words, the word being spoken is yellow and bigger feel, others white
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = get_font(82, " ".join(words))
    space = d.textlength(" ", font=font)
    lines, cur, cur_w = [], [], 0.0
    for i, w in enumerate(words):
        ww = d.textlength(w, font=get_font(82, w))
        if cur and cur_w + space + ww > W - 120:
            lines.append(cur); cur, cur_w = [], 0.0
        cur_w += (space if cur else 0) + ww; cur.append((i, w, ww))
    if cur: lines.append(cur)
    for li, ln in enumerate(lines[:2]):
        total = sum(x[2] for x in ln) + space * (len(ln) - 1)
        x = (W - total) / 2
        for i, w, ww in ln:
            col = (255, 224, 40, 255) if i == hi else (255, 255, 255, 255)
            d.text((x, y_start + li * 108), w, font=get_font(82, w), fill=col, stroke_width=9, stroke_fill=(0, 0, 0, 255))
            x += ww + space
    layer.save(dst)

def overlay_png(text, dst):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    big = get_font(230 if len(text) <= 3 else 130, text)
    bw = d.textlength(text, font=big)
    d.text(((W - bw) / 2, 110 if not LONG else 40), text, font=big, fill=(255, 224, 40, 255), stroke_width=14, stroke_fill=(0, 0, 0, 255))
    layer.save(dst)

def prepare_scene(raw, idx, text, voice_dur, words=None, overlay=""):
    img = Image.open(raw).convert("RGB")
    fx = 0
    if LONG:     # 16:9 frame: wide picture fills it; square picture centred with a blurred copy at the sides
        s = max(W / img.width, H / img.height)
        bg = img.resize((int(img.width * s), int(img.height * s)))
        l, t = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((l, t, l + W, t + H))
        if img.width / img.height > 1.3:
            fg = bg; bg = Image.new("RGB", (W, H), (0, 0, 0))
        else:
            bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(45))).enhance(0.65)
            fg = img.resize((H, H)); fx = (W - H) // 2
        fy = 0; text_y = H - 250
    elif (img.width / img.height) > 0.8:   # whole picture visible, blurred copy fills the rest of the tall frame
        s = max(W / img.width, H / img.height)
        bg = img.resize((int(img.width * s), int(img.height * s)))
        l, t = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(45))
        bg = ImageEnhance.Brightness(bg).enhance(0.65)
        fg = img.resize((W, W)); fy = 300; text_y = 300 + W + 70
    else:        # tall picture: fill the frame
        s = max(W / img.width, H / img.height)
        fg = img.resize((int(img.width * s), int(img.height * s)))
        l, t = (fg.width - W) // 2, (fg.height - H) // 2
        fg = fg.crop((l, t, l + W, t + H)); bg = Image.new("RGB", (W, H), (0, 0, 0)); fy = 0; text_y = 1420
    bg_p, fg_p = OUT / f"s{idx}_bg.png", OUT / f"s{idx}_fg.png"
    bg.save(bg_p); fg.save(fg_p)
    caps = []
    if overlay:   # big letter for the whole scene (alphabet series)
        op = OUT / f"s{idx}_ov.png"; overlay_png(overlay, op)
        caps.append((op, 0, 9999))
    if words:   # word-by-word captions: groups of 3 words, the spoken word highlighted
        for g in range(0, len(words), 3):
            grp = words[g:g + 3]
            for k, (st, en, w) in enumerate(grp):
                nxt = words[g + k + 1][0] if g + k + 1 < len(words) else max(en, voice_dur)
                cp = OUT / f"s{idx}_w{g + k}.png"
                word_caption_png([x[2] for x in grp], k, text_y, cp)
                caps.append((cp, TRANS + st, TRANS + nxt))
        return dict(bg=bg_p, fg=fg_p, fw=fg.width, fh=fg.height, fx=fx, fy=fy, caps=caps)
    chunks = split_chunks(text)
    total_chars = sum(len(c) for c in chunks)
    t0 = TRANS
    for j, c in enumerate(chunks):
        span = voice_dur * len(c) / total_chars
        cp = OUT / f"s{idx}_cap{j}.png"
        caption_png(c, text_y, cp)
        caps.append((cp, t0, t0 + span)); t0 += span
    return dict(bg=bg_p, fg=fg_p, fw=fg.width, fh=fg.height, fx=fx, fy=fy, caps=caps)

MOTIONS = [  # gentle camera moves (small zoom so characters near the edges are never cut off)
    "z='1+0.10*on/{F}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2'",          # slow zoom in
    "z='1.08':x='(iw-iw/zoom)*on/{F}':y='(ih-ih/zoom)/2'",              # pan right
    "z='1.10-0.10*on/{F}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2'",       # slow zoom out
    "z='1.08':x='(iw-iw/zoom)*(1-on/{F})':y='(ih-ih/zoom)/2'",          # pan left
    "z='1+0.09*on/{F}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*0.25'",       # zoom toward top
]

def scene_clip(sc, audio, out, idx, extra=0.0):
    # picture only (the voice is placed later on one exact timeline, so it can never drift from the pictures)
    al = audio_len(audio)
    F = int(math.ceil((TRANS + al + extra + TRANS) * FPS))   # voice (+ sound effect) starts after the transition and ends before the next one
    dur = F / FPS                                    # whole frames only -> exact timing
    k = 2 if sc["fw"] == W and sc["fh"] == W else 1.5
    motion = MOTIONS[idx % len(MOTIONS)].replace("{F}", str(F))
    inputs = ["-loop", "1", "-framerate", str(FPS), "-i", str(sc["bg"]),
              "-loop", "1", "-framerate", str(FPS), "-i", str(sc["fg"])]
    for cp, _, _ in sc["caps"]:
        inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str(cp)]
    fg_chain = (f"[1:v]scale={int(sc['fw']*k)}:{int(sc['fh']*k)},"
                f"zoompan={motion}:d={F}:s={sc['fw']}x{sc['fh']}:fps={FPS}[fg];"
                f"[0:v][fg]overlay={sc.get('fx', 0)}:{sc['fy']}:shortest=1[b0];")
    chain, prev = "", "b0"
    for j, (_, t0, t1) in enumerate(sc["caps"]):
        chain += f"[{prev}][{2+j}:v]overlay=0:0:enable='between(t,{t0:.2f},{t1:.2f})'[b{j+1}];"
        prev = f"b{j+1}"
    fc = fg_chain + chain + f"[{prev}]setsar=1,format=yuv420p[v]"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-frames:v", str(F),
         "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(out)])
    return dur

# ---------- 5. CINEMATIC JOIN: transitions + colour grade + vignette + film grain + © watermark ----------
def watermark_png(dst):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    text = f"© {CHANNEL_NAME}"
    font = get_font(44, text)
    tw = d.textlength(text, font=font)
    d.text((W - tw - 40, 60), text, font=font, fill=(255, 255, 255, 190), stroke_width=3, stroke_fill=(0, 0, 0, 140))
    if OVERLAY_TEXT:   # big letter / colour name at the top, drawn by the code so it is always spelled right
        big = get_font(170 if len(OVERLAY_TEXT) <= 3 else 120, OVERLAY_TEXT)
        bw = d.textlength(OVERLAY_TEXT, font=big)
        d.text(((W - bw) / 2, 140), OVERLAY_TEXT, font=big, fill=(255, 224, 40, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    layer.save(dst)

def join_clips(clips, durs, out):
    n = len(clips)
    names = ["fade", "smoothleft", "fade", "smoothright"]
    inputs = []
    for c in clips: inputs += ["-i", str(c)]
    fc, vprev, starts, acc = "", "0:v", [0.0], 0.0   # starts = when each scene begins in the joined video
    for i in range(1, n):
        acc += durs[i-1]
        off = acc - i * TRANS
        starts.append(off)
        tr = names[(i-1) % len(names)]
        fc += f"[{vprev}][{i}:v]xfade=transition={tr}:duration={TRANS}:offset={off:.4f}[xv{i}];"
        vprev = f"xv{i}"
    grade = "eq=contrast=1.07:saturation=1.12,vignette=PI/4.5,noise=alls=3:allf=t"
    wm = OUT / "watermark.png"; watermark_png(wm)
    inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str(wm)]
    fc += f"[{vprev}]{grade}[g];[g][{n}:v]overlay=0:0:shortest=1,format=yuv420p[vout]"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[vout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "6M", "-bufsize", "12M", str(out)])
    return starts, sum(durs) - (n - 1) * TRANS

def join_many(clips, durs, out, size=10):
    # long videos: join 10 scenes at a time (keeps ffmpeg memory low), then glue the parts together
    if len(clips) <= size + 2:
        return join_clips(clips, durs, out)
    parts, total, starts = [], 0.0, []
    for i in range(0, len(clips), size):
        pp = OUT / f"part{i // size}.mp4"
        st, t = join_clips(clips[i:i + size], durs[i:i + size], pp)
        starts += [total + x for x in st]
        parts.append(pp); total += t
        print(f"  joined part {i // size + 1}/{(len(clips) + size - 1) // size}")
    lst = OUT / "parts.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return starts, total

# ---------- 5b. REAL SOUND EFFECTS (Freesound, Creative Commons 0 only = free to use, no credit needed) ----------
SFX_CACHE = {}

def get_sfx(query):
    # returns (path, seconds) of a short real sound, or (None, 0)
    q = (query or "").strip()
    if not q or not FREESOUND_KEY: return None, 0
    if q in SFX_CACHE: return SFX_CACHE[q]
    res = (None, 0)
    params = {"query": q, "token": FREESOUND_KEY, "sort": "rating_desc", "page_size": 8,
              "filter": 'license:"Creative Commons 0" duration:[0.6 TO 6]', "fields": "id,name,previews,license,duration"}
    for url in ("https://freesound.org/apiv2/search/text/", "https://freesound.org/apiv2/search/"):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.status_code != 200: continue
            for hit in r.json().get("results", []):
                prev = (hit.get("previews") or {}).get("preview-hq-mp3")
                if not prev: continue
                dst = OUT / f"sfx_{hit['id']}.mp3"
                a = requests.get(prev, timeout=60)
                if a.status_code != 200 or len(a.content) < 2000: continue
                dst.write_bytes(a.content)
                res = (dst, min(audio_len(dst), 6.0))
                print(f"  sound effect: {q} -> {hit.get('name', '')[:40]}")
                break
            if res[0]: break
        except Exception as e:
            print(f"  sound effect {q} failed ({str(e)[:60]})")
    SFX_CACHE[q] = res
    return res

# ---------- 6. BACKGROUND MUSIC (soft royalty-free tracks, auto-lowered under the voice) ----------
# Tracks by Kevin MacLeod (incompetech.com), free under CC BY 4.0 -> put the credit line (saved in out/music_credit.txt) in your video description.
MUSIC_BASES = ["https://incompetech.com/music/royalty-free/mp3-royaltyfree/",
               "https://aux.incompetech.com/music/royalty-free/mp3-royaltyfree/"]
SOFT = ["Wallpaper.mp3", "Dreamer.mp3", "Carefree.mp3", "Local Forecast - Elevator.mp3"]
MUSIC = {   # soft music for every mood; first track that downloads is used
    "playful":  ["Carefree.mp3"] + SOFT,
    "calm":     SOFT,
    "dramatic": ["Dreamer.mp3"] + SOFT,
}
MUSIC_VOL = 0.18      # music level when nobody speaks (0.12 softer, 0.25 louder)

def get_music(mood):
    own = Path("music.mp3")      # if you upload your own music.mp3 to Colab, it is used instead
    if own.exists():
        print("using your music.mp3")
        return own, None
    for name in MUSIC.get(mood, MUSIC["playful"]):
        dst = OUT / ("track_" + name.replace(" ", "_"))
        for b in MUSIC_BASES:
            try:
                r = requests.get(b + urllib.parse.quote(name), timeout=60, headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code != 200 or len(r.content) < 100000:
                    continue
                dst.write_bytes(r.content)
                audio_len(dst)   # check it is real audio
                title = name[:-4]
                credit = (f'"{title}" Kevin MacLeod (incompetech.com)\n'
                          "Licensed under Creative Commons: By Attribution 4.0 License\n"
                          "http://creativecommons.org/licenses/by/4.0/")
                (OUT / "music_credit.txt").write_text(credit, encoding="utf-8")
                print(f"using music: {title}")
                return dst, credit
            except Exception as e:
                print(f"  music {name} failed ({str(e)[:60]})")
    return None, None


def write_wav(path, mono):
    pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
    st = np.repeat(pcm[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes(st.tobytes())

def voice_track(voices, starts, total, dst):
    # every scene's voice is placed at an exact time: scene start + TRANS (same clock the captions use)
    track = np.zeros(int((total + 8) * SR), dtype=np.float32)
    def load(path, k):
        tmp = OUT / f"v{k}.wav"
        run(["ffmpeg", "-y", "-i", str(path), "-ac", "1", "-ar", str(SR), str(tmp)])
        with wave.open(str(tmp), "rb") as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32767
    for k, ((mp3, sfx), st) in enumerate(zip(voices, starts)):
        pcm = load(mp3, k)
        a = int(round((st + TRANS) * SR)); b = min(len(track), a + len(pcm))
        track[a:b] += pcm[: b - a]
        if sfx:   # real sound effect, right after this scene's narration
            fx = load(sfx, f"fx{k}")[: int(6 * SR)]
            fx = fx / (np.max(np.abs(fx)) + 1e-9) * 0.8
            a2 = b + int(0.15 * SR); b2 = min(len(track), a2 + len(fx))
            if b2 > a2: track[a2:b2] += fx[: b2 - a2]
    track = track[: int(total * SR)]
    write_wav(dst, track / max(1.0, float(np.max(np.abs(track)))))

def add_sound(video, voice_wav, total, offsets, mood, final):
    music_wav = OUT / "music.wav"
    track, credit = get_music(mood)
    if track:   # loop to video length, soft fade in and fade out
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(track), "-t", f"{total:.2f}",
             "-af", f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0, total - 2.5):.2f}:d=2.5",
             "-ar", str(SR), "-ac", "2", str(music_wav)])
    else:
        print("no music could be downloaded, video will have voice + effects only")
        write_wav(music_wav, np.zeros(int(total * SR)))
    base = ("[1:a]aformat=sample_rates=44100:channel_layouts=stereo,asplit=2[v1][v2];"
            f"[2:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={MUSIC_VOL}[m];"
            "[m][v2]sidechaincompress=threshold=0.02:ratio=12:attack=10:release=600[md];"   # music dips while the voice speaks
            "[v1][md]amix=inputs=2:duration=first:dropout_transition=0{NORM}[a]")
    last = None
    for norm, boost in ((":normalize=0", ""), ("", ",volume=2.2")):
        try:
            fc = base.replace("{NORM}", norm).replace("[a]", f"{boost}[a]") if boost else base.replace("{NORM}", norm)
            run(["ffmpeg", "-y", "-i", str(video), "-i", str(voice_wav), "-i", str(music_wav),
                 "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final)])
            if credit:
                print("\nPUT THIS IN YOUR VIDEO DESCRIPTION (music credit):\n" + credit + "\n")
            return
        except RuntimeError as e:
            last = e
    raise last


# ---------- 6b. ANIMATED ALPHABET SHORTS (Manim: teacher "Didi", 3D pictures, writing pencil, sound effects) ----------
# abc / swar / vyanjan Shorts are drawn as a real animation instead of AI pictures (kids_scene.py in the repo).
# Pictures: Google Noto 3D emoji (Apache 2.0, free). Words without a 3D picture use an AI picture in a white frame.
EMOJI_URL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/3D/png/512/emoji_u{}.png"
EMOJI = {   # word -> 3D picture code ("" = AI picture)
    "Apple": "1f34e", "Ball": "26bd", "Cat": "1f431", "Dog": "1f436", "Elephant": "1f418", "Fish": "1f41f", "Goat": "1f410",
    "Hat": "1f452", "Ice cream": "1f366", "Jug": "", "Kite": "1fa81", "Lion": "1f981", "Mango": "1f96d", "Nest": "1faba",
    "Orange": "1f34a", "Parrot": "1f99c", "Queen": "1f478", "Rabbit": "1f407", "Sun": "1f31e", "Tiger": "1f405",
    "Umbrella": "2602", "Van": "1f690", "Watch": "231a", "Xylophone": "", "Yak": "", "Zebra": "1f993",
    "अनार": "", "आम": "1f96d", "इमली": "", "ईख": "", "उल्लू": "1f989", "ऊन": "1f9f6", "ऋषि": "", "एड़ी": "1f9b6",
    "ऐनक": "1f453", "ओखली": "", "औरत": "1f469", "अंगूर": "1f347",
    "कबूतर": "1f54a", "खरगोश": "1f407", "गमला": "1fab4", "घड़ी": "1f570", "चम्मच": "1f944", "छतरी": "2602", "जहाज़": "1f6a2",
    "झंडा": "1f1ee_1f1f3", "टमाटर": "1f345", "ठेला": "", "डमरू": "", "ढोलक": "1fa98", "तरबूज़": "1f349", "थरमस": "",
    "दरवाज़ा": "1f6aa", "धनुष": "", "नल": "1f6b0", "पतंग": "1fa81", "फल": "", "बतख़": "1f986", "भालू": "1f43b",
    "मछली": "1f41f", "योग": "1f9d8", "रथ": "", "लट्टू": "", "वन": "1f333", "शेर": "1f981", "षट्कोण": "", "सेब": "1f34e",
    "हाथी": "1f418", "क्षत्रिय": "1f934", "त्रिकोण": "1f53a", "ज्ञानी": "1f9d3",
}
ACTS = {   # small action for the picture
    "walk": ["Cat", "Dog", "Goat", "Lion", "Rabbit", "Tiger", "Zebra", "खरगोश", "भालू", "शेर"],
    "fly": ["Parrot", "Kite", "उल्लू", "कबूतर", "पतंग"],
    "swim": ["Fish", "मछली", "बतख़", "जहाज़"],
    "fall": ["Apple", "Mango", "Orange", "आम", "सेब"],
    "bounce": ["Ball"],
    "stomp": ["Elephant", "हाथी"],
}
ANIM_EXTRA = ["2b50", "270f", "1f31e", "2601", "1f33c", "1f337", "1f98b", "1f333", "1f30a", "1f4a6", "1f388", "1f308"]   # scene decoration
HERE = Path(__file__).resolve().parent

def use_animation():
    return bool(SERIES and SERIES.get("alpha") and not LONG and os.environ.get("KIDS_ANIM", "yes").lower() != "no"
                and (HERE / "kids_scene.py").exists())

def get_emoji(code, dst_dir):
    dst = dst_dir / f"emoji_u{code}.png"
    if dst.exists(): return True
    for _ in range(3):
        try:
            r = requests.get(EMOJI_URL.format(code), timeout=60)
            if r.status_code == 200 and len(r.content) > 2000:
                dst.write_bytes(r.content); return True
        except Exception:
            time.sleep(3)
    return False

def make_sfx(d):
    # small sound effects made by the code (no copyright): pop, boing, ding, whoosh, thud, sparkle
    def save(n, a):
        a = a / (np.max(np.abs(a)) + 1e-9) * 0.7
        write_wav_rate(d / f"sfx_{n}.wav", a, SR)
    rng = np.random.default_rng(1)
    t = np.arange(int(0.18 * SR)) / SR; save("pop", np.sin(2 * np.pi * (900 - 3000 * t) * t) * np.exp(-t / 0.04))
    t = np.arange(int(0.45 * SR)) / SR; save("boing", np.sin(2 * np.pi * (180 + 120 * np.sin(2 * np.pi * 9 * t)) * t) * np.exp(-t / 0.15))
    t = np.arange(int(0.8 * SR)) / SR; save("ding", (np.sin(2 * np.pi * 1568 * t) + 0.5 * np.sin(2 * np.pi * 2093 * t)) * np.exp(-t / 0.25))
    t = np.arange(int(0.6 * SR)) / SR; save("whoosh", rng.standard_normal(len(t)) * np.sin(np.pi * t / 0.6) ** 2 * 0.5)
    t = np.arange(int(0.5 * SR)) / SR; save("thud", np.sin(2 * np.pi * (70 - 40 * t) * t) * np.exp(-t / 0.12))
    t = np.arange(int(1.0 * SR)) / SR
    save("sparkle", sum(np.sin(2 * np.pi * f * t) * np.exp(-((t - dl) % 1) / 0.08) * (t > dl) for f, dl in [(2093, 0), (2637, .12), (3136, .24), (4186, .36)]))

def build_animated(script):
    rows, hi = alpha_letters(), LANG == "hi"
    work = (OUT / "anim").resolve(); (work / "em").mkdir(parents=True, exist_ok=True)
    make_sfx(work)
    for c in ANIM_EXTRA:
        get_emoji(c, work / "em")
    items = []
    for n, (L, word, pic) in enumerate(rows):
        it = {"big": L if hi else f"{L}{L.lower()}", "word": word}
        if word:
            code = EMOJI.get(word, "")
            if code and get_emoji(code, work / "em"):
                it["emoji"] = code
            else:   # no 3D picture -> AI picture (Cloudflare / NVIDIA / Pollinations, as before)
                raw = work / f"pic{n}.png"
                make_image(f"{pic}, single object centered, plain white background", raw, n)
                it["image"] = str(raw)
            it["act"] = next((k for k, v in ACTS.items() if word in v), "pop")
        items.append(it)
    first, last = rows[0][0], rows[-1][0]
    spec = {"channel": CHANNEL_NAME, "emoji_dir": str(work / "em"), "sfx_dir": str(work),
            "title_big": f"{first} - {last}", "title_small": "चलो सीखें!" if hi else "Let's learn!",
            "end_text": "शाबाश!" if hi else "Well done!", "items": items}
    # voices: the same narration lines as before (intro, one per letter, recap) -> Edge voice
    voice = {}
    keys = ["intro"] + [f"i{n}" for n in range(len(rows))] + ["outro"]
    for k, sc in zip(keys, script["scenes"]):
        mp3 = work / f"v_{k}.mp3"
        make_voice(sc["narration"], mp3)
        voice[k] = {"file": str(mp3), "dur": audio_len(mp3)}
    (work / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    (work / "voice.json").write_text(json.dumps(voice, ensure_ascii=False), encoding="utf-8")
    print("drawing the animation (Manim)...")
    p = subprocess.run(["manim", "-qh", "--disable_caching", "--media_dir", str(work / "media"), "-o", "anim.mp4",
                        str(HERE / "kids_scene.py"), "Kids"], cwd=str(work), capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("Manim failed:\n" + p.stderr[-3000:])
    anim = next((work / "media").rglob("anim.mp4"))
    # soft music under the voice (same music list as the other videos)
    final = OUT / "final.mp4"
    track, credit = get_music("playful")
    if track:
        run(["ffmpeg", "-y", "-i", str(anim), "-stream_loop", "-1", "-i", str(track), "-filter_complex",
             f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={MUSIC_VOL * 0.8}[m];"
             "[0:a]aformat=sample_rates=44100:channel_layouts=stereo,asplit=2[v1][v2];"
             "[m][v2]sidechaincompress=threshold=0.02:ratio=10:attack=10:release=600[md];"
             "[v1][md]amix=inputs=2:duration=first:normalize=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(final)])
    else:
        run(["ffmpeg", "-y", "-i", str(anim), "-c", "copy", str(final)])
    return final

# ===== RUN =====
def build_video(script):
    if SERIES and SERIES.get("character"):
        script["character"] = SERIES["character"]   # same mascot in every picture of the series
    mood = (SERIES or {}).get("mood") or script.get("mood", "playful")
    if mood not in MUSIC: mood = "playful"
    clips, durs, voices = [], [], []
    for i, sc in enumerate(script["scenes"]):
        print(f"scene {i+1}/{len(script['scenes'])}: picture, voice, camera move")
        raw, mp3, clip = OUT / f"s{i}_raw.png", OUT / f"s{i}.mp3", OUT / f"s{i}.mp4"
        ch = str(script.get("character", "") or "").strip()
        make_image(f"{ch}. {sc['image_prompt']}" if ch else sc["image_prompt"], raw, i)
        words = make_voice(sc["narration"], mp3)
        layers = prepare_scene(raw, i, sc["narration"], audio_len(mp3), words, sc.get("overlay", ""))
        sfx, sfx_len = get_sfx(sc.get("sfx", ""))
        durs.append(scene_clip(layers, mp3, clip, i, extra=(sfx_len + 0.4) if sfx else 0.0)); clips.append(clip); voices.append((mp3, sfx))
    print("joining scenes with transitions + cinematic look...")
    joined = OUT / "joined.mp4"
    starts, total = join_many(clips, durs, joined)
    print(f"adding voice (exact timing) and music ({mood})...")
    voice_wav = OUT / "voice.wav"
    voice_track(voices, starts, total, voice_wav)
    add_sound(joined, voice_wav, total, starts, mood, OUT / "final.mp4")
    return OUT / "final.mp4"

# ---------- 7. YOUTUBE UPLOAD (free YouTube Data API; needs YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN secrets) ----------
def upload_youtube(video, title, description, privacy):
    cid, csec, rtok = (os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and csec and rtok):
        print("YouTube secrets missing -> skipping YouTube upload"); return None
    tok = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": cid, "client_secret": csec, "refresh_token": rtok, "grant_type": "refresh_token"})
    tok.raise_for_status()
    access = tok.json()["access_token"]
    tags = ["kids", "learning", "kids videos", CHANNEL_NAME] + (["hindi kahani", "bachon ki kahani"] if LANG == "hi" else ["kids learning", "preschool"])
    if SERIES: tags.append(SERIES["name"])
    if not LONG: tags.append("shorts")
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "categoryId": "27", "tags": tags},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": True}}   # kids channel: marked "made for kids" as YouTube requires
    size = Path(video).stat().st_size
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                      headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(meta), timeout=60)
    r.raise_for_status()
    with open(video, "rb") as f:
        up = requests.put(r.headers["Location"], data=f, timeout=900,
                          headers={"Authorization": f"Bearer {access}", "Content-Type": "video/mp4"})
    up.raise_for_status()
    vid = up.json()["id"]
    print(f"uploaded to YouTube ({privacy}): https://youtube.com/shorts/{vid}")
    return vid

ensure_hindi_font()
if SERIES:
    setup_series()
if not TOPIC and LONG:
    TOPIC = f"any original {STORY_GENRE} story idea of your choice"
if not TOPIC:
    print("0/3 no topic given -> picking one automatically...")
    TOPIC = auto_topic()
    print("auto topic:", TOPIC)
print("1/3 writing script...")
script = write_script()
(OUT / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
print("2/3 building scenes...")
if use_animation():
    try:
        final = build_animated(script)
    except Exception as e:   # animation failed -> make the video the old way, so the day is never missed
        print("animation failed, making the picture video instead:", str(e)[:800])
        final = build_video(script)
else:
    final = build_video(script)
print("3/3 DONE ->", final)

# title + description for the GitHub release (your site) and YouTube
_title = (script.get("title") or TOPIC).strip()
if SERIES:   # "F for Fish | ABC with Golu #6" - the episode number is how the next run finds its place
    _title = f"{clean_title(_title)[:55]} | {SERIES['name']} #{EP}"
_credit = (OUT / "music_credit.txt").read_text(encoding="utf-8") if (OUT / "music_credit.txt").exists() else ""
_desc = "\n".join(s["narration"] for s in script["scenes"]) + ("\n\nMusic:\n" + _credit if _credit else "") + ("" if LONG else "\n\n#shorts")
(OUT / "title.txt").write_text(_title, encoding="utf-8")
(OUT / "release_notes.txt").write_text(f"Topic: {TOPIC}\nLanguage: {LANG} | Voice: {VOICE_GENDER} | Style: {IMAGE_STYLE}\n\n{_desc}", encoding="utf-8")
if os.environ.get("YT_UPLOAD", "").lower() in ("yes", "true", "1"):
    try:
        upload_youtube(final, _title if LONG else f"{_title} #shorts", _desc, os.environ.get("YT_PRIVACY", "private") or "private")
    except Exception as e:
        print("YouTube upload failed (video is still saved):", str(e)[:300])

try:   # in Colab: show and download; on GitHub: the workflow uploads out/final.mp4 for you
    from IPython.display import Video, display
    from google.colab import files
    display(Video(str(final), embed=True, width=300))
    files.download(str(final))
except Exception:
    pass
