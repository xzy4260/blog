import threading

_article_version = 0
_version_lock = threading.Lock()


def notify_article_update():
    global _article_version
    with _version_lock:
        _article_version += 1


def get_version():
    with _version_lock:
        return _article_version
