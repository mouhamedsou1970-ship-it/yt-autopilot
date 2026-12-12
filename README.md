# Arabic Tech Shorts & Weekly Longform Autopilot

مستودع إنتاج ونشر يومي تلقائي لفيديوهات Shorts / Reels عربية (`9:16`) وفيديو أسبوعي طويل (`16:9`) بتقنية الرسوم المتحركة الكاملة (`trickat-stickman`) مع تكيّف ذاتي للأسلوب بناءً على أداء الفيديوهات السابقة.

## آلية النماذج والمفاتيح
- **النماذج اللغوية (LLM):** تسلسل ذكي عبر `gemini-3.8-flash` ← `gemini-3.6-flash` ← `gemini-3.5-flash-lite` ← `gemini-3.1-flash-lite` مع إعادة محاولة ذكية عند الازدحام (`429`/`503`)، ثم الانتقال إلى `GROQ_KEY_1`، `GROQ_KEY_3`، `OPENROUTER_KEY`، `COHERE_KEY`، `ZAI_KEY`.
- **الصوت (TTS):** `gemini-3.8-flash-tts` (`v1beta` بصوتَي `Puck` و `Fenrir`)، ثم احتياطي `Groq Orpheus`، ثم `Edge-TTS` و `gTTS`.
- **مزامنة الصوت (Whisper):** `Groq Whisper` أولاً، وفي حال التعذر ينتقل فوراً إلى **`faster-whisper` المحلي** على خادم GitHub (دون توزيع زمني عشوائي).
- **الفيديو الطويل الأسبوعي (16:9) والريلز الترويجي:** بعد نشر الشورت اليومي، ينفّذ النظام مرحلة واحدة آمنة يومياً (كتابة ← فصول 0-1 ← فصول 2-3 ← فصل 4 ← دمج ونشر + ريلز ترويجي).

## المتطلبات والأسرار (GitHub Secrets)
أضف الأسرار التالية في `Settings -> Secrets and variables -> Actions`:
- `GOOGLE_AI_KEY`: مفتاح Google AI Studio.
- `GROQ_KEY_1` و `GROQ_KEY_3`: مفاتيح Groq.
- `OPENROUTER_KEY` و `ZAI_KEY` و `COHERE_KEY`: احتياطي نماذج اللغة.
- `PIXABAY_KEY`: اختياري.
- `YT_TOKEN_JSON`: ملف توكن YouTube OAuth (بصيغة **Production**).
- `FB_PAGE_ID` و `FB_PAGE_ACCESS_TOKEN` و `IG_USER_ID`: لنشر Facebook Reels و Instagram Reels (اختياري).
