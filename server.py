#!/usr/bin/env python3
# =====================================================================
#  DEPOT — offline chat server (v2)
#  Runs on the Raspberry Pi at http://10.42.0.1  (port 80)
# =====================================================================
#
# WHAT IS THIS FILE?
#   This is the Python program that is the "brain" of DEPOT.
#   Whenever someone opens the chat on their phone, this program:
#     1) serves them the chat web-page (HTML + JS)
#     2) listens for new messages, and
#     3) pushes those messages to everyone else's phone the INSTANT
#        they are sent (real-time, no refreshing).
#
# HOW DOES THE "REAL-TIME" PUSH WORK?
#   Via Server-Sent Events (SSE).
#
#   A WebSocket is a two-way phone call between browser and server.
#   SSE is like a radio station: the Pi keeps a permanent, open connection
#   to every phone's browser and "broadcasts" new messages out. The phone
#   can only LISTEN, but it just broadcasts messages by making a simple
#   HTTP POST request to /api/send (which we do anyway below).
#
#   Why SSE and not WebSockets? We tried WebSockets first (flask-sock).
#   On the Pi 1 hardware it silently failed to broadcast to other clients —
#   we proved it with an automated 2-client test on loopback. SSE with
#   Python threads on the Pi is rock-solid and is what we now use.
#
# HOW DOES THE CHAT SURVIVE A REBOOT / REFRESH?
#   Many messages get saved into a little database file (SQLite) on the Pi's
#   SD card. SQLite is a "file-backed database" — one file, no server needed.
#   On a refresh, the client is told the highest ID message it already has
#   (localStorage.depot_lastid) so it only fetches NEW ones. On reboot, the
#   database is still there, so chat history comes back too.
#
# =====================================================================

# ---------------------------------------------------------------------
# Imports - libraries (pre-written code) we need
# ---------------------------------------------------------------------
import json        # helps encode/decode messages between server and browsers
import queue       # a "waiting line" — used to park messages for each client
import pathlib     # nice way to handle file paths
import sqlite3     # mini database (one .db file on the Pi's SD card)
import threading   # lets multiple phones talk at the same time
import time        # timestamps for messages

# Flask = the mini web framework. It makes serving web pages + APIs easy.
from flask import Flask, request, jsonify, Response, redirect, send_from_directory

# ---------------------------------------------------------------------
# Settings — the "knobs" you might want to tweak
# ---------------------------------------------------------------------
DB = pathlib.Path("/home/netpie/depot/depot.db")     # SQLite chat log file
STATIC = "/home/netpie/depot/static"                 # folder with the web UI
MAX_HISTORY = 500                                    # max chat lines to load on refresh

# Create the Flask "app". Think of it as the web server itself.
app = Flask("depot", static_folder=STATIC, static_url_path="/static")

# ---------------------------------------------------------------------
# The "hub" — a map of every currently-connected phone
# ---------------------------------------------------------------------
# Imagine a desk operator taking calls. Every phone that opens the chat is
# like a caller; we keep a little notepad with: their ID, name, and a mailbox
# (the queue) to drop messages into. "listeners" IS that notepad.
listeners = {}     #  id  ->  { "user": nickname, "q": queue }
seq = [0]          # simple counter so each client gets a unique number
lock = threading.Lock()    # a "traffic light" so multiple phones updating at
                           # the same time don't overwrite each other's notes

# ---------------------------------------------------------------------
# SQLite helpers — the save / load / wipe functions
# ---------------------------------------------------------------------
def db():
    """Open the chat log. Every write/read uses a fresh short connection —
    that's the safe way with SQLite when multiple threads are active."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row   # lets the row be accessed like a dict
    return conn

def init_db():
    """Make the table if it doesn't exist yet (first ever run)."""
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,   -- auto-numbered
            user TEXT NOT NULL,                     -- who wrote it
            text TEXT NOT NULL,                     -- what they wrote
            ts REAL NOT NULL)""")                   -- when (unix time)

def push_message(user, text):
    """Save a new message into the database and return its info (incl. its id)."""
    ts = time.time()
    with db() as c:
        c.execute("INSERT INTO messages (user, text, ts) VALUES (?,?,?)",
                  (user, text, ts))
        row = c.execute(
            "SELECT last_insert_rowid() id, user, text, ts "
            "FROM messages WHERE id=last_insert_rowid()").fetchone()
    return dict(row)

def get_history(limit=MAX_HISTORY, after_id=0):
    """Read messages. If after_id is given, only return NEWER ones
    (used when a client refreshes and only wants what it missed)."""
    with db() as c:
        rows = c.execute(
            "SELECT id, user, text, ts FROM messages WHERE id > ? LIMIT ?",
            (after_id, limit)).fetchall()
    return [dict(r) for r in rows]

# ---------------------------------------------------------------------
# SSE hub helpers — the functions every client-stream and every POST uses
# ---------------------------------------------------------------------
def register(user):
    """Add a new client. Give it an ID, a mailbox queue, and tell
    everyone ELSE that a new person joined."""
    q = queue.Queue(maxsize=500)
    with lock:
        seq[0] += 1
        listeners[seq[0]] = {"user": user, "q": q}
        cid = seq[0]
    broadcast({"type": "system", "text": f"{user} joined", "ts": time.time()},
              exclude=cid)
    return cid, q

def unregister(cid, user):
    """Remove a client when their browser connection closes. Tell the rest."""
    with lock:
        listeners.pop(cid, None)
    broadcast({"type": "system", "text": f"{user} left", "ts": time.time()})

def broadcast(payload, exclude=None):
    """Drop a message into EVERY connected phone's mailbox.
    exclude= lets us skip one specific client (e.g. when a phone joins,
    everyone else hears about it, but not that same phone — it already knows)."""
    data = json.dumps(payload)
    with lock:
        targets = [(cid, e["q"]) for cid, e in listeners.items() if cid != exclude]
    for cid, q in targets:
        try:
            q.put_nowait(data)          # put message in (won't block)
        except queue.Full:
            pass                        # if someone's mailbox overflows, skip it

# ---------------------------------------------------------------------
# THE SSE ENDPOINT — one persistent "radio channel" per client
# ---------------------------------------------------------------------
@app.route("/api/stream")
def stream():
    """A browser opens this URL and keeps it open FOREVER.
    Our job: keep feeding the browser new messages as they happen."""
    user = request.args.get("user", "anon")[:20]
    after = int(request.args.get("after", 0))   # "give me anything after this id"

    def gen():
        cid, q = register(user)
        try:
            # First, immediately send anything they missed since <after>.
            for m in get_history(after_id=after):
                yield f"data: {json.dumps({'type':'msg', **m})}\n\n"
            # Tell the browser 'connected' so it can light up the green dot.
            yield f"data: {json.dumps({'type':'connected','ts': time.time()})}\n\n"
            # Now just listen to the mailbox forever.
            while True:
                try:
                    data = q.get(timeout=25)              # wait for the next message
                    yield f"data: {data}\n\n"             # push it to the phone
                except queue.Empty:
                    yield ": keepalive\n\n"               # 25 s of silence → vote "yes, alive"
        finally:
            unregister(cid, user)                         # clean up when they leave

    resp = Response(gen(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache, no-store"
    resp.headers["X-Accel-Buffering"] = "no"              # don't buffer - real-time!
    return resp

# ---------------------------------------------------------------------
# POST endpoint — how messages are SENT
# ---------------------------------------------------------------------
@app.route("/api/send", methods=["POST"])
def send_msg():
    """A phone sends {"user": "A", "text": "hi"} → we save it and
    push it into everyone's mailbox (including the sender — saves us
    having to draw it on the client before we know its real id)."""
    data = request.get_json(force=True, silent=True) or {}
    user = str(data.get("user", ""))[:20] or "anon"     # cap name at 20 chars
    text = str(data.get("text", ""))[:2000].strip()     # cap message at 2000 chars
    if not text:
        return {"ok": False, "error": "empty"}, 400
    m = push_message(user, text)
    broadcast({"type": "msg", **m})
    return {"ok": True, **m}

# ---------------------------------------------------------------------
# POST endpoint — the "wipe the whole chat" big red button
# ---------------------------------------------------------------------
@app.route("/api/clear", methods=["POST"])
def clear_chat():
    """Called when someone presses the 🗑 button. Empty the SQLite table,
    and tell EVERY client to empty their screen immediately."""
    with db() as c:
        c.execute("DELETE FROM messages")
    broadcast({"type": "clear", "ts": time.time()})
    return jsonify({"ok": True, "ts": time.time()})

# ---------------------------------------------------------------------
# Static routes — serving the chat web page
# ---------------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")

@app.route("/<path:fname>")
def static_(fname):
    return send_from_directory(STATIC, fname)

@app.route("/favicon.ico")
def favicon():
    return ("", 204)      # no favicon — stops 404 errors in browser logs

# ---------------------------------------------------------------------
# Boot!
# ---------------------------------------------------------------------
init_db()

if __name__ == "__main__":
    print("[depot] server ready → http://10.42.0.1  (SSID: depot)")
    # threaded=True means "one Python thread per phone" — critical for
    # letting many people chat at once on this tiny Pi CPU.
    app.run(host="0.0.0.0", port=80, threaded=True)
