#!/usr/bin/env python3
import os
import json
import base64
import hashlib
import secrets
import mimetypes
import time
import threading
import io
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from datetime import datetime, timedelta

PBKDF2_ITERATIONS = 600000
PBKDF2_ALGO = 'sha256'
PBKDF2_DK_LEN = 32
TOKEN_MAX_AGE = timedelta(hours=24)
LOGIN_ATTEMPTS = {}
LOGIN_MAX = 5
LOGIN_WINDOW = 60

import qrcode

_article_version = 0
_version_lock = threading.Lock()

def notify_article_update():
    global _article_version
    with _version_lock:
        _article_version += 1

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
ARTICLES_DIR = os.path.join(DATA_DIR, 'articles')
CONFIG_PATH = os.path.join(DATA_DIR, 'config.json')
AUTH_PATH = os.path.join(DATA_DIR, 'auth.json')
DIRS_PATH = os.path.join(DATA_DIR, 'dirs.json')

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

def hash_password(pw):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(PBKDF2_ALGO, pw.encode(), salt.encode(), PBKDF2_ITERATIONS, dklen=PBKDF2_DK_LEN)
    return f"{salt}:{PBKDF2_ITERATIONS}:{dk.hex()}"

def verify_password(stored, pw):
    if not stored:
        return False
    parts = stored.split(':')
    if len(parts) == 2:
        salt, h = parts
        return hashlib.sha256((salt + pw).encode()).hexdigest() == h
    salt, iterations, h = parts
    dk = hashlib.pbkdf2_hmac(PBKDF2_ALGO, pw.encode(), salt.encode(), int(iterations), dklen=PBKDF2_DK_LEN)
    return dk.hex() == h

def gen_id():
    import time, random
    return f"art_{int(time.time()*1000)}{random.randint(1000,9999)}"

class BlogHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _read_body(self):
        length = int(self.headers.get('Content-Length', 0))
        if length == 0:
            return {}
        body = self.rfile.read(length)
        return json.loads(body.decode('utf-8'))

    def _serve_file(self, filepath):
        if not os.path.exists(filepath):
            self.send_error(404)
            return
        mime, _ = mimetypes.guess_type(filepath)
        if mime is None:
            mime = 'application/octet-stream'
        with open(filepath, 'rb') as f:
            content = f.read()
        self.send_response(200)
        self.send_header('Content-Type', f'{mime}; charset=utf-8')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')

        # API routes
        if path == '/api/articles':
            articles = []
            for fname in os.listdir(ARTICLES_DIR):
                if fname.endswith('.json'):
                    try:
                        with open(os.path.join(ARTICLES_DIR, fname), 'r', encoding='utf-8') as f:
                            art = json.load(f)
                            if 'type' not in art:
                                art['type'] = 'article'
                            if 'path' not in art:
                                art['path'] = '/'
                            articles.append(art)
                    except:
                        pass
            articles.sort(key=lambda a: a.get('date', ''), reverse=True)
            self._send_json({'articles': articles})
            return

        if path.startswith('/api/articles/'):
            art_id = path.split('/')[-1]
            art_path = os.path.join(ARTICLES_DIR, f'{art_id}.json')
            if os.path.exists(art_path):
                with open(art_path, 'r', encoding='utf-8') as f:
                    self._send_json(json.load(f))
            else:
                self._send_json({'error': 'not found'}, 404)
            return

        if path == '/api/config':
            config = load_json(CONFIG_PATH, {
                "author": "站长", "nickname": "独立开发者",
                "role": "Full-Stack Engineer", "avatar": "",
                "title": "blog", "desc": "blog", "favicon": "",
                "faviconUseAvatar": False, "pixelColor": "#7c8aff"
            })
            self._send_json(config)
            return

        if path == '/api/dirs':
            dirs = load_json(DIRS_PATH, [])
            self._send_json({'dirs': dirs})
            return

        if path == '/api/auth/status':
            auth = load_json(AUTH_PATH, {})
            self._send_json({'hasPassword': bool(auth.get('password'))})
            return

        if path == '/api/events':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'keep-alive')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            last = 0
            try:
                while True:
                    with _version_lock:
                        v = _article_version
                    if v != last:
                        last = v
                        self.wfile.write(b'data: updated\n\n')
                        self.wfile.flush()
                    else:
                        self.wfile.write(b': keepalive\n\n')
                        self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            return

        if path == '/api/qr':
            qs = parse_qs(parsed.query)
            url = qs.get('url', [None])[0]
            if not url:
                self._send_json({'error': 'missing url'}, 400)
                return
            qr = qrcode.QRCode(box_size=4, border=1)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color='#888888', back_color='#1a1a1a')
            buf = io.BytesIO()
            img.save(buf, 'PNG')
            buf.seek(0)
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.send_header('Cache-Control', 'public, max-age=86400')
            self.end_headers()
            self.wfile.write(buf.read())
            return

        # Serve static files
        if path == '' or path == '/':
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'index.html')
        elif path == '/admin' or path == '/admin/':
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'admin', 'index.html')
        else:
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), path.lstrip('/'))
            if os.path.isdir(filepath):
                filepath = os.path.join(filepath, 'index.html')

        self._serve_file(filepath)

    def _check_token(self):
        auth = load_json(AUTH_PATH, {})
        header = self.headers.get('Authorization', '')
        now = datetime.now()
        if header.startswith('Bearer '):
            token = header[7:]
            for t in auth.get('tokens', []):
                created = t.get('created')
                if created:
                    try:
                        dt = datetime.fromisoformat(created)
                        if now - dt > TOKEN_MAX_AGE:
                            continue
                    except ValueError:
                        continue
                if t['token'] == token:
                    return True
        return False

    def _clean_expired_tokens(self):
        auth = load_json(AUTH_PATH, {})
        now = datetime.now()
        kept = [t for t in auth.get('tokens', []) if
                t.get('created') and (now - datetime.fromisoformat(t['created'])) <= TOKEN_MAX_AGE]
        if len(kept) != len(auth.get('tokens', [])):
            auth['tokens'] = kept
            save_json(AUTH_PATH, auth)

    def _require_auth(self):
        ok = self._check_token()
        self._clean_expired_tokens()
        if not ok:
            self._send_json({'error': '未授权'}, 401)
            return False
        return True

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')
        body = self._read_body()

        if path == '/api/auth/setup':
            auth = load_json(AUTH_PATH, {})
            if auth.get('password'):
                self._send_json({'error': '密码已设置'}, 400)
                return
            pw = body.get('password', '')
            if len(pw) < 4:
                self._send_json({'error': '密码至少4个字符'}, 400)
                return
            auth['password'] = hash_password(pw)
            save_json(AUTH_PATH, auth)
            self._send_json({'ok': True})
            return

        if path == '/api/auth/login':
            auth = load_json(AUTH_PATH, {})
            pw = body.get('password', '')
            ip = self.client_address[0]
            now_ts = time.time()
            LOGIN_ATTEMPTS[ip] = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now_ts - t < LOGIN_WINDOW]
            if len(LOGIN_ATTEMPTS[ip]) >= LOGIN_MAX:
                self._send_json({'error': '尝试次数过多，请稍后再试'}, 429)
                return
            if verify_password(auth.get('password', ''), pw):
                LOGIN_ATTEMPTS.pop(ip, None)
                # Migrate legacy SHA256 hash to PBKDF2 on successful login
                stored = auth.get('password', '')
                if stored and len(stored.split(':')) == 2:
                    auth['password'] = hash_password(pw)
                token = secrets.token_hex(32)
                auth['tokens'] = auth.get('tokens', [])
                auth['tokens'].append({'token': token, 'created': datetime.now().isoformat()})
                if len(auth['tokens']) > 10:
                    auth['tokens'] = auth['tokens'][-10:]
                save_json(AUTH_PATH, auth)
                self._send_json({'ok': True, 'token': token})
            else:
                LOGIN_ATTEMPTS[ip].append(now_ts)
                self._send_json({'error': '密码错误'}, 401)
            return

        if path == '/api/auth/change-password':
            if not self._require_auth():
                return
            auth = load_json(AUTH_PATH, {})
            old_pw = body.get('oldPassword', '')
            new_pw = body.get('newPassword', '')
            if not verify_password(auth.get('password', ''), old_pw):
                self._send_json({'error': '原密码错误'}, 401)
                return
            if len(new_pw) < 4:
                self._send_json({'error': '新密码至少4个字符'}, 400)
                return
            auth['password'] = hash_password(new_pw)
            save_json(AUTH_PATH, auth)
            self._send_json({'ok': True})
            return

        if not self._require_auth():
            return

        if path == '/api/articles':
            title = body.get('title', '').strip()
            if not title:
                self._send_json({'error': '标题不能为空'}, 400)
                return
            article = {
                'id': gen_id(),
                'title': title,
                'tags': body.get('tags', ''),
                'content': body.get('content', ''),
                'status': body.get('status', 'draft'),
                'date': body.get('date', datetime.now().strftime('%Y-%m-%d')),
                'path': body.get('path', '/'),
                'type': 'article'
            }
            save_json(os.path.join(ARTICLES_DIR, f'{article["id"]}.json'), article)
            self._send_json(article, 201)
            notify_article_update()
            return

        if path == '/api/config':
            config = load_json(CONFIG_PATH, {})
            config.update(body)
            save_json(CONFIG_PATH, config)
            self._send_json({'ok': True, 'config': config})
            return

        if path == '/api/dirs':
            dirs = load_json(DIRS_PATH, [])
            action = body.get('action')
            if action == 'create':
                dir_path = body.get('path', '')
                if dir_path and dir_path not in dirs:
                    dirs.append(dir_path)
                    save_json(DIRS_PATH, dirs)
                self._send_json({'ok': True, 'dirs': dirs})
                notify_article_update()
            elif action == 'delete':
                dir_path = body.get('path', '')
                dirs = [d for d in dirs if d != dir_path]
                save_json(DIRS_PATH, dirs)
                self._send_json({'ok': True, 'dirs': dirs})
                notify_article_update()
            elif action == 'set':
                save_json(DIRS_PATH, body.get('dirs', []))
                self._send_json({'ok': True, 'dirs': body.get('dirs', [])})
                notify_article_update()
            else:
                self._send_json({'ok': True, 'dirs': dirs})
            return

        if path == '/api/upload/avatar':
            img_data = body.get('data', '')
            ext = body.get('ext', 'png')
            if not img_data:
                self._send_json({'error': 'no data'}, 400)
                return
            try:
                raw = base64.b64decode(img_data)
            except Exception:
                self._send_json({'error': 'invalid base64'}, 400)
                return
            assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
            os.makedirs(assets, exist_ok=True)
            name = f'avatar.{ext}'
            path_out = os.path.join(assets, name)
            with open(path_out, 'wb') as f:
                f.write(raw)
            self._send_json({'ok': True, 'url': f'/assets/{name}'})
            return

        if path == '/api/upload/bg':
            if not self._require_auth():
                return
            target = body.get('target', '')
            if target not in ('blog', 'admin'):
                self._send_json({'error': 'invalid target'}, 400)
                return
            ext = body.get('ext', '').lower()
            img_data = body.get('data', '')
            if not img_data or not ext:
                self._send_json({'error': 'missing data or ext'}, 400)
                return
            try:
                raw = base64.b64decode(img_data)
            except Exception:
                self._send_json({'error': 'invalid base64'}, 400)
                return

            max_size = 5 * 1024 * 1024
            if ext in ('mp4', 'webm', 'mov'):
                max_size = 200 * 1024 * 1024
            if len(raw) > max_size:
                self._send_json({'error': '文件过大'}, 400)
                return

            # Validate image resolution
            if ext in ('jpg', 'jpeg', 'png', 'gif', 'webp'):
                try:
                    from PIL import Image
                    import io
                    img = Image.open(io.BytesIO(raw))
                    w, h = img.size
                    if w < 800 or h < 600:
                        self._send_json({'error': f'图片分辨率至少 800x600，当前 {w}x{h}'}, 400)
                        return
                except ImportError:
                    pass
                except Exception:
                    pass

            # Validate video resolution
            if ext in ('mp4', 'webm', 'mov'):
                try:
                    import subprocess
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix='.' + ext, delete=False) as tmp:
                        tmp.write(raw)
                        tmp_path = tmp.name
                    result = subprocess.run(
                        ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                         '-show_entries', 'stream=width,height', '-of', 'csv=p=0',
                         tmp_path],
                        capture_output=True, text=True, timeout=10
                    )
                    os.unlink(tmp_path)
                    if result.returncode == 0 and result.stdout.strip():
                        parts = result.stdout.strip().split(',')
                        w, h = int(parts[0]), int(parts[1])
                        if w < 640 or h < 360:
                            self._send_json({'error': f'视频分辨率至少 640x360，当前 {w}x{h}'}, 400)
                            return
                except Exception:
                    pass

            assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
            os.makedirs(assets, exist_ok=True)
            name = f'bg-{target}.{ext}'
            path_out = os.path.join(assets, name)
            with open(path_out, 'wb') as f:
                f.write(raw)
            self._send_json({'ok': True, 'url': f'/assets/{name}'})
            return

        self.send_error(404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')
        body = self._read_body()

        if not self._require_auth():
            return

        if path.startswith('/api/articles/'):
            art_id = path.split('/')[-1]
            art_path = os.path.join(ARTICLES_DIR, f'{art_id}.json')
            if not os.path.exists(art_path):
                self._send_json({'error': 'not found'}, 404)
                return
            with open(art_path, 'r', encoding='utf-8') as f:
                article = json.load(f)
            article.update({k: v for k, v in body.items() if k != 'id'})
            save_json(art_path, article)
            self._send_json(article)
            notify_article_update()
            return

        self.send_error(404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/')

        if not self._require_auth():
            return

        if path.startswith('/api/articles/'):
            art_id = path.split('/')[-1]
            art_path = os.path.join(ARTICLES_DIR, f'{art_id}.json')
            if os.path.exists(art_path):
                trash_dir = os.path.join(DATA_DIR, 'trash')
                os.makedirs(trash_dir, exist_ok=True)
                os.rename(art_path, os.path.join(trash_dir, f'{art_id}.json'))
                self._send_json({'ok': True})
                notify_article_update()
            else:
                self._send_json({'error': 'not found'}, 404)
            return

        self.send_error(404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def log_message(self, format, *args):
        pass  # suppress logs

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 3000))
    server = ThreadingHTTPServer(('0.0.0.0', port), BlogHandler)
    print(f'Blog server running on http://0.0.0.0:{port}')
    server.serve_forever()
