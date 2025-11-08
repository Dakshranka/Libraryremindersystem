import pandas as pd
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from ics import Calendar, Event
import jinja2
import tempfile
import os
from difflib import get_close_matches
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

try:
    import requests
    _HAS_REQUESTS = True
except Exception:
    _HAS_REQUESTS = False
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    _HAS_SKLEARN = True
except Exception:
    _HAS_SKLEARN = False

CATALOG_FILE = "book_catalog.csv"
RECOMMENDER_PREFERENCE = "auto"

try:
    import json
    if os.path.exists("config.json"):
        with open("config.json", "r", encoding="utf-8") as _f:
            _cfg = json.load(_f)
            if "recommender_preference" in _cfg:
                RECOMMENDER_PREFERENCE = _cfg.get("recommender_preference") or RECOMMENDER_PREFERENCE
except Exception:
    pass


def recommend_books(borrowed_title, titles, top_n=3):
    """Return a list of recommended book titles similar to borrowed_title.

    Uses TF-IDF + cosine similarity if scikit-learn is available, otherwise falls back
    to difflib.get_close_matches.
    """
    if not borrowed_title or not titles:
        return []
    seen = set()
    cleaned = []
    for t in titles:
        s = str(t).strip()
        if s and s not in seen:
            seen.add(s)
            cleaned.append(s)

    if not cleaned:
        return []

    try:
        if _HAS_SKLEARN:
            vectorizer = TfidfVectorizer().fit(cleaned + [borrowed_title])
            tfidf_matrix = vectorizer.transform(cleaned)
            borrowed_vec = vectorizer.transform([borrowed_title])
            sims = cosine_similarity(borrowed_vec, tfidf_matrix)[0]
            pairs = [(sims[i], cleaned[i]) for i in range(len(cleaned))]
            pairs = [p for p in pairs if p[1].lower() != borrowed_title.strip().lower()]
            pairs.sort(key=lambda x: x[0], reverse=True)
            return [p[1] for p in pairs[:top_n] if p[0] > 0][:top_n]
    except Exception:
        pass
    pref = globals().get("RECOMMENDER_PREFERENCE", "auto")
    gemmini_key = os.environ.get("GEMMINI_API_KEY")
    use_external = False
    if pref == "external":
        use_external = True
    elif pref == "local":
        use_external = False
    else:  
        use_external = True if gemmini_key and _HAS_REQUESTS else False

    if use_external and gemmini_key and _HAS_REQUESTS:
        try:
            print(f"[recommend] Using Gemmini external recommender for '{borrowed_title}'")
            gem_recs = recommend_books_via_gemmini(borrowed_title, top_n=top_n, api_key=gemmini_key)
            if gem_recs:
                return gem_recs
            else:
                print("[recommend] ⚠️ Gemmini returned no results; falling back to local model.")
        except Exception as e:
            print(f"[recommend] ❌ Gemmini API call failed: {e}. Falling back.")
    if _HAS_SKLEARN and os.path.exists(CATALOG_FILE):
        try:
            catalog = pd.read_csv(CATALOG_FILE)
            cols = {c.lower(): c for c in catalog.columns}
            title_col = cols.get('title') or cols.get('book title') or None
            desc_col = cols.get('description') or cols.get('desc') or None
            if title_col and desc_col:
                cat_titles = catalog[title_col].astype(str).tolist()
                cat_descs = catalog[desc_col].fillna("").astype(str).tolist()
                qdesc = None
                for t, d in zip(cat_titles, cat_descs):
                    if str(t).strip().lower() == borrowed_title.strip().lower():
                        qdesc = d
                        break
                if not qdesc:
                    qdesc = borrowed_title
                vectorizer = TfidfVectorizer().fit(cat_descs + [qdesc])
                desc_matrix = vectorizer.transform(cat_descs)
                q_vec = vectorizer.transform([qdesc])
                sims = cosine_similarity(q_vec, desc_matrix)[0]
                pairs = [(sims[i], cat_titles[i]) for i in range(len(cat_titles))]
                pairs = [p for p in pairs if p[1].strip().lower() != borrowed_title.strip().lower()]
                pairs.sort(key=lambda x: x[0], reverse=True)
                return [p[1] for p in pairs[:top_n] if p[0] > 0][:top_n]
        except Exception:
            pass
    matches = get_close_matches(borrowed_title, cleaned, n=top_n + 1, cutoff=0.1)
    matches = [m for m in matches if m.strip().lower() != borrowed_title.strip().lower()]
    return matches[:top_n]


def recommend_books_via_gemmini(borrowed_title, top_n=3, api_key=None):
    """
    Connects to Gemmini's external recommendation API and returns similar book titles.

    Supports multiple API versions and response formats. Logs debug info if errors occur.
    """
    import json
    import requests

    if not api_key:
        api_key = os.environ.get("GEMMINI_API_KEY")

    if not api_key:
        print("[gemmini] ❌ Missing GEMMINI_API_KEY environment variable.")
        return []

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    api_version = os.environ.get("GEMMINI_API_VERSION", "2.5-flash")
    base_endpoints = [
        f"https://api.gemmini.ai/v2.5/flash/recommend",
        f"https://api.gemmini.ai/recommend",
        f"https://api.gemmini.ai/v1/recommend"
    ]

    # Payload shapes Gemmini might accept
    payloads = [
        {"title": borrowed_title, "top_n": top_n},
        {"query": borrowed_title, "k": top_n},
        {"prompt": borrowed_title, "limit": top_n},
    ]

    recommendations = []
    last_error = None

    for endpoint in base_endpoints:
        for payload in payloads:
            try:
                print(f"[gemmini] → POST {endpoint} with payload {payload}")
                resp = requests.post(endpoint, json=payload, headers=headers, timeout=10)

                # Continue if endpoint not found
                if resp.status_code == 404:
                    continue

                resp.raise_for_status()
                data = resp.json()

                # Try common response patterns
                recs = []
                if isinstance(data, dict):
                    # 1️⃣ Direct keys
                    for key in ("recommendations", "results", "items", "data"):
                        if key in data and isinstance(data[key], list):
                            recs = data[key]
                            break
                    # 2️⃣ Nested under 'data'
                    if not recs and "data" in data and isinstance(data["data"], dict):
                        for key in ("recommendations", "results", "items"):
                            if key in data["data"] and isinstance(data["data"][key], list):
                                recs = data["data"][key]
                                break
                    # 3️⃣ Text-based responses (e.g. choices)
                    if not recs and "choices" in data and isinstance(data["choices"], list):
                        text_data = data["choices"][0].get("text", "")
                        recs = [line.strip("-• ") for line in text_data.splitlines() if line.strip()]
                elif isinstance(data, list):
                    recs = data

                # If still empty, fallback to parsing text body
                if not recs:
                    text = resp.text or ""
                    lines = [l.strip("-• ") for l in text.splitlines() if l.strip()]
                    recs = lines

                # Normalize and dedupe
                for r in recs:
                    s = str(r).strip()
                    if s and s.lower() != borrowed_title.lower() and s not in recommendations:
                        recommendations.append(s)
                        if len(recommendations) >= top_n:
                            break

                if recommendations:
                    print(f"[gemmini] ✅ Got {len(recommendations)} recs from {endpoint}")
                    return recommendations[:top_n]

            except Exception as exc:
                last_error = str(exc)
                continue

    print(f"[gemmini] ⚠️ No valid recommendations. Last error: {last_error}")
    return []
CSV_FILE = "library_records.csv"
SENDER_EMAIL = "rankadaksh7@gmail.com"
SENDER_PASSWORD = "nelu mbwd ooza ndkh" 
def send_email_with_calendar(to_email, subject, message, book_title, due_date, student_name, calendar_link=None, recs=None, book_id=None):
    try:
        calendar = Calendar()
        event = Event()
        event.name = f"Return Book: {book_title}"
        event.begin = f"{due_date} 09:00:00"
        event.end = f"{due_date} 10:00:00"
        event.description = f"Dear {student_name}, please return the book '{book_title}' by {due_date}."
        event.location = "Library"
        calendar.events.add(event)
        fd, path = tempfile.mkstemp(suffix=".ics")
        os.close(fd)
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(calendar.serialize_iter())

        # Build message with HTML body, plain fallback, inline calendar part and an .ics attachment
        msg = MIMEMultipart("mixed")
        msg["From"] = SENDER_EMAIL
        msg["To"] = to_email
        msg["Subject"] = subject

        # alternative part: plain text and HTML, plus inline calendar
        alternative = MIMEMultipart("alternative")

        # plain text part
        plain_part = MIMEText(message, "plain", _charset="utf-8")
        alternative.attach(plain_part)

        # Prepare HTML content: prefer rendering the email_template.html if available
        safe_message_html = message.replace("\n", "<br>")
        html_content_fallback = "<html><body style='font-family:Segoe UI, sans-serif; color:#333'><p>{}</p></body></html>".format(safe_message_html)

        rendered_html = html_content_fallback
        try:
            # load templates directory relative to this file
            templates_dir = os.path.join(os.path.dirname(__file__), 'templates')
            env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir), autoescape=True)
            tmpl = env.get_template('email_template.html')
            rendered_html = tmpl.render(name=student_name or '', book_id=book_id or '', book_title=book_title or '', due_date=due_date, recs=recs or [], calendar_link=calendar_link or '#')
        except Exception:
            # fall back to simple HTML if template missing or render fails
            rendered_html = html_content_fallback

        html_part = MIMEText(rendered_html, "html", _charset="utf-8")
        alternative.attach(html_part)

        # attach inline calendar part (some clients expect text/calendar in the alternative)
        with open(path, "r", encoding="utf-8") as f:
            ics_content = f.read()

        inline_cal = MIMEText(ics_content, "calendar", _charset="utf-8")
        inline_cal.add_header("Content-Class", "urn:content-classes:calendarmessage")
        inline_cal.add_header("Content-Type", 'text/calendar; method=REQUEST; charset="UTF-8"')
        alternative.attach(inline_cal)

        msg.attach(alternative)

        # also attach a proper .ics file as MIMEBase (some clients prefer an attachment)
        ics_attach = MIMEBase('text', 'calendar')
        ics_attach.set_payload(ics_content)
        encoders.encode_base64(ics_attach)
        ics_attach.add_header('Content-Disposition', 'attachment; filename="book_due_reminder.ics"')
        ics_attach.add_header('Content-Type', 'text/calendar; method=REQUEST; name="book_due_reminder.ics"')
        msg.attach(ics_attach)

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.send_message(msg)

        print(f"✅ Email + calendar invite sent to {to_email}")

    except Exception as e:
        print(f"❌ Failed to send reminder to {to_email}: {e}")
    finally:
        try:
            if 'path' in locals() and os.path.exists(path):
                os.unlink(path)
        except Exception:
            pass
def check_due_dates():
    try:
        data = pd.read_csv(CSV_FILE)
    except FileNotFoundError:
        print("⚠️ CSV file not found. Please create 'library_records.csv'.")
        return

    today = datetime.now().date()

    for _, row in data.iterrows():
        name = row.get("Student Name")
        email = row.get("Email")
        book = row.get("Book Title")
        due_date = datetime.strptime(row.get("Due Date"), "%Y-%m-%d").date()

        days_left = (due_date - today).days

        if days_left < 0:
            subject = f"Overdue Notice: '{book}' was due on {due_date}"
            message = (
                f"Dear {name},\n\n"
                f"The book '{book}' was due on {due_date}. Please return it immediately "
                f"to avoid fines.\n\n"
                f"- Library Management System"
            )
            try:
                titles = data["Book Title"].dropna().astype(str).unique().tolist()
                recs = recommend_books(book, titles, top_n=3)
                if recs:
                    message += "\n\nRecommended books you might like:\n"
                    for r in recs:
                        message += f" - {r}\n"
            except Exception:
                pass

            send_email_with_calendar(email, subject, message, book, due_date, name)

        elif days_left <= 2:
            subject = f"Reminder: '{book}' due on {due_date}"
            message = (
                f"Dear {name},\n\n"
                f"This is a reminder that your borrowed book '{book}' is due on {due_date} "
                f"({days_left} days left).\nPlease return or renew it before the due date.\n\n"
                f"- Library Management System"
            )
            try:
                titles = data["Book Title"].dropna().astype(str).unique().tolist()
                recs = recommend_books(book, titles, top_n=3)
                if recs:
                    message += "\n\nRecommended books you might like:\n"
                    for r in recs:
                        message += f" - {r}\n"
            except Exception:
                pass

            send_email_with_calendar(email, subject, message, book, due_date, name)

    print("📅 Reminder and calendar invitation process complete.")

if __name__ == "__main__":
    check_due_dates()
