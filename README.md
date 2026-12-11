# 🎬 PromptReel: AI ad studio

PromptReel turns a **structured brief** into everything an ad needs:
- prompts for image and video models
- ad copy
- a timed storyboard
- a poster
- a short video

It's built like a small SaaS product:
- A FastAPI backend with API keys.
- Subscription plans and daily credits stored in Redis.
- Prompt caching.
- A Streamlit studio UI.

It runs fully offline in mock mode. Set one environment variable to switch to Google's Gemini (copy and prompt writing), Imagen (images) and Veo (video).

![PromptReel studio](assets/screenshot_studio.png)

## Why structured prompts

Free-form prompts give inconsistent ads. PromptReel asks for the brand, product, key message, audience, platform, format, tone, visual style, call to action, length, language and brand colours, then writes:

- **An image prompt**, composed for the platform's aspect ratio (9:16 for Reels and Shorts, 1:1 for feed posts, 16:9 for YouTube) with room left for the headline.
- **A video prompt** with a timed shot list (hook, then the product, then the call to action) that adds up to the requested length.
- **A negative prompt** for common image-generation artefacts.
- **Ad copy** that fits platform limits (headline up to 40 characters, main text up to 125).
- **Compliance warnings** for risky claims such as "guaranteed", "100%", "best in India", or health and weight-loss claims.
- **Prompt ideas**: three ready-to-edit briefs from a one-line product idea.

![One brief, three formats](assets/poster_formats.jpg)

*Mock-mode posters for the same brief in 1:1, 16:9 and 9:16. With a model provider, Imagen and Veo generate the real visuals from the same prompts.*

## Architecture

```mermaid
flowchart LR
  UI[Streamlit studio] --> S[AdStudio service]
  API[FastAPI + API keys] --> S
  S --> B[Plans, credits, rate limits]
  S --> C[Prompt cache]
  B --- R[(Redis)]
  C --- R
  S --> P[Prompt builder<br>storyboard + checks]
  S --> M{Provider}
  M -->|mock| O[Templates, Pillow poster,<br>OpenCV animatic]
  M -->|gemini| G[Gemini copy, Imagen image,<br>Veo video]
```

## Plans and credits

| Plan | Credits per day | Video | Requests per minute |
|---|---|---|---|
| Free | 20 | no | 5 |
| Pro | 200 | yes | 30 |

Costs: prompts 1 credit, copy 1, image 2, video 10. Prompts are cached for a day, so asking again for the same brief is free. Credits are reserved with an atomic Redis `INCRBY`, rolled back if over the limit, and refunded if generation fails.

## Run it

```bash
git clone https://github.com/NEEELIFIED/ai-ad-studio.git
cd ai-ad-studio
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

streamlit run app.py                                     # studio UI
uvicorn adstudio.api:create_app --factory --reload       # REST API on :8000, docs at /docs
```

No Redis? It falls back to an in-memory Redis. To use real models, copy `.env.example` to `.env`, then set `ADSTUDIO_PROVIDER=gemini` and `GEMINI_API_KEY`. Model names are configurable because providers rename them often.

With Docker (API, UI and Redis):

```bash
docker compose up --build
```

## API

```bash
# prompts for a brief (cached)
curl -X POST localhost:8000/v1/prompts -H "X-API-Key: demo-free" -H "Content-Type: application/json" \
  -d '{"brand":"Brewly","product":"cold brew coffee","key_message":"Smooth cold brew, ready in seconds"}'

# full ad: copy, poster and video (video needs the Pro plan)
curl -X POST localhost:8000/v1/ads -H "X-API-Key: demo-pro" -H "Content-Type: application/json" \
  -d '{"brief":{"brand":"Brewly","product":"cold brew coffee","key_message":"Smooth cold brew, ready in seconds"},"assets":["image","video"]}'

curl localhost:8000/v1/usage -H "X-API-Key: demo-pro"
```

The other endpoints are `POST /v1/ideas` and `GET /v1/plans`. The API returns 401 for an unknown key, 402 when credits run out, 403 for a feature outside the plan, 422 for an invalid brief and 429 when rate limited.

## Project structure

| File | What's inside |
|---|---|
| `adstudio/schemas.py` | Pydantic models: structured brief, prompt pack, storyboard, ad copy, results |
| `adstudio/prompts.py` | Prompt builder, storyboard timing, compliance checks, template copy, idea-to-brief generator |
| `adstudio/providers.py` | Mock provider and Gemini/Imagen/Veo provider (google-genai SDK) |
| `adstudio/render.py` | Offline poster (Pillow) and storyboard animatic (OpenCV, H.264) |
| `adstudio/billing.py` | Plans, daily credits, per-minute rate limits in Redis |
| `adstudio/service.py` | Orchestration, prompt cache, refunds on failure |
| `adstudio/api.py` | FastAPI app with API-key auth and file serving |
| `app.py` | Streamlit studio |

## Tests

```bash
pytest   # 18 tests: prompts, storyboard timing, compliance, credits, rate limits, API flows
```

The tests run in mock mode with an in-memory Redis. The Gemini, Imagen and Veo calls need your own API key and are not covered by the tests.

## License

MIT
