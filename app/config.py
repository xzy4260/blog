import os
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')
ARTICLES_DIR = os.path.join(DATA_DIR, 'articles')
CONFIG_PATH = os.path.join(DATA_DIR, 'config.json')
AUTH_PATH = os.path.join(DATA_DIR, 'auth.json')
DIRS_PATH = os.path.join(DATA_DIR, 'dirs.json')
ASSETS_DIR = os.path.join(BASE_DIR, 'assets')

PBKDF2_ITERATIONS = 600000
PBKDF2_ALGO = 'sha256'
PBKDF2_DK_LEN = 32

CORS_ORIGINS = os.environ.get('CORS_ORIGINS', '').split(',') if os.environ.get('CORS_ORIGINS') else []

os.makedirs(ARTICLES_DIR, exist_ok=True)


def load_json(path, default=None):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default if default is not None else {}


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
