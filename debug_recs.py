import os
import json
import traceback
import pandas as pd

print("--- Diagnostic for recommendations ---")
print(f"Working dir: {os.getcwd()}")
print()

# env
print("Environment variables:")
print("  GEMMINI_API_KEY:", bool(os.environ.get('GEMMINI_API_KEY')))
print("  GEMMINI_API_VERSION:", os.environ.get('GEMMINI_API_VERSION'))
print()

# config.json
cfg = {}
if os.path.exists('config.json'):
    try:
        with open('config.json','r',encoding='utf-8') as f:
            cfg = json.load(f)
    except Exception as e:
        print('Failed to read config.json:', e)
print('config.json:', cfg)
print()

# availability
try:
    import requests
    print('requests: installed')
except Exception:
    print('requests: MISSING')
try:
    import sklearn
    print('scikit-learn: installed')
except Exception:
    print('scikit-learn: MISSING')
print()

# load main and try recommend functions
try:
    import main
    print('Imported main.py OK')
except Exception as e:
    print('Failed to import main.py:', e)
    traceback.print_exc()
    raise SystemExit(1)

sample_title = 'Introduction to Python'
print(f"\nTesting recommend_books_via_gemmini for title: {sample_title}")
try:
    # try direct gemmini helper (may raise)
    res = main.recommend_books_via_gemmini(sample_title, top_n=3, api_key=os.environ.get('GEMMINI_API_KEY'))
    print('Gemmini helper returned:', res)
except Exception as e:
    print('Gemmini helper failed:', e)
    traceback.print_exc()

print(f"\nTesting recommend_books (full flow) for title: {sample_title}")
# prepare titles from CSVs
titles = []
if os.path.exists('library_records.csv'):
    try:
        df = pd.read_csv('library_records.csv')
        titles = df['Book Title'].dropna().astype(str).unique().tolist()
    except Exception as e:
        print('Could not read library_records.csv:', e)
if not titles and os.path.exists('book_catalog.csv'):
    try:
        df2 = pd.read_csv('book_catalog.csv')
        titles = df2['Title'].dropna().astype(str).unique().tolist()
    except Exception as e:
        print('Could not read book_catalog.csv:', e)

print('Candidate titles count:', len(titles))
try:
    recs = main.recommend_books(sample_title, titles, top_n=3)
    print('recommend_books returned:', recs)
except Exception as e:
    print('recommend_books failed:', e)
    traceback.print_exc()

print('\nDiagnostic complete.')
