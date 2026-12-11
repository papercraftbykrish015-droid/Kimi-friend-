import io
import os
from typing import List, Optional

import edge_tts
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

app = FastAPI(title="KIMI AI Companion Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

VOICE_MAP = {
    "hi-IN": "hi-IN-SwaraNeural",
    "hi": "hi-IN-SwaraNeural",
    "hinglish": "hi-IN-SwaraNeural",
    "en-IN": "en-IN-NeerjaNeural",
    "en-US": "en-US-AnaNeural",
    "en": "en-IN-NeerjaNeural",
    "ja-JP": "ja-JP-NanamiNeural",
    "ja": "ja-JP-NanamiNeural",
    "mr-IN": "mr-IN-AarohiNeural",
    "mr": "mr-IN-AarohiNeural",
}

APPROVED_MOODS = [
    "Happy",
    "Playful",
    "Curious",
    "Calm",
    "Excited",
    "Shy",
    "Sleepy",
    "Focused",
    "Thoughtful",
    "Serious",
    "Frustrated",
    "Sad",
    "Worried",
    "Supportive",
    "Confident",
]

OFFICIAL_CHARACTER_SPEC = (
    "Long shiny black hair with subtle purple highlights, heterochromia eyes (one blue eye, one pink/magenta eye), "
    "thin round glasses, black cat ears with pink inner ears, blue hair clip, cute cat-shaped earrings, "
    "maroon formal shirt with rolled-up sleeves, black tie with pink paw symbol, black trousers, "
    "black belt with silver buckle, black formal shoes, black wristband."
)


class TTSRequest(BaseModel):
    text: str
    lang: str = "hi-IN"
    voice: Optional[str] = None
    rate: str = "+2%"
    pitch: str = "+10Hz"


class ChatRequest(BaseModel):
    message: str
    lang: str = "hi-IN"
    section: str = "chat"
    history: List[dict] = []
    memory: Optional[dict] = None
    memory_enabled: bool = True


class ReviewRequest(BaseModel):
    mode: str = "drawing"  # "drawing" | "video"
    notes: str = ""
    filename: str = ""
    lang: str = "hi-IN"
    memory: Optional[dict] = None
    memory_enabled: bool = True


def _project_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


async def synthesize_mp3(text: str, voice: str, rate: str = "+2%", pitch: str = "+10Hz") -> bytes:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Text cannot be empty")
    communicate = edge_tts.Communicate(cleaned, voice=voice, rate=rate, pitch=pitch)
    buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            buf.write(chunk["data"])
    data = buf.getvalue()
    if not data:
        raise RuntimeError("No audio bytes generated")
    return data


def _memory_context_summary(memory: Optional[dict], memory_enabled: bool) -> str:
    if not memory_enabled or not isinstance(memory, dict):
        return ""
    keys = ["userProfile", "creativeProjects", "conversationContext", "mediaContext"]
    parts = []
    for k in keys:
        val = memory.get(k)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    return " | ".join(parts[:2])


def _is_confident_creative_praise(low_msg: str, section: str) -> bool:
    if section not in ("drawing", "review"):
        return False
    praise_terms = [
        "achha", "accha", "badiya", "badhiya", "mast", "zabardast", "awesome",
        "great", "nice", "clean", "sharp", "smooth", "strong", "best", "cool",
        "kya achha", "kya badiya", "highlight", "praise", "compliment", "confident",
        "improve", "improvement", "review", "check", "edit", "image", "drawing", "video"
    ]
    return any(t in low_msg for t in praise_terms)


def generate_kimi_response(
    message: str,
    section: str = "chat",
    lang: str = "hi-IN",
    filename: str = "",
    memory: Optional[dict] = None,
    memory_enabled: bool = True,
) -> dict:
    msg = (message or "").strip()
    low = msg.lower()
    ctx = _memory_context_summary(memory, memory_enabled)
    file_note = f" ({filename})" if filename else ""

    angry_triggers = [
        "gussa", "gusa", "ghussa", "bakwas", "stupid", "pagal",
        "shut up", "chup", "bura", "kharaab", "kharab", "irritating", "angry"
    ]
    if any(k in low for k in angry_triggers):
        return {
            "reply": "Aap gussa kar rahe hain... mujhe thoda sad lag raha hai. Kya hum shaanti se baat kar sakte hain?",
            "mood": "Sad",
            "effect": "None",
            "video": "crossLegInvite",
        }

    if section == "drawing" or any(
        k in low
        for k in [
            "drawing",
            "sketch",
            "line art",
            "proportion",
            "proportions",
            "hair",
            "eyes",
            "colour",
            "color",
            "shading",
            "lighting",
            "folds",
            "image",
        ]
    ):
        if not filename and not msg:
            return {
                "reply": (
                    "Abhi koi drawing ya image file attach nahi hui hai. Gallery se file upload kijiye, "
                    "phir hum line art, proportions, shading aur achhe points par baat karenge."
                ),
                "mood": "Curious",
                "effect": "Question marks",
                "video": "crossLegInvite",
            }
        prefix = f"Aapki drawing/image{file_note} ke liye: "
        if any(k in low for k in ["eye", "eyes", "aankh"]):
            body = "Eyes ke iris highlights, pupil alignment aur upper lash balance kaafi achha lag raha hai—light direction ke hisaab se soft shading bhi clean rakhiye."
        elif any(k in low for k in ["hair", "baal"]):
            body = "Long hair strands ka flow aur rhythm kaafi achha ban raha hai—clean line art aur shadow highlights se isko aur nikhariye."
        elif any(k in low for k in ["shade", "shading", "light", "lighting", "color", "colour"]):
            body = "Colour balance aur light-shadow contrast kaafi achha lag raha hai—primary light source aur clothing folds ko smooth rakhiye."
        else:
            body = "Line art, proportions aur overall composition mein kaafi achha balance dikh raha hai—aage hair strands, folds aur shading par kaam badha sakte hain."
        if ctx:
            body = f"{body} Saved project/profile context ke saath iska direction align rakhte hain."
        if _is_confident_creative_praise(low, "drawing") or filename:
            return {
                "reply": f"Is drawing/image{file_note} mein jo achha ban raha hai, us par poora confidence rakhiye—{body}",
                "mood": "Confident",
                "effect": "Sparkles",
                "video": "glassesFocusScreen",
            }
        return {
            "reply": prefix + body,
            "mood": "Focused",
            "effect": "Sparkles",
            "video": "glassesFocusScreen",
        }

    if section == "review" or any(
        k in low
        for k in [
            "video",
            "shorts",
            "edit",
            "pacing",
            "transition",
            "hook",
            "youtube",
            "title",
            "caption",
            "description",
            "music",
        ]
    ):
        if not filename and not msg:
            return {
                "reply": (
                    "Abhi koi video file upload nahi hui hai. Video file attach kijiye ya apna edit/Shorts concept "
                    "share kijiye taaki main achhe points aur next steps bata sakoon."
                ),
                "mood": "Thoughtful",
                "effect": "Question marks",
                "video": "crossLegInvite",
            }
        prefix = f"Aapke video edit{file_note} ke liye: "
        if any(k in low for k in ["hook", "pacing", "start", "shuru"]):
            body = "Shuru ke 2-3 seconds ka hook aur scene pacing kaafi achha jam raha hai—cuts aur transitions ko beat ke saath sync rakhiye."
        elif any(k in low for k in ["title", "caption", "description", "shorts", "youtube"]):
            body = "Title, caption aur presentation ka idea kaafi strong aur clear lag raha hai—viewer retention ke liye isi flow ko maintain rakhiye."
        else:
            body = "Scenes, pacing, transitions aur music sync kaafi achha feel de rahe hain—agle cut mein timing aur polish aur behtar ho sakti hai."
        if ctx:
            body = f"{body} Saved creative context ko dhyan mein rakhte hue agla step bhi decide kar sakte hain."
        if _is_confident_creative_praise(low, "review") or filename:
            return {
                "reply": f"Is video edit{file_note} mein jo achha hai, usko poore confidence ke saath highlight karti hoon—{body}",
                "mood": "Confident",
                "effect": "Sparkles",
                "video": "glassesFocusScreen",
            }
        return {
            "reply": prefix + body,
            "mood": "Supportive",
            "effect": "Sparkles",
            "video": "glassesFocusScreen",
        }

    if any(k in low for k in ["yaad hai", "pehle bataya", "continue", "aage badha", "remember"]):
        if ctx:
            return {
                "reply": f"Saved memory ke mutabik mere paas yeh jaankari hai: {ctx}. Kya hum isi ko aage badhayein?",
                "mood": "Thoughtful",
                "effect": "Sparkles",
                "video": "glassesFocusScreen",
            }
        return {
            "reply": "Is waqt saved memory mein is baare mein koi record nahi hai—aur main bina save hue kuch yaad hone ka bahana nahi banati. Kya aap share karenge?",
            "mood": "Calm",
            "effect": "Question marks",
            "video": "crossLegInvite",
        }

    if any(k in low for k in ["hi", "hello", "namaste", "hey", "kaisi ho", "kaise ho"]):
        return {
            "reply": "Hey! Main Kimi hoon, apne room mein hi hoon. Aaj kya chal raha hai—koi drawing, image, video edit ya naya idea?",
            "mood": "Happy",
            "effect": "Hearts",
            "video": "chairWaveGreet",
        }

    if any(k in low for k in ["thak", "tired", "neend", "sleep", "stress", "sad"]):
        return {
            "reply": "Lagta hai thoda rest ya calm break ka waqt hai. Aaram se relax kijiye—chahein toh routine ya break plan check kar lein?",
            "mood": "Supportive",
            "effect": "Sleepy effects",
            "video": "crossLegInvite",
        }

    return {
        "reply": f"Maine aapki baat samajh li: '{msg}'. Ismein aap aage kya karna chahte hain?",
        "mood": "Curious",
        "effect": "Sparkles",
        "video": "chairWaveGreet",
    }


@app.get("/api/health")
async def health():
    root = _project_root()
    audio_dir = os.path.join(root, "public", "audio")
    video_dir = os.path.join(root, "public", "videos")
    image_dir = os.path.join(root, "public", "images")
    return {
        "status": "ok",
        "app": "KIMI AI",
        "approved_moods": APPROVED_MOODS,
        "character_spec": OFFICIAL_CHARACTER_SPEC,
        "audio_files": sorted(os.listdir(audio_dir)) if os.path.isdir(audio_dir) else [],
        "video_files": sorted(os.listdir(video_dir)) if os.path.isdir(video_dir) else [],
        "image_files": sorted(os.listdir(image_dir)) if os.path.isdir(image_dir) else [],
    }


@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    return generate_kimi_response(
        req.message,
        section=req.section,
        lang=req.lang,
        memory=req.memory,
        memory_enabled=req.memory_enabled,
    )


@app.post("/api/review")
async def review_endpoint(req: ReviewRequest):
    return generate_kimi_response(
        req.notes,
        section=req.mode,
        lang=req.lang,
        filename=req.filename,
        memory=req.memory,
        memory_enabled=req.memory_enabled,
    )


@app.get("/api/tts")
@app.post("/api/tts")
async def tts_endpoint(
    request: Request,
    text: Optional[str] = Query(default=None),
    lang: str = Query(default="hi-IN"),
    voice: Optional[str] = Query(default=None),
    rate: str = Query(default="+2%"),
    pitch: str = Query(default="+10Hz"),
):
    body_data = {}
    if request.method == "POST":
        try:
            raw = await request.json()
            if isinstance(raw, dict):
                body_data = raw
        except Exception:
            body_data = {}

    final_text = str(body_data.get("text") or text or "").strip()
    final_lang = str(body_data.get("lang") or lang or "hi-IN").strip()
    final_voice = body_data.get("voice") or voice
    final_rate = str(body_data.get("rate") or rate or "+2%").strip()
    final_pitch = str(body_data.get("pitch") or pitch or "+10Hz").strip()

    if not final_text:
        raise HTTPException(status_code=400, detail="Missing 'text'")

    resolved_voice = str(final_voice).strip() if final_voice else VOICE_MAP.get(final_lang, "hi-IN-SwaraNeural")
    try:
        mp3_bytes = await synthesize_mp3(final_text, resolved_voice, final_rate, final_pitch)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"TTS synthesis error: {exc}")

    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )
