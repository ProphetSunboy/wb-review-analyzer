# wb-review-analyzer

A local Wildberries review analyzer with an AI-powered verdict.

The idea came from personal experience: I ordered a pull-up bar rated 5.0 with 93 reviews - it arrived missing parts. Turns out there were dozens of complaints about the same issue buried under fake five-star reviews with no text. That's how this tool was born.

## What it does

- Fetches product reviews via the Wildberries public API
- Sorts by rating - negative reviews first
- Detects rating manipulation (many empty five-star reviews, high rating despite serious complaints)
- Analyzes negative reviews through an LLM and returns a verdict: **TRUST / WITH CAUTION / DO NOT TRUST**
- Automatic fallback between free OpenRouter models

## Stack

- **Backend:** Python 3.10+, stdlib only (no dependencies)
- **Frontend:** HTML + vanilla JS
- **LLM:** OpenRouter (free models - llama, gemma, nemotron)
- **Data:** Wildberries public API

## Limitations

The public WB API returns only a partial set of reviews, not all of them. Analysis is based on available data. Accessing all reviews requires a WB seller token.

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/wb-review-analyzer
cd wb-review-analyzer
python3 app.py
```

Open in browser: `http://localhost:8765`

## Configuration

1. Get a free API key at [openrouter.ai/keys](https://openrouter.ai/keys)
2. Enter it in the field on the page - it's saved in the browser automatically

## How to find the Root ID

Wildberries uses an internal product group ID (`root`) that differs from the article number in the URL.

1. Open the product page on WB
2. Press **F12** → **Network** tab
3. Type `detail` in the filter
4. Click on the request → **Response** tab
5. Find the `"root"` field - that's the Root ID

## Project structure

```
wb-review-analyzer/
├── app.py        - Python server, WB parser, LLM integration
├── index.html    - web interface
└── README.md
```

## Screenshot

**Step 1 - Enter article and Root ID. Suspicious rating detected automatically:**
![Input and suspicious rating](images/screenshot-1.png)

**Step 2 - Statistics and rating distribution:**
![Statistics](images/screenshot-2.png)

**Step 3 - AI verdict based on negative reviews:**
![AI verdict](images/screenshot-3.png)

## License

MIT