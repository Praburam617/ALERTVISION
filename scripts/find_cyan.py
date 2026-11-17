import os

def search_text(term):
    matches = []
    for root, dirs, files in os.walk('.'):
        if any(x in root for x in ['venv', '.git', '.pytest_cache']):
            continue
        for f in files:
            p = os.path.join(root, f)
            try:
                with open(p, 'r', encoding='utf-8', errors='ignore') as fp:
                    content = fp.read()
                    if term.lower() in content.lower():
                        matches.append(p)
            except Exception:
                pass
    return matches

for term in ['AI ENGINE ACTIVE', 'DEFENSE AI', '00e5ff', 'alertvision_dashboard.html', 'dashboard.py']:
    found = search_text(term)
    print(f'Term "{term}": {found}')
