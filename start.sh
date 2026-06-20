#!/bin/sh
cd "$(dirname "$0")"
nohup python3 server.py > /tmp/blog_serv.log 2>&1 &
