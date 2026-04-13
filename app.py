import json, urllib.request, urllib.parse, urllib.error, gzip, time
from http.server import HTTPServer, BaseHTTPRequestHandler

OPENROUTER_API_KEY = "sk-or-..."

WB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer": "https://www.wildberries.ru/",
    "Origin": "https://www.wildberries.ru",
    "x-client-name": "site",
}


def fetch_reviews(root_id, article=None):
    url = f"https://feedbacks1.wb.ru/feedbacks/v2/{root_id}?sort=Newest&take=5000"
    req = urllib.request.Request(url, headers=WB_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            data = json.loads(raw)
    except Exception as e:
        raise RuntimeError(f"Ошибка загрузки отзывов: {e}")
    reviews = data.get("feedbacks") or []

    return reviews


MODELS = [
    "nvidia/nemotron-3-super-120b-a12b:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
    "nousresearch/hermes-3-llama-3.1-405b:free",
    "openrouter/free",
]


def ask_llm(prompt, api_key=None):
    key = api_key or OPENROUTER_API_KEY
    last_error = None
    for model in MODELS:
        payload = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2000,
            }
        ).encode()
        try:
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                    "HTTP-Referer": "https://wb-analyzer.local",
                    "X-Title": "WB Review Analyzer",
                },
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            if "choices" in data:
                print(f"LLM: использована модель {model}")
                return data["choices"][0]["message"]["content"], model
            last_error = f"Unexpected response from {model}: {str(data)[:100]}"
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")
            last_error = f"{model} HTTP {e.code}: {body[:150]}"
            print(f"LLM fallback: {last_error}")
            if e.code not in (429, 404, 503):
                break
        except Exception as e:
            last_error = f"{model}: {e}"
            print(f"LLM fallback: {last_error}")
    raise RuntimeError(f"Все модели недоступны. Последняя ошибка: {last_error}")


def detect_suspicious(reviews):
    total = len(reviews)
    if not total:
        return []
    ones = sum(1 for r in reviews if r.get("productValuation") == 1)
    fives = sum(1 for r in reviews if r.get("productValuation") == 5)
    avg = sum(r.get("productValuation", 0) for r in reviews) / total
    short_fives = sum(
        1
        for r in reviews
        if r.get("productValuation") == 5 and len(r.get("text") or "") < 20
    )
    flags = []
    if ones / total > 0.07 and avg > 4.4:
        flags.append(
            f"{ones} отзывов с 1★ ({ones/total*100:.0f}%), но средний рейтинг {avg:.1f}"
        )
    if fives > 10 and short_fives / fives > 0.6:
        flags.append(
            f"{short_fives/fives*100:.0f}% пятизвёздочных — без текста или < 20 символов"
        )
    if total > 15 and fives / total > 0.85:
        flags.append(f"{fives/total*100:.0f}% оценок — 5★ (нетипично много)")
    return flags


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        article = params.get("article", [""])[0].strip()
        root_id = params.get("root_id", [""])[0].strip()

        if parsed.path == "/":
            with open("index.html", "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if not root_id.isdigit():
            self.send_json({"error": "Некорректный root_id"}, 400)
            return

        try:
            reviews = fetch_reviews(root_id, article or None)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)
            return

        if not reviews:
            self.send_json({"error": "Отзывы не найдены"}, 404)
            return

        total = len(reviews)
        avg = sum(r.get("productValuation", 0) for r in reviews) / total

        if parsed.path == "/analyze":
            dist = {
                str(s): sum(1 for r in reviews if r.get("productValuation") == s)
                for s in range(1, 6)
            }
            with_text = sum(1 for r in reviews if (r.get("text") or "").strip())
            self.send_json(
                {
                    "total": total,
                    "avg": round(avg, 2),
                    "distribution": dist,
                    "with_text_pct": round(with_text / total * 100),
                    "suspicious": detect_suspicious(reviews),
                    "reviews": [
                        {
                            "stars": r.get("productValuation", 0),
                            "text": r.get("text") or "",
                            "date": (r.get("createdDate") or "")[:10],
                        }
                        for r in reviews
                    ],
                }
            )
            return

        if parsed.path == "/verdict":
            ones = sum(1 for r in reviews if r.get("productValuation", 0) <= 2)
            fives = sum(1 for r in reviews if r.get("productValuation", 0) == 5)

            neg_reviews = [r for r in reviews if r.get("productValuation", 5) <= 3]
            sample = neg_reviews[:50] if neg_reviews else reviews[:50]
            lines = "\n".join(
                f"[{r.get('productValuation','?')}★] {(r.get('text') or '(нет текста)')[:200]}"
                for r in sample
            )
            prompt = f"""Ты аналитик отзывов покупателей на Wildberries. Артикул: {article}
Статистика: всего {total} отзывов, средний рейтинг {avg:.1f}, из них 1-3★: {ones}

Негативные отзывы покупателей (1-3★):
{lines}

Проанализируй ТОЛЬКО негативные стороны товара. Ответь строго в этом формате:

ВЕРДИКТ: [ДОВЕРЯТЬ / С ОСТОРОЖНОСТЬЮ / НЕ ДОВЕРЯТЬ]

ГЛАВНЫЕ ПРОБЛЕМЫ:
- ...

ТИПИЧНЫЕ ЖАЛОБЫ:
- ...

ПРИЗНАКИ НАКРУТКИ РЕЙТИНГА:
- ... (или "не обнаружены")

ИТОГ:
(1-2 предложения — стоит ли покупать)

Только по-русски. Будь конкретным."""
            try:
                api_key = params.get("api_key", [""])[0].strip()
                verdict, used_model = ask_llm(prompt, api_key or None)
                self.send_json({"verdict": verdict, "model": used_model})
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
            return

        self.send_response(404)
        self.end_headers()


if __name__ == "__main__":
    print("Сервер запущен: http://localhost:8765")
    HTTPServer(("localhost", 8765), Handler).serve_forever()
