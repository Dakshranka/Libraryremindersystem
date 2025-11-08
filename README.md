# Library Reminder Web UI

This is a small Flask frontend for the library reminder script.

Features
- View library records from `library_records.csv`
- Send a single reminder + .ics invite from the UI
- View recommended books (simple TF-IDF or fuzzy fallback)
- Trigger batch reminders (runs the same logic as `main.check_due_dates()`)
- In-memory settings page to update sender email/password

Quick start
1. Install dependencies:
```powershell
python -m pip install -r requirements.txt
```
2. Edit sender credentials in `Settings` (or set them directly in `main.py`).
3. Run the web app:
```powershell
python webapp.py
```
4. Open http://127.0.0.1:5000 in your browser.

Notes
- The UI updates `core.SENDER_EMAIL` and `core.SENDER_PASSWORD` in memory. For persistent storage, we can add a config file.
- For better recommendations, provide a book catalog with descriptions and update `recommend_books` to vectorize descriptions instead of titles.

Security
- This is a simple internal tool. Do not expose it publicly without adding auth and HTTPS.
