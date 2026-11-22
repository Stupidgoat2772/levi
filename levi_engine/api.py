#!/usr/bin/env python3
"""Tiny HTTP API for Levi.  python3 -m levi_engine.api --port 8777"""
from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import query, users


def _resolve_request_user(handler):
    """Resolve identity server-side; optionally accept a trusted proxy header.

    The header is ignored unless ``LEVI_TRUST_USER_HEADER=1``.  Even then, it
    must be set by an authenticated local proxy or gateway after it has
    validated the real account.  The browser and the model must not be allowed
    to choose their own user id.
    """
    headers = getattr(handler, "headers", None)
    value = None
    if headers is not None and os.environ.get("LEVI_TRUST_USER_HEADER") == "1":
        value = headers.get("X-Levi-User") or headers.get("x-levi-user")
    return users.resolve_user(explicit=value, strict=bool(value))


class Handler(BaseHTTPRequestHandler):
    def _request_user(self):
        return _resolve_request_user(self)

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Levi-User")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/help"):
                return self._send({"name": "levi-monster", "endpoints": [
                    "/whoami", "/users", "/user/notebook", "/stats", "/doctor",
                    "/verse?ref=John 3:16", "/interlinear?ref=John 3:16",
                    "/search?q=living water&limit=20", "/word?q=H7307",
                    "/crossref?ref=Rom 8:28", "/context?ref=John 3:16",
                    "/language?ref=Daniel 2:4", "/commentary?ref=John 3:16",
                    "/topic?q=grace", "/purpose?ref=Ezekiel 27", "/overlap?book=Romans",
                    "/character?q=Moses", "/ancient?ref=Genesis 1:1", "/notes",
                    "/sefaria?ref=Genesis 1:1", "/random", "/overview",
                    "/sefirot/recall?q=logos&depth=2", "/sefirot/trace?node=logos-creation-and-incarnation",
                    "/sefirot/path?from=3&to=4", "/sefirot/review?limit=10",
                    "/sefirot/show?node=1", "/sefirot/list", "/sefirot/stats",
                    "/sefirot/threads", "/sefirot/mesh?ref=John 6:35&depth=1",
                    "POST /sefirot/add", "POST /sefirot/link", "POST /sefirot/unlink",
                    "POST /sefirot/scan", "POST /user/remember"]})
            if u.path == "/whoami":
                return self._send({"ok": True, "user": users.whoami(_resolve_request_user(self)),
                                   "trusted_user_header": os.environ.get("LEVI_TRUST_USER_HEADER") == "1"})
            if u.path == "/users":
                return self._send({"ok": True, "default_user": users.load_registry()["default_user"],
                                   "users": users.list_users()})
            if u.path == "/user/notebook":
                current = _resolve_request_user(self)
                return self._send(users.read_notebook(current, ensure=True))
            if u.path == "/doctor":
                return self._send(query.doctor())
            if u.path == "/overview":
                current = _resolve_request_user(self)
                return self._send(query.overview(user_id=current["id"]))
            if u.path == "/stats":
                return self._send(query.stats())
            if u.path == "/verse":
                data = query.get_verse(q.get("ref", ""))
                return self._send(data, 200 if data else 404)
            if u.path == "/interlinear":
                data = query.interlinear(q.get("ref", ""))
                return self._send(data, 200 if data else 404)
            if u.path == "/search":
                return self._send(query.search(q.get("q", ""), limit=int(q.get("limit", 20)),
                                               testament=q.get("testament"), book=q.get("book"),
                                               translation=q.get("translation")))
            if u.path == "/word":
                return self._send(query.word_lookup(q.get("q", ""), limit=int(q.get("limit", 30))))
            if u.path == "/crossref":
                return self._send(query.crossrefs(q.get("ref", ""), limit=int(q.get("limit", 30))))
            if u.path == "/context":
                current = _resolve_request_user(self)
                return self._send(query.context(q.get("ref", ""), user_id=current["id"]))
            if u.path == "/language":
                data = query.language(q.get("ref", ""))
                return self._send(data, 200 if data else 404)
            if u.path == "/commentary":
                return self._send(query.commentary(q.get("ref", "")))
            if u.path == "/topic":
                return self._send(query.topic_search(q.get("q", "")))
            if u.path == "/purpose":
                data = query.purpose(q.get("ref", ""))
                return self._send(data, 200 if data else 404)
            if u.path == "/chunks":
                return self._send(query.chunks(q.get("ref", "")))
            if u.path == "/overlap":
                return self._send(query.book_overlap(q.get("book", ""), limit=int(q.get("limit", 15))))
            if u.path == "/character":
                return self._send(query.character_search(q.get("q", ""), limit=int(q.get("limit", 20))))
            if u.path == "/ancient":
                v = query.get_verse(q.get("ref", ""))
                return self._send((v or {}).get("ancient_versions", []))
            if u.path == "/notes":
                return self._send(query.list_notes(ref=q.get("ref"), limit=int(q.get("limit", 50))))
            if u.path.startswith("/sefirot/"):
                from . import sefirot
                current = _resolve_request_user(self)
                uid = current["id"]
                action = u.path[len("/sefirot/"):]
                if action == "recall":
                    return self._send(sefirot.recall(
                        q.get("q", q.get("query", "")), ref=q.get("ref"),
                        depth=int(q.get("depth", 1)), limit=int(q.get("limit", 20)),
                        kind=q.get("kind"), tag=q.get("tag"), user_id=uid))
                if action == "trace":
                    return self._send(sefirot.trace(q.get("node", ""),
                                                    depth=int(q.get("depth", 3)),
                                                    user_id=uid))
                if action == "path":
                    return self._send(sefirot.find_path(
                        q.get("from", q.get("source", "")),
                        q.get("to", q.get("target", "")),
                        max_depth=int(q.get("depth", 6)), user_id=uid))
                if action == "review":
                    return self._send(sefirot.review(limit=int(q.get("limit", 10)),
                                                     user_id=uid))
                if action in ("show", "node"):
                    return self._send(sefirot.show(q.get("node", ""), user_id=uid)
                                      or {"error": "not found"}, 404)
                if action == "list":
                    return self._send(sefirot.list_nodes(
                        kind=q.get("kind"), tag=q.get("tag"), limit=int(q.get("limit", 50)),
                        user_id=uid))
                if action == "stats":
                    return self._send(sefirot.stats())
                if action == "threads":
                    return self._send(sefirot.threads(limit=int(q.get("limit", 50)),
                                                      user_id=uid))
                if action == "mesh":
                    return self._send(sefirot.mesh(q.get("ref", ""), limit=int(q.get("limit", 100)),
                                                   depth=int(q.get("depth", 1)), user_id=uid))
                if action == "export":
                    return self._send({"format": "mermaid",
                                       "mermaid": sefirot.export_mermaid(
                                           q.get("node", ""), depth=int(q.get("depth", 3)),
                                           user_id=uid)})
                return self._send({"error": f"unknown Sefirot endpoint: {action}"}, 404)
            if u.path == "/sefaria":
                from . import sefaria
                return self._send(sefaria.fetch_verse(q.get("ref", "")))
            if u.path == "/books":
                return self._send(query.books())
            if u.path == "/sources":
                return self._send(query.sources())
            if u.path == "/random":
                return self._send(query.random_verse() or {})
            return self._send({"error": "not found"}, 404)
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        except Exception as exc:
            return self._send({"error": str(exc)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            data = self._read_json()
            current = _resolve_request_user(self)
            uid = current["id"]
            from . import sefirot
            if u.path in ("/user/remember", "/sefirot/remember"):
                return self._send(users.remember(
                    current, data.get("text", ""), section=data.get("section", "Personal context"),
                    title=data.get("title", ""), refs=data.get("refs") or [],
                    tags=data.get("tags") or []), 201)
            if u.path == "/sefirot/add":
                return self._send(sefirot.create_node(
                    title=data.get("title", ""), body=data.get("body", ""),
                    refs=data.get("refs") or [], tags=data.get("tags") or [],
                    kind=data.get("kind", "insight"), parent_id=data.get("parent_id"),
                    confidence=data.get("confidence", "exploratory"),
                    source=data.get("source", "levi"), slug=data.get("slug"),
                    meta=data.get("meta"), user_id=uid), 201)
            if u.path == "/sefirot/link":
                return self._send(sefirot.add_link(
                    data.get("from_node"), to_node=data.get("to_node"),
                    to_ref=data.get("to_ref"), relation=data.get("relation", "see-also"),
                    note=data.get("note", ""), weight=data.get("weight", 1.0),
                    source=data.get("source", "levi"), user_id=uid), 201)
            if u.path == "/sefirot/update":
                return self._send(sefirot.update_node(
                    data.get("node"), title=data.get("title"), body=data.get("body"),
                    refs=data.get("refs", sefirot._UNSET), tags=data.get("tags", sefirot._UNSET),
                    kind=data.get("kind"), confidence=data.get("confidence"),
                    parent_id=data.get("parent_id", sefirot._UNSET), user_id=uid))
            if u.path == "/sefirot/unlink":
                return self._send(sefirot.unlink(data.get("link_id"), user_id=uid))
            if u.path == "/sefirot/archive":
                return self._send(sefirot.archive_node(data.get("node"), user_id=uid))
            if u.path == "/sefirot/scan":
                include_users = data.get("include_users")
                if include_users is None:
                    include_users = data.get("path") is None
                return self._send(sefirot.scan(
                    data.get("path"), archive_missing=data.get("archive_missing", True),
                    include_users=bool(include_users)))
            return self._send({"error": "not found"}, 404)
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        except Exception as exc:
            return self._send({"error": str(exc)}, 500)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Levi API on http://{args.host}:{args.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
