#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║   B E L M O N T   L A B S                                       ║
║   Stereo-Panel Amplification Nexus  ·  S.P.A.N.                 ║
║                                                                  ║
║   Spans YouTube video across multiple screens via mpv + yt-dlp  ║
║   Built-in remote control server — send URLs from your phone     ║
║   Run with --install to set up dependencies & desktop launcher   ║
╚══════════════════════════════════════════════════════════════════╝
"""

import sys
import os
import shutil
import subprocess
import threading
import socket
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser

# ┌─────────────────────────────────────────────────────────────────┐
# │  PATH RESOLUTION                                                 │
# └─────────────────────────────────────────────────────────────────┘
SEARCH_DIRS = [
    "/usr/bin", "/usr/local/bin", "/bin",
    os.path.expanduser("~/.local/bin"),
    "/usr/local/sbin", "/usr/sbin", "/sbin",
]

def find_binary(name: str):
    for d in SEARCH_DIRS:
        candidate = os.path.join(d, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return shutil.which(name)

def safe_env() -> dict:
    env = os.environ.copy()
    existing = env.get("PATH", "").split(":")
    extra    = [d for d in SEARCH_DIRS if d not in existing]
    env["PATH"] = ":".join(extra + existing)
    for var in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR",
                "XDG_SESSION_TYPE", "DBUS_SESSION_BUS_ADDRESS",
                "XDG_CURRENT_DESKTOP", "QT_QPA_PLATFORM"):
        if var in os.environ and var not in env:
            env[var] = os.environ[var]
    if "WAYLAND_DISPLAY" not in env and "DISPLAY" not in env:
        xdg_runtime = env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        if os.path.exists(os.path.join(xdg_runtime, "wayland-0")):
            env["WAYLAND_DISPLAY"] = "wayland-0"
        else:
            env["DISPLAY"] = ":0"
    return env

WEBSITE   = "https://www.belmontlabs.dev"
SPAN_PORT = 8765


# ┌─────────────────────────────────────────────────────────────────┐
# │  LOCAL IP DETECTION                                              │
# └─────────────────────────────────────────────────────────────────┘
def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ┌─────────────────────────────────────────────────────────────────┐
# │  REMOTE CONTROL WEB SERVER                                       │
# └─────────────────────────────────────────────────────────────────┘
REMOTE_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<title>S.P.A.N. Remote</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: #1a1a2e;
    color: #eaeaea;
    font-family: -apple-system, 'Segoe UI', sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 24px;
  }
  .card {
    background: #16213e;
    border-radius: 16px;
    padding: 32px 24px;
    width: 100%;
    max-width: 480px;
    box-shadow: 0 8px 32px rgba(0,0,0,0.4);
  }
  h1 { font-size: 2rem; font-weight: 800; letter-spacing: 0.15em; color: #eaeaea; text-align: center; }
  .subtitle { color: #e94560; font-style: italic; text-align: center; font-size: 0.8rem; margin-top: 4px; margin-bottom: 6px; }
  .lab { color: #7a7a9a; text-align: center; font-size: 0.72rem; margin-bottom: 28px; }
  label { display: block; font-size: 0.85rem; color: #7a7a9a; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.08em; }
  input[type=text] {
    width: 100%; background: #0f3460; border: 2px solid #0f3460;
    border-radius: 10px; color: #eaeaea; font-size: 1rem;
    padding: 14px 16px; outline: none; transition: border-color 0.2s;
    -webkit-appearance: none;
  }
  input[type=text]:focus { border-color: #e94560; }
  button {
    margin-top: 16px; width: 100%; background: #e94560; color: #fff;
    font-size: 1.1rem; font-weight: 700; border: none; border-radius: 10px;
    padding: 16px; cursor: pointer; letter-spacing: 0.08em;
    transition: background 0.15s, transform 0.1s;
    -webkit-tap-highlight-color: transparent;
  }
  button:active { background: #c73652; transform: scale(0.98); }
  .status { margin-top: 18px; text-align: center; font-size: 0.9rem; min-height: 1.4em; color: #4ecca3; }
  .divider { border: none; border-top: 1px solid #0f3460; margin: 24px 0; }
  .quick-label { font-size: 0.75rem; color: #7a7a9a; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 10px; }
  .history { display: flex; flex-direction: column; gap: 8px; max-height: 220px; overflow-y: auto; }
  .history-item {
    background: #0f3460; border-radius: 8px; padding: 10px 12px;
    font-size: 0.8rem; color: #aaa; cursor: pointer; word-break: break-all;
    transition: background 0.15s;
  }
  .history-item:active { background: #e94560; color: #fff; }
  .footer { margin-top: 20px; color: #3a3a5a; font-size: 0.7rem; text-align: center; }
</style>
</head>
<body>
<div class="card">
  <h1>S.P.A.N.</h1>
  <div class="subtitle">Stereo-Panel Amplification Nexus</div>
  <div class="lab">Belmont Labs &middot; Remote Transmitter</div>
  <label for="url">YouTube URL</label>
  <input type="text" id="url" placeholder="Paste YouTube link here&hellip;"
         inputmode="url" autocomplete="off" autocorrect="off"
         autocapitalize="none" spellcheck="false">
  <button onclick="transmit()">&#9654; TRANSMIT</button>
  <div class="status" id="status"></div>
  <hr class="divider">
  <div class="quick-label">Recent transmissions</div>
  <div class="history" id="history"></div>
</div>
<div class="footer">WEBSITE_PLACEHOLDER &middot; S.P.A.N. Remote v1.0</div>
<script>
const HISTORY_KEY = 'span_history';
function loadHistory() {
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]'); }
  catch { return []; }
}
function saveHistory(url) {
  let h = loadHistory().filter(u => u !== url);
  h.unshift(url);
  if (h.length > 10) h = h.slice(0, 10);
  localStorage.setItem(HISTORY_KEY, JSON.stringify(h));
}
function renderHistory() {
  const el = document.getElementById('history');
  const h = loadHistory();
  el.innerHTML = '';
  h.forEach(function(u) {
    const div = document.createElement('div');
    div.className = 'history-item';
    div.textContent = u;
    div.addEventListener('click', function() { setUrl(u); });
    el.appendChild(div);
  });
}
function setUrl(u) {
  document.getElementById('url').value = u;
}
async function transmit() {
  const url = document.getElementById('url').value.trim();
  const status = document.getElementById('status');
  if (!url) { status.textContent = 'No URL entered'; return; }
  status.textContent = 'Transmitting...';
  try {
    const r = await fetch('/play', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({url})
    });
    const d = await r.json();
    if (d.ok) {
      status.textContent = 'Transmission accepted!';
      saveHistory(url);
      renderHistory();
      setTimeout(() => { status.textContent = ''; }, 3000);
    } else {
      status.textContent = 'Error: ' + (d.error || 'Unknown');
    }
  } catch(e) {
    status.textContent = 'Could not reach S.P.A.N. - same Wi-Fi?';
  }
}
document.getElementById('url').addEventListener('keydown', e => {
  if (e.key === 'Enter') transmit();
});
renderHistory();
</script>
</body>
</html>"""


def start_remote_server(app_ref):
    """Minimal stdlib HTTP server — no Flask needed. Daemon thread."""
    import http.server
    import json

    class SPANHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # suppress console noise

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                page = REMOTE_PAGE.replace(
                    "WEBSITE_PLACEHOLDER", WEBSITE).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/play":
                length = int(self.headers.get("Content-Length", 0))
                body   = self.rfile.read(length)
                try:
                    data = json.loads(body)
                    url  = data.get("url", "").strip()
                    if not url:
                        raise ValueError("empty url")
                    app_ref.after(0, lambda u=url: app_ref.remote_play(u))
                    resp = json.dumps({"ok": True}).encode()
                    self.send_response(200)
                except Exception as e:
                    resp = json.dumps({"ok": False, "error": str(e)}).encode()
                    self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
            else:
                self.send_response(404)
                self.end_headers()

    server = http.server.HTTPServer(("0.0.0.0", SPAN_PORT), SPANHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()


# ┌─────────────────────────────────────────────────────────────────┐
# │  INSTALLER  (python3 span.py --install)                         │
# └─────────────────────────────────────────────────────────────────┘
DESKTOP_ENTRY = """\
[Desktop Entry]
Name=S.P.A.N.
GenericName=Stereo-Panel Amplification Nexus
Comment=Belmont Labs · YouTube multi-screen player
Exec={python3} {script_path}
Icon=mpv
Terminal=false
Type=Application
Categories=AudioVideo;Video;Player;
Keywords=youtube;multiscreen;span;mpv;belmont;
Path={home}
"""

def run_installer():
    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║   B E L M O N T   L A B S  —  S . P . A . N .              ║")
    print("║   Stereo-Panel Amplification Nexus  ·  Installer            ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print()

    print("[ 1/4 ]  Installing system dependencies via dnf...")
    try:
        subprocess.run(
            ["sudo", "dnf", "install", "-y", "mpv", "yt-dlp",
             "python3-tkinter", "python3-qrcode", "python3-pillow"],
            check=True
        )
        print("         ✔  Dependencies installed.")
    except subprocess.CalledProcessError:
        print("         ⚠  dnf failed for some packages, trying pip for qrcode...")
        subprocess.run(["pip3", "install", "--user", "qrcode[pil]"], check=False)

    print()
    print("[ 2/4 ]  Updating yt-dlp to latest version...")
    ytdlp_path = shutil.which("yt-dlp")
    if ytdlp_path:
        try:
            subprocess.run(["sudo", ytdlp_path, "-U"], check=False)
            print("         ✔  yt-dlp updated.")
        except Exception as e:
            print(f"         ⚠  yt-dlp self-update failed (non-fatal): {e}")

    print()
    print("[ 3/4 ]  Installing S.P.A.N. to ~/.local/bin ...")
    bin_dir     = os.path.expanduser("~/.local/bin")
    os.makedirs(bin_dir, exist_ok=True)
    script_dest = os.path.join(bin_dir, "span")
    shutil.copy2(os.path.abspath(__file__), script_dest)
    os.chmod(script_dest, 0o755)
    print(f"         ✔  Installed to {script_dest}")

    print()
    print("[ 4/4 ]  Creating .desktop launcher...")
    apps_dir     = os.path.expanduser("~/.local/share/applications")
    os.makedirs(apps_dir, exist_ok=True)
    desktop_path = os.path.join(apps_dir, "span-belmont.desktop")
    python3_path = find_binary("python3") or "/usr/bin/python3"
    with open(desktop_path, "w") as f:
        f.write(DESKTOP_ENTRY.format(
            python3=python3_path,
            script_path=script_dest,
            home=os.path.expanduser("~"),
        ))
    print(f"         ✔  Launcher written to {desktop_path}")

    print()
    print("══════════════════════════════════════════════════════════════")
    print("  S.P.A.N. installation complete!")
    print()
    print("  Launch:  span   or search 'S.P.A.N.' in KDE/GNOME")
    print(f"  {WEBSITE}")
    print("══════════════════════════════════════════════════════════════")
    print()


# ┌─────────────────────────────────────────────────────────────────┐
# │  COLOUR PALETTE                                                  │
# └─────────────────────────────────────────────────────────────────┘
BG        = "#1a1a2e"
PANEL     = "#16213e"
ACCENT    = "#0f3460"
HIGHLIGHT = "#e94560"
TEXT      = "#eaeaea"
MUTED     = "#7a7a9a"
SUCCESS   = "#4ecca3"


# ┌─────────────────────────────────────────────────────────────────┐
# │  DEPENDENCY CHECK                                                │
# └─────────────────────────────────────────────────────────────────┘
def check_deps():
    return [name for name in ("mpv", "yt-dlp") if not find_binary(name)]


# ┌─────────────────────────────────────────────────────────────────┐
# │  MPV COMMAND BUILDER                                             │
# └─────────────────────────────────────────────────────────────────┘
def build_mpv_cmd(video_url: str, audio_url: str, mode: str,
                  span_w: int, span_h: int, span_x: int, span_y: int,
                  stretch: bool = True) -> list[str]:
    mpv = find_binary("mpv") or "mpv"

    cmd = [mpv, video_url]
    if audio_url and audio_url != video_url:
        cmd.append(f"--audio-file={audio_url}")

    session_type    = os.environ.get("XDG_SESSION_TYPE", "").lower()
    wayland_display = os.environ.get("WAYLAND_DISPLAY", "")
    if wayland_display or session_type == "wayland":
        cmd += ["--vo=gpu", "--gpu-context=wayland"]
    else:
        cmd += ["--vo=gpu", "--gpu-context=x11egl"]

    if mode == "Span both screens":
        cmd += ["--no-border", f"--geometry={span_w}x{span_h}+{span_x}+{span_y}"]
    elif mode == "Fullscreen – Screen 1":
        cmd += ["--fullscreen", "--fs-screen=0", "--screen=0"]
    elif mode == "Fullscreen – Screen 2":
        cmd += ["--fullscreen", "--fs-screen=1", "--screen=1"]
    elif mode == "Windowed – Screen 1":
        cmd += ["--screen=0", "--geometry=1280x720+0+0"]
    elif mode == "Windowed – Screen 2":
        cmd += ["--screen=1", "--geometry=1280x720+0+0"]

    if stretch:
        cmd += ["--keepaspect=no", "--video-aspect-override=no"]

    cmd += [
        "--hwdec=auto",
        "--cache=yes",
        "--demuxer-max-bytes=300MiB",
        "--demuxer-max-back-bytes=150MiB",
        "--cache-pause=no",
        "--cache-pause-wait=1",
        "--demuxer-readahead-secs=60",
    ]
    return cmd


# ┌─────────────────────────────────────────────────────────────────┐
# │  STREAM RESOLVER                                                 │
# └─────────────────────────────────────────────────────────────────┘
def resolve_stream(page_url: str, quality: str, status_var) -> tuple:
    ytdlp = find_binary("yt-dlp") or "yt-dlp"
    max_h = {"Best available": None, "1080p": 1080,
             "720p": 720, "480p": 480}.get(quality)
    v_fmt = (f"bestvideo[height<={max_h}][ext=mp4]/bestvideo[height<={max_h}]/bestvideo"
             if max_h else "bestvideo[ext=mp4]/bestvideo")
    a_fmt = "bestaudio[ext=m4a]/bestaudio"

    status_var.set("⏳  Resolving stream URLs via yt-dlp…")

    def get_url(fmt):
        r = subprocess.run([
            ytdlp, "--no-playlist", "--format", fmt,
            "--print", "%(url)s",
            "--add-header",
            "User-Agent:Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
            page_url,
        ], capture_output=True, text=True, env=safe_env())
        lines = [l for l in r.stdout.strip().splitlines() if l.startswith("http")]
        return (lines[0] if lines else ""), r.stderr.strip()

    video_url, video_err = get_url(v_fmt)
    audio_url, audio_err = get_url(a_fmt)

    print(f"S.P.A.N. video → {video_url[:80] if video_url else 'NONE'}")
    print(f"S.P.A.N. audio → {audio_url[:80] if audio_url else 'NONE'}")

    if not video_url:
        status_var.set("⏳  Falling back to combined stream…")
        video_url, err = get_url("best[ext=mp4]/best")
        audio_url = video_url
        if not video_url:
            raise RuntimeError(f"All format attempts failed.\n{err[:300]}")

    if not audio_url:
        audio_url = video_url

    return video_url, audio_url


# ┌─────────────────────────────────────────────────────────────────┐
# │  PLAYBACK THREAD                                                 │
# └─────────────────────────────────────────────────────────────────┘
def launch_video(url, mode, quality, span_w, span_h, span_x, span_y,
                 stretch, status_var, btn):
    status_var.set("⏳  Engaging S.P.A.N. systems…")
    if btn:
        btn.config(state="disabled")
    try:
        video_url, audio_url = resolve_stream(url, quality, status_var)
        cmd = build_mpv_cmd(video_url, audio_url, mode,
                            span_w, span_h, span_x, span_y, stretch)
        print("S.P.A.N. launching:", " ".join(cmd[:5]), "…")

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=safe_env())
        status_var.set("▶  Signal acquired — transmission in progress")

        output_lines = []
        for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace").rstrip()
            print(line)
            output_lines.append(line)

        proc.wait()
        if proc.returncode != 0:
            tail = "\n".join(output_lines[-20:]) or "(no output)"
            status_var.set(f"✖  mpv exited with code {proc.returncode}")
            messagebox.showerror("S.P.A.N. — Transmission Failure",
                                 f"mpv exited with code {proc.returncode}.\n\n{tail}")
        else:
            status_var.set("✔  Transmission complete  ·  awaiting next signal")

    except RuntimeError as e:
        status_var.set("✖  Stream resolution failed")
        messagebox.showerror("S.P.A.N. — Resolution Failure", str(e))
    except FileNotFoundError as e:
        status_var.set(f"✖  System fault: {e}")
        messagebox.showerror("S.P.A.N. — Launch Failure", str(e))
    except Exception as e:
        status_var.set(f"✖  Unexpected anomaly: {e}")
        messagebox.showerror("S.P.A.N. — Error", str(e))
    finally:
        if btn:
            btn.config(state="normal")


# ┌─────────────────────────────────────────────────────────────────┐
# │  QR CODE HELPER                                                  │
# └─────────────────────────────────────────────────────────────────┘
def make_qr_image(url: str, size: int = 120):
    try:
        import qrcode
        from PIL import Image
        import io, base64, tkinter as tk

        qr = qrcode.QRCode(box_size=4, border=2,
                           error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(url)
        qr.make(fit=True)
        raw = qr.make_image(fill_color="#eaeaea", back_color="#16213e")

        # Unwrap qrcode wrapper to plain PIL Image
        if isinstance(raw, Image.Image):
            pil_img = raw
        elif hasattr(raw, "_img"):
            pil_img = raw._img
        else:
            buf = io.BytesIO()
            raw.save(buf, format="PNG")
            buf.seek(0)
            pil_img = Image.open(buf).copy()

        pil_img = pil_img.convert("RGB").resize((size, size), Image.LANCZOS)

        # Encode as PNG into base64 and load via Tkinter's native PhotoImage
        # — avoids the python3-pillow-tk dependency entirely
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue())
        return tk.PhotoImage(data=b64)

    except Exception as e:
        print(f"S.P.A.N. QR generation failed: {e}")
        return None


# ┌─────────────────────────────────────────────────────────────────┐
# │  GUI APPLICATION                                                 │
# └─────────────────────────────────────────────────────────────────┘
class SPANApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("S.P.A.N.  ·  Belmont Labs")
        self.configure(bg=BG)
        self.resizable(False, False)

        self._local_ip   = get_local_ip()
        self._remote_url = f"http://{self._local_ip}:{SPAN_PORT}"
        self._qr_image   = None

        missing = check_deps()
        if missing:
            messagebox.showerror(
                "S.P.A.N. — Missing Components",
                "The following tools must be installed:\n\n"
                + "\n".join(f"  • {m}" for m in missing)
                + "\n\nRun:  python3 span.py --install"
            )

        self._build_ui()
        self._start_server()

    # ── server ───────────────────────────────────────────────────────
    def _start_server(self):
        try:
            start_remote_server(self)
            self.status_var.set(
                f"S.P.A.N. systems nominal  ·  remote on {self._remote_url}")
        except Exception as e:
            self.status_var.set(f"⚠  Remote server failed to start: {e}")

    def remote_play(self, url: str):
        """Receives URL from HTTP server thread, runs in GUI thread via after()."""
        self.url_var.set(url)
        self.status_var.set("📡  Remote signal received — transmitting…")
        self._on_play(from_remote=True)

    # ── widget helpers ───────────────────────────────────────────────
    def _label(self, parent, text, size=10, muted=False):
        return tk.Label(parent, text=text, bg=BG,
                        fg=MUTED if muted else TEXT,
                        font=("Inter", size))

    def _entry(self, parent, textvariable=None, width=52):
        return tk.Entry(
            parent, bg=ACCENT, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=("Inter", 11),
            textvariable=textvariable, width=width,
            highlightthickness=1, highlightcolor=HIGHLIGHT,
            highlightbackground=ACCENT
        )

    def _combo(self, parent, values, textvariable, width=28):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Dark.TCombobox",
                        fieldbackground=ACCENT, background=ACCENT,
                        foreground=TEXT, arrowcolor=TEXT,
                        selectbackground=HIGHLIGHT, selectforeground=TEXT)
        return ttk.Combobox(
            parent, values=values, textvariable=textvariable,
            width=width, state="readonly", style="Dark.TCombobox",
            font=("Inter", 10)
        )

    # ── layout ───────────────────────────────────────────────────────
    def _build_ui(self):
        pad = dict(padx=18, pady=6)

        tk.Frame(self, bg=HIGHLIGHT, height=4).pack(fill="x")

        tk.Label(self, text="S.P.A.N.", bg=BG, fg=TEXT,
                 font=("Inter", 22, "bold")).pack(pady=(16, 0))
        tk.Label(self, text="Stereo-Panel Amplification Nexus",
                 bg=BG, fg=HIGHLIGHT,
                 font=("Inter", 10, "italic")).pack(pady=(0, 2))
        tk.Label(self, text="Belmont Labs  ·  Multi-Screen YouTube Player",
                 bg=BG, fg=MUTED, font=("Inter", 8)).pack(pady=(0, 10))

        # ── Remote control panel ──────────────────────────────────────
        remote_outer = tk.Frame(self, bg=PANEL, padx=12, pady=10)
        remote_outer.pack(fill="x", padx=18, pady=(0, 6))
        remote_inner = tk.Frame(remote_outer, bg=PANEL)
        remote_inner.pack(fill="x")

        info_col = tk.Frame(remote_inner, bg=PANEL)
        info_col.pack(side="left", fill="both", expand=True)

        tk.Label(info_col, text="📡  REMOTE TRANSMITTER",
                 bg=PANEL, fg=HIGHLIGHT,
                 font=("Inter", 9, "bold")).pack(anchor="w")

        self._remote_addr_var = tk.StringVar(value=self._remote_url)
        addr_lbl = tk.Label(info_col, textvariable=self._remote_addr_var,
                            bg=PANEL, fg=SUCCESS,
                            font=("Courier", 10, "bold"), cursor="hand2")
        addr_lbl.pack(anchor="w", pady=(4, 2))
        addr_lbl.bind("<Button-1>",
                      lambda _: webbrowser.open(self._remote_url))

        tk.Label(info_col,
                 text="Open on your phone to send URLs wirelessly",
                 bg=PANEL, fg=MUTED, font=("Inter", 8)).pack(anchor="w")

        tk.Button(
            info_col, text="Copy URL", bg=ACCENT, fg=TEXT,
            font=("Inter", 8), relief="flat", padx=8, pady=3,
            cursor="hand2", command=self._copy_remote_url
        ).pack(anchor="w", pady=(6, 0))

        # QR code (right side of remote panel)
        self._qr_label = tk.Label(remote_inner, bg=PANEL,
                                  text="QR loading…", fg=MUTED,
                                  font=("Inter", 7))
        self._qr_label.pack(side="right", padx=(12, 0))
        self.after(200, self._render_qr)

        # ── URL row ───────────────────────────────────────────────────
        url_frame = tk.Frame(self, bg=BG)
        url_frame.pack(fill="x", **pad)
        self._label(url_frame, "YouTube URL").pack(anchor="w")
        self.url_var = tk.StringVar()
        url_entry = self._entry(url_frame, textvariable=self.url_var, width=60)
        url_entry.pack(fill="x", pady=(4, 0))
        url_entry.bind("<Control-a>",
                       lambda e: (url_entry.select_range(0, "end"), "break"))

        # ── Mode + Quality ────────────────────────────────────────────
        opts = tk.Frame(self, bg=BG)
        opts.pack(fill="x", **pad)

        left = tk.Frame(opts, bg=BG)
        left.pack(side="left", padx=(0, 16))
        self._label(left, "Display mode").pack(anchor="w")
        self.mode_var = tk.StringVar(value="Span both screens")
        mc = self._combo(left, [
            "Span both screens",
            "Fullscreen – Screen 1", "Fullscreen – Screen 2",
            "Windowed – Screen 1",   "Windowed – Screen 2",
        ], self.mode_var, width=22)
        mc.pack(anchor="w", pady=(4, 0))
        mc.bind("<<ComboboxSelected>>", self._on_mode_change)

        right = tk.Frame(opts, bg=BG)
        right.pack(side="left")
        self._label(right, "Quality").pack(anchor="w")
        self.quality_var = tk.StringVar(value="Best available")
        self._combo(right, ["Best available", "1080p", "720p", "480p"],
                    self.quality_var, width=14).pack(anchor="w", pady=(4, 0))

        # ── Span geometry ─────────────────────────────────────────────
        self.span_frame = tk.Frame(self, bg=BG)
        self.span_frame.pack(fill="x", padx=18, pady=(2, 0))
        sg = self.span_frame

        self._label(sg, "Combined resolution & offset  (Width × Height + X + Y)",
                    muted=True).pack(anchor="w")
        geo_row = tk.Frame(sg, bg=BG)
        geo_row.pack(anchor="w", pady=(4, 0))

        self.span_w = tk.IntVar(value=3840)
        self.span_h = tk.IntVar(value=1080)
        self.span_x = tk.IntVar(value=-1920)
        self.span_y = tk.IntVar(value=0)

        for lbl, var, w, lo in [("W", self.span_w, 6, 0),   ("H", self.span_h, 6, 0),
                                 ("X", self.span_x, 6, -9999), ("Y", self.span_y, 6, -9999)]:
            tk.Label(geo_row, text=lbl, bg=BG, fg=MUTED,
                     font=("Inter", 9)).pack(side="left", padx=(0, 2))
            tk.Spinbox(geo_row, from_=lo, to=9999, textvariable=var,
                       width=w, bg=ACCENT, fg=TEXT, buttonbackground=PANEL,
                       relief="flat", font=("Inter", 10),
                       insertbackground=TEXT).pack(side="left", padx=(0, 10))

        self._label(sg,
            "Tip: screen 2 left of screen 1 → W=3840 H=1080 X=-1920 Y=0  |  side-by-side equal → X=0",
            muted=True, size=8).pack(anchor="w", pady=(2, 0))

        self.stretch_var = tk.BooleanVar(value=True)
        stretch_row = tk.Frame(sg, bg=BG)
        stretch_row.pack(anchor="w", pady=(6, 0))
        tk.Checkbutton(
            stretch_row,
            text="Stretch video to fill window  (removes black bars)",
            variable=self.stretch_var,
            bg=BG, fg=TEXT, selectcolor=ACCENT,
            activebackground=BG, activeforeground=TEXT,
            font=("Inter", 10)
        ).pack(side="left")

        tk.Frame(self, bg=ACCENT, height=1).pack(fill="x", padx=18, pady=12)

        self.play_btn = tk.Button(
            self, text="▶  TRANSMIT",
            bg=HIGHLIGHT, fg=TEXT,
            font=("Inter", 12, "bold"), relief="flat",
            activebackground="#c73652", activeforeground=TEXT,
            padx=36, pady=8, cursor="hand2",
            command=self._on_play
        )
        self.play_btn.pack(pady=(0, 8))

        link = tk.Label(self, text="www.belmontlabs.dev",
                        bg=BG, fg=ACCENT,
                        font=("Inter", 8, "underline"), cursor="hand2")
        link.pack(pady=(0, 6))
        link.bind("<Button-1>", lambda _: webbrowser.open(WEBSITE))
        link.bind("<Enter>",    lambda _: link.config(fg=HIGHLIGHT))
        link.bind("<Leave>",    lambda _: link.config(fg=ACCENT))

        self.status_var = tk.StringVar(
            value="S.P.A.N. systems nominal  ·  awaiting transmission coordinates")
        tk.Label(self, textvariable=self.status_var,
                 bg=PANEL, fg=SUCCESS,
                 font=("Inter", 9), anchor="w",
                 padx=12, pady=6).pack(fill="x", side="bottom")

        self.bind("<Return>", lambda _: self._on_play())

    def _render_qr(self):
        img = make_qr_image(self._remote_url, size=120)
        if img:
            self._qr_image = img
            self._qr_label.config(image=img, text="")
        else:
            self._qr_label.config(
                text="Run --install\nfor QR code", fg=MUTED)

    def _copy_remote_url(self):
        self.clipboard_clear()
        self.clipboard_append(self._remote_url)
        self.status_var.set(f"✔  Copied {self._remote_url} to clipboard")
        self.after(3000, lambda: self.status_var.set(
            f"S.P.A.N. systems nominal  ·  remote on {self._remote_url}"))

    def _on_mode_change(self, _=None):
        if self.mode_var.get() == "Span both screens":
            self.span_frame.pack(fill="x", padx=18, pady=(2, 0))
        else:
            self.span_frame.pack_forget()
        self.update_idletasks()
        self.geometry("")

    def _on_play(self, from_remote=False):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("S.P.A.N.",
                                   "No transmission coordinates detected.\n"
                                   "Please paste a YouTube URL.")
            return
        if "youtube.com" not in url and "youtu.be" not in url:
            if not from_remote:
                if not messagebox.askyesno("S.P.A.N. — Unusual Signal",
                        "This doesn't appear to be a YouTube URL.\n"
                        "Attempt transmission anyway?"):
                    return

        threading.Thread(
            target=launch_video,
            args=(
                url,
                self.mode_var.get(),
                self.quality_var.get(),
                self.span_w.get(), self.span_h.get(),
                self.span_x.get(), self.span_y.get(),
                self.stretch_var.get(),
                self.status_var,
                self.play_btn,
            ),
            daemon=True
        ).start()


# ┌─────────────────────────────────────────────────────────────────┐
# │  ENTRY POINT                                                     │
# └─────────────────────────────────────────────────────────────────┘
if __name__ == "__main__":
    if "--install" in sys.argv:
        run_installer()
    else:
        app = SPANApp()
        app.mainloop()