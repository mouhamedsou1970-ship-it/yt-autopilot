import os, json, re, time, random, requests

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

GEMINI_MODEL_CHAIN = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

TRANSIENT_CODES = {429, 500, 502, 503, 504}


def _extract_json(text: str) -> dict:
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"No JSON found in LLM output: {text[:200]}")
    return json.loads(m.group(0))


def _call_gemini_with_smart_retry(g_key: str, model_id: str, system_prompt: str, user_prompt: str) -> tuple[dict | None, str | None]:
    """يحاول استدعاء نموذج Gemini مع معالجة ذكية لازدحام السيرفر المؤقت (429/503) قبل الانتقال للنموذج التالي."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={g_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }
    last_err = ""
    for attempt in range(3):
        try:
            r = requests.post(
                url,
                headers={"User-Agent": UA, "Content-Type": "application/json"},
                json=payload,
                timeout=40,
            )
            if r.ok:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return _extract_json(txt), None
            last_err = f"{model_id}:{r.status_code}"
            if r.status_code in TRANSIENT_CODES and attempt < 2:
                delay = (1.5 * (2 ** attempt)) + random.uniform(0.2, 1.0)
                time.sleep(delay)
                continue
            break
        except (requests.Timeout, requests.ConnectionError) as e:
            last_err = f"{model_id}:net:{e}"
            if attempt < 2:
                time.sleep(1.5 + random.uniform(0.2, 0.8))
                continue
            break
        except Exception as e:
            last_err = f"{model_id}:{e}"
            break
    return None, last_err


def call_llm_json(system_prompt: str, user_prompt: str) -> tuple[dict, str]:
    """
    يستدعي نماذج Gemini بالتسلسل الذكي (3.8 -> 3.6 -> 3.5-flash-lite -> 3.1-flash-lite)
    مع التبديل عند الازدحام المؤقت، وإذا فشلت كلها ينتقل للمفاتيح الاحتياطية (Groq, OpenRouter, Cohere, Z.AI).
    """
    errors = []

    # 1. Google AI Gemini Chain
    g_key = os.getenv("GOOGLE_AI_KEY", "").strip()
    if g_key:
        for model_id in GEMINI_MODEL_CHAIN:
            res, err = _call_gemini_with_smart_retry(g_key, model_id, system_prompt, user_prompt)
            if res is not None:
                return res, f"Google_AI_{model_id}"
            if err:
                errors.append(err)

    # 2 & 3. Groq Keys (1 then 3)
    for idx, env_name in enumerate(["GROQ_KEY_1", "GROQ_KEY_3"], start=1):
        gk = os.getenv(env_name, "").strip()
        if gk:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"User-Agent": UA, "Authorization": f"Bearer {gk}", "Content-Type": "application/json"},
                    json={
                        "model": "openai/gpt-oss-120b",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.7,
                    },
                    timeout=35,
                )
                if r.ok:
                    txt = r.json()["choices"][0]["message"]["content"]
                    return _extract_json(txt), f"Groq_{idx}"
                errors.append(f"Groq_{idx}:{r.status_code}")
            except Exception as e:
                errors.append(f"Groq_{idx}:{e}")

    # 4. OpenRouter Free
    or_key = os.getenv("OPENROUTER_KEY", "").strip()
    if or_key:
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"User-Agent": UA, "Authorization": f"Bearer {or_key}", "Content-Type": "application/json"},
                json={
                    "model": "openrouter/free",
                    "messages": [
                        {"role": "system", "content": system_prompt + "\nRespond with valid JSON ONLY."},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=40,
            )
            if r.ok:
                txt = r.json()["choices"][0]["message"]["content"]
                return _extract_json(txt), "OpenRouter_Free"
            errors.append(f"OpenRouter:{r.status_code}")
        except Exception as e:
            errors.append(f"OpenRouter:{e}")

    # 5. Cohere (Aya Expanse 32B)
    co_key = os.getenv("COHERE_KEY", "").strip()
    if co_key:
        try:
            r = requests.post(
                "https://api.cohere.com/v2/chat",
                headers={"User-Agent": UA, "Authorization": f"Bearer {co_key}", "Content-Type": "application/json"},
                json={
                    "model": "c4ai-aya-expanse-32b",
                    "messages": [
                        {"role": "system", "content": system_prompt + "\nReturn JSON ONLY."},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=40,
            )
            if r.ok:
                txt = r.json()["message"]["content"][0]["text"]
                return _extract_json(txt), "Cohere_Aya32B"
            errors.append(f"Cohere:{r.status_code}")
        except Exception as e:
            errors.append(f"Cohere:{e}")

    # 6. Z.ai (GLM-4.5-Flash)
    z_key = os.getenv("ZAI_KEY", "").strip()
    if z_key:
        try:
            r = requests.post(
                "https://api.z.ai/api/paas/v4/chat/completions",
                headers={"User-Agent": UA, "Authorization": f"Bearer {z_key}", "Content-Type": "application/json"},
                json={
                    "model": "glm-4.5-flash",
                    "messages": [
                        {"role": "system", "content": system_prompt + "\nReturn JSON ONLY."},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=40,
            )
            if r.ok:
                txt = r.json()["choices"][0]["message"]["content"]
                return _extract_json(txt), "ZAI_GLM45"
            errors.append(f"ZAI:{r.status_code}")
        except Exception as e:
            errors.append(f"ZAI:{e}")

    raise RuntimeError("All LLM providers failed: " + " | ".join(errors))
