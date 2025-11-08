from flask import Flask, render_template, request, redirect, url_for, flash, Response
from urllib.parse import quote_plus
import pandas as pd
import main as core
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)
CSV_FILE = core.CSV_FILE

# Small helper to read records safely
def read_records():
    try:
        df = pd.read_csv(CSV_FILE)
        return df
    except Exception:
        return pd.DataFrame(columns=["Student Name", "Email", "Book Title", "Due Date"])

@app.route('/records')
def records():
    df = read_records()
    # convert due date to string for display if it's not already
    records = df.to_dict(orient='records')
    # pass indexed records to avoid using enumerate() inside the Jinja template
    records_with_index = list(enumerate(records))
    return render_template('index.html', records_with_index=records_with_index)


@app.route('/')
def home():
    df = read_records()
    total = len(df)
    today = pd.Timestamp.now().date()
    overdue = 0
    due_soon = 0
    try:
        for _, row in df.iterrows():
            try:
                due = pd.to_datetime(row.get('Due Date')).date()
            except Exception:
                continue
            days_left = (due - today).days
            if days_left < 0:
                overdue += 1
            elif days_left <= 2:
                due_soon += 1
    except Exception:
        pass

    return render_template('home.html', total=total, overdue=overdue, due_soon=due_soon)

@app.route('/details/<int:idx>')
def details(idx):
    df = read_records()
    if idx < 0 or idx >= len(df):
        flash('Record not found', 'danger')
        return redirect(url_for('records'))
    row = df.iloc[idx]
    title = str(row.get('Book Title', ''))
    # get recommendations
    titles = df['Book Title'].dropna().astype(str).unique().tolist()
    recs = core.recommend_books(title, titles, top_n=5)
    return render_template('details.html', idx=idx, row=row.to_dict(), recs=recs)

@app.route('/send/<int:idx>', methods=['POST'])
def send(idx):
    df = read_records()
    if idx < 0 or idx >= len(df):
        flash('Record not found', 'danger')
        return redirect(url_for('index'))
    row = df.iloc[idx]
    # ensure core has the latest sender config (can be edited in settings)
    to_email = row.get('Email')
    name = row.get('Student Name')
    book = row.get('Book Title')
    due_date = row.get('Due Date')
    days_left = (pd.to_datetime(due_date).date() - pd.Timestamp.now().date()).days
    if days_left < 0:
        subject = f"Overdue Notice: '{book}' was due on {due_date}"
        message = (
            f"Dear {name},\n\n"
            f"The book '{book}' was due on {due_date}. Please return it immediately to avoid fines.\n\n"
            f"- Library Management System"
        )
    else:
        subject = f"Reminder: '{book}' due on {due_date}"
        message = (
            f"Dear {name},\n\n"
            f"This is a reminder that your borrowed book '{book}' is due on {due_date} ({days_left} days left).\nPlease return or renew it before the due date.\n\n"
            f"- Library Management System"
        )

    # append recommendations
    try:
        titles = df['Book Title'].dropna().astype(str).unique().tolist()
        recs = core.recommend_books(str(book), titles, top_n=3)
        if recs:
            message += "\n\nRecommended books you might like:\n"
            for r in recs:
                message += f" - {r}\n"
    except Exception:
        recs = []

    try:
        # build a Google Calendar creation link so recipients can open the event in Google Calendar
        try:
            sd = pd.to_datetime(due_date).strftime('%Y%m%dT090000Z')
            ed = pd.to_datetime(due_date).strftime('%Y%m%dT100000Z')
        except Exception:
            sd = ed = ''
        g_title = quote_plus(f"Return Book: {book}")
        g_details = quote_plus(f"Dear {name}, please return the book '{book}' by {due_date}.")
        g_loc = quote_plus('Library')
        if sd and ed:
            calendar_link = f"https://www.google.com/calendar/render?action=TEMPLATE&text={g_title}&details={g_details}&location={g_loc}&dates={sd}/{ed}"
        else:
            calendar_link = url_for('calendar', idx=idx, _external=True)

        core.send_email_with_calendar(to_email, subject, message, book, due_date, name, calendar_link=calendar_link, recs=recs, book_id=row.get('Book ID'))
        flash(f'Email + invite sent to {to_email}', 'success')
    except Exception as e:
        flash(f'Failed to send: {e}', 'danger')

    return redirect(url_for('details', idx=idx))


@app.route('/preview/<int:idx>')
def preview(idx):
    df = read_records()
    if idx < 0 or idx >= len(df):
        return ("Record not found", 404)
    row = df.iloc[idx]
    name = row.get('Student Name')
    book = row.get('Book Title')
    due_date = row.get('Due Date')
    days_left = (pd.to_datetime(due_date).date() - pd.Timestamp.now().date()).days

    if days_left < 0:
        subject = f"Overdue Notice: '{book}' was due on {due_date}"
        message = (
            f"Dear {name},\n\n"
            f"The book '{book}' was due on {due_date}. Please return it immediately to avoid fines.\n\n"
            f"- Library Management System"
        )
    else:
        subject = f"Reminder: '{book}' due on {due_date}"
        message = (
            f"Dear {name},\n\n"
            f"This is a reminder that your borrowed book '{book}' is due on {due_date} ({days_left} days left).\nPlease return or renew it before the due date.\n\n"
            f"- Library Management System"
        )

    # append recommendations
    try:
        titles = df['Book Title'].dropna().astype(str).unique().tolist()
        recs = core.recommend_books(str(book), titles, top_n=3)
        if recs:
            message += "\n\nRecommended books you might like:\n"
            for r in recs:
                message += f" - {r}\n"
    except Exception:
        pass

    # build recommendations for preview
    try:
        titles = df['Book Title'].dropna().astype(str).unique().tolist()
        recs = core.recommend_books(str(book), titles, top_n=3)
    except Exception:
        recs = []
    # build a Google Calendar creation link for the preview/button
    # Google Calendar 'create' URL expects dates in YYYYMMDDTHHMMSSZ format
    try:
        sd = pd.to_datetime(due_date).strftime('%Y%m%dT090000Z')
        ed = pd.to_datetime(due_date).strftime('%Y%m%dT100000Z')
    except Exception:
        sd = ed = ''
    g_title = quote_plus(f"Return Book: {book}")
    g_details = quote_plus(f"Dear {name}, please return the book '{book}' by {due_date}.")
    g_loc = quote_plus('Library')
    if sd and ed:
        calendar_link = f"https://www.google.com/calendar/render?action=TEMPLATE&text={g_title}&details={g_details}&location={g_loc}&dates={sd}/{ed}"
    else:
        calendar_link = url_for('calendar', idx=idx, _external=True)
    rendered = render_template('email_template.html', name=name or '', book_id=row.get('Book ID') or idx,
                               book_title=book or '', due_date=due_date, recs=recs,
                               calendar_link=calendar_link)
    return Response(rendered, status=200, mimetype='text/html')


@app.route('/calendar/<int:idx>')
def calendar(idx):
    # serve a generated .ics file for the record (no temp file needed)
    df = read_records()
    if idx < 0 or idx >= len(df):
        return ("Record not found", 404)
    row = df.iloc[idx]
    name = row.get('Student Name') or ''
    book = row.get('Book Title') or 'Book'
    due_date = row.get('Due Date')
    try:
        from ics import Calendar, Event
        cal = Calendar()
        ev = Event()
        ev.name = f"Return Book: {book}"
        ev.begin = f"{due_date} 09:00:00"
        ev.end = f"{due_date} 10:00:00"
        ev.description = f"Dear {name}, please return the book '{book}' by {due_date}."
        ev.location = "Library"
        cal.events.add(ev)
        ics_text = cal.serialize()
        resp = Response(ics_text, mimetype='text/calendar')
        resp.headers['Content-Disposition'] = 'attachment; filename=book_due_reminder.ics'
        return resp
    except Exception as e:
        return (f"Failed to generate calendar: {e}", 500)

@app.route('/run_all', methods=['POST'])
def run_all():
    # trigger the batch process
    try:
        core.check_due_dates()
        flash('Batch reminder run completed', 'success')
    except Exception as e:
        flash(f'Batch run failed: {e}', 'danger')
    return redirect(url_for('records'))

@app.route('/settings', methods=['GET', 'POST'])
def settings():
    if request.method == 'POST':
        email = request.form.get('sender_email')
        password = request.form.get('sender_password')
        pref = request.form.get('recommender_pref')
        if email:
            core.SENDER_EMAIL = email
        if password:
            core.SENDER_PASSWORD = password
        if pref:
            # update in-memory preference and persist to config.json
            try:
                core.RECOMMENDER_PREFERENCE = pref
                import json
                cfg = {}
                if os.path.exists('config.json'):
                    try:
                        with open('config.json', 'r', encoding='utf-8') as _f:
                            cfg = json.load(_f)
                    except Exception:
                        cfg = {}
                cfg['recommender_preference'] = pref
                with open('config.json', 'w', encoding='utf-8') as _f:
                    json.dump(cfg, _f)
            except Exception:
                pass
        flash('Settings updated (in-memory)', 'success')
        return redirect(url_for('settings'))

    current = {
        'sender_email': getattr(core, 'SENDER_EMAIL', ''),
        'sender_password': getattr(core, 'SENDER_PASSWORD', ''),
        'recommender_pref': getattr(core, 'RECOMMENDER_PREFERENCE', 'auto')
    }
    return render_template('settings.html', current=current)

if __name__ == '__main__':
    # run dev server
    app.run(host='0.0.0.0', port=5000, debug=True)
