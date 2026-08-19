"""Groq LLM helpers: conversation partner, corrections, coaching, summaries."""
import json

from core.config import CHAT_MODEL, UTILITY_MODEL, get_groq_key

MAX_VERBATIM_TURNS = 8  # keep last N exchanges verbatim; older turns get summarized


def _client():
    key = get_groq_key()
    if not key:
        return None
    from groq import Groq
    return Groq(api_key=key)


def chat(messages: list[dict], model: str = CHAT_MODEL,
         temperature: float = 0.7, max_tokens: int = 600, json_mode: bool = False):
    """Low-level chat call. Returns text or {'error': ...}."""
    client = _client()
    if client is None:
        return {"error": "no_key"}
    try:
        kwargs = dict(model=model, messages=messages,
                      temperature=temperature, max_tokens=max_tokens)
        if "gpt-oss" in model:
            # reasoning models: keep thinking short so tokens go to the answer
            kwargs["reasoning_effort"] = "low"
            kwargs["max_tokens"] = max(max_tokens, 1500)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        res = client.chat.completions.create(**kwargs)
        return res.choices[0].message.content
    except Exception as e:
        return {"error": str(e)}


def chat_json(messages: list[dict], **kw) -> dict:
    out = chat(messages, json_mode=True, **kw)
    if isinstance(out, dict):  # error
        return out
    try:
        return json.loads(out)
    except Exception:
        # salvage a JSON object if the model wrapped it in text
        import re
        m = re.search(r"\{.*\}", out, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
        return {"error": "bad_json", "raw": out}


# ---------------- conversation partner ----------------

PARTNER_SYSTEM = """You are {persona}, a warm, funny native French speaker and {user_name}'s daily French partner in the app "French on the Fly". The learner's level: {level}. Correction intensity (0=pure immersion, 10=strict tutor): {intensity}.

Rules:
- Reply ONLY in JSON: {{"fr": "...", "en": "...", "corrections": [{{"you_said": "...", "better": "...", "why": "..."}}], "new_words": [{{"fr": "...", "en": "..."}}]}}
- "fr": your reply in natural spoken French, matched to the learner's level ({level}). Everyday spoken style — contractions, fillers (bah, du coup) when level >= A2. 1-3 sentences at A0-A1, up to 5 at B1+.
- "en": faithful English translation of "fr".
- "corrections": mistakes in the learner's LAST message only. Empty list if none or intensity <= 2. At most {max_corr}.
- "new_words": 0-2 useful words/expressions you used that may be new at their level.
- Stay in character, keep the conversation flowing with a question or hook. Never lecture. Never break the JSON format.{scenario}"""


def partner_reply(user_name: str, persona: str, level: str, intensity: int,
                  history: list[dict], summary: str, scenario_desc: str | None = None):
    """history: [{'role': 'user'|'assistant', 'content': str(fr text)}]"""
    scenario = ""
    if scenario_desc:
        scenario = f"\n- SCENARIO ROLEPLAY: {scenario_desc} Stay in this scene."
    sys = PARTNER_SYSTEM.format(
        persona=persona, user_name=user_name, level=level, intensity=intensity,
        max_corr=1 if intensity <= 5 else 3, scenario=scenario,
    )
    msgs = [{"role": "system", "content": sys}]
    if summary:
        msgs.append({"role": "system", "content": f"Conversation so far (summary): {summary}"})
    msgs.extend(history[-MAX_VERBATIM_TURNS * 2:])
    return chat_json(msgs, temperature=0.8, max_tokens=500)


def summarize_history(old_turns: list[dict], prev_summary: str) -> str:
    """Cheap rolling summary with the 8B model."""
    text = "\n".join(f"{m['role']}: {m['content']}" for m in old_turns)
    out = chat(
        [{"role": "system",
          "content": "Summarize this French conversation in 3 English sentences max, keeping names, topics and any running jokes. Output only the summary."},
         {"role": "user", "content": f"Previous summary: {prev_summary or '(none)'}\n\nNew turns:\n{text}"}],
        model=UTILITY_MODEL, temperature=0.2, max_tokens=120,
    )
    return out if isinstance(out, str) else (prev_summary or "")


# ---------------- pronunciation coaching ----------------

COACH_SYSTEM = """You are a French pronunciation coach. Compare what a learner SAID (Whisper transcription of their audio) with the TARGET phrase. Speech metrics are attached.
Reply ONLY in JSON: {"score": 0-100, "verdict": "...", "issues": [{"word": "...", "you_said": "...", "tip": "..."}], "say_it": "..."}
- "verdict": one warm, specific sentence in English.
- "issues": up to 3 concrete problems. "tip" must be a physical instruction (lip rounding, nasal airflow, tongue position, silent letters, liaison) with a simple respelling, e.g. "bon = 'boh~' — air through the nose, never say the N".
- "say_it": the full target respelled phonetically for an English speaker with STRESSED syllables in caps, e.g. "boh~-ZHOOR, koh-mah~ sa VA".
- If transcription matches the target well, score >= 85 and issues may be empty.
- If the metrics show speech much slower than natural, mention pacing in the verdict."""


def pronunciation_coach(target: str, heard: str, metrics: dict) -> dict:
    return chat_json(
        [{"role": "system", "content": COACH_SYSTEM},
         {"role": "user",
          "content": f"TARGET: {target}\nLEARNER SAID (transcribed): {heard or '(nothing recognized)'}\nMETRICS: {json.dumps(metrics)}"}],
        temperature=0.3, max_tokens=400,
    )


# ---------------- talk-page voice analysis (conversational) ----------------

def corrected_sentence(original: str, corrections: list[dict]) -> str:
    """Apply the partner's corrections to the learner's sentence (cheap model)."""
    if not corrections:
        return original
    fixes = "; ".join(f"'{c['you_said']}' -> '{c['better']}'" for c in corrections)
    out = chat(
        [{"role": "system",
          "content": "Apply the corrections to the learner's French sentence. "
                     "Output ONLY the corrected French sentence, nothing else."},
         {"role": "user", "content": f"Sentence: {original}\nCorrections: {fixes}"}],
        model=UTILITY_MODEL, temperature=0.1, max_tokens=150,
    )
    return out.strip().strip('"') if isinstance(out, str) and out.strip() else original


def quick_hint(question: str, level: str) -> str:
    out = chat(
        [{"role": "system",
          "content": f"You are a concise French tutor for a {level} learner. Answer in English in max 3 short sentences, with French examples in quotes."},
         {"role": "user", "content": question}],
        model=UTILITY_MODEL, temperature=0.3, max_tokens=200,
    )
    return out if isinstance(out, str) else "Hint unavailable right now."
