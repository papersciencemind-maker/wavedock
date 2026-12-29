"""Translations, in the family's format (strings.txt: one block per message: English, Tiếng Việt, 日本語, 中文, 한국어).
The language is the one chosen in MacMint, or the system's when MacMint has not set one."""
import os

LANGUAGES = ('en', 'vi', 'ja', 'zh', 'ko')
HERE = os.path.dirname(os.path.abspath(__file__))
_table, _language = {}, 'en'


def current():
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    try:
        with open(os.path.join(base, 'macmint', 'language')) as f:
            code = f.read().strip()
    except OSError:
        code = ''
    if code not in LANGUAGES:
        code = (os.environ.get('LC_ALL') or os.environ.get('LC_MESSAGES') or os.environ.get('LANG') or 'en')[:2]
    return code if code in LANGUAGES else 'en'


def entries():
    with open(os.path.join(HERE, 'strings.txt'), encoding='utf-8') as f:
        lines = [ln for ln in f.read().split('\n') if not ln.startswith('#')]
    block = []
    for line in lines + ['']:
        if line:
            block.append(line.replace('\\n', '\n'))
        elif block:
            yield block
            block = []


def refresh():
    """Read the chosen language again: called whenever a menu or window is about to open."""
    global _table, _language
    code = current()
    if code == _language:
        return
    col = LANGUAGES.index(code)
    try:
        _table = {e[0]: e[col] for e in entries() if len(e) == 5} if col else {}
        _language = code
    except OSError:
        _table = {}


def tr(text):
    return _table.get(text, text)


refresh()
