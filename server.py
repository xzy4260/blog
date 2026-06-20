#!/usr/bin/env python3
import os
from http.server import ThreadingHTTPServer
from app.handler import BlogHandler

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 3000))
    host = os.environ.get('HOST', '0.0.0.0')
    server = ThreadingHTTPServer((host, port), BlogHandler)
    print(f'Blog server running on http://{host}:{port}')
    server.serve_forever()
