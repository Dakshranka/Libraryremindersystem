Gemmini API integration
=======================

This project optionally integrates with an external recommender API (referred to here as "Gemmini"). The code will call the external API only when an environment variable `GEMMINI_API_KEY` is set and the `requests` library is installed.

Assumptions
- The helper `recommend_books_via_gemmini` assumes an endpoint at `https://api.gemmini.ai/recommend` accepting a POST JSON body:
  {
    "title": "The borrowed book title",
    "top_n": 3
  }
- The API should return JSON with a `recommendations` list, e.g.:
  {
    "recommendations": ["Related Book 1", "Related Book 2"]
  }

How to enable
1. Install `requests` if not already installed:
```powershell
python -m pip install requests
```
2. Set the environment variable (PowerShell):
```powershell
setx GEMMINI_API_KEY "<your_api_key_here>"
```
3. Restart your terminal/session so the environment variable is available to Python.

Security notes
- Never commit API keys into source control. Use environment variables or a secure secret manager.
- The code will NOT store keys in files; it reads them at runtime from the environment.

If your Gemmini API uses a different endpoint or payload, edit the function `recommend_books_via_gemmini` in `main.py` and adapt headers/payload accordingly.

Version and endpoint notes
--------------------------
- The code will check the environment variable `GEMMINI_API_VERSION` (default: `2.5-flash`) and attempt endpoints/payloads suitable for that version.
- For `2.5-flash` the code will first try `https://api.gemmini.ai/v2.5/flash/recommend` with payloads like `{"title": ..., "top_n": N}` or `{"query": ..., "k": N}`.
- If the API responds with other shapes (e.g., `{"recommendations": [...]}`, `{"data": {"recommendations": [...]}}`, or LLM-style `choices` with a `text` block), the helper will attempt to parse those.

If you have the exact Gemmini API docs (endpoint, payload, and response), paste them and I'll tailor `recommend_books_via_gemmini` precisely to the required format and add retries/backoff.

If you want, provide the exact Gemmini endpoint and expected request/response format and I will update the helper to match it precisely (and add optional retries/backoff).