#!/usr/bin/env python3
"""Pomodoro Pixel - timer pomodoro dengan karakter pixel art yang ikut fokus.

Hanya memakai pustaka bawaan Python (Tkinter). Jalankan:  python pomodoro_pixel.py
Fitur: pilih karakter & latar, nama tugas + kategori, timer 25/50 menit,
jeda/lanjutkan/berhenti (dengan konfirmasi), istirahat otomatis tiap 4 sesi,
efek suara, rekap ala Strava, pop-up mini ala bongo cat, minimize & keluar.
"""
import json, os, random, shutil, struct, subprocess, sys, tempfile, time, wave
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta

# ---------------------------------------------------------------- konfigurasi
BLUE, INK, GREEN, CREAM = "#7f97db", "#111111", "#22ee66", "#dbe8c4"
RED, YEL, WHITE, MUTED = "#f01414", "#ffc83a", "#ffffff", "#555555"
SEL = "#ff4d97"          # warna tombol terpilih / tab aktif
FONT, PIXEL, SCALE = "Consolas", False, 1.0     # diisi otomatis oleh setup_font()
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
# font pixel yang dikenali (nama: faktor ukuran). Taruh file .ttf/.otf di folder "fonts/" di samping script.
PIXEL_FONTS = {"Pixelify Sans": 1.0, "Silkscreen": 1.0, "Press Start 2P": 0.6, "VT323": 1.3,
               "Determination Mono": 1.0, "Pixel Operator": 1.0, "Jersey 10": 1.3}
CATS = ["Belajar", "Kerja", "Coding", "Membaca", "Lainnya"]
SHORT_BREAK, LONG_BREAK = 5 * 60, 15 * 60
DATA_FILE = os.path.join(os.path.expanduser("~"), ".pomodoro_pixel.json")
DAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]


def F(size, bold=True):
    # font pixel tidak dibuat tebal supaya pikselnya tetap tajam
    return (FONT, max(7, round(size * SCALE)), "bold" if bold and not PIXEL else "normal")


def font_family(path):
    """Baca nama keluarga font dari tabel 'name' file TTF/OTF."""
    with open(path, "rb") as f:
        d = f.read()
    n = struct.unpack(">H", d[4:6])[0]
    for i in range(n):
        tag, _, off, _ = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
        if tag == b"name":
            cnt, so = struct.unpack(">HH", d[off + 2:off + 6])
            names = {}
            for j in range(cnt):
                pid, _, _, nid, ln, o = struct.unpack(">6H", d[off + 6 + 12 * j:off + 18 + 12 * j])
                raw = d[off + so + o:off + so + o + ln]
                names.setdefault(nid, raw.decode("utf-16-be" if pid in (0, 3) else "latin-1", "ignore"))
            return names.get(1) or names.get(16)
    return None


def font_dirs():
    """Folder pencarian font: folder script, serta subfolder bernama font/fonts (huruf besar-kecil bebas).
    Mendukung juga versi .exe hasil PyInstaller (sys._MEIPASS dan folder .exe)."""
    bases = [os.path.dirname(os.path.abspath(__file__))]
    if getattr(sys, "frozen", False):
        bases += [getattr(sys, "_MEIPASS", ""), os.path.dirname(sys.executable)]
    out = []
    for b in dict.fromkeys(x for x in bases if x and os.path.isdir(x)):
        out.append(b)
        for d in os.listdir(b):
            if d.lower() in ("font", "fonts") and os.path.isdir(os.path.join(b, d)):
                out.append(os.path.join(b, d))
    return out


def load_font_files():
    """Pasang font dari folder fonts/. Return (daftar keluarga, True bila perlu restart)."""
    fams, restart = [], False
    files = [(d, fn) for d in font_dirs() for fn in sorted(os.listdir(d)) if fn.lower().endswith((".ttf", ".otf"))]
    for d, fn in files:
        path = os.path.join(d, fn)
        try:
            if sys.platform.startswith("win"):
                import ctypes
                ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0)      # 0x10 = hanya untuk proses ini
            else:
                dest_dir = os.path.expanduser("~/Library/Fonts" if sys.platform == "darwin" else "~/.local/share/fonts")
                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, fn)
                if not os.path.exists(dest):
                    shutil.copy2(path, dest)
                    restart = True
                    if sys.platform != "darwin":
                        subprocess.run(["fc-cache", "-f"], timeout=20)
            fam = font_family(path)
            if fam:
                fams.append(fam)
        except Exception:
            pass
    return fams, restart


def setup_font():
    """Pilih font pixel: dari folder fonts/ dulu, lalu font pixel yang sudah terpasang."""
    global FONT, PIXEL, SCALE
    loaded, restart = load_font_files()
    installed = {f.lower(): f for f in tkfont.families()}
    for name in loaded + list(PIXEL_FONTS):
        real = installed.get(name.lower()) or (name if name in loaded and sys.platform.startswith("win") else None)
        if real:
            FONT, PIXEL, SCALE = real, True, PIXEL_FONTS.get(name, 1.0)
            return "ok"
    return "restart" if restart else "none"


# ------------------------------------------------------------------- sprite
def mir(rows):                      # setengah baris dicerminkan -> sprite simetris 16 px
    return [r + r[::-1] for r in rows]


SPRITES = {
    "cat": {"name": "Kucing", "hand": "#2a2630",
            "pal": {"k": "#2a2630", "y": "#f5b942", "n": "#e88a9a"},
            "rows": mir(["..kk....", "..kkk...", "..kkkkkk", ".kkkkkkk", ".kkkykkk", ".kkkkkkn",
                         ".kkkkkkk", "..kkkkkk", "..kkkkkk", ".kkkkkkk", ".kkkkkkk"])},
    "dog": {"name": "Anjing", "hand": "#e0902f",
            "pal": {"o": "#e0902f", "c": "#f6e6c8", "k": "#2a1a10"},
            "rows": mir(["..oo....", "..ooo...", "..oooooo", ".ooooooo", ".oookooo", ".oocccck",
                         "..oocccc", "..oooooo", "...ccccc", "..cccccc", ".ooooccc"])},
    "peng": {"name": "Pinguin", "hand": "#2b2b36",
             "pal": {"k": "#2b2b36", "w": "#f4f4f4", "o": "#f0a030"},
             "rows": mir(["..kkkkkk", ".kkkkkkk", ".kkkkkkk", ".kkwwwww", ".kkwkwww", ".kkwwwww",
                          ".kkkwwwo", ".kkkwwww", ".kkwwwww", ".kkwwwww", ".kkwwwww"])},
}
CHARS = list(SPRITES)


def rect(cv, x, y, w, h, color, tag):
    cv.create_rectangle(x, y, x + w, y + h, fill=color, outline="", tags=tag)


def draw_char(cv, cid, frame, px, ox=0, oy=0, tag="chr", desk=True, hands=True):
    """frame: 0/3 = kedua tangan naik, 1 = kiri mengetuk, 2 = kanan mengetuk."""
    sp = SPRITES[cid]
    dy = 1 if frame in (1, 2) else 0
    if desk:
        rect(cv, ox, oy + 14 * px, 16 * px, 2 * px, "#8a5a36", tag)
        rect(cv, ox, oy + 14 * px, 16 * px, px, "#d99a52", tag)
    for y, row in enumerate(sp["rows"]):
        for x, ch in enumerate(row):
            if ch != ".":
                rect(cv, ox + x * px, oy + (y + 1 + dy) * px, px, px, sp["pal"][ch], tag)
    if hands:
        for x, down in ((3, frame == 1), (10, frame == 2)):
            y = 13 if down else 12
            rect(cv, ox + x * px, oy + y * px, 3 * px, 2 * px, sp["hand"], tag)
            rect(cv, ox + x * px, oy + (y + 1) * px, 3 * px, px, "#6b4a33", tag)


# -------------------------------------------------------------------- latar
BACKGROUNDS = ["Perpustakaan", "Toko Roti", "Taman"]


def draw_bg(cv, kind, W, tag="bg"):
    """Latar pixel pada grid 96x66 yang diskalakan ke lebar W."""
    s, rnd = W / 96, random.Random(7)

    def f(c, x, y, w, h):
        cv.create_rectangle(x * s, y * s, (x + w) * s, (y + h) * s, fill=c, outline="", tags=tag)

    if kind == 0:   # perpustakaan sore
        f("#3b2a1a", 0, 0, 96, 66); f("#e9a23f", 34, 6, 34, 26); f("#f4c06a", 34, 6, 34, 9)
        f("#2b1d12", 50, 6, 2, 26)
        for sx in (2, 68):
            f("#4a3220", sx, 4, 26, 44)
            for r in range(4):
                f("#2a1b10", sx, 10 + r * 10, 26, 1)
                for i in range(12):
                    f(rnd.choice(["#3f6f7a", "#a8553a", "#c98b3a", "#4d5d3a"]),
                      sx + 1 + i * 2, 4 + r * 10 + rnd.randint(0, 1), 1.4, 5)
        f("#c9702f", 0, 48, 96, 18); f("#e98f40", 0, 48, 96, 2)
        f("#6fa3c4", 44, 36, 14, 12); f("#9bc7e0", 46, 38, 10, 8)
    elif kind == 1:  # toko roti
        f("#4c3a40", 0, 0, 96, 66); f("#8a4a3e", 0, 0, 96, 7)
        for i in range(8): f("#a65a4a", i * 12 + 2, 1, 10, 4)
        f("#2f4a3a", 6, 10, 22, 20); f("#e8dcc0", 8, 12, 18, 16)
        f("#dcdcd0", 64, 10, 18, 18); f("#c05a4a", 66, 12, 14, 14)
        f("#2f5a3e", 0, 42, 96, 10)
        for i in range(12): f("#244a32", i * 8, 44 + (i % 2) * 4, 6, 1)
        f("#b9783a", 0, 38, 96, 4); f("#8fb3ae", 8, 28, 80, 10)
        for i in range(11): f(["#e8a13a", "#d4792a", "#7a4030"][i % 3], 10 + i * 7, 32, 6, 6)
        for r in range(5):
            for i in range(12): f("#cfc3c0" if (i + r) % 2 else "#6a5a62", i * 8, 52 + r * 3, 8, 3)
    else:            # taman dengan jembatan kayu
        f("#3f9bb0", 0, 0, 96, 66)
        for _ in range(70): f("#7fd0dc", rnd.randint(0, 92), rnd.randint(0, 62), 4, 1)
        f("#4c8f4a", 0, 0, 96, 14)
        for i in range(34): f(["#2f6f3a", "#6fb85a"][i % 2], rnd.randint(0, 90), rnd.randint(0, 14), 6, 4)
        for i in range(9): f("#b98a52" if i % 2 else "#d1a366", 4 + i * 10, 24 + i * 2, 13, 12)
        f("#6fbf5a", 20, 46, 6, 3); f("#6fbf5a", 50, 54, 7, 3)


# --------------------------------------------------------------------- suara
SOUNDS = {"start": [(523, .12), (659, .12), (784, .12), (659, .1), (1047, .3)],
          "done": [(1047, .15), (784, .15), (659, .15), (523, .35)],
          "tick": [(880, .06)]}


def sound_file(name):
    path = os.path.join(tempfile.gettempdir(), f"pomodoro_pixel_{name}.wav")
    if not os.path.exists(path):
        sr, buf = 22050, bytearray()
        for freq, dur in SOUNDS[name]:
            n = int(sr * dur)
            for i in range(n):
                v = 9000 if (i * freq * 2 // sr) % 2 == 0 else -9000   # gelombang kotak 8-bit
                buf += struct.pack("<h", int(v * (1 - i / n)))
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(bytes(buf))
    return path


def play(name):
    try:
        path = sound_file(name)
        if sys.platform.startswith("win"):
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        elif sys.platform == "darwin":
            subprocess.Popen(["afplay", path])
        else:
            subprocess.Popen(["aplay", "-q", path])
    except Exception:
        pass


# ----------------------------------------------------------------- komponen UI
def shade(c, k):
    """Terangkan (k>0) atau gelapkan (k<0) warna hex."""
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    f = (lambda v: int(v + (255 - v) * k)) if k > 0 else (lambda v: int(v * (1 + k)))
    return "#%02x%02x%02x" % (f(r), f(g), f(b))


class PBtn(tk.Canvas):
    """Tombol pixel: bingkai tebal, bevel terang-gelap, dan bayangan keras.
    Saat ditekan, tombol bergeser ke posisi bayangannya (efek 'tertekan')."""
    _SKIP = ("highlightthickness", "activebackground", "activeforeground", "disabledforeground",
             "relief", "bd", "padx", "pady")

    def __init__(self, parent, text, cmd, bg=WHITE, fg=INK, size=14):
        self._fn = tkfont.Font(font=F(size))
        self._text, self._cmd, self._face, self._fg = text, cmd, bg, fg
        self._st, self._hov, self._down = "normal", False, False
        self._sh = 3 if size <= 12 else 4
        self._W = self._H = 0
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0)
        self.bind("<Enter>", lambda e: self._set(_hov=True))
        self.bind("<Leave>", lambda e: self._set(_hov=False, _down=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(_down=True) if self._st == "normal" else None)
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def configure(self, cnf=None, **kw):          # kompatibel dengan tk.Button: text, bg, fg, state
        kw.update(cnf or {})
        for k in self._SKIP:
            kw.pop(k, None)
        changed = False
        for k, attr in (("text", "_text"), ("bg", "_face"), ("fg", "_fg"), ("state", "_st"), ("command", "_cmd")):
            if k in kw:
                setattr(self, attr, kw.pop(k)); changed = True
        if kw:
            tk.Canvas.configure(self, **kw)
        if changed:
            self._draw()

    config = configure

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _release(self, e):
        was, self._down = self._down, False
        self._draw()
        if was and 0 <= e.x <= self._W and 0 <= e.y <= self._H and self._cmd:
            self._cmd()

    def _draw(self):
        sh, fn, dis = self._sh, self._fn, self._st != "normal"
        w, h = fn.measure(self._text) + 28, fn.metrics("linespace") + 10
        self._W, self._H = w + sh + 6, h + sh + 6
        tk.Canvas.configure(self, width=self._W, height=self._H, cursor="arrow" if dis else "hand2")
        self.delete("all")
        face = shade(self._face, .5 if dis else (.12 if self._hov else 0))
        o = sh if (self._down and not dis) else 0
        x = y = 3 + o
        if not o:                                              # bayangan keras kanan-bawah
            self.create_rectangle(3 + sh, 3 + sh, 3 + sh + w, 3 + sh + h, fill=INK, outline="")
        self.create_rectangle(x, y, x + w, y + h, fill=face, outline=INK, width=3)
        lt, dk = shade(face, .55), shade(face, -.25)
        self.create_line(x + 3, y + 3, x + w - 3, y + 3, fill=lt, width=2)
        self.create_line(x + 3, y + 3, x + 3, y + h - 3, fill=lt, width=2)
        self.create_line(x + 3, y + h - 3, x + w - 3, y + h - 3, fill=dk, width=2)
        self.create_line(x + w - 3, y + 3, x + w - 3, y + h - 3, fill=dk, width=2)
        self.create_text(x + w / 2, y + h / 2, text=self._text, font=fn, fill="#8a8a99" if dis else self._fg)


def pbtn(parent, text, cmd, bg=WHITE, fg=INK, size=14):
    return PBtn(parent, text, cmd, bg, fg, size)


def outlined(parent, text, size, fg=WHITE, oc=INK, bg=WHITE):
    """Teks dengan outline hitam seperti pada desain."""
    fn = tkfont.Font(font=F(size))
    w, h = fn.measure(text) + 10, fn.metrics("linespace") + 8
    c = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
        c.create_text(w / 2 + dx, h / 2 + dy, text=text, font=fn, fill=oc)
    c.create_text(w / 2, h / 2, text=text, font=fn, fill=fg)
    return c


def pill(cv, x, y, text, size=15, tag="ui"):
    t = cv.create_text(x, y, text=text, font=F(size), fill=INK, anchor="n", tags=tag)
    b = cv.bbox(t)
    r = cv.create_rectangle(b[0] - 10, b[1] - 1, b[2] + 10, b[3] + 1, fill=CREAM, outline=INK, width=3, tags=tag)
    cv.tag_lower(r, t)


def fmt(sec):
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


# ---------------------------------------------------------------- aplikasi
class App:
    def __init__(self):
        r = self.root = tk.Tk()
        r.title("Pomodoro Pixel")
        font_status = setup_font()               # harus sebelum widget dibuat
        r.overrideredirect(True)                 # bingkai jendela digambar sendiri
        r.configure(bg=BLUE)
        w, h = 780, 540
        r.geometry(f"{w}x{h}+{(r.winfo_screenwidth() - w) // 2}+{(r.winfo_screenheight() - h) // 2}")

        self.ci = self.bi = 0
        self.mode, self.cat, self.cat_run, self.cur_task = 25, CATS[0], CATS[0], ""
        self.task = tk.StringVar()
        self.fast = tk.BooleanVar(value=False)
        self.sound = tk.BooleanVar(value=True)
        self.minivis = tk.BooleanVar(value=True)
        self.phase, self.run, self.sesi = "idle", False, 0
        self.left = self.tot = 25 * 60
        self.frame = self.k = 0
        self.last = time.monotonic()
        self.minimized = False
        self.toast_job = None
        self.log = self.load()

        self.build_window()
        self.build_pick()
        self.build_focus()
        self.build_mini()
        self.show("pick")
        self.pick_draw()
        self.render()
        self.tick()
        self.animate()
        hint = {"none": "Font pixel tidak ditemukan: taruh file .ttf di folder Font/ di samping script",
                "restart": "Font baru dipasang. Tutup lalu buka lagi aplikasi"}.get(font_status)
        if hint:
            r.after(600, lambda: self.toast(hint))

    # ---- data -------------------------------------------------------
    def load(self):
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                return json.load(f).get("log", [])
        except Exception:
            return []

    def save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump({"log": self.log}, f, ensure_ascii=False)
        except Exception:
            pass

    def beep(self, name):
        if self.sound.get():
            play(name)

    # ---- kerangka jendela ------------------------------------------
    def build_window(self):
        r = self.root
        bar = tk.Frame(r, bg=BLUE)
        bar.pack(fill="x", padx=14, pady=(10, 4))
        title = outlined(bar, "Pomodoro Pixel", 20, bg=BLUE, oc="#333333")
        title.pack(side="left")
        pbtn(bar, "X", self.close, RED, WHITE, 12).pack(side="right")
        pbtn(bar, "_", self.minimize, "#d0d0d0", INK, 12).pack(side="right", padx=8)
        for wdg in (bar, title):                 # seret jendela lewat title bar
            wdg.bind("<ButtonPress-1>", self._drag_start)
            wdg.bind("<B1-Motion>", self._drag_move)

        tabs = tk.Frame(r, bg=BLUE)
        tabs.pack(fill="x", padx=14, pady=(0, 8))
        self.tabs = {}
        for key, label in (("pick", "Pilih"), ("focus", "Fokus"), ("recap", "Rekap")):
            b = pbtn(tabs, label, lambda k=key: self.show(k), WHITE, INK, 12)
            b.pack(side="left", padx=(0, 8))
            self.tabs[key] = b
        for text, var, cmd in (("Pop-up mini", self.minivis, self.update_mini), ("Suara", self.sound, None)):
            tk.Checkbutton(tabs, text=text, variable=var, command=cmd, bg=BLUE, fg=WHITE,
                           selectcolor=BLUE, activebackground=BLUE, activeforeground=WHITE,
                           font=F(11)).pack(side="right")

        self.panel = tk.Frame(r, bg=WHITE)
        self.panel.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.screens = {n: tk.Frame(self.panel, bg=WHITE) for n in ("pick", "focus", "recap")}
        self.toast_lbl = tk.Label(r, bg=GREEN, fg=INK, font=F(12), highlightthickness=3, highlightbackground=INK)

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def show(self, name):
        for f in self.screens.values():
            f.pack_forget()
        self.screens[name].pack(fill="both", expand=True)
        for k, b in self.tabs.items():
            b.config(bg=SEL if k == name else WHITE, fg=WHITE if k == name else INK)
        if name == "recap":
            self.recap_draw()

    def toast(self, msg):
        self.toast_lbl.config(text=f" {msg} ")
        self.toast_lbl.place(relx=0.5, y=6, anchor="n")
        if self.toast_job:
            self.root.after_cancel(self.toast_job)
        self.toast_job = self.root.after(2400, self.toast_lbl.place_forget)

    # ---- layar: pilih karakter & latar ---------------------------
    def build_pick(self):
        p = self.screens["pick"]
        pbtn(p, "Konfirmasi", self.confirm_pick, GREEN, WHITE, 18).pack(side="bottom", pady=14)
        left = tk.Frame(p, bg=WHITE); left.pack(side="left", expand=True)
        right = tk.Frame(p, bg=WHITE); right.pack(side="left", expand=True)
        outlined(left, "Pilih Karakter", 20).pack(pady=(10, 6))
        self.car = tk.Canvas(left, width=330, height=190, bg=WHITE, highlightthickness=0)
        self.car.pack()
        arrows = tk.Frame(left, bg=WHITE); arrows.pack(pady=4)
        for t, d in (("<-", -1), ("->", 1)):
            pbtn(arrows, t, lambda d=d: self.step_char(d), WHITE, INK, 12).pack(side="left", padx=10)
        outlined(right, "Pilih Latar", 20).pack(pady=(10, 6))
        self.prev = tk.Canvas(right, width=330, height=193, bg=WHITE, highlightthickness=3, highlightbackground=INK)
        self.prev.pack()
        arrows = tk.Frame(right, bg=WHITE); arrows.pack(pady=4)
        for t, d in (("<-", -1), ("->", 1)):
            pbtn(arrows, t, lambda d=d: self.step_bg(d), WHITE, INK, 14).pack(side="left", padx=14)

    def step_char(self, d):
        self.ci = (self.ci + d) % len(CHARS); self.beep("tick"); self.pick_draw()

    def step_bg(self, d):
        self.bi = (self.bi + d) % len(BACKGROUNDS); self.beep("tick"); self.pick_draw()

    def confirm_pick(self):
        self.show("focus")
        self.toast(f"{SPRITES[CHARS[self.ci]]['name']} siap menemanimu")

    def pick_draw(self):
        c = self.car
        c.delete("all")
        specs = [((self.ci - 1) % 3, 90, 112, 3), (self.ci, 130, 164, 5), ((self.ci + 1) % 3, 90, 112, 3)]
        x = 0
        for idx, bw, bh, px in specs:
            by = 186 - bh
            c.create_rectangle(x + 2, by, x + bw - 2, 186, fill=WHITE, outline=INK, width=3)
            c.create_text(x + bw / 2, by + 14, text=SPRITES[CHARS[idx]]["name"], font=F(11 if px == 3 else 13))
            draw_char(c, CHARS[idx], 0, px, x + (bw - 16 * px) / 2, 186 - 16 * px - 4, "card", desk=False, hands=False)
            x += bw + 10
        self.prev.delete("all")
        draw_bg(self.prev, self.bi, 330, "bg")
        pill(self.prev, 165, 10, fmt(self.mode * 60), 16, "pill")
        self.scene_bg()
        self.mini_bg()
        self.render()

    # ---- layar: fokus -----------------------------------------------
    def build_focus(self):
        p = self.screens["focus"]
        left = tk.Frame(p, bg=WHITE); left.pack(side="left", padx=12, pady=12, anchor="n")
        right = tk.Frame(p, bg=WHITE); right.pack(side="left", fill="both", expand=True, padx=8, pady=12)
        self.scene = tk.Canvas(left, width=340, height=234, bg=WHITE, highlightthickness=3, highlightbackground=INK)
        self.scene.pack()

        self.info = tk.Frame(right, bg=WHITE); self.info.pack(fill="x")
        self.setup = tk.Frame(self.info, bg=WHITE)
        tk.Label(self.setup, text="Nama tugas", font=F(12, False), bg=WHITE, fg=MUTED).pack(anchor="w")
        tk.Entry(self.setup, textvariable=self.task, font=F(14), relief="flat", highlightthickness=3,
                 highlightbackground=INK, highlightcolor=INK).pack(fill="x", pady=(2, 6))
        tk.Label(self.setup, text="Kategori", font=F(12, False), bg=WHITE, fg=MUTED).pack(anchor="w")
        row = tk.Frame(self.setup, bg=WHITE); row.pack(anchor="w", pady=2)
        self.cat_btns = {}
        for c in CATS:
            b = pbtn(row, c, lambda c=c: self.set_cat(c), WHITE, INK, 10)
            b.config(highlightthickness=2); b.pack(side="left", padx=2)
            self.cat_btns[c] = b
        tk.Label(self.setup, text="Durasi fokus", font=F(12, False), bg=WHITE, fg=MUTED).pack(anchor="w", pady=(6, 0))
        row = tk.Frame(self.setup, bg=WHITE); row.pack(anchor="w", pady=2)
        self.mode_btns = {}
        for m in (25, 50):
            b = pbtn(row, f"{m} menit", lambda m=m: self.set_mode(m), WHITE, INK, 10)
            b.config(highlightthickness=2); b.pack(side="left", padx=2)
            self.mode_btns[m] = b
        tk.Checkbutton(self.setup, text="Preview x60 (untuk demo)", variable=self.fast, bg=WHITE,
                       font=F(11, False), activebackground=WHITE).pack(anchor="w", pady=(6, 0))
        self.run_info = tk.Frame(self.info, bg=WHITE)
        self.lbl_task = tk.Label(self.run_info, font=F(16), bg=WHITE, wraplength=300, justify="left")
        self.lbl_task.pack(anchor="w")
        self.lbl_meta = tk.Label(self.run_info, font=F(12, False), bg=WHITE, fg=MUTED)
        self.lbl_meta.pack(anchor="w")

        tk.Label(right, text="Sesi (4 sesi, lalu istirahat panjang)", font=F(12, False), bg=WHITE,
                 fg=MUTED).pack(anchor="w", pady=(8, 2))
        self.dots = tk.Canvas(right, width=140, height=28, bg=WHITE, highlightthickness=0)
        self.dots.pack(anchor="w")
        row = tk.Frame(right, bg=WHITE); row.pack(anchor="w", pady=12)
        self.b_start = pbtn(row, "Mulai", self.start, GREEN, WHITE, 14); self.b_start.pack(side="left", padx=3)
        self.b_pause = pbtn(row, "Jeda", self.toggle_pause, YEL, INK, 14); self.b_pause.pack(side="left", padx=3)
        self.b_stop = pbtn(row, "Berhenti", self.stop, RED, WHITE, 14); self.b_stop.pack(side="left", padx=3)
        self.set_cat(self.cat); self.set_mode(self.mode)

    def set_cat(self, c):
        self.cat = c
        for k, b in self.cat_btns.items():
            b.config(bg=SEL if k == c else WHITE, fg=WHITE if k == c else INK)

    def set_mode(self, m):
        self.mode = m
        for k, b in self.mode_btns.items():
            b.config(bg=SEL if k == m else WHITE, fg=WHITE if k == m else INK)
        if self.phase == "idle":
            self.left = self.tot = m * 60
        if hasattr(self, "prev"):                # perbarui pil timer di pratinjau latar
            self.prev.delete("pill")
            pill(self.prev, 165, 10, fmt(m * 60), 16, "pill")

    def scene_bg(self):
        self.scene.delete("bg"); draw_bg(self.scene, self.bi, 340, "bg"); self.scene.tag_lower("bg")

    def scene_ui(self):
        c = self.scene
        c.delete("chr"); c.delete("ui")
        draw_char(c, CHARS[self.ci], self.frame, 10, 90, 74, "chr")
        pill(c, 170, 8, fmt(self.left), 20)
        label = {"idle": "Siap fokus", "focus": "Fokus" if self.run else "Dijeda",
                 "brk": "Istirahat", "long": "Istirahat panjang"}[self.phase]
        t = c.create_text(170, 48, text=label, font=F(11), anchor="n", tags="ui")
        b = c.bbox(t)
        r = c.create_rectangle(b[0] - 6, b[1] - 1, b[2] + 6, b[3] + 1, fill=WHITE, outline=INK, width=2, tags="ui")
        c.tag_lower(r, t)

    # ---- pop-up mini (bongo cat) ----------------------------------
    def build_mini(self):
        m = self.mini = tk.Toplevel(self.root)
        m.overrideredirect(True)
        m.attributes("-topmost", True)
        m.configure(bg=INK)
        box = tk.Frame(m, bg=BLUE); box.pack(padx=3, pady=3)
        self.mc = tk.Canvas(box, width=190, height=130, bg=WHITE, highlightthickness=2, highlightbackground=INK)
        self.mc.pack(padx=4, pady=(4, 2))
        row = tk.Frame(box, bg=BLUE); row.pack(pady=(0, 4))
        self.b_mpause = pbtn(row, "II", self.toggle_pause, WHITE, INK, 10); self.b_mpause.pack(side="left", padx=2)
        self.b_mstop = pbtn(row, "[]", self.stop, WHITE, INK, 10); self.b_mstop.pack(side="left", padx=2)
        pbtn(row, "Buka", self.restore, WHITE, INK, 10).pack(side="left", padx=2)
        for b in (self.b_mpause, self.b_mstop):
            b.config(highlightthickness=2)
        for wdg in (self.mc, box):
            wdg.bind("<ButtonPress-1>", lambda e: setattr(self, "_mx", (e.x_root - m.winfo_x(), e.y_root - m.winfo_y())))
            wdg.bind("<B1-Motion>", lambda e: m.geometry(f"+{e.x_root - self._mx[0]}+{e.y_root - self._mx[1]}"))
        m.update_idletasks()
        m.geometry(f"+{self.root.winfo_screenwidth() - m.winfo_reqwidth() - 30}+{self.root.winfo_screenheight() - m.winfo_reqheight() - 90}")

    def mini_bg(self):
        if hasattr(self, "mc"):
            self.mc.delete("bg"); draw_bg(self.mc, self.bi, 190, "bg"); self.mc.tag_lower("bg")

    def mini_ui(self):
        c = self.mc
        c.delete("chr"); c.delete("ui")
        draw_char(c, CHARS[self.ci], self.frame, 5, 55, 50, "chr")
        pill(c, 95, 4, fmt(self.left), 14)

    def update_mini(self):
        if self.minivis.get() or self.minimized:
            self.mini.deiconify()
        else:
            self.mini.withdraw()

    # ---- minimize & keluar ------------------------------------------
    def minimize(self):
        self.minimized = True
        self.root.withdraw()
        self.update_mini()                       # pop-up mini tetap tampil, timer tetap jalan

    def restore(self):
        self.minimized = False
        self.root.deiconify()
        self.update_mini()

    def close(self):
        if self.phase != "idle":
            was = self.run
            self.run = False
            if not self.ask("Keluar dari aplikasi?", "Sesi yang sedang berjalan akan hilang dan tidak masuk rekap.",
                            "Ya, keluar", "Batal"):
                self.run, self.last = was, time.monotonic()
                return
        self.root.destroy()

    def ask(self, title, msg, yes="Ya", no="Batal"):
        d = tk.Toplevel(self.root)
        d.overrideredirect(True); d.attributes("-topmost", True); d.configure(bg=INK)
        box = tk.Frame(d, bg=WHITE, padx=18, pady=14); box.pack(padx=3, pady=3)
        tk.Label(box, text=title, font=F(16), bg=WHITE).pack(anchor="w")
        tk.Label(box, text=msg, font=F(12, False), bg=WHITE, wraplength=320, justify="left").pack(pady=10)
        res = [False]

        def done(v):
            res[0] = v; d.destroy()

        row = tk.Frame(box, bg=WHITE); row.pack(anchor="e")
        pbtn(row, yes, lambda: done(True), RED, WHITE, 12).pack(side="left", padx=4)
        pbtn(row, no, lambda: done(False), WHITE, INK, 12).pack(side="left")
        d.update_idletasks()
        d.geometry(f"+{(d.winfo_screenwidth() - d.winfo_width()) // 2}+{(d.winfo_screenheight() - d.winfo_height()) // 2}")
        d.bind("<Escape>", lambda e: done(False))
        d.grab_set(); d.focus_force()
        self.root.wait_window(d)
        return res[0]

    # ---- logika timer --------------------------------------------------
    def begin(self, phase, sec):
        self.phase, self.left, self.tot = phase, sec, sec
        self.run, self.last = True, time.monotonic()
        self.render()

    def reset(self):
        self.phase, self.run, self.sesi = "idle", False, 0
        self.left = self.tot = self.mode * 60
        self.render()

    def start(self):
        name = self.task.get().strip()
        if not name:
            self.toast("Isi nama tugas dulu")
            return
        self.cur_task, self.cat_run = name, self.cat
        self.beep("start")
        self.begin("focus", self.mode * 60)

    def toggle_pause(self):
        if self.phase == "idle":
            return
        self.run = not self.run
        self.last = time.monotonic()
        self.beep("tick")
        self.render()

    def stop(self):
        if self.phase == "idle":
            return
        was = self.run
        self.run = False
        self.render()
        msg = f"Sisa waktu {fmt(self.left)} untuk \"{self.cur_task}\". Sesi ini belum selesai dan tidak masuk rekap."
        if self.ask("Berhenti sekarang?", msg, "Ya, berhenti", "Lanjut fokus"):
            self.reset(); self.toast("Sesi dihentikan")
        else:
            self.run, self.last = was, time.monotonic()
            self.render()

    def tick(self):
        now = time.monotonic()
        if self.run:
            self.left -= (now - self.last) * (60 if self.fast.get() else 1)
            if self.left <= 0:
                self.finish_phase()
        self.last = now
        self.root.after(200, self.tick)

    def finish_phase(self):
        if self.phase == "focus":
            self.sesi += 1
            self.log.append({"ch": CHARS[self.ci], "task": self.cur_task, "cat": self.cat_run,
                             "mins": self.mode, "ts": datetime.now().isoformat(timespec="minutes")})
            self.save(); self.beep("done")
            if self.sesi >= 4:
                self.toast("4 sesi selesai! Istirahat panjang 15 menit"); self.begin("long", LONG_BREAK)
            else:
                self.toast("Sesi selesai! Istirahat 5 menit"); self.begin("brk", SHORT_BREAK)
        else:
            if self.phase == "long":
                self.sesi = 0
            self.beep("start"); self.toast("Istirahat selesai, lanjut fokus")
            self.begin("focus", self.mode * 60)

    def render(self):
        idle = self.phase == "idle"
        if idle:
            self.run_info.pack_forget(); self.setup.pack(fill="x")
        else:
            self.setup.pack_forget(); self.run_info.pack(fill="x")
            self.lbl_task.config(text=self.cur_task)
            self.lbl_meta.config(text=f"{self.cat_run} | {self.mode} menit")
        self.b_start.config(state="normal" if idle else "disabled")
        self.b_pause.config(text="Jeda" if self.run else "Lanjutkan", state="disabled" if idle else "normal")
        self.b_stop.config(state="disabled" if idle else "normal")
        self.b_mpause.config(text="II" if self.run else ">", state="disabled" if idle else "normal")
        self.b_mstop.config(state="disabled" if idle else "normal")
        self.dots.delete("all")
        for i in range(4):
            col = GREEN if i < self.sesi else (YEL if i == self.sesi and self.phase == "focus" else WHITE)
            self.dots.create_rectangle(4 + i * 34, 4, 28 + i * 34, 26, fill=col, outline=INK, width=3)

    def animate(self):
        self.k += 1
        if self.run and self.phase == "focus":
            self.frame = [1, 0, 2, 0][self.k % 4]           # mengetuk meja bergantian
        elif self.run:
            self.frame = 0 if self.k % 2 else 3              # santai saat istirahat
        else:
            self.frame = 0
        self.scene_ui(); self.mini_ui()
        self.root.after(230, self.animate)

    # ---- layar: rekap ala Strava -----------------------------------
    def recap_draw(self):
        p = self.screens["recap"]
        for w in p.winfo_children():
            w.destroy()
        today = datetime.now().date()
        week, days = [0] * 7, set()
        for e in self.log:
            d = datetime.fromisoformat(e["ts"]).date()
            days.add(d)
            if d.isocalendar()[:2] == today.isocalendar()[:2]:
                week[d.weekday()] += e["mins"]
        streak, d = 0, today
        while d in days:
            streak, d = streak + 1, d - timedelta(days=1)
        total = sum(week)
        outlined(p, "Rekap minggu ini", 18).pack(anchor="w", padx=14, pady=(8, 4))
        row = tk.Frame(p, bg=WHITE); row.pack(fill="x", padx=14)
        stats = [("Total fokus", f"{total // 60}j {total % 60}m"), ("Sesi", str(len(self.log))),
                 ("Beruntun", f"{streak} hari"), ("Teman", SPRITES[CHARS[self.ci]]["name"])]
        for i, (a, b) in enumerate(stats):
            f = tk.Frame(row, bg=WHITE, highlightthickness=3, highlightbackground=INK, padx=8, pady=2)
            f.grid(row=0, column=i, padx=4, sticky="ew"); row.columnconfigure(i, weight=1)
            tk.Label(f, text=a, font=F(10, False), bg=WHITE, fg=MUTED).pack(anchor="w")
            tk.Label(f, text=b, font=F(16), bg=WHITE).pack(anchor="w")
        ch = tk.Canvas(p, width=700, height=130, bg=WHITE, highlightthickness=3, highlightbackground=INK)
        ch.pack(padx=14, pady=8)
        mx = max(week + [1])
        for i, v in enumerate(week):
            x0 = 20 + i * 94
            h = v / mx * 70
            ch.create_rectangle(x0, 96 - h, x0 + 60, 96, fill=GREEN if i == today.weekday() else BLUE, outline=INK, width=2)
            ch.create_text(x0 + 30, 86 - h, text=str(v), font=F(10))
            ch.create_text(x0 + 30, 112, text=DAYS[i], font=F(11), fill=MUTED)
        tk.Label(p, text="Aktivitas terbaru", font=F(13), bg=WHITE).pack(anchor="w", padx=14)
        if not self.log:
            tk.Label(p, text="Belum ada sesi. Selesaikan sesi fokus pertamamu!", font=F(12, False),
                     bg=WHITE, fg=MUTED).pack(anchor="w", padx=14, pady=6)
        for e in reversed(self.log[-3:]):
            f = tk.Frame(p, bg=WHITE, highlightthickness=3, highlightbackground=INK)
            f.pack(fill="x", padx=14, pady=3)
            av = tk.Canvas(f, width=48, height=48, bg=CREAM, highlightthickness=0); av.pack(side="left", padx=6, pady=4)
            draw_char(av, e["ch"], 0, 3, 0, 0, "a", desk=False, hands=False)
            tk.Label(f, text=f"{e['task']}  [{e['cat']}]", font=F(13), bg=WHITE).pack(anchor="w", padx=6)
            tk.Label(f, text=f"{e['mins']} menit | {e['ts'].replace('T', ' ')} | bersama {SPRITES[e['ch']]['name']}",
                     font=F(11, False), bg=WHITE, fg=MUTED).pack(anchor="w", padx=6)


if __name__ == "__main__":
    App().root.mainloop()