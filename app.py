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

KIMI_VOICE_MAP = {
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
    "Happy", "Playful", "Curious", "Calm", "Excited",
    "Shy", "Sleepy", "Focused", "Thoughtful", "Serious",
    "Frustrated", "Sad", "Worried", "Supportive", "Confident",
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
    rate: str = "+6%"
    pitch: str = "+16Hz"


class ChatRequest(BaseModel):
    message: str
    lang: str = "hi-IN"
    section: str = "chat"
    history: List[dict] = []
    memory: Optional[dict] = None
    memory_enabled: bool = True


class ReviewRequest(BaseModel):
    mode: str = "drawing"
    notes: str = ""
    filename: str = ""
    lang: str = "hi-IN"
    memory: Optional[dict] = None
    memory_enabled: bool = True


def _project_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


async def synthesize_kimi_mp3(text: str, voice: str, rate: str = "+6%", pitch: str = "+16Hz") -> bytes:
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
        k in low for k in ["drawing", "sketch", "line art", "proportion", "proportions", "hair", "eyes", "shading", "lighting", "image"]
    ):
        if not filename and not msg:
            return {
                "reply": "Koi drawing ya image file upload kijiye—hum line art, proportions, shading aur finishing par baat karenge.",
                "mood": "Curious",
                "effect": "Question marks",
                "video": "crossLegInvite",
            }
        body = "Line art, proportions aur overall composition mein achha balance dikh raha hai—shading aur light direction par kaam aage badha sakte hain."
        if any(k in low for k in ["eye", "eyes", "aankh"]):
            body = "Eyes ke highlights, iris depth aur expression alignment kaafi achhe lag rahe hain—soft shading se aur clean look aayega."
        elif any(k in low for k in ["hair", "baal"]):
            body = "Hair strands ka flow aur movement kaafi achha ban raha hai—clean line art aur highlights se aur nikhar sakta hai."
        if ctx:
            body = f"{body} Aapke saved context ko bhi dhyan mein rakhte hain."
        return {
            "reply": f"Aapki drawing/image{file_note} ke liye: {body}",
            "mood": "Confident" if filename else "Focused",
            "effect": "Sparkles",
            "video": "glassesFocusScreen",
        }

    if section == "review" or any(
        k in low for k in ["video", "shorts", "edit", "pacing", "transition", "hook", "youtube", "title", "caption"]
    ):
        if not filename and not msg:
            return {
                "reply": "Apna video ya YouTube Shorts draft attach kijiye ya concept batayiye—pacing, hook aur presentation par ideas share karti hoon.",
                "mood": "Thoughtful",
                "effect": "Question marks",
                "video": "crossLegInvite",
            }
        body = "Shuru ka hook, pacing aur transitions ka flow kaafi achha lag raha hai—Shorts ke viewer retention ke liye isi energy ko banaye rakhiye."
        if ctx:
            body = f"{body} Saved project notes ke saath bhi yeh well-aligned hai."
        return {
            "reply": f"Aapke video/Shorts edit{file_note} ke liye: {body}",
            "mood": "Confident" if filename else "Supportive",
            "effect": "Sparkles",
            "video": "glassesFocusScreen",
        }

    if any(k in low for k in ["yaad hai", "remember", "memory", "pehle bataya"]):
        if ctx:
            return {
                "reply": f"Saved memory ke mutabik mere paas yeh jaankari hai: {ctx}. Kya hum isi ko aage badhayein?",
                "mood": "Thoughtful",
                "effect": "Sparkles",
                "video": "glassesFocusScreen",
            }
        return {
            "reply": "Is waqt saved memory mein is baare mein koi record nahi hai. Kya aap batana chahenge?",
            "mood": "Calm",
            "effect": "Question marks",
            "video": "crossLegInvite",
        }

    if any(k in low for k in ["hi", "hello", "namaste", "hey", "kaisi ho", "kaise ho"]):
        return {
            "reply": "Hey! Main Kimi hoon, apne room mein hi hoon. Aaj kya plan hai—baat karni hai, drawing review ya Shorts idea?",
            "mood": "Happy",
            "effect": "Hearts",
            "video": "chairWaveGreet",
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
        "voice_profile": "Kimi Anime Girl Voice",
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
    rate: str = Query(default="+6%"),
    pitch: str = Query(default="+16Hz"),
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
    final_rate = str(body_data.get("rate") or rate or "+6%").strip()
    final_pitch = str(body_data.get("pitch") or pitch or "+16Hz").strip()

    if not final_text:
        raise HTTPException(status_code=400, detail="Missing 'text'")

    resolved_voice = str(final_voice).strip() if final_voice else KIMI_VOICE_MAP.get(final_lang, "hi-IN-SwaraNeural")
    try:
        mp3_bytes = await synthesize_kimi_mp3(final_text, resolved_voice, final_rate, final_pitch)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Kimi TTS synthesis error: {exc}")

    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )
