import tkinter as tk
from tkinter import filedialog, messagebox
import requests
import threading
import json
import base64
from pathlib import Path
from datetime import datetime
import sys


def enable_dpi_awareness():
    """Windows'ta bulanık (piksel piksel) görüntüyü engeller. Tk açılmadan ÖNCE çalışmalı."""
    if sys.platform.startswith('win'):
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)   # per-monitor DPI
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


enable_dpi_awareness()

try:
    from PIL import Image, ImageDraw, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# =====================================================
# AYARLAR
# =====================================================

APP_NAME = 'Can AI'
APP_VERSION = '13.1'
USER_NAME = 'Can'
OLLAMA_URL = 'http://localhost:11434/api/chat'
MODEL = 'qwen2.5:1.5b'          # daha iyi Türkçe için: qwen2.5:3b / qwen2.5:7b
VISION_MODEL = 'qwen2.5vl:3b'

BG = '#F8F6FC'
SIDEBAR_BG = '#F7F4FC'
DARK = '#1E1B2E'
CARD_BG = '#FFFFFF'
PURPLE = '#A97BE8'
PURPLE_DARK = '#7B5CFF'
PURPLE_LIGHT = '#EDE7FF'
PURPLE_SOFT = '#C4B5FD'
TEXT = '#1A1A2E'
TEXT_MUTED = '#8A8A9E'
BORDER = '#E8E4F0'
OUTER_BG = '#EFE9F8'      # pencere dışı arka plan
SHADOW = '#D8CDEB'
BLOB = '#E6DBF6'

FONT = 'Segoe UI'

BASE_DIR = Path.home() / 'CanAI'
CHAT_DIR = BASE_DIR / 'Sohbetler'
CHAT_DIR.mkdir(parents=True, exist_ok=True)

PLACEHOLDER = "Can AI'ye bir şey sor..."
SEARCH_PLACEHOLDER = 'Sohbetlerde ara'

IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
TEXT_EXT = {'.txt', '.py', '.md', '.csv', '.json', '.ino', '.c', '.cpp', '.h',
            '.html', '.css', '.js', '.xml', '.log'}

try:
    from ddgs import DDGS
    SEARCH_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        SEARCH_AVAILABLE = True
    except ImportError:
        SEARCH_AVAILABLE = False

try:
    import pyttsx3
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False

try:
    import speech_recognition as sr
    SPEECH_AVAILABLE = True
except ImportError:
    SPEECH_AVAILABLE = False

try:
    from pypdf import PdfReader
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

# ==== MATEMATİK BAŞLANGIÇ ====
import ast
import math
import operator
import re

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda x: math.sin(math.radians(x)),     # derece cinsinden
    'cos': lambda x: math.cos(math.radians(x)),
    'tan': lambda x: math.tan(math.radians(x)),
    'log': math.log10, 'ln': math.log, 'abs': abs, 'fakt': math.factorial,
}
_CONST = {'pi': math.pi, 'e': math.e}


def safe_eval(expr):
    """Güvenli hesap makinesi (eval kullanmaz)."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 1000:
                raise ValueError('üs çok büyük')
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id in _FUNCS and len(n.args) == 1 and not n.keywords):
            return _FUNCS[n.func.id](ev(n.args[0]))
        raise ValueError('desteklenmeyen ifade')
    return ev(ast.parse(expr, mode='eval'))


def fmt_num(v):
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    if isinstance(v, float):
        return f'{v:.10g}'
    return str(v)


def normalize_math(t):
    t = t.lower().replace('×', '*').replace('÷', '/').replace('−', '-').replace('^', '**')
    t = re.sub(r'√\s*(\d+(?:\.\d+)?)', r'sqrt(\1)', t)
    t = re.sub(r'karek[öo]k', 'sqrt', t)
    t = re.sub(r'(?<=\d)\s*x\s*(?=\d)', '*', t)
    t = re.sub(r'(\d),(\d)', r'\1.\2', t)
    return t.strip(' =?.')


def direct_math_answer(text):
    """Mesajın tamamı bir işlemse sonucu doğrudan döndürür, değilse None."""
    n = normalize_math(text)
    if not n or not re.fullmatch(r'[\d\s.+\-*/%()a-z]+', n) or not re.search(r'\d', n):
        return None
    if not re.search(r'[+\-*/%]|sqrt|sin|cos|tan|log|ln|fakt', n):
        return None
    try:
        return f'{text.strip(" =?")} = {fmt_num(safe_eval(n))}'
    except Exception:
        return None


def math_hints(text):
    """Metnin içindeki işlemleri bulup kesin sonuçlarını listeler."""
    n = normalize_math(text)
    hints = []
    for m in re.findall(r'(?<![\w.*^])(?:\d|\()[\d\s.+\-*/()]*[\d)](?![\w.(])', n):
        expr = m.strip()
        if not re.search(r'[+\-*/]', expr):
            continue
        try:
            hints.append(f'{expr} = {fmt_num(safe_eval(expr))}')
        except Exception:
            continue
    return hints[:6]


MATH_WORDS = re.compile(r'hesapla|çöz|denklem|türev|integral|kaç eder|toplam|çarp|böl|yüzde|oran',
                        re.I)
# ==== MATEMATİK BİTİŞ ====

# ==== SEMBOLİK MATEMATİK BAŞLANGIÇ ====
try:
    import sympy as sp
    from sympy.parsing.sympy_parser import (
        parse_expr, standard_transformations,
        implicit_multiplication_application, convert_xor)
    SYMPY_AVAILABLE = True
    _TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
except ImportError:
    SYMPY_AVAILABLE = False

_TOKEN_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü]+|\d+(?:[.,]\d+)?|[=+\-*/^()×÷√]|\S")
_OP_SET = set('=+-*/^()')
_FUNC_WORDS = {'sqrt', 'sin', 'cos', 'tan', 'log', 'ln', 'exp', 'abs', 'pi'}
_VAR_LETTERS = set('abcdfghjklmnpqrstuvwxyz')


def _math_runs(text):
    """Metni, aralarında Türkçe kelime olmayan matematik parçalarına böler."""
    runs, cur, prev = [], [], ''
    for tok in _TOKEN_RE.findall(text):
        val = None
        if tok[0].isdigit():
            val = tok.replace(',', '.')
        elif tok in _OP_SET:
            val = tok
        elif tok == '×':
            val = '*'
        elif tok == '÷':
            val = '/'
        elif tok == '√':
            val = 'sqrt'
        elif tok[0].isalpha() and prev not in ("'", '’'):
            low = tok.lower()
            if low in _FUNC_WORDS:
                val = low
            elif len(tok) == 1 and low in _VAR_LETTERS:
                val = low
        prev = tok
        if val is not None:
            cur.append(val)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    out = []
    for r in runs:
        while r and r[0] in '+*/^=)':
            r = r[1:]
        while r and r[-1] in '+-*/^=(':
            r = r[:-1]
        if r:
            out.append(r)
    return out


def _is_var(tok):
    return len(tok) == 1 and tok in _VAR_LETTERS


def _parse(tokens):
    return parse_expr(' '.join(tokens), transformations=_TRANSFORMS,
                      local_dict={'log': lambda v: sp.log(v, 10)})


def _fmt(e):
    s = sp.sstr(e).replace('**', '^')
    s = re.sub(r'\bI\b', 'i', s)          # sanal birim
    try:
        if e.is_number and not e.is_Rational:
            s += f' ≈ {float(e):.6g}'
    except Exception:
        pass
    return s


def _pick_var(expr):
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    if not syms:
        return None
    return next((s for s in syms if s.name == 'x'), syms[0])


def _best_expr(runs):
    """İçinde değişken olan en uzun parçayı (varsa '=' sağını) ifade olarak döndürür."""
    cands = []
    for r in runs:
        if '=' in r:
            r = r[len(r) - r[::-1].index('='):]
        if any(_is_var(t) for t in r):
            cands.append(r)
    if not cands:
        return None
    return _parse(max(cands, key=len))


def solve_math(text):
    """Denklem, denklem sistemi, türev, integral, çarpanlara ayırma. Bulamazsa None."""
    if not SYMPY_AVAILABLE:
        return None
    kw = text.replace('İ', 'i').replace('I', 'i').lower()
    try:
        # ---- integral ----
        if re.search(r'integral|integre|∫', kw):
            bounds = None
            m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*['’]?\s*[dt][ae]n\s+(-?\d+(?:[.,]\d+)?)"
                          r"\s*['’]?\s*[yn]?[ea]\b", text)
            if m:
                bounds = (sp.Rational(m.group(1).replace(',', '.')),
                          sp.Rational(m.group(2).replace(',', '.')))
                text = text[:m.start()] + ' ' + text[m.end():]
            expr = _best_expr(_math_runs(text))
            if expr is None:
                return None
            var = _pick_var(expr)
            if bounds:
                val = sp.integrate(expr, (var, bounds[0], bounds[1]))
                if val.has(sp.Integral):
                    return None
                return f'∫[{bounds[0]},{bounds[1]}] {_fmt(expr)} d{var} = {_fmt(sp.simplify(val))}'
            F = sp.integrate(expr, var)
            if F.has(sp.Integral):
                return None
            return f'∫ {_fmt(expr)} d{var} = {_fmt(F)} + C'

        # ---- türev ----
        if re.search(r'türev|turev|d/dx', kw):
            order = 1
            if re.search(r'ikinci|2\.\s*türev|2\.\s*turev', kw):
                order = 2
            elif re.search(r'üçüncü|ucuncu|3\.\s*türev', kw):
                order = 3
            expr = _best_expr(_math_runs(text))
            if expr is None:
                return None
            var = _pick_var(expr)
            d = sp.simplify(sp.diff(expr, var, order))
            return f"({_fmt(expr)})" + ("'" * order) + f" = {_fmt(d)}"

        # ---- çarpanlara ayırma / sadeleştirme / açma ----
        ops = [(r'çarpan|carpan', sp.factor, 'çarpanlara ayrılmış hali'),
               (r'sadele', sp.simplify, 'sadeleşmiş hali'),
               (r'parantezi aç|çarpımı aç|expand|genişlet|genislet', sp.expand, 'açılmış hali')]
        for pat, fn, label in ops:
            if re.search(pat, kw):
                expr = _best_expr(_math_runs(text))
                if expr is None:
                    return None
                return f'{_fmt(expr)} → {label}: {_fmt(fn(expr))}'

        # ---- denklem / denklem sistemi ----
        eqs = []
        for r in _math_runs(text):
            if r.count('=') != 1:
                continue
            i = r.index('=')
            if not r[:i] or not r[i + 1:]:
                continue
            eq = sp.Eq(_parse(r[:i]), _parse(r[i + 1:]))
            if (eq.lhs - eq.rhs).free_symbols:
                eqs.append(eq)
        eqs = eqs[:4]
        if not eqs:
            return None
        if len(eqs) == 1:
            var = _pick_var(eqs[0].lhs - eqs[0].rhs)
            sols = sp.solve(eqs[0], var)
            real = [s for s in sols if s.is_real is not False]
            if not real:
                return (f'{var} için gerçek (reel) çözüm yok'
                        + (f' (karmaşık: {", ".join(_fmt(s) for s in sols)})' if sols else ''))
            return ', '.join(f'{var} = {_fmt(s)}' for s in real)
        syms = sorted(set().union(*[(e.lhs - e.rhs).free_symbols for e in eqs]),
                      key=lambda s: s.name)
        sols = sp.solve(eqs, syms, dict=True)
        if not sols:
            return 'Denklem sisteminin çözümü yok'
        return ' veya '.join(', '.join(f'{k} = {_fmt(v)}' for k, v in sol.items())
                             for sol in sols)
    except Exception:
        return None
# ==== SEMBOLİK MATEMATİK BİTİŞ ====


def split_blocks(text):
    """Metni ('text'|'code', içerik, dil) parçalarına ayırır. Kapanmamış ``` da kod sayılır."""
    parts, pos = [], 0
    for m in re.finditer(r'```([^\n`]*)\n(.*?)(?:```|\Z)', text, re.S):
        if m.start() > pos:
            parts.append(('text', text[pos:m.start()], ''))
        parts.append(('code', m.group(2).rstrip('\n'), m.group(1).strip()))
        pos = m.end()
    if pos < len(text):
        parts.append(('text', text[pos:], ''))
    return parts


def clean_md(t):
    """Label'da düzgün görünsün diye basit markdown işaretlerini temizler."""
    t = re.sub(r'\*\*(.+?)\*\*', r'\1', t)
    t = re.sub(r'^#{1,6}\s*', '', t, flags=re.M)
    t = re.sub(r'^(\s*)[-*]\s+', '\\1• ', t, flags=re.M)
    t = re.sub(r'`([^`\n]+)`', r'\1', t)
    return t.strip()



SYSTEM_PROMPT = '''Sen Can AI adlı gelişmiş bir Türkçe yapay zekâ asistanısın.

TEMEL KURALLAR:
- Her zaman Türkçe cevap ver.
- Doğal, anlaşılır ve yardımcı ol.
- Önceki mesajları dikkate al.
- Aynı cevabı gereksiz yere tekrar etme; aynı cümleyi ya da adımı ikinci kez yazma.
- Soru eksik, belirsiz ya da birden fazla cevabı olabilirse uydurma; neyin eksik olduğunu söyle ve kısa bir soru sor.
- Cevapları kısa ve öz tut.
- Bilmediğin bilgiyi uydurma.
- Kullanıcının sorusunu dikkatlice anla.
- Gerektiğinde örneklerle açıkla.

MATEMATİK:
- Mesajda 'Hesap makinesi sonuçları' varsa onları kesin doğru kabul et, aynen kullan, kendin yeniden hesaplama.
- İşlemleri adım adım çöz.
- Sonucu kontrol et.
- Formülleri açıkla.

KODLAMA:
- Çalışabilir kod üret.
- Kodun nasıl çalıştığını açıkla.
- Python, Arduino ve elektronik projelerinde yardımcı ol.

EĞİTİM:
- Öğretmen gibi anlat.
- Gerektiğinde örnek ver.

ARAŞTIRMA:
- Bilgileri dikkatlice değerlendir.
- Emin olmadığın bilgileri kesinmiş gibi sunma.'''

DEEP_PROMPT = ('\n\nDERİN DÜŞÜNME MODU: Cevap vermeden önce problemi adım adım analiz et, '
               'olası hataları kontrol et, sonra net ve düzenli bir cevap yaz.')

CARDS = [
    ('◷', 'Verileri sentezle', 'Uzun metinleri kısa ve anlaşılır\nözetlere dönüştür.',
     'Aşağıdaki metni kısa ve anlaşılır maddelerle özetle:\n\n'),
    ('✦', 'Yaratıcı fikirler', 'Yeni projeler, fikirler ve yaratıcı\nçözümler üret.',
     'Elektronik ve yazılım alanında yaratıcı proje fikirleri öner.'),
    ('✎', 'Bilgileri kontrol et', 'Bir konuyu karşılaştır ve adım adım\naçıkla.',
     'Şu konuyu adım adım açıkla ve karşılaştır: '),
]


def now_greeting():
    hour = datetime.now().hour
    if 5 <= hour < 12:
        return 'Günaydın'
    if 12 <= hour < 18:
        return 'İyi günler'
    if 18 <= hour < 24:
        return 'İyi akşamlar'
    return 'İyi geceler'


class CanAI:
    def __init__(self, root):
        self.root = root
        self.conversation = []
        self.attached = []          # [(Path, kind)]
        self.current_chat_file = None
        self.busy = False
        self.deep_think = False
        self.speak_enabled = False
        self.bubble_labels = []
        self.history_filter = ''
        self.stop_event = threading.Event()
        self.response = None
        self.compact = False        # ekran alçaksa öneri kartları gizlenir
        self.tight = False          # çok alçaksa halka da gizlenir
        self.welcome_active = False

        self.s = max(1.0, root.winfo_fpixels('1i') / 96)   # ekran ölçek oranı
        self.images = []                                    # PhotoImage referansları

        root.title(f'{APP_NAME} {APP_VERSION}')
        w = min(self.px(1280), root.winfo_screenwidth() - 80)
        h = min(self.px(800), root.winfo_screenheight() - 120)
        root.geometry(f'{w}x{h}+40+30')
        root.minsize(min(self.px(900), root.winfo_screenwidth() - 40),
                     min(self.px(560), root.winfo_screenheight() - 100))
        root.configure(bg=OUTER_BG)
        try:
            root.state('zoomed')            # Windows'ta tam ekran aç
        except tk.TclError:
            pass

        self.setup_shell()
        self.build_sidebar()
        self.build_main()
        self.refresh_history()
        self.show_welcome()
        root.protocol('WM_DELETE_WINDOW', self.on_close)

    # -------------------------------------------------
    # Dış çerçeve: boşluk, gölge, arka plan şekilleri
    # -------------------------------------------------
    def setup_shell(self):
        self.bg_canvas = tk.Canvas(self.root, bg=OUTER_BG, highlightthickness=0)
        self.bg_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.shadow = tk.Frame(self.root, bg=SHADOW)
        self.shell = tk.Frame(self.root, bg=CARD_BG)
        self.root.bind('<Configure>', self.layout_shell)
        self.root.after(50, self.layout_shell)

    def layout_shell(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        if w < 200 or h < 200:
            return
        mx = max(self.px(14), int(w * 0.055))
        mt = max(self.px(12), int(h * 0.062))
        mb = max(self.px(12), int(h * 0.035))
        cw, ch = w - 2 * mx, h - mt - mb
        off = self.px(7)
        self.shadow.place(x=mx + off, y=mt + off, width=cw, height=ch)
        self.shell.place(x=mx, y=mt, width=cw, height=ch)
        c = self.bg_canvas
        c.delete('all')
        c.create_oval(-w * 0.12, -h * 0.30, w * 0.26, h * 0.05, fill=BLOB, outline='')
        c.create_oval(w * 0.80, h * 0.66, w * 1.18, h * 1.25, fill=BLOB, outline='')
        compact = ch < self.px(710)       # kartlar sığmıyorsa gizle
        tight = ch < self.px(545)         # halka da sığmıyorsa gizle
        if (compact, tight) != (self.compact, self.tight):
            self.compact, self.tight = compact, tight
            self.update_cards()

    # -------------------------------------------------
    # Yardımcı arayüz parçaları
    # -------------------------------------------------
    def px(self, n):
        return int(n * self.s)

    @staticmethod
    def _lerp(c1, c2, t):
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

    def _smooth_image(self, size, draw_fn):
        """4x büyük çizip küçültür: kenarlar pürüzsüz (anti-alias) olur."""
        k = 4
        big = size * k
        img = Image.new('RGBA', (big, big), (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(img), big)
        img = img.resize((size, size), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        self.images.append(photo)
        return photo

    def make_orb(self, parent, bg):
        size = self.px(150)
        if PIL_AVAILABLE:
            def draw(d, big):
                c = big / 2

                def circle(frac, color):
                    r = c * frac
                    d.ellipse((c - r, c - r, c + r, c + r), fill=color)
                circle(0.96, self._lerp(PURPLE_LIGHT, PURPLE_LIGHT, 0))
                steps = 16
                for i in range(steps):                     # ince, geçişli dış halka
                    t = i / (steps - 1)
                    circle(0.74 - 0.075 * t, self._lerp(PURPLE_SOFT, PURPLE_DARK, t))
                circle(0.62, '#F7F2FF')
                circle(0.50, PURPLE_SOFT)                  # iç ince halka
                circle(0.475, '#FBF8FF')
            return tk.Label(parent, image=self._smooth_image(size, draw), bg=bg, bd=0)
        cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0)
        m = size / 150
        for r, col in ((71, PURPLE_LIGHT), (53, PURPLE_SOFT), (45, PURPLE_DARK), (33, '#F4EEFF')):
            cv.create_oval(75 * m - r * m, 75 * m - r * m, 75 * m + r * m, 75 * m + r * m,
                           fill=col, outline='')
        return cv

    def make_logo(self, parent, bg):
        size = self.px(48)
        if PIL_AVAILABLE:
            def draw(d, big):
                c = big / 2
                d.ellipse((0, 0, big, big), fill=PURPLE_SOFT)
                r = big * 0.30
                d.polygon([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], fill=PURPLE_DARK)
                q = big * 0.10
                d.ellipse((c - q, c - q, c + q, c + q), fill='white')
            return tk.Label(parent, image=self._smooth_image(size, draw), bg=bg, bd=0)
        cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0)
        m = size / 48
        cv.create_oval(2 * m, 2 * m, 46 * m, 46 * m, fill=PURPLE_SOFT, outline='')
        cv.create_polygon(24 * m, 10 * m, 38 * m, 24 * m, 24 * m, 38 * m, 10 * m, 24 * m,
                          fill=PURPLE_DARK, outline='')
        cv.create_oval(19 * m, 19 * m, 29 * m, 29 * m, fill='white', outline='')
        return cv

    def button(self, parent, text, command, bg=CARD_BG, fg=TEXT, hover=None,
               font=(FONT, 10), padx=None, pady=None, anchor='center'):
        hover = hover or bg
        padx = self.px(14) if padx is None else padx   # çağıran zaten ölçekledi
        pady = self.px(8) if pady is None else pady
        lbl = tk.Label(parent, text=text, bg=bg, fg=fg, font=font, padx=padx,
                       pady=pady, cursor='hand2', anchor=anchor)
        lbl.bind('<Button-1>', lambda e: command())
        lbl.bind('<Enter>', lambda e: lbl.config(bg=hover))
        lbl.bind('<Leave>', lambda e: lbl.config(bg=bg))
        return lbl

    def build_sidebar(self):
        sb = tk.Frame(self.shell, bg=SIDEBAR_BG, width=self.px(250))
        sb.pack(side='left', fill='y')
        sb.pack_propagate(False)
        self.sidebar = sb

        logo = tk.Frame(sb, bg=SIDEBAR_BG)
        logo.pack(fill='x', padx=self.px(22), pady=(self.px(24), self.px(16)))
        self.make_logo(logo, SIDEBAR_BG).pack(side='left')
        t = tk.Frame(logo, bg=SIDEBAR_BG)
        t.pack(side='left', padx=self.px(10))
        tk.Label(t, text=APP_NAME, bg=SIDEBAR_BG, fg=TEXT,
                 font=(FONT, 16, 'bold')).pack(anchor='w')
        tk.Label(t, text='YOUR AI ASSISTANT', bg=SIDEBAR_BG, fg=TEXT_MUTED,
                 font=(FONT, 7)).pack(anchor='w')

        self.button(sb, '+   Yeni sohbet', self.new_chat, bg=DARK, fg='white',
                    hover='#2D2A3E', font=(FONT, 11, 'bold'), pady=self.px(14)).pack(
            fill='x', padx=self.px(18), pady=(self.px(4), self.px(12)))

        sf = tk.Frame(sb, bg=CARD_BG, highlightbackground=BORDER, highlightthickness=1)
        sf.pack(fill='x', padx=self.px(18), pady=(self.px(0), self.px(14)))
        tk.Label(sf, text='⌕', bg=CARD_BG, fg=TEXT_MUTED).pack(side='left', padx=(self.px(10), self.px(4)))
        self.search_entry = tk.Entry(sf, relief='flat', bg=CARD_BG, fg=TEXT_MUTED,
                                     font=(FONT, 10), bd=0)
        self.search_entry.insert(0, SEARCH_PLACEHOLDER)
        self.search_entry.pack(side='left', fill='x', expand=True, ipady=self.px(9))
        self.search_entry.bind('<FocusIn>', self.search_focus_in)
        self.search_entry.bind('<FocusOut>', self.search_focus_out)
        self.search_entry.bind('<KeyRelease>', self.search_changed)

        tk.Label(sb, text='ÇALIŞMA ALANI', bg=SIDEBAR_BG, fg=TEXT_MUTED,
                 font=(FONT, 8, 'bold')).pack(anchor='w', padx=self.px(24), pady=(self.px(8), self.px(6)))
        nav = [('⌂', 'Ana sayfa', self.new_chat),
               ('◎', 'Keşfet', lambda: self.soon('Keşfet')),
               ('▣', 'Kütüphane', lambda: self.soon('Kütüphane')),
               ('▤', 'Dosyalar', self.attach_files),
               ('◷', 'Geçmiş', self.refresh_history)]
        for icon, name, cmd in nav:
            self.button(sb, f'{icon}   {name}', cmd, bg=SIDEBAR_BG, fg=TEXT,
                        hover=PURPLE_LIGHT, font=(FONT, 11), padx=self.px(24), pady=self.px(10),
                        anchor='w').pack(fill='x')

        tk.Frame(sb, bg=BORDER, height=1).pack(fill='x', pady=self.px(12))
        tk.Label(sb, text='SON SOHBETLER', bg=SIDEBAR_BG, fg=TEXT_MUTED,
                 font=(FONT, 8, 'bold')).pack(anchor='w', padx=self.px(24), pady=(self.px(4), self.px(6)))
        user = tk.Frame(sb, bg=CARD_BG, highlightbackground=BORDER, highlightthickness=1)
        user.pack(side='bottom', fill='x', padx=self.px(16), pady=self.px(16))
        av = tk.Label(user, text=USER_NAME[0], bg=PURPLE_LIGHT, fg=PURPLE_DARK,
                      font=(FONT, 14, 'bold'), width=3, height=2)
        av.pack(side='left')
        ut = tk.Frame(user, bg=CARD_BG)
        ut.pack(side='left', padx=self.px(10))
        tk.Label(ut, text=f'{APP_NAME} Kullanıcısı', bg=CARD_BG, fg=TEXT,
                 font=(FONT, 9, 'bold')).pack(anchor='w')
        tk.Label(ut, text='Yerel asistan', bg=CARD_BG, fg=TEXT_MUTED,
                 font=(FONT, 8)).pack(anchor='w')

        self.history_frame = tk.Frame(sb, bg=SIDEBAR_BG)
        self.history_frame.pack(fill='both', expand=True)

    def build_main(self):
        main = tk.Frame(self.shell, bg=CARD_BG)
        main.pack(side='left', fill='both', expand=True)
        self.main = main

        # --- üst çubuk ---
        top = tk.Frame(main, bg=CARD_BG, height=self.px(76))
        top.pack(side='top', fill='x')
        top.pack_propagate(False)
        tk.Frame(main, bg=BORDER, height=1).pack(side='top', fill='x')
        tk.Label(top, text=f'✦  {APP_NAME}  ▾', bg=BG, fg=TEXT, font=(FONT, 10),
                 padx=self.px(14), pady=self.px(8)).pack(side='left', padx=self.px(28), pady=self.px(20))
        tk.Label(top, text=APP_VERSION, bg=DARK, fg='white', font=(FONT, 10),
                 padx=self.px(14), pady=self.px(10)).pack(side='right', padx=(self.px(6), self.px(24)))
        self.button(top, '↗  Sohbeti dışa aktar', self.export_chat, bg=BG,
                    hover=PURPLE_LIGHT, font=(FONT, 9), padx=self.px(14), pady=self.px(10)).pack(
            side='right', pady=self.px(20))
        self.button(top, '•••', self.show_menu, bg=CARD_BG, hover=BG,
                    font=(FONT, 11, 'bold'), padx=self.px(10)).pack(side='right', pady=self.px(20))

        # --- alt: footer, kartlar, giriş ---
        self.status_label = tk.Label(
            main, text=f'{APP_NAME} {APP_VERSION}  •  Yerel yapay zekâ asistanı',
            bg=CARD_BG, fg=TEXT_MUTED, font=(FONT, 8))
        self.status_label.pack(side='bottom', pady=(self.px(4), self.px(8)))

        self.cards_frame = tk.Frame(main, bg=CARD_BG)
        self.cards_frame.pack(side='bottom', fill='x', padx=self.px(60), pady=(self.px(8), self.px(0)))
        for i, (icon, title, desc, prompt) in enumerate(CARDS):
            self.cards_frame.columnconfigure(i, weight=1, uniform='cards')
            card = tk.Frame(self.cards_frame, bg=CARD_BG, highlightbackground=BORDER,
                            highlightthickness=1, cursor='hand2')
            card.grid(row=0, column=i, sticky='nsew', padx=self.px(6))
            tk.Label(card, text=icon, bg=PURPLE_LIGHT, fg=PURPLE_DARK,
                     font=(FONT, 12), width=3, pady=self.px(4)).pack(anchor='w', padx=self.px(16), pady=(self.px(16), self.px(10)))
            tk.Label(card, text=title, bg=CARD_BG, fg=TEXT,
                     font=(FONT, 10, 'bold')).pack(anchor='w', padx=self.px(16))
            tk.Label(card, text=desc, bg=CARD_BG, fg=TEXT_MUTED, font=(FONT, 8),
                     justify='left').pack(anchor='w', padx=self.px(16), pady=(self.px(4), self.px(18)))
            for w in [card] + list(card.winfo_children()):
                w.bind('<Button-1>', lambda e, p=prompt: self.use_prompt(p))

        self.input_card = tk.Frame(main, bg=CARD_BG, highlightbackground=BORDER,
                                   highlightthickness=1)
        self.input_card.pack(side='bottom', fill='x', padx=self.px(66), pady=(self.px(8), self.px(8)))
        self.message_entry = tk.Text(self.input_card, height=3, wrap='word', relief='flat',
                                     font=(FONT, 12), bg=CARD_BG, fg=TEXT_MUTED, bd=0,
                                     padx=self.px(18), pady=self.px(16), insertbackground=TEXT)
        self.message_entry.pack(fill='x')
        self.message_entry.insert('1.0', PLACEHOLDER)
        self.message_entry.bind('<FocusIn>', self.entry_focus_in)
        self.message_entry.bind('<FocusOut>', self.entry_focus_out)
        self.message_entry.bind('<Return>', self.on_enter)

        bar = tk.Frame(self.input_card, bg=CARD_BG)
        bar.pack(fill='x', padx=self.px(14), pady=(self.px(0), self.px(14)))
        self.deep_btn = self.button(bar, '✧  Derin düşünme', self.toggle_deep,
                                    bg=CARD_BG, fg=PURPLE_DARK, hover=PURPLE_LIGHT,
                                    font=(FONT, 9), padx=self.px(12), pady=self.px(8))
        self.deep_btn.pack(side='left')
        self.attach_btn = self.button(bar, '▪  Dosya ekle', self.attach_files, bg=CARD_BG,
                                      fg=TEXT_MUTED, hover=BG, font=(FONT, 9))
        self.attach_btn.pack(side='left', padx=self.px(6))

        self.speak_btn = self.button(bar, '🔊', self.toggle_speak, bg=CARD_BG,
                                     fg=TEXT_MUTED, hover=BG, font=(FONT, 11))
        self.speak_btn.pack(side='right', padx=(self.px(4), self.px(10)))
        self.mic_btn = self.button(bar, '🎤', self.listen, bg=CARD_BG, fg=TEXT_MUTED,
                                   hover=BG, font=(FONT, 11))
        self.mic_btn.pack(side='right', padx=self.px(4))
        self.send_btn = self.button(bar, '➤', self.send_or_stop, bg=PURPLE, fg='white',
                                    hover=PURPLE_DARK, font=(FONT, 14, 'bold'),
                                    padx=self.px(26), pady=self.px(6))
        self.send_btn.pack(side='right', padx=self.px(4))

        # --- orta içerik: karşılama ve sohbet ---
        self.content = tk.Frame(main, bg=CARD_BG)
        self.content.pack(side='top', fill='both', expand=True)
        self.build_welcome()
        self.build_chat_view()

    def build_welcome(self):
        w = tk.Frame(self.content, bg=CARD_BG)
        self.welcome = w
        inner = tk.Frame(w, bg=CARD_BG)
        inner.place(relx=0.5, rely=0.5, anchor='center')
        self.orb = self.make_orb(inner, CARD_BG)
        self.orb.pack()
        self.greet_label = tk.Label(inner, text='', bg=CARD_BG, fg=PURPLE,
                                    font=(FONT, 24, 'bold'))
        self.greet_label.pack(pady=(self.px(10), self.px(4)))
        tk.Label(inner, text='Bugün sana nasıl yardımcı olabilirim?', bg=CARD_BG, fg=TEXT,
                 font=(FONT, 22, 'bold')).pack(pady=self.px(4))
        tk.Label(inner, text='Sorunu yaz, birlikte çözelim.', bg=CARD_BG, fg=TEXT_MUTED,
                 font=(FONT, 10)).pack(pady=self.px(6))

    def build_chat_view(self):
        f = tk.Frame(self.content, bg=CARD_BG)
        self.chat_frame = f
        self.canvas = tk.Canvas(f, bg=CARD_BG, highlightthickness=0)
        sbar = tk.Scrollbar(f, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sbar.set)
        sbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.chat_inner = tk.Frame(self.canvas, bg=CARD_BG)
        self.canvas_win = self.canvas.create_window((0, 0), window=self.chat_inner, anchor='nw')
        self.chat_inner.bind('<Configure>',
                             lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', self.on_canvas_resize)
        self.root.bind_all('<MouseWheel>', self.on_wheel)

    def on_canvas_resize(self, event):
        self.canvas.itemconfig(self.canvas_win, width=event.width)
        wrap = max(300, int(event.width * 0.68))
        for lbl in self.bubble_labels:
            try:
                lbl.config(wraplength=wrap)
            except tk.TclError:
                pass

    def on_wheel(self, event):
        if self.chat_frame.winfo_ismapped():
            self.canvas.yview_scroll(int(-event.delta / 120), 'units')

    # -------------------------------------------------
    # Görünümler
    # -------------------------------------------------
    def show_welcome(self):
        self.greet_label.config(text=f'Merhaba, {USER_NAME}!')
        self.chat_frame.pack_forget()
        self.welcome.pack(fill='both', expand=True)
        self.welcome_active = True
        self.update_cards()

    def show_chat(self):
        self.welcome.pack_forget()
        self.welcome_active = False
        self.update_cards()
        self.chat_frame.pack(fill='both', expand=True)

    def update_cards(self):
        """Ekran alçaksa kartları/halkayı gizle ki yazı kutusu her zaman görünsün."""
        if not hasattr(self, 'input_card'):
            return
        if self.welcome_active and not self.compact:
            self.cards_frame.pack(side='bottom', fill='x', padx=self.px(60),
                                  pady=(self.px(8), self.px(0)), before=self.input_card)
        else:
            self.cards_frame.pack_forget()
        if self.tight:
            self.orb.pack_forget()
        else:
            self.orb.pack(before=self.greet_label)
        self.message_entry.config(height=2 if self.compact else 3)

    def set_status(self, text):
        self.root.after(0, lambda: self.status_label.config(text=text))

    def soon(self, name):
        messagebox.showinfo(APP_NAME, f'{name} bölümü yakında eklenecek.')

    def show_menu(self):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label='Sohbeti temizle', command=self.new_chat)
        menu.add_command(label='Sohbet klasörünü göster', command=self.open_folder)
        menu.add_separator()
        menu.add_command(label='Hakkında', command=lambda: messagebox.showinfo(
            APP_NAME, f'{APP_NAME} {APP_VERSION}\nModel: {MODEL}\nGörsel model: {VISION_MODEL}'))
        x = self.root.winfo_pointerx()
        y = self.root.winfo_pointery()
        menu.tk_popup(x, y)

    def open_folder(self):
        import os
        try:
            os.startfile(CHAT_DIR)
        except Exception:
            messagebox.showinfo(APP_NAME, str(CHAT_DIR))

    # -------------------------------------------------
    # Giriş alanı
    # -------------------------------------------------
    def entry_focus_in(self, _=None):
        if self.message_entry.get('1.0', 'end').strip() == PLACEHOLDER:
            self.message_entry.delete('1.0', 'end')
            self.message_entry.config(fg=TEXT)

    def entry_focus_out(self, _=None):
        if not self.message_entry.get('1.0', 'end').strip():
            self.message_entry.insert('1.0', PLACEHOLDER)
            self.message_entry.config(fg=TEXT_MUTED)

    def get_user_text(self):
        text = self.message_entry.get('1.0', 'end').strip()
        return '' if text == PLACEHOLDER else text

    def set_user_text(self, text):
        self.message_entry.delete('1.0', 'end')
        self.message_entry.config(fg=TEXT)
        self.message_entry.insert('1.0', text)
        self.message_entry.focus_set()

    def clear_input(self):
        self.message_entry.delete('1.0', 'end')
        self.root.focus_set()
        self.entry_focus_out()

    def on_enter(self, event):
        if event.state & 0x0001:      # Shift+Enter = yeni satır
            return None
        self.send()
        return 'break'

    def use_prompt(self, prompt):
        self.set_user_text(prompt)

    def toggle_deep(self):
        self.deep_think = not self.deep_think
        if self.deep_think:
            self.deep_btn.config(bg=PURPLE_LIGHT)
            self.deep_btn.bind('<Leave>', lambda e: self.deep_btn.config(bg=PURPLE_LIGHT))
        else:
            self.deep_btn.config(bg=CARD_BG)
            self.deep_btn.bind('<Leave>', lambda e: self.deep_btn.config(bg=CARD_BG))
        self.set_status('Derin düşünme ' + ('açık' if self.deep_think else 'kapalı'))

    def toggle_speak(self):
        if not TTS_AVAILABLE:
            messagebox.showinfo(APP_NAME, 'Sesli okuma için: pip install pyttsx3')
            return
        self.speak_enabled = not self.speak_enabled
        self.speak_btn.config(fg=PURPLE_DARK if self.speak_enabled else TEXT_MUTED)
        self.set_status('Sesli okuma ' + ('açık' if self.speak_enabled else 'kapalı'))

    def speak(self, text):
        def run():
            try:
                engine = pyttsx3.init()
                engine.say(text[:600])
                engine.runAndWait()
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def listen(self):
        if not SPEECH_AVAILABLE:
            messagebox.showinfo(APP_NAME,
                                'Sesle yazma için: pip install SpeechRecognition pyaudio')
            return

        def run():
            r = sr.Recognizer()
            try:
                with sr.Microphone() as source:
                    self.set_status('Dinleniyor...')
                    r.adjust_for_ambient_noise(source, duration=0.5)
                    audio = r.listen(source, timeout=6, phrase_time_limit=20)
                self.set_status('Çözümleniyor...')
                text = r.recognize_google(audio, language='tr-TR')
                self.root.after(0, lambda: self.set_user_text(text))
                self.set_status('Hazır')
            except Exception as e:
                self.set_status(f'Mikrofon hatası: {e}')
        threading.Thread(target=run, daemon=True).start()

    # -------------------------------------------------
    # Dosya ekleme
    # -------------------------------------------------
    def attach_files(self):
        paths = filedialog.askopenfilenames(title='Dosya seç')
        for p in paths:
            path = Path(p)
            ext = path.suffix.lower()
            if ext in IMAGE_EXT:
                self.attached.append((path, 'image'))
            elif ext == '.pdf':
                if PDF_AVAILABLE:
                    self.attached.append((path, 'pdf'))
                else:
                    messagebox.showinfo(APP_NAME, 'PDF için: pip install pypdf')
            elif ext in TEXT_EXT:
                self.attached.append((path, 'text'))
            else:
                messagebox.showinfo(APP_NAME, f'Desteklenmeyen dosya türü: {ext}')
        if self.attached:
            names = ', '.join(p.name for p, _ in self.attached)
            self.attach_btn.config(text=f'▪  {len(self.attached)} dosya', fg=PURPLE_DARK)
            self.set_status(f'Ekli: {names}')

    def read_attachment(self, path, kind):
        if kind == 'image':
            return base64.b64encode(path.read_bytes()).decode()
        if kind == 'pdf':
            reader = PdfReader(str(path))
            return '\n'.join((pg.extract_text() or '') for pg in reader.pages[:30])
        return path.read_text(encoding='utf-8', errors='replace')

    # -------------------------------------------------
    # Mesajlar
    # -------------------------------------------------
    def wrap_width(self):
        return max(300, int(self.canvas.winfo_width() * 0.68))

    def add_text_label(self, parent, text, bg):
        lbl = tk.Label(parent, text=text, justify='left', anchor='w', bg=bg, fg=TEXT,
                       font=(FONT, 11), padx=self.px(16), pady=self.px(8),
                       wraplength=self.wrap_width())
        lbl.pack(fill='x')
        self.bubble_labels.append(lbl)
        return lbl

    def copy_code(self, btn, code):
        self.root.clipboard_clear()
        self.root.clipboard_append(code)
        btn.config(text='✓ Kopyalandı')
        self.root.after(1500, lambda: btn.winfo_exists() and btn.config(text='⧉ Kopyala'))

    def add_code_block(self, parent, code, lang):
        head_bg = '#2D2A3E'
        box = tk.Frame(parent, bg=DARK)
        box.pack(fill='x', padx=self.px(12), pady=self.px(6))
        head = tk.Frame(box, bg=head_bg)
        head.pack(fill='x')
        tk.Label(head, text=lang or 'kod', bg=head_bg, fg=PURPLE_SOFT, font=(FONT, 9),
                 padx=self.px(10), pady=self.px(4)).pack(side='left')
        copy = tk.Label(head, text='⧉ Kopyala', bg=head_bg, fg='#E8E4F0', font=(FONT, 9),
                        padx=self.px(10), pady=self.px(4), cursor='hand2')
        copy.pack(side='right')
        copy.bind('<Button-1>', lambda e: self.copy_code(copy, code))

        lines = code.split('\n')
        longest = max(len(l) for l in lines)
        txt = tk.Text(box, height=len(lines), width=min(longest + 1, 90), wrap='none',
                      bg=DARK, fg='#E8E4F0', font=('Consolas', 10), relief='flat', bd=0,
                      padx=self.px(12), pady=self.px(8), selectbackground='#5B4B9A',
                      highlightthickness=0)
        txt.insert('1.0', code)
        txt.config(state='disabled')
        txt.pack(fill='x')
        if longest > 90:
            hbar = tk.Scrollbar(box, orient='horizontal', command=txt.xview)
            txt.config(xscrollcommand=hbar.set)
            hbar.pack(fill='x')

    def render_rich(self, bubble, text):
        """Asistan cevabını metin + kod bloğu parçaları olarak çizer."""
        for w in bubble.winfo_children():
            w.destroy()
        self.bubble_labels = [l for l in self.bubble_labels if l.winfo_exists()]
        for kind, content, lang in split_blocks(text):
            if kind == 'code':
                self.add_code_block(bubble, content, lang)
            else:
                cleaned = clean_md(content)
                if cleaned:
                    self.add_text_label(bubble, cleaned, BG)
        if not bubble.winfo_children():
            self.add_text_label(bubble, text, BG)
        self.scroll_bottom()

    def add_message(self, role, text, stream=False):
        row = tk.Frame(self.chat_inner, bg=CARD_BG)
        row.pack(fill='x', padx=self.px(40), pady=self.px(8))
        is_user = role == 'user'
        bg = PURPLE_LIGHT if is_user else BG
        bubble = tk.Frame(row, bg=bg)
        bubble.pack(side='right' if is_user else 'left')
        if is_user or stream:
            bubble.stream = self.add_text_label(bubble, text, bg)
        else:
            self.render_rich(bubble, text)
        self.scroll_bottom()
        return bubble

    def scroll_bottom(self):
        self.canvas.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        self.canvas.yview_moveto(1.0)

    def update_bubble(self, bubble, text):
        try:
            bubble.stream.config(text=text)
            self.scroll_bottom()
        except (tk.TclError, AttributeError):
            pass

    def clear_chat_display(self):
        for w in self.chat_inner.winfo_children():
            w.destroy()
        self.bubble_labels.clear()
        self.canvas.update_idletasks()
        self.canvas.configure(scrollregion=(0, 0, 1, 1))
        self.canvas.yview_moveto(0)      # eski kaydırma konumu boş ekran bırakmasın

    # -------------------------------------------------
    # Gönderme / Durdurma / Ollama
    # -------------------------------------------------
    def set_busy(self, flag):
        self.busy = flag
        self.send_btn.config(text='■' if flag else '➤')

    def send_or_stop(self):
        if self.busy:
            self.stop_generation()
        else:
            self.send()

    def stop_generation(self):
        self.stop_event.set()
        r = self.response
        if r is not None:
            try:
                r.close()          # bekleyen okumayı keser
            except Exception:
                pass
        self.set_status('Durduruluyor...')

    def send(self):
        if self.busy:
            return
        text = self.get_user_text()
        if not text and not self.attached:
            return
        if not text:
            text = 'Ekli dosyayı incele ve açıkla.'

        images = []
        shown = text
        content = text
        for path, kind in self.attached:
            try:
                data = self.read_attachment(path, kind)
            except Exception as e:
                messagebox.showerror(APP_NAME, f'{path.name} okunamadı: {e}')
                continue
            if kind == 'image':
                images.append(data)
                content += f'\n\n[Görsel: {path.name}]'
            else:
                content += f'\n\n[Dosya: {path.name}]\n{data[:8000]}'
            shown += f'\n📎 {path.name}'
        self.attached = []
        self.attach_btn.config(text='▪  Dosya ekle', fg=TEXT_MUTED)

        self.clear_input()
        self.show_chat()
        self.add_message('user', shown)
        self.conversation.append({'role': 'user', 'content': content})
        direct = None if images else direct_math_answer(text)
        if direct:                       # saf işlem: modele sormadan doğru sonucu ver
            self.add_message('assistant', direct)
            self.conversation.append({'role': 'assistant', 'content': direct})
            self.save_current_chat()
            return
        bubble = self.add_message('assistant', '...', stream=True)

        self.stop_event.clear()
        self.set_busy(True)
        self.set_status('Can AI yazıyor...  (durdurmak için ■)')
        threading.Thread(target=self.worker, args=(text, images, bubble),
                         daemon=True).start()

    def worker(self, user_text, images, bubble):
        prefix = ''
        model_text = ''
        try:
            system = SYSTEM_PROMPT + (DEEP_PROMPT if self.deep_think else '')
            history = [dict(m) for m in self.conversation[-20:]]

            if user_text.lower().startswith('/ara '):
                query = user_text[5:].strip()
                if SEARCH_AVAILABLE and query:
                    self.set_status('İnternette aranıyor...')
                    try:
                        results = DDGS().text(query, max_results=4)
                        info = '\n'.join(f"- {r.get('title')}: {r.get('body')}" for r in results)
                        history[-1]['content'] += f'\n\n[İnternet sonuçları]\n{info}'
                    except Exception as e:
                        history[-1]['content'] += f'\n\n(Arama başarısız: {e})'
                elif not SEARCH_AVAILABLE:
                    history[-1]['content'] += '\n\n(Arama modülü kurulu değil: pip install ddgs)'

            # --- matematik: önce sympy (denklem/türev/integral), olmazsa hesap makinesi ---
            sym = None
            if not images:
                try:
                    sym = solve_math(user_text)
                except Exception:
                    sym = None
            hints = []
            if sym:
                prefix = f'✅ Sonuç (hesaplandı): {sym}\n\n'
                history[-1]['content'] += ('\n\n[Hesap sonucu - kesin doğrudur. Adımları bu sonuca '
                                           'götürecek şekilde kısaca açıkla, farklı sonuç yazma]\n'
                                           + sym)
                self.root.after(0, lambda: self.update_bubble(bubble, prefix + '...'))
            else:
                hints = math_hints(user_text)
                if hints:
                    history[-1]['content'] += ('\n\n[Hesap makinesi sonuçları - kesin doğrudur, '
                                               'aynen kullan]\n' + '\n'.join(hints))
            is_math = bool(sym) or bool(hints) or bool(MATH_WORDS.search(user_text))

            model = MODEL
            if images:
                history[-1]['images'] = images
                model = VISION_MODEL

            payload = {
                'model': model,
                'messages': [{'role': 'system', 'content': system}] + history,
                'stream': True,
                'options': {
                    'temperature': 0.3 if is_math else 0.7,
                    'top_p': 0.9,
                    'repeat_penalty': 1.18,     # aynı cümleyi tekrarlamayı engeller
                    'repeat_last_n': 256,
                    'num_ctx': 4096,
                    'num_predict': 1200,        # sonsuz uzayan cevapları keser
                },
            }
            if not self.stop_event.is_set():
                r = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=(5, 300))
                self.response = r
                r.raise_for_status()
                for line in r.iter_lines():
                    if self.stop_event.is_set():
                        break
                    if not line:
                        continue
                    chunk = json.loads(line)
                    piece = chunk.get('message', {}).get('content', '')
                    if piece:
                        model_text += piece
                        self.root.after(0, lambda t=prefix + model_text:
                                        self.update_bubble(bubble, t))
                    if chunk.get('done'):
                        break
                if not model_text and not self.stop_event.is_set():
                    model_text = '(Boş cevap geldi, tekrar dene.)'
        except requests.exceptions.ConnectionError:
            if not self.stop_event.is_set():
                model_text = ('Ollama\'ya bağlanılamadı.\nOllama\'nın açık olduğundan emin ol '
                              f'(ollama serve) ve modeli indir: ollama pull {MODEL}')
        except requests.exceptions.HTTPError as e:
            model_text = f'Ollama hatası: {e}\nModel yüklü mü? (ollama list)'
        except Exception as e:
            if not self.stop_event.is_set():
                model_text = f'Beklenmeyen hata: {e}'
        finally:
            self.response = None

        final = prefix + model_text
        if self.stop_event.is_set():
            final = (final.rstrip() + '\n\n') if final.strip() else ''
            final += '■ (durduruldu)'
        self.root.after(0, lambda: self.finish(bubble, final))

    def finish(self, bubble, full):
        self.render_rich(bubble, full)
        self.conversation.append({'role': 'assistant', 'content': full})
        self.set_busy(False)
        self.set_status(f'{APP_NAME} {APP_VERSION}  •  Yerel yapay zekâ asistanı')
        self.save_current_chat()
        if self.speak_enabled and TTS_AVAILABLE:
            self.speak(re.sub(r'```.*?```', ' kod bloğu. ', full, flags=re.S))

    # -------------------------------------------------
    # Sohbet kaydı
    # -------------------------------------------------
    def save_current_chat(self):
        if not self.conversation:
            return
        if self.current_chat_file is None:
            self.current_chat_file = CHAT_DIR / datetime.now().strftime('sohbet_%Y%m%d_%H%M%S.json')
        first_user = next((m['content'] for m in self.conversation
                           if m.get('role') == 'user'), 'Yeni sohbet')
        data = {
            'title': first_user[:45].replace('\n', ' '),
            'date': datetime.now().isoformat(),
            'messages': self.conversation,
        }
        tmp = self.current_chat_file.with_suffix('.tmp')
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            tmp.replace(self.current_chat_file)
            self.refresh_history()
        except OSError as e:
            print('Sohbet kaydetme hatası:', e)

    def load_chat(self, path):
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
        except Exception as e:
            messagebox.showerror(APP_NAME, f'Sohbet açılamadı: {e}')
            return
        self.save_current_chat()
        self.conversation = data.get('messages', [])
        self.current_chat_file = Path(path)
        self.clear_chat_display()
        self.show_chat()
        for m in self.conversation:
            if m.get('role') in ('user', 'assistant'):
                self.add_message(m['role'], m.get('content', ''))

    def delete_chat(self, path):
        if messagebox.askyesno(APP_NAME, 'Bu sohbet silinsin mi?'):
            try:
                Path(path).unlink()
            except OSError:
                pass
            if self.current_chat_file == path:
                self.new_chat(save=False)
            self.refresh_history()

    def new_chat(self, save=True):
        if self.busy:
            return
        if save:
            self.save_current_chat()
        self.conversation = []
        self.current_chat_file = None
        self.attached = []
        self.attach_btn.config(text='▪  Dosya ekle', fg=TEXT_MUTED)
        self.clear_chat_display()
        self.show_welcome()
        self.refresh_history()

    def refresh_history(self):
        for w in self.history_frame.winfo_children():
            w.destroy()
        files = sorted(CHAT_DIR.glob('sohbet_*.json'), reverse=True)
        shown = 0
        for f in files:
            try:
                title = json.loads(f.read_text(encoding='utf-8')).get('title', f.stem)
            except Exception:
                continue
            if self.history_filter and self.history_filter not in title.lower():
                continue
            shown += 1
            if shown > 12:
                break
            active = (f == self.current_chat_file)
            short = title if len(title) <= 26 else title[:25] + '…'
            lbl = self.button(self.history_frame, f'▫  {short}', lambda p=f: self.load_chat(p),
                              bg=PURPLE_LIGHT if active else SIDEBAR_BG, fg=TEXT,
                              hover=PURPLE_LIGHT, font=(FONT, 10), padx=self.px(24), pady=self.px(7),
                              anchor='w')
            lbl.pack(fill='x')
            lbl.bind('<Button-3>', lambda e, p=f: self.delete_chat(p))

    def export_chat(self):
        if not self.conversation:
            messagebox.showinfo(APP_NAME, 'Dışa aktarılacak sohbet yok.')
            return
        path = filedialog.asksaveasfilename(
            defaultextension='.txt', filetypes=[('Metin dosyası', '*.txt')],
            initialfile=datetime.now().strftime('canai_%Y%m%d_%H%M.txt'))
        if not path:
            return
        lines = []
        for m in self.conversation:
            who = USER_NAME if m['role'] == 'user' else APP_NAME
            lines.append(f"{who}:\n{m['content']}\n")
        Path(path).write_text('\n'.join(lines), encoding='utf-8')
        self.set_status('Sohbet dışa aktarıldı.')

    # -------------------------------------------------
    # Arama kutusu
    # -------------------------------------------------
    def search_focus_in(self, _=None):
        if self.search_entry.get() == SEARCH_PLACEHOLDER:
            self.search_entry.delete(0, 'end')
            self.search_entry.config(fg=TEXT)

    def search_focus_out(self, _=None):
        if not self.search_entry.get().strip():
            self.search_entry.delete(0, 'end')
            self.search_entry.insert(0, SEARCH_PLACEHOLDER)
            self.search_entry.config(fg=TEXT_MUTED)

    def search_changed(self, _=None):
        value = self.search_entry.get()
        self.history_filter = '' if value == SEARCH_PLACEHOLDER else value.strip().lower()
        self.refresh_history()

    def on_close(self):
        self.save_current_chat()
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    CanAI(root)
    root.mainloop()
