"""ポッドキャストのアートワーク生成。

- docs/cover-v2.jpg : 番組全体のカバー(チャンネル)
  ※ 差し替えるときは COVER_FILE の番号を上げ、config.PODCAST_COVER_FILE も
    合わせて更新すること。配信先がURL単位でキャッシュするため、同名のまま
    中身だけ差し替えても反映されない。
- docs/art/lux.jpg  : 第1弾 Rosalía『LUX』のエピソード・アート
- docs/art/gkmc.jpg : 第2弾 Kendrick Lamar『good kid, m.A.A.d city』のエピソード・アート

実在のアルバムジャケットは複製せず、作品のテーマから起こしたオリジナルの図案。
macOS のシステムフォント(Didot / Futura / Avenir Next / Hiragino)を使用。
共通の意匠(粒状感・ヴィネット・トラッキングした欧文＋日本語)でシリーズ感を出す。
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

S = 3000          # 書き出しサイズ(正方形)
SMALL = 600       # グラデーション/マスクの内部生成サイズ(拡大して滑らかに)

OUT = Path(__file__).resolve().parent.parent / "docs"
COVER_FILE = "cover-v2.jpg"   # config.PODCAST_COVER_FILE と揃えること

def _pick_font(*candidates):
    """先に見つかったフォントを使う。

    既定は macOS のシステムフォント。Linux(CI や作業用コンテナ)には存在しないので、
    同系統の代替を後ろに並べておく。代替は Debian/Ubuntu の
    fonts-gfs-didot / fonts-texgyre / fonts-noto-cjk で入る。
    """
    for path in candidates:
        if Path(path).exists():
            return path
    raise FileNotFoundError(f"使えるフォントがありません: {candidates}")


F_DIDOT = _pick_font(
    "/System/Library/Fonts/Supplemental/Didot.ttc",
    "/usr/share/fonts/opentype/didot/GFSDidot.otf",
)
F_FUTURA = _pick_font(
    "/System/Library/Fonts/Supplemental/Futura.ttc",
    "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyreadventor-regular.otf",
)
F_AVENIR = _pick_font(
    "/System/Library/Fonts/Avenir Next.ttc",
    "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyreheros-regular.otf",
)
F_JP = _pick_font(
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
)


def font(path, size, index=0):
    # 代替フォントは単一フェイスの .otf なので、フェイス番号は捨てる
    if not path.endswith(".ttc"):
        index = 0
    return ImageFont.truetype(path, size, index=index)


# ---------- 下地 ----------

def vgradient(stops):
    """縦グラデーション。stops: [(0..1, (r,g,b)), ...]"""
    strip = Image.new("RGB", (1, SMALL))
    px = strip.load()
    for y in range(SMALL):
        t = y / (SMALL - 1)
        c = stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                k = 0 if p1 == p0 else (t - p0) / (p1 - p0)
                k = k * k * (3 - 2 * k)  # smoothstep
                c = tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                break
        px[0, y] = c
    return strip.resize((S, S), Image.LANCZOS)


def radial_mask(cx, cy, radius, falloff=2.2):
    """中心が明るい円形マスク(L)。座標・半径は最終サイズ基準。"""
    k = SMALL / S
    m = Image.new("L", (SMALL, SMALL), 0)
    d = ImageDraw.Draw(m)
    steps = 140
    for i in range(steps, 0, -1):
        t = i / steps
        r = radius * k * t
        v = int(255 * ((1 - t) ** falloff))
        d.ellipse([cx * k - r, cy * k - r, cx * k + r, cy * k + r], fill=v)
    return m.resize((S, S), Image.LANCZOS).filter(ImageFilter.GaussianBlur(S // 260))


def glow(base, cx, cy, radius, color, falloff=2.2):
    base.paste(Image.new("RGB", base.size, color), (0, 0), radial_mask(cx, cy, radius, falloff))


def vignette(img, strength=0.6, radius_ratio=0.80):
    m = radial_mask(S / 2, S / 2, S * radius_ratio, falloff=1.5)
    inv = ImageChops.invert(m).point(lambda v: int(v * strength))
    img.paste(Image.new("RGB", img.size, (0, 0, 0)), (0, 0), inv)


def grain(img, amount=0.055, sigma=26):
    noise = Image.effect_noise((S, S), sigma).convert("RGB")
    return Image.blend(img, noise, amount)


# ---------- 文字 ----------

def tracked(draw, text, fnt, y, fill, tracking=0, cx=S / 2):
    """字間(トラッキング)を効かせた中央揃えテキスト。yはアセンダ基準の上端。"""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += w + tracking
    return total


class Stack:
    """字面(グリフ)の実寸で縦に積んでいくレイアウト。重なりと余白を正確に制御する。"""

    def __init__(self, draw, top):
        self.d = draw
        self.y = top

    def gap(self, px):
        self.y += px
        return self

    def text(self, text, fnt, fill, tracking=0):
        top_off, bot_off = fnt.getbbox(text)[1], fnt.getbbox(text)[3]
        tracked(self.d, text, fnt, self.y - top_off, fill, tracking)
        self.y += bot_off - top_off
        return self

    def rule(self, half_width, color, w=3):
        self.d.line([S / 2 - half_width, self.y, S / 2 + half_width, self.y], fill=color, width=w)
        self.y += w
        return self


# =====================================================================
# 1. 番組カバー ── レコードの溝と、灯り
# =====================================================================

def make_channel_cover():
    img = vgradient([(0.0, (13, 13, 16)), (0.55, (22, 19, 19)), (1.0, (30, 23, 18))])

    cx, cy = S / 2, S * 0.415
    glow(img, cx, cy, S * 0.40, (196, 150, 86), falloff=2.6)   # 中心の灯り
    glow(img, cx, cy, S * 0.13, (255, 226, 178), falloff=2.0)

    # レコードの溝(同心円)
    rings = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rings)
    r = S * 0.085
    i = 0
    while r < S * 0.46:
        fade = 1 - (r / (S * 0.46)) ** 1.7
        a = int(46 + 78 * fade)
        col = (236, 216, 184, a) if i % 7 else (214, 172, 104, min(255, a + 46))
        rd.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=3)
        r += S * 0.0122
        i += 1
    img = Image.alpha_composite(img.convert("RGBA"), rings).convert("RGB")

    # 中心のレーベル部
    d = ImageDraw.Draw(img)
    rr = S * 0.052
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(24, 19, 16), outline=(201, 162, 96), width=5)
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(201, 162, 96))

    gold, cream, muted = (201, 162, 96), (240, 233, 219), (150, 141, 128)

    s = Stack(d, S * 0.700)
    s.text("ALBUM DEEP DIVE", font(F_FUTURA, 74, 0), gold, tracking=44)
    s.gap(58).rule(S * 0.105, (134, 113, 80), 4).gap(72)
    s.text("アルバム全曲解説", font(F_JP, 238, 2), cream, tracking=16)
    s.gap(74).text("名盤を、1曲ずつ。", font(F_JP, 82, 0), muted, tracking=12)
    print("  cover type bottom:", int(s.y))

    vignette(img, 0.62, 0.80)
    return grain(img, 0.05)


# =====================================================================
# 2. 第1弾 Rosalía『LUX』 ── 光背(ひかり)
# =====================================================================

def make_lux():
    img = vgradient([(0.0, (11, 13, 34)), (0.45, (32, 20, 54)), (1.0, (13, 11, 30))])

    cx, cy = S / 2, S * 0.395

    # 放射する光条
    rays = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    n = 96
    for i in range(n):
        a = 2 * math.pi * i / n
        long_ray = (i % 4 == 0)
        r0 = S * 0.115
        r1 = S * (0.46 if long_ray else 0.335)
        w = 7 if long_ray else 4
        alpha = 128 if long_ray else 74
        rd.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a),
                 cx + r1 * math.cos(a), cy + r1 * math.sin(a)],
                fill=(255, 232, 190, alpha), width=w)
    rays = rays.filter(ImageFilter.GaussianBlur(4))
    img = Image.alpha_composite(img.convert("RGBA"), rays).convert("RGB")

    # 光輪
    glow(img, cx, cy, S * 0.36, (150, 120, 190), falloff=2.8)
    glow(img, cx, cy, S * 0.155, (255, 236, 198), falloff=2.1)
    glow(img, cx, cy, S * 0.055, (255, 252, 244), falloff=1.6)

    d = ImageDraw.Draw(img)
    arcs = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arcs)
    for rr, a in ((S * 0.205, 92), (S * 0.245, 58), (S * 0.300, 34)):
        ad.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(255, 236, 205, a), width=3)
    img = Image.alpha_composite(img.convert("RGBA"), arcs).convert("RGB")
    d = ImageDraw.Draw(img)

    cream, gold, muted = (243, 236, 222), (222, 190, 128), (168, 156, 178)

    Stack(d, S * 0.068).text("SERIES 01", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.660)
    s.text("ROSALÍA", font(F_DIDOT, 146, 0), gold, tracking=54)
    s.gap(64).text("LUX", font(F_DIDOT, 430, 2), cream, tracking=30)
    s.gap(76).rule(S * 0.086, (128, 112, 104), 3).gap(58)
    s.text("全曲解説", font(F_JP, 78, 0), muted, tracking=26)
    print("  lux type bottom:", int(s.y))

    vignette(img, 0.6, 0.82)
    return grain(img, 0.05)


# =====================================================================
# 3. 第2弾 Kendrick Lamar『good kid, m.A.A.d city』 ── 夜のコンプトン
# =====================================================================

def _palm(d, x, base_y, h, lean=1.0, scale=1.0, col=(9, 8, 12)):
    """幹＋葉のシルエット。"""
    top_x = x + 120 * lean * scale
    top_y = base_y - h
    pts = []
    for i in range(21):
        t = i / 20
        px = x + (top_x - x) * (t ** 1.6)
        py = base_y - h * t
        pts.append((px, py))
    for i in range(len(pts) - 1):
        w = int((34 - 22 * (i / len(pts))) * scale)
        d.line([pts[i], pts[i + 1]], fill=col, width=max(4, w), joint="curve")

    for k in range(9):
        ang = math.pi * (0.06 + 0.98 * k / 8) + math.pi  # 上向きに扇状
        length = (300 + 130 * math.sin(k * 1.7)) * scale
        seg = []
        for j in range(15):
            t = j / 14
            rr = length * t
            sag = 210 * scale * (t ** 2.1)
            seg.append((top_x + rr * math.cos(ang), top_y + rr * math.sin(ang) + sag))
        for j in range(len(seg) - 1):
            w = int((26 - 22 * (j / len(seg))) * scale)
            d.line([seg[j], seg[j + 1]], fill=col, width=max(3, w), joint="curve")


def make_gkmc():
    horizon = S * 0.615
    img = vgradient([
        (0.0, (9, 13, 34)), (0.34, (26, 26, 58)), (0.52, (72, 46, 62)),
        (0.605, (150, 88, 60)), (0.618, (26, 20, 26)), (1.0, (12, 10, 15)),
    ])

    # 街灯の光
    glow(img, S * 0.735, horizon - S * 0.055, S * 0.30, (206, 118, 52), falloff=2.7)
    glow(img, S * 0.735, horizon - S * 0.055, S * 0.055, (255, 214, 150), falloff=1.8)
    glow(img, S * 0.22, horizon - S * 0.01, S * 0.16, (150, 74, 60), falloff=2.6)

    d = ImageDraw.Draw(img)
    dark = (9, 8, 12)

    # 電線と電柱
    d.rectangle([S * 0.735 - 9, horizon - S * 0.30, S * 0.735 + 9, horizon], fill=dark)
    d.line([S * 0.735, horizon - S * 0.30, S * 0.700, horizon - S * 0.312], fill=dark, width=9)
    d.ellipse([S * 0.700 - 34, horizon - S * 0.327, S * 0.700 + 34, horizon - S * 0.297],
              fill=(255, 205, 140))
    for off, sag in ((0.020, 0.052), (0.041, 0.064)):
        pts = []
        for i in range(41):
            t = i / 40
            y = horizon - S * (0.30 - off) + S * sag * math.sin(math.pi * t)
            pts.append((S * t, y))
        d.line(pts, fill=(14, 12, 18), width=6, joint="curve")

    # ヤシの木
    _palm(d, S * 0.135, horizon + S * 0.010, S * 0.375, lean=1.0, scale=1.0)
    _palm(d, S * 0.345, horizon + S * 0.004, S * 0.265, lean=-0.7, scale=0.74)
    _palm(d, S * 0.905, horizon + S * 0.008, S * 0.315, lean=-1.1, scale=0.86)

    # 遠景の街並み
    for bx, bw, bh in ((0.44, 0.075, 0.052), (0.52, 0.05, 0.035), (0.58, 0.062, 0.045),
                       (0.655, 0.04, 0.03), (0.03, 0.06, 0.04)):
        d.rectangle([S * bx, horizon - S * bh, S * (bx + bw), horizon], fill=(15, 13, 20))

    # シネマスコープの黒帯("A Short Film" への目配せ)
    bar = int(S * 0.072)
    d.rectangle([0, 0, S, bar], fill=(0, 0, 0))
    d.rectangle([0, S - bar, S, S], fill=(0, 0, 0))

    cream, amber, muted = (238, 231, 218), (226, 154, 78), (156, 148, 140)

    Stack(d, S * 0.100).text("SERIES 02", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.650)
    s.text("KENDRICK LAMAR", font(F_FUTURA, 80, 0), amber, tracking=40)
    s.gap(66).text("good kid,", font(F_AVENIR, 208, 2), cream, tracking=6)
    s.gap(46).text("m.A.A.d city", font(F_AVENIR, 208, 2), cream, tracking=6)
    s.gap(70).rule(S * 0.082, (112, 98, 88), 3).gap(54)
    s.text("全曲解説", font(F_JP, 74, 0), muted, tracking=26)
    print("  gkmc type bottom:", int(s.y), "/ letterbox starts:", int(S - S * 0.072))

    vignette(img, 0.55, 0.86)
    return grain(img, 0.062)


# =====================================================================
# 4. 第3弾 Beyoncé『Lemonade』 ── 黄金の水面(オシュンと南部の夜)
# =====================================================================

def make_lemonade():
    horizon = S * 0.600
    img = vgradient([
        (0.0, (8, 24, 27)), (0.30, (16, 44, 44)), (0.50, (58, 66, 46)),
        (0.585, (152, 112, 42)), (0.601, (14, 30, 32)), (1.0, (7, 14, 17)),
    ])

    cx, sy = S / 2, horizon - S * 0.022
    glow(img, cx, sy, S * 0.34, (186, 136, 44), falloff=2.6)   # オシュンの黄金
    glow(img, cx, sy, S * 0.075, (255, 226, 152), falloff=1.8)

    d = ImageDraw.Draw(img)
    rr = S * 0.050
    d.ellipse([cx - rr, sy - rr, cx + rr, sy + rr], fill=(255, 233, 172))

    # 水面の反射(「When the Levee Breaks」の水、川の女神オシュン)
    ripples = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rp = ImageDraw.Draw(ripples)
    random.seed(7)
    y = horizon + S * 0.006
    end = S * 0.735
    while y < end:
        t = (y - horizon) / (end - horizon)
        w = S * 0.018 + S * 0.105 * t + random.uniform(-S * 0.014, S * 0.014)
        a = int(165 * (1 - t) ** 1.25)
        off = random.uniform(-S * 0.012, S * 0.012)
        rp.line([cx - w + off, y, cx + w + off, y], fill=(255, 214, 140, a), width=5)
        y += S * 0.0092
    img = Image.alpha_composite(img.convert("RGBA"), ripples).convert("RGB")
    d = ImageDraw.Draw(img)

    # 南部の樹とサルオガセモドキ(スパニッシュモス)
    moss = (7, 17, 17)
    branch = []
    for i in range(41):
        t = i / 40
        branch.append((S * t, S * (0.052 + 0.030 * math.sin(t * 3.1 + 0.6))))
    for i in range(len(branch) - 1):
        d.line([branch[i], branch[i + 1]], fill=moss, width=int(S * 0.020), joint="curve")

    random.seed(3)
    for i in range(19):
        bx = S * (0.028 + 0.052 * i) + random.uniform(-S * 0.008, S * 0.008)
        by = S * (0.052 + 0.030 * math.sin((bx / S) * 3.1 + 0.6)) + S * 0.008
        length = random.uniform(S * 0.055, S * 0.195)
        seg = []
        for j in range(16):
            t = j / 15
            seg.append((bx + S * 0.016 * math.sin(t * 5.0 + i), by + length * t))
        for j in range(len(seg) - 1):
            w = max(3, int((14 - 11 * (j / len(seg))) * (S / 3000) * 1.6))
            d.line([seg[j], seg[j + 1]], fill=moss, width=w, joint="curve")

    cream, gold, muted = (240, 232, 214), (223, 176, 86), (150, 156, 148)

    Stack(d, S * 0.140).text("SERIES 03", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.735)
    s.text("BEYONCÉ", font(F_DIDOT, 142, 0), gold, tracking=52)
    s.gap(58).text("LEMONADE", font(F_DIDOT, 296, 2), cream, tracking=24)
    s.gap(68).rule(S * 0.084, (118, 106, 88), 3).gap(54)
    s.text("全曲解説", font(F_JP, 76, 0), muted, tracking=26)
    print("  lemonade type bottom:", int(s.y))

    vignette(img, 0.58, 0.84)
    return grain(img, 0.055)


# =====================================================================
# 5. 第4弾 Bad Bunny『Debí Tirar Más Fotos』 ── 撮り忘れた午後(プエルトリコ)
# =====================================================================

def make_dtmf():
    """カリブの午後の光、椰子、そして“写真”のフレーム。
    タイトル(=もっと写真を撮っておけばよかった)にちなみ、白フチの
    スナップ写真の枠を画面に据える。"""
    img = vgradient([
        (0.0, (18, 92, 132)), (0.34, (58, 148, 168)), (0.56, (150, 190, 168)),
        (0.655, (214, 176, 96)), (0.668, (30, 78, 74)), (1.0, (14, 44, 46)),
    ])

    horizon = S * 0.665
    glow(img, S * 0.50, horizon - S * 0.068, S * 0.32, (226, 168, 74), falloff=2.6)
    glow(img, S * 0.50, horizon - S * 0.068, S * 0.062, (255, 236, 176), falloff=1.8)

    d = ImageDraw.Draw(img)

    # 海の照り返し
    shim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sp = ImageDraw.Draw(shim)
    random.seed(11)
    y = horizon + S * 0.005
    while y < S * 0.80:
        t = (y - horizon) / (S * 0.80 - horizon)
        w = S * 0.02 + S * 0.115 * t + random.uniform(-S * 0.015, S * 0.015)
        sp.line([S * 0.5 - w, y, S * 0.5 + w, y],
                fill=(255, 226, 160, int(140 * (1 - t) ** 1.3)), width=5)
        y += S * 0.0095
    img = Image.alpha_composite(img.convert("RGBA"), shim).convert("RGB")
    d = ImageDraw.Draw(img)

    # 椰子(両端に配置して写真の枠を邪魔しない)
    _palm(d, S * 0.085, horizon + S * 0.02, S * 0.40, lean=1.0, scale=1.05, col=(16, 46, 44))
    _palm(d, S * 0.945, horizon + S * 0.015, S * 0.33, lean=-1.15, scale=0.9, col=(16, 46, 44))

    # スナップ写真(ポラロイド風)。夕景そのものを“写真に収める”ように重ねる
    fw, fh = int(S * 0.520), int(S * 0.390)
    bw, bw_bottom = 34, 124
    frame = Image.new("RGBA", (fw, fh), (247, 244, 236, 236))
    ImageDraw.Draw(frame).rectangle(
        [bw, bw, fw - bw, fh - bw_bottom], fill=(0, 0, 0, 0)
    )
    frame = frame.rotate(-3.0, expand=True, resample=Image.BICUBIC)
    img = img.convert("RGBA")
    img.alpha_composite(
        frame,
        (int(S * 0.5 - frame.width / 2), int(S * 0.475 - frame.height / 2)),
    )
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)

    cream, gold, muted = (243, 238, 226), (232, 196, 118), (176, 196, 192)

    Stack(d, S * 0.055).text("SERIES 04", font(F_FUTURA, 58, 0), (228, 240, 238), tracking=40)

    s = Stack(d, S * 0.700)
    s.text("BAD BUNNY", font(F_FUTURA, 88, 0), gold, tracking=46)
    s.gap(54).text("DEBÍ TIRAR", font(F_DIDOT, 180, 2), cream, tracking=18)
    s.gap(28).text("MÁS FOTOS", font(F_DIDOT, 180, 2), cream, tracking=18)
    s.gap(54).rule(S * 0.078, (126, 152, 146), 3).gap(48)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  dtmf type bottom:", int(s.y))

    vignette(img, 0.52, 0.86)
    return grain(img, 0.058)


# =====================================================================
# 6. 第5弾 Radiohead『OK Computer』 ── 高速道路と、無機質な信号
# =====================================================================

def make_okc():
    """他4枚が自然物(光・街・水・夕景)なのに対し、この一枚だけは幾何学と機械。
    夜の高速道路を上から見た図と、淡々と流れる走査線で構成する。"""
    img = vgradient([
        (0.0, (14, 18, 24)), (0.42, (26, 34, 44)), (0.72, (40, 52, 62)),
        (1.0, (12, 15, 20)),
    ])

    d = ImageDraw.Draw(img)
    cx = S * 0.5
    vanish_y = S * 0.395           # 消失点
    road_y = S * 0.618             # 手前側
    half = S * 0.255               # 手前側の道幅(片側)

    # ヘッドライトの滲み(消失点の光)。線を描く前に置く
    glow(img, cx, vanish_y, S * 0.19, (104, 134, 166), falloff=2.8)
    glow(img, cx, vanish_y, S * 0.032, (224, 240, 255), falloff=1.9)

    # 道路は塗らず、収束する2本の路肩線と中央の破線だけで示す
    road = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(road)
    for sign in (-1, 1):
        rd.line([cx + sign * S * 0.004, vanish_y, cx + sign * half, road_y],
                fill=(176, 198, 214, 190), width=5)
    n = 22
    for i in range(n):
        t0 = i / n
        t1 = t0 + 0.030
        y0 = vanish_y + (road_y - vanish_y) * (t0 ** 1.8)
        y1 = vanish_y + (road_y - vanish_y) * (t1 ** 1.8)
        w0 = S * (0.0012 + 0.0072 * t0)
        w1 = S * (0.0012 + 0.0072 * t1)
        a = int(38 + 180 * t0)
        rd.polygon([(cx - w0, y0), (cx + w0, y0), (cx + w1, y1), (cx - w1, y1)],
                   fill=(228, 218, 184, a))
    img = Image.alpha_composite(img.convert("RGBA"), road).convert("RGB")
    d = ImageDraw.Draw(img)

    # 走査線(ブラウン管/端末の質感)
    scan = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scan)
    y = 0
    while y < S:
        sd.line([0, y, S, y], fill=(0, 0, 0, 34), width=2)
        y += 6
    img = Image.alpha_composite(img.convert("RGBA"), scan).convert("RGB")
    d = ImageDraw.Draw(img)

    # 幾何学的な枠(端末の窓)
    m = S * 0.070
    d.rectangle([m, m, S - m, S - m], outline=(150, 168, 186), width=4)
    for corner in ((m, m), (S - m, m), (m, S - m), (S - m, S - m)):
        d.rectangle([corner[0] - 16, corner[1] - 16, corner[0] + 16, corner[1] + 16],
                    fill=(196, 214, 230))

    cream, cyan, muted = (232, 240, 246), (150, 200, 214), (140, 158, 172)

    Stack(d, S * 0.108).text("SERIES 05", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.665)
    s.text("RADIOHEAD", font(F_FUTURA, 100, 0), cyan, tracking=54)
    s.gap(62).text("OK", font(F_DIDOT, 300, 2), cream, tracking=30)
    s.gap(24).text("COMPUTER", font(F_DIDOT, 232, 2), cream, tracking=20)
    s.gap(64).rule(S * 0.076, (120, 140, 156), 3).gap(52)
    s.text("全曲解説", font(F_JP, 74, 0), muted, tracking=26)
    print("  okc type bottom:", int(s.y))

    vignette(img, 0.56, 0.86)
    return grain(img, 0.062)


# =====================================================================
# 7. 第6弾 Daddy Yankee『Barrio Fino』 ── 団地の窓と、低音の輪
# =====================================================================

def make_barrio():
    """『上品な(fino)barrio』というタイトルの反転を、意匠で言う。
    第2弾GKMCが「夕景・ヤシ・電線」の情景なのに対し、こちらは正面からの幾何学。
    カセリオ(公営団地)の窓のグリッドを金で描き、そこからデンボウの低音が
    同心円で広がっていく構図。安価な素材を金に置き換える=barrio fino。"""
    img = vgradient([
        (0.0, (14, 8, 24)), (0.38, (34, 16, 34)), (0.66, (58, 28, 26)),
        (1.0, (12, 7, 14)),
    ])

    cx, cy = S / 2, S * 0.330

    # ナトリウム灯の橙。団地の背後から
    glow(img, cx, cy, S * 0.40, (198, 108, 40), falloff=2.6)
    glow(img, cx, cy, S * 0.11, (255, 210, 132), falloff=1.9)

    # 低音の同心円(デンボウの拍)。窓より先に置いて奥行きを出す
    rings = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rings)
    r = S * 0.08
    i = 0
    while r < S * 0.52:
        fade = 1 - (r / (S * 0.52)) ** 1.4
        a = int(30 + 108 * fade)
        col = (244, 192, 100, min(255, a + 54)) if i % 4 == 0 else (226, 206, 188, a)
        rd.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=8 if i % 4 == 0 else 4)
        r += S * 0.0215
        i += 1
    img = Image.alpha_composite(img.convert("RGBA"), rings).convert("RGB")

    # カセリオ(公営団地)を正面から。窓のグリッドだけで建物を示す
    d = ImageDraw.Draw(img)
    dark = (13, 8, 15)
    rnd = random.Random(2004)          # 発売年で固定。再生成しても同じ絵になる
    blocks = ((0.030, 0.215, 0.300), (0.265, 0.235, 0.212),
              (0.520, 0.225, 0.255), (0.775, 0.195, 0.180))
    base_y = S * 0.610
    for bx, bw, bh in blocks:
        x0, x1 = S * bx, S * (bx + bw)
        y0 = base_y - S * bh
        d.rectangle([x0, y0, x1, base_y], fill=dark)
        cols = max(3, int(bw / 0.052))
        rows = max(3, int(bh / 0.062))
        mw, mh = (x1 - x0) / cols, (base_y - y0) / rows
        for c in range(cols):
            for rr in range(rows):
                wx = x0 + mw * (c + 0.30)
                wy = y0 + mh * (rr + 0.34)
                ww, wh = mw * 0.40, mh * 0.34
                lit = rnd.random()
                if lit < 0.44:
                    col = (252, 208, 124) if lit < 0.30 else (238, 158, 84)
                else:
                    col = (32, 24, 30)
                d.rectangle([wx, wy, wx + ww, wy + wh], fill=col)

    # 手前の路面。金の一本線で締める
    d.rectangle([0, base_y, S, S], fill=(11, 7, 13))
    d.line([0, base_y, S, base_y], fill=(198, 152, 76), width=5)

    # 文字を置く下半分を沈める(窓の明滅と競合させない)
    scrim = Image.new("L", (1, SMALL), 0)
    sp = scrim.load()
    for y in range(SMALL):
        tt = y / (SMALL - 1)
        sp[0, y] = 0 if tt < 0.50 else int(225 * min(1.0, (tt - 0.50) / 0.16) ** 1.4)
    img.paste(Image.new("RGB", img.size, (8, 5, 10)), (0, 0),
              scrim.resize((S, S), Image.LANCZOS))
    d = ImageDraw.Draw(img)

    cream, gold, muted = (244, 234, 214), (232, 176, 74), (168, 146, 138)

    Stack(d, S * 0.075).text("SERIES 06", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.705)
    s.text("DADDY YANKEE", font(F_FUTURA, 86, 0), gold, tracking=44)
    s.gap(56).text("BARRIO", font(F_DIDOT, 232, 2), cream, tracking=24)
    s.gap(26).text("FINO", font(F_DIDOT, 232, 2), cream, tracking=24)
    s.gap(56).rule(S * 0.078, (146, 110, 62), 3).gap(50)
    s.text("全曲解説", font(F_JP, 74, 0), muted, tracking=26)
    print("  barrio type bottom:", int(s.y))

    vignette(img, 0.58, 0.84)
    return grain(img, 0.062)


# =====================================================================
# 8. 第8弾 Nas『Illmatic』 ── 鋼の格子越しの街(クイーンズブリッジ 1994)
# =====================================================================

def make_illmatic():
    """クイーンズブリッジ団地の足元から、橋の鋼格子越しにマンハッタンを望む構図。
    バリオ・フィノが「窓のグリッド=正面の幾何学」なのに対し、こちらは
    「格子の向こうの遠景=隔たり」。The World Is Yours と歌いながら、
    川の手前に立っている距離感を、鋼のXラティスで言う。
    色は煤けたセピア＋青灰。90年代のダストの粒子を強めに乗せる。"""
    img = vgradient([
        (0.0, (16, 20, 28)), (0.36, (36, 38, 44)), (0.58, (86, 70, 50)),
        (0.66, (24, 22, 24)), (1.0, (10, 10, 13)),
    ])

    horizon = S * 0.660

    # スモッグに滲む街の明かり(ナトリウム灯のセピア)
    glow(img, S * 0.46, horizon - S * 0.10, S * 0.36, (168, 122, 58), falloff=2.7)
    glow(img, S * 0.46, horizon - S * 0.10, S * 0.09, (240, 198, 128), falloff=1.9)

    d = ImageDraw.Draw(img)

    # 対岸マンハッタンのスカイライン(遠景・シルエット)
    rnd = random.Random(1994)          # 発売年で固定
    dark = (14, 13, 17)
    x = 0.0
    towers = []
    while x < 1.0:
        bw = rnd.uniform(0.035, 0.085)
        bh = rnd.uniform(0.055, 0.200) * (1.25 if 0.30 < x < 0.66 else 1.0)
        towers.append((x, bw, bh))
        x += bw * rnd.uniform(0.82, 1.05)
    for bx, bw, bh in towers:
        x0, x1 = S * bx, S * min(1.0, bx + bw)
        y0 = horizon - S * bh
        d.rectangle([x0, y0, x1, horizon], fill=dark)
        cols = max(2, int((x1 - x0) / (S * 0.022)))
        rows = max(3, int((horizon - y0) / (S * 0.030)))
        mw, mh = (x1 - x0) / cols, (horizon - y0) / rows
        for c in range(cols):
            for rr in range(rows):
                if rnd.random() < 0.16:
                    wx = x0 + mw * (c + 0.34)
                    wy = y0 + mh * (rr + 0.36)
                    d.rectangle([wx, wy, wx + mw * 0.30, wy + mh * 0.26],
                                fill=(214, 168, 96))

    # 川面(イースト・リバー)。控えめな照り返し
    river = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rp = ImageDraw.Draw(river)
    y = horizon + S * 0.004
    while y < S * 0.78:
        t = (y - horizon) / (S * 0.78 - horizon)
        w = S * 0.02 + S * 0.13 * t + rnd.uniform(-S * 0.02, S * 0.02)
        a = int(70 * (1 - t) ** 1.4)
        off = rnd.uniform(-S * 0.03, S * 0.03)
        rp.line([S * 0.46 - w + off, y, S * 0.46 + w + off, y],
                fill=(218, 172, 104, a), width=4)
        y += S * 0.011
    img = Image.alpha_composite(img.convert("RGBA"), river).convert("RGB")
    d = ImageDraw.Draw(img)

    # 手前: 橋の鋼格子(Xラティス)。画面上半分を斜めに横切る
    steel = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(steel)
    girder = (8, 8, 11, 255)
    top_y, bot_y = S * 0.075, S * 0.470
    sd.line([0, top_y, S, top_y], fill=girder, width=int(S * 0.030))
    sd.line([0, bot_y, S, bot_y], fill=girder, width=int(S * 0.040))
    n = 6
    for i in range(n + 1):
        x0 = S * i / n
        sd.line([x0, top_y, x0, bot_y], fill=girder, width=int(S * 0.020))
    for i in range(n):
        xa, xb = S * i / n, S * (i + 1) / n
        sd.line([xa, top_y, xb, bot_y], fill=girder, width=int(S * 0.015))
        sd.line([xb, top_y, xa, bot_y], fill=girder, width=int(S * 0.015))
    # リベット(鋲)を淡く
    for i in range(n + 1):
        x0 = S * i / n
        for yy in (top_y, bot_y):
            r = S * 0.006
            sd.ellipse([x0 - r, yy - r, x0 + r, yy + r], fill=(52, 46, 42, 255))
    img = Image.alpha_composite(img.convert("RGBA"), steel).convert("RGB")
    d = ImageDraw.Draw(img)

    # 手前の岸(足元)。黒く沈める
    d.rectangle([0, S * 0.78, S, S], fill=(9, 9, 12))
    d.line([0, S * 0.78, S, S * 0.78], fill=(120, 96, 58), width=4)

    cream, gold, muted = (238, 230, 214), (216, 170, 92), (152, 146, 140)

    Stack(d, S * 0.028).text("SERIES 08", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.800)
    s.text("NAS", font(F_FUTURA, 92, 0), gold, tracking=64)
    s.gap(50).text("ILLMATIC", font(F_DIDOT, 262, 2), cream, tracking=26)
    s.gap(56).rule(S * 0.080, (118, 100, 72), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  illmatic type bottom:", int(s.y))

    vignette(img, 0.60, 0.84)
    return grain(img, 0.072)


# =====================================================================
# 9. 第9弾 The Velvet Underground & Nico ── 銀箔の壁と、一灯のタングステン
# =====================================================================

def make_velvet():
    """ウォーホルのファクトリーは、壁も天井も銀箔で覆われていた。
    その銀箔の壁に、タングステン電球がひとつ灯り、暗色の人影が立つ構図。
    実在のバナナ・ジャケットは複製しない。色はモノクロ＋銀＋電球の琥珀のみ。
    他シリーズが風景なのに対し、これは「部屋の壁」。最も接写の一枚。"""
    img = vgradient([
        (0.0, (30, 30, 33)), (0.45, (52, 52, 56)), (0.62, (40, 40, 44)),
        (1.0, (14, 14, 16)),
    ])

    rnd = random.Random(1967)          # 発売年で固定

    # 銀箔の壁: 縦に走る不規則な皺(ハイライトと影の細い縦線)
    foil = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fd = ImageDraw.Draw(foil)
    x = 0
    while x < S:
        w = rnd.uniform(S * 0.004, S * 0.028)
        bright = rnd.random()
        if bright < 0.30:
            col = (214, 214, 220, rnd.randint(26, 70))      # ハイライト
        elif bright < 0.55:
            col = (8, 8, 10, rnd.randint(30, 80))           # 影
        else:
            col = (120, 120, 128, rnd.randint(12, 36))      # 中間
        drift = rnd.uniform(-S * 0.012, S * 0.012)
        fd.polygon([(x, 0), (x + w, 0), (x + w + drift, S), (x + drift, S)], fill=col)
        x += w * rnd.uniform(0.7, 1.5)
    # 皺の折れ(斜めの短い筋)
    for _ in range(90):
        cx0 = rnd.uniform(0, S)
        cy0 = rnd.uniform(0, S * 0.72)
        ln = rnd.uniform(S * 0.02, S * 0.10)
        ang = rnd.uniform(-0.5, 0.5) + (math.pi / 2)
        col = (230, 230, 236, rnd.randint(14, 40)) if rnd.random() < 0.5 else (0, 0, 0, rnd.randint(16, 44))
        fd.line([cx0, cy0, cx0 + ln * math.cos(ang), cy0 + ln * math.sin(ang)],
                fill=col, width=rnd.randint(2, 5))
    img = Image.alpha_composite(img.convert("RGBA"), foil).convert("RGB")

    # タングステン電球: 一灯だけの暖色。コードで天井から吊るす
    bx, by = S * 0.640, S * 0.300
    glow(img, bx, by, S * 0.30, (170, 120, 58), falloff=2.9)
    glow(img, bx, by, S * 0.075, (255, 210, 140), falloff=1.9)
    d = ImageDraw.Draw(img)
    d.line([bx, 0, bx, by - S * 0.020], fill=(10, 10, 12), width=9)
    rr = S * 0.020
    d.ellipse([bx - rr, by - rr, bx + rr, by + rr], fill=(255, 232, 178))

    # 人影: サングラスの立ち姿(黒いシルエット、画面左)
    px, base = S * 0.300, S * 0.760
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    black = (7, 7, 9, 255)
    head_r = S * 0.052
    hx, hy = px, base - S * 0.330
    sd.ellipse([hx - head_r, hy - head_r, hx + head_r, hy + head_r], fill=black)
    sd.polygon([  # 肩から胴(細身のジャケット)
        (hx - S * 0.105, hy + head_r * 1.7), (hx + S * 0.105, hy + head_r * 1.7),
        (hx + S * 0.088, base), (hx - S * 0.088, base),
    ], fill=black)
    sd.rectangle([hx - S * 0.024, hy + head_r * 0.8, hx + S * 0.024, hy + head_r * 1.8], fill=black)
    img = Image.alpha_composite(img.convert("RGBA"), sh).convert("RGB")
    d = ImageDraw.Draw(img)
    # サングラスの反射: 頭部に銀の細線を2本
    d.line([hx - head_r * 0.62, hy - head_r * 0.1, hx - head_r * 0.10, hy - head_r * 0.1],
           fill=(196, 196, 204), width=7)
    d.line([hx + head_r * 0.10, hy - head_r * 0.1, hx + head_r * 0.62, hy - head_r * 0.1],
           fill=(196, 196, 204), width=7)

    # 床: 暗色で沈める
    d.rectangle([0, S * 0.760, S, S], fill=(11, 11, 13))
    d.line([0, S * 0.760, S, S * 0.760], fill=(96, 96, 104), width=4)

    cream, silver, muted = (238, 236, 232), (196, 196, 204), (150, 148, 150)

    Stack(d, S * 0.045).text("SERIES 09", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.790)
    s.text("THE VELVET UNDERGROUND", font(F_FUTURA, 84, 0), silver, tracking=30)
    s.gap(54).text("& NICO", font(F_DIDOT, 252, 2), cream, tracking=28)
    s.gap(56).rule(S * 0.080, (110, 110, 118), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  velvet type bottom:", int(s.y))

    vignette(img, 0.62, 0.82)
    return grain(img, 0.075)


# =====================================================================
# 10. 第10弾 Kraftwerk『Tour de France』 ── 車輪の同心円と、一本の心電図
# =====================================================================

def make_tdf():
    """路面を走る一本の線が、二つの車輪のあいだで心拍の波形になる図案。

    他シリーズが情景(街・光・部屋)なのに対し、こちらは計器盤の抽象。
    アルバムの主題である「身体を機械として設計し直す」を、
    車輪=回転する幾何と、心電図=生き物の証拠、の重ね合わせで言う。
    実在のジャケットは複製せず、鋼灰＋朱赤の二色で構成する。
    """
    img = vgradient([
        (0.00, (24, 28, 36)), (0.34, (44, 49, 58)), (0.52, (66, 71, 80)),
        (0.57, (18, 19, 23)), (1.00, (7, 7, 9)),
    ])

    road = S * 0.552
    red = (214, 38, 34)
    steel = (146, 154, 166)

    # 走行光: 路面のすぐ上に冷たい光を溜める
    glow(img, S * 0.50, road - S * 0.03, S * 0.44, (96, 116, 138), falloff=2.8)
    glow(img, S * 0.50, road - S * 0.02, S * 0.12, (168, 188, 208), falloff=2.0)

    d = ImageDraw.Draw(img)

    # 速度の残像: 路面の手前を横切る細い線を、下へ行くほど薄く
    streaks = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(streaks)
    rnd = random.Random(2003)          # 発表年で固定
    for i in range(26):
        t = i / 25
        y = road + S * (0.020 + 0.300 * t * t)
        half = S * rnd.uniform(0.18, 0.50)
        cx = S * rnd.uniform(0.42, 0.58)
        x0, x1 = cx - half, cx + half
        a = int(52 * (1 - t) ** 1.6)
        sd.line([x0, y, x1, y], fill=(178, 190, 204, a), width=max(2, int(S * 0.0016)))
    img = Image.alpha_composite(img.convert("RGBA"), streaks).convert("RGB")
    d = ImageDraw.Draw(img)

    # 車輪: 同心円とスポーク。左右2枚を路面の上に立てる
    def wheel(cx, r):
        d.ellipse([cx - r, road - r, cx + r, road + r], outline=steel, width=int(S * 0.0055))
        d.ellipse([cx - r * 0.93, road - r * 0.93, cx + r * 0.93, road + r * 0.93],
                  outline=(88, 94, 104), width=int(S * 0.0022))
        for k in range(36):          # スポーク
            a = math.pi * 2 * k / 36
            d.line([cx + math.cos(a) * r * 0.10, road + math.sin(a) * r * 0.10,
                    cx + math.cos(a) * r * 0.90, road + math.sin(a) * r * 0.90],
                   fill=(74, 80, 90), width=max(2, int(S * 0.0012)))
        hr = r * 0.085               # ハブ
        d.ellipse([cx - hr, road - hr, cx + hr, road + hr], fill=(20, 21, 25))
        d.ellipse([cx - hr, road - hr, cx + hr, road + hr], outline=red, width=int(S * 0.0030))

    rw = S * 0.148
    wheel(S * 0.268, rw)
    wheel(S * 0.732, rw)

    # 路面の一本線。車輪と車輪のあいだだけ、心電図の波形になる
    pulse = [(0.000, 0.00), (0.150, 0.00), (0.230, 0.14), (0.300, -0.16),
             (0.370, 0.00), (0.430, 0.10), (0.500, -1.00), (0.560, 0.62),
             (0.620, 0.00), (0.760, -0.10), (0.850, 0.00), (1.000, 0.00)]
    px0, px1 = S * 0.400, S * 0.600
    ph = S * 0.150
    pts = [(0, road), (px0, road)]
    pts += [(px0 + (px1 - px0) * t, road + ph * v) for t, v in pulse]
    pts += [(px1, road), (S, road)]
    d.line(pts, fill=red, width=int(S * 0.0042), joint="curve")

    # 地平の細い罫: 路面と空を分ける
    d.line([0, road + S * 0.001, S, road + S * 0.001], fill=(40, 44, 52), width=3)

    cream, muted = (238, 236, 232), (146, 150, 158)

    Stack(d, S * 0.040).text("SERIES 10", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.790)
    s.text("KRAFTWERK", font(F_FUTURA, 86, 0), red, tracking=52)
    s.gap(52).text("TOUR DE FRANCE", font(F_DIDOT, 196, 2), cream, tracking=18)
    s.gap(56).rule(S * 0.080, (96, 102, 112), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  tdf type bottom:", int(s.y))

    vignette(img, 0.58, 0.84)
    return grain(img, 0.070)


# =====================================================================
# 11. 第11弾 Frank Ocean『Blonde』 ── 桃色の空と、二重にずれた人影
# =====================================================================

def make_blonde():
    """夏の終わりの、桃色から白へ抜ける空。水平線の上に、同じ人影が二重にずれて立つ。

    本作の中心技法は声のピッチ加工=ひとりの人間が「二つのバージョン」で歌うこと。
    それを、色のずれた二重露光の人影で言う。他シリーズが夜や室内なのに対し、
    これだけは昼の屋外で、明るい。実在のジャケット(緑髪・シャワー)は複製しない。
    色は桃・生成り・砂。粒子を強めに乗せて、褪せた写真の質感にする。"""
    img = vgradient([
        (0.00, (238, 196, 200)), (0.30, (247, 222, 218)), (0.56, (252, 242, 230)),
        (0.61, (250, 236, 220)), (0.80, (236, 224, 210)), (1.00, (222, 208, 194)),
    ])

    horizon = S * 0.605

    # 低い太陽: 水平線のすぐ上に白い光を溜める
    glow(img, S * 0.62, horizon - S * 0.035, S * 0.42, (255, 250, 240), falloff=2.6)
    glow(img, S * 0.62, horizon - S * 0.02, S * 0.10, (255, 255, 250), falloff=1.6)

    d = ImageDraw.Draw(img)
    d.line([0, horizon, S, horizon], fill=(214, 186, 178), width=3)

    # 人影: 同じ立ち姿を、色を変えて二重にずらす(=二つのバージョン)
    def figure(layer, cx, base, tint):
        ld = ImageDraw.Draw(layer)
        head_r = S * 0.050
        hx, hy = cx, base - S * 0.335
        ld.ellipse([hx - head_r, hy - head_r, hx + head_r, hy + head_r], fill=tint)
        ld.rectangle([hx - S * 0.022, hy + head_r * 0.85, hx + S * 0.022, hy + head_r * 1.75], fill=tint)
        ld.polygon([
            (hx - S * 0.100, hy + head_r * 1.75), (hx + S * 0.100, hy + head_r * 1.75),
            (hx + S * 0.082, base), (hx - S * 0.082, base),
        ], fill=tint)

    base = S * 0.760
    for cx, tint in ((S * 0.352, (108, 88, 118, 150)), (S * 0.388, (150, 84, 96, 170))):
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        figure(layer, cx, base, tint)
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(img)

    # 足元の砂: 明るいまま、わずかに沈める
    d.rectangle([0, base, S, S], fill=(224, 210, 196))
    d.line([0, base, S, base], fill=(206, 190, 176), width=3)

    ink, rose, muted = (74, 54, 62), (150, 84, 96), (132, 110, 116)

    Stack(d, S * 0.040).text("SERIES 11", font(F_FUTURA, 58, 0), muted, tracking=40)

    s = Stack(d, S * 0.790)
    s.text("FRANK OCEAN", font(F_FUTURA, 86, 0), rose, tracking=52)
    s.gap(52).text("BLONDE", font(F_DIDOT, 262, 2), ink, tracking=30)
    s.gap(56).rule(S * 0.080, (176, 150, 150), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  blonde type bottom:", int(s.y))

    vignette(img, 0.22, 0.90)
    return grain(img, 0.085)


# =====================================================================
# 12. 第12弾 Aphex Twin『Richard D. James Album』 ── 岬の揺れ岩と、砕ける格子
# =====================================================================

def make_rdj():
    """コーンウォールの岬に、均衡した揺れ岩(ローガン・ロック)が立つ夜。

    空には細かな短冊が格子状に並ぶが、左から右へ進むほど規則を失って散っていく。
    人間の手では叩けない細かさまで刻み直されたブレイクビーツ=機械の精度が、
    それ自体の細かさで砕けていく様子を言う。風景は本人の故郷、格子は機械の中身。
    「名前と顔は本人のもの、中身は機械のもの」を、顔を描かずに言う図案。
    実在のジャケット(本人の顔のアップ)は複製しない。色は粘板岩の青緑＋白墨＋アシッド・グリーン。"""
    img = vgradient([
        (0.00, (14, 24, 28)), (0.40, (26, 44, 48)), (0.60, (58, 82, 80)),
        (0.63, (16, 26, 28)), (1.00, (8, 12, 14)),
    ])
    horizon = S * 0.625

    glow(img, S * 0.30, horizon - S * 0.02, S * 0.40, (60, 96, 92), falloff=2.8)

    # 空: 短冊の格子。右へ行くほど位置と角度が乱れ、一部がアシッド・グリーンに変わる
    rnd = random.Random(1996)          # 発表年で固定
    shards = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shards)
    cols, rows = 30, 15
    x0, y0, cw, rh = S * 0.06, S * 0.10, S * 0.88 / cols, S * 0.42 / rows
    for r in range(rows):
        for c in range(cols):
            k = c / (cols - 1)                     # 0=規則的 … 1=崩壊
            chaos = k ** 2.2
            if rnd.random() < chaos * 0.35:
                continue                           # 抜け落ちる短冊
            cx = x0 + cw * (c + 0.5) + rnd.uniform(-1, 1) * cw * 2.4 * chaos
            cy = y0 + rh * (r + 0.5) + rnd.uniform(-1, 1) * rh * 2.8 * chaos
            w, h = cw * 0.52, rh * 0.18
            a = rnd.uniform(-1, 1) * math.pi * 0.5 * chaos
            pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
            pts = [(cx + px * math.cos(a) - py * math.sin(a), cy + px * math.sin(a) + py * math.cos(a)) for px, py in pts]
            acid = rnd.random() < 0.05 + 0.22 * chaos
            col = (178, 236, 64, int(150 + 90 * chaos)) if acid else (214, 226, 220, int(120 - 40 * chaos))
            sd.polygon(pts, fill=col)
    img = Image.alpha_composite(img.convert("RGBA"), shards).convert("RGB")
    d = ImageDraw.Draw(img)

    # 海面: 細い横線で、わずかに光を返す
    sea = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sp = ImageDraw.Draw(sea)
    y = horizon + S * 0.006
    while y < S * 0.76:
        t = (y - horizon) / (S * 0.76 - horizon)
        w = S * (0.05 + 0.20 * t)
        sp.line([S * 0.30 - w, y, S * 0.30 + w, y], fill=(150, 180, 172, int(60 * (1 - t) ** 1.5)), width=3)
        y += S * 0.012
    img = Image.alpha_composite(img.convert("RGBA"), sea).convert("RGB")
    d = ImageDraw.Draw(img)

    # 岬(右)と、その上で均衡する揺れ岩
    dark = (6, 10, 12)
    d.polygon([(S * 0.52, horizon), (S * 0.60, horizon - S * 0.035), (S * 0.70, horizon - S * 0.075),
               (S * 0.80, horizon - S * 0.090), (S * 0.92, horizon - S * 0.070), (S, horizon - S * 0.060),
               (S, S * 0.76), (S * 0.52, S * 0.76)], fill=dark)
    bx, by = S * 0.795, horizon - S * 0.090
    d.ellipse([bx - S * 0.058, by - S * 0.082, bx + S * 0.062, by + S * 0.004], fill=dark)
    d.line([bx - S * 0.050, by - S * 0.040, bx + S * 0.054, by - S * 0.046], fill=(40, 56, 56), width=4)
    d.ellipse([bx - S * 0.006, by - S * 0.004, bx + S * 0.006, by + S * 0.008], fill=(178, 236, 64))

    d.rectangle([0, S * 0.76, S, S], fill=(7, 11, 13))
    d.line([0, S * 0.76, S, S * 0.76], fill=(60, 84, 82), width=4)

    chalk, acid, muted = (226, 232, 226), (178, 236, 64), (132, 150, 146)
    Stack(d, S * 0.040).text("SERIES 12", font(F_FUTURA, 58, 0), muted, tracking=40)
    s = Stack(d, S * 0.790)
    s.text("APHEX TWIN", font(F_FUTURA, 86, 0), acid, tracking=52)
    s.gap(52).text("RICHARD D. JAMES", font(F_DIDOT, 176, 2), chalk, tracking=14)
    s.gap(56).rule(S * 0.080, (78, 100, 98), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  rdj type bottom:", int(s.y))

    vignette(img, 0.55, 0.84)
    return grain(img, 0.075)


def make_homogenic():
    """アイスランドの溶岩台地。夜の地面に一本の裂け目が走り、その奥で溶岩が光る。

    空には、細く張った八本の弦が縦に並ぶ(アイスランド弦楽八重奏)。弦は地面の裂け目で
    途切れず、裂け目の光を受けて揺れる=電子のビートを火山の地面に、弦を自然の側に
    置いたという作品の作り方を言う図案。左右から迫る玄武岩の柱状節理が、機械の規則。
    実在のジャケット(本人の装いのポートレート)は複製しない。
    色は黒曜石の黒＋氷河の青白＋溶岩の橙。"""
    img = vgradient([
        (0.00, (10, 14, 22)), (0.45, (22, 32, 46)), (0.62, (54, 66, 80)),
        (0.64, (14, 14, 16)), (1.00, (6, 6, 8)),
    ])
    horizon = S * 0.64
    glow(img, S * 0.5, horizon, S * 0.30, (120, 60, 30), falloff=2.4)
    d = ImageDraw.Draw(img)

    # 左右の玄武岩の柱(規則正しい六角柱の側面)
    rnd = random.Random(1997)          # 発表年で固定
    for side in (-1, 1):
        for i in range(9):
            w = S * 0.034
            x = S * 0.5 + side * (S * 0.20 + i * w * 1.05)
            top = horizon - S * (0.05 + 0.028 * i) - rnd.uniform(0, S * 0.02)
            shade = 18 + i * 2
            d.rectangle([x - w / 2, top, x + w / 2, S * 0.78], fill=(shade, shade + 2, shade + 6))
            d.line([x - w / 2, top, x - w / 2, S * 0.78], fill=(40, 48, 58), width=3)

    # 八本の弦(空から地面の裂け目へ)
    strings = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strings)
    for k in range(8):
        x = S * (0.395 + k * 0.03)
        pts = []
        for j in range(61):
            t = j / 60
            y = S * 0.08 + t * (horizon - S * 0.08)
            amp = S * 0.006 * t ** 2 * (1 + (k % 3))
            pts.append((x + amp * math.sin(t * math.pi * (6 + k)), y))
        sd.line(pts, fill=(214, 232, 240, 170), width=4)
    img = Image.alpha_composite(img.convert("RGBA"), strings).convert("RGB")
    d = ImageDraw.Draw(img)

    # 地面と、溶岩の裂け目
    d.rectangle([0, horizon, S, S * 0.78], fill=(10, 10, 12))
    crack = [(S * 0.5, horizon)]
    x, y = S * 0.5, horizon
    while y < S * 0.78:
        y += S * 0.012
        x += rnd.uniform(-1, 1) * S * 0.012
        crack.append((x, y))
    for width, col in ((26, (120, 40, 14)), (12, (236, 120, 40)), (4, (255, 214, 140))):
        d.line(crack, fill=col, width=width)
    d.line([0, horizon, S, horizon], fill=(236, 120, 40), width=3)

    d.rectangle([0, S * 0.78, S, S], fill=(6, 6, 8))
    d.line([0, S * 0.78, S, S * 0.78], fill=(70, 84, 98), width=4)

    ice, lava, muted = (224, 236, 242), (236, 120, 40), (130, 144, 156)
    Stack(d, S * 0.040).text("SERIES 13", font(F_FUTURA, 58, 0), muted, tracking=40)
    s = Stack(d, S * 0.810)
    s.text("BJÖRK", font(F_FUTURA, 86, 0), lava, tracking=52)
    s.gap(52).text("HOMOGENIC", font(F_DIDOT, 196, 2), ice, tracking=18)
    s.gap(56).rule(S * 0.080, (84, 98, 110), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  homogenic type bottom:", int(s.y))

    vignette(img, 0.55, 0.84)
    return grain(img, 0.07)


def make_1989():
    """明け方のマンハッタン。碁盤の目の街を見下ろす空に、何も描かれていない白い額縁がひとつ浮かぶ。

    額縁=「Blank Space」、他人が勝手に書き込んできた自分の像と、これから自分で描き直す余白。
    左下から右上へ、夜の紺が1980年代のシンセ・ポップを思わせる淡い桃色と水色の朝へほどけていく。
    街は高層ビルの影絵、窓にはまだ灯りが残る。カントリーの故郷を離れて出てきた街。
    実在のジャケット(本人の顔を切り取ったインスタント写真風)は複製しない。"""
    img = vgradient([
        (0.00, (34, 40, 78)), (0.35, (92, 104, 150)), (0.55, (214, 170, 186)),
        (0.68, (246, 214, 200)), (0.70, (40, 38, 58)), (1.00, (18, 18, 30)),
    ])
    horizon = S * 0.69
    glow(img, S * 0.62, horizon, S * 0.34, (255, 226, 214), falloff=2.2)
    d = ImageDraw.Draw(img)

    # 白い額縁(中身は空のまま、わずかに傾く)
    frame = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    cx, cy, w, h, a = S * 0.5, S * 0.35, S * 0.44, S * 0.36, math.radians(-4)
    def rect(hw, hh):
        pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
        return [(cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)) for x, y in pts]
    fd.polygon(rect(w / 2 + 6, h / 2 + 6), fill=(30, 30, 50, 60))
    fd.polygon(rect(w / 2, h / 2), fill=(250, 246, 240, 236))
    fd.polygon(rect(w / 2 - S * 0.022, h / 2 - S * 0.022), fill=(200, 196, 214, 70))
    img = Image.alpha_composite(img.convert("RGBA"), frame).convert("RGB")
    d = ImageDraw.Draw(img)

    # 摩天楼の影絵と、残った窓の灯り
    rnd = random.Random(1989)          # 生年で固定
    x = -S * 0.02
    while x < S:
        bw = rnd.uniform(S * 0.035, S * 0.085)
        bh = rnd.uniform(S * 0.05, S * 0.22) * (1.5 if rnd.random() < 0.12 else 1)
        top = horizon - bh
        d.rectangle([x, top, x + bw, S * 0.80], fill=(24, 22, 38))
        if rnd.random() < 0.25:
            d.polygon([(x + bw * 0.3, top), (x + bw * 0.5, top - S * 0.03), (x + bw * 0.7, top)], fill=(24, 22, 38))
        for wy in range(int(top + S * 0.01), int(S * 0.79), int(S * 0.016)):
            for wx in range(int(x + S * 0.008), int(x + bw - S * 0.006), int(S * 0.014)):
                if rnd.random() < 0.10:
                    d.rectangle([wx, wy, wx + S * 0.004, wy + S * 0.006], fill=(255, 214, 160))
        x += bw + rnd.uniform(0, S * 0.006)

    d.rectangle([0, S * 0.80, S, S], fill=(16, 16, 28))
    d.line([0, S * 0.80, S, S * 0.80], fill=(214, 170, 186), width=4)

    pale, rose, muted = (248, 242, 236), (238, 168, 186), (150, 150, 178)
    Stack(d, S * 0.040).text("SERIES 14", font(F_FUTURA, 58, 0), (250, 236, 236), tracking=40)
    s = Stack(d, S * 0.828)
    s.text("TAYLOR SWIFT", font(F_FUTURA, 86, 0), rose, tracking=52)
    s.gap(52).text("1989", font(F_DIDOT, 196, 2), pale, tracking=40)
    s.gap(56).rule(S * 0.080, (110, 104, 140), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  1989 type bottom:", int(s.y))

    vignette(img, 0.45, 0.86)
    return grain(img, 0.06)


def make_art_of_loving():
    """練習帳の一頁。クリーム色の紙に、ひとつの曲線(輪)が何十回も書き重ねられている。

    上の段ほど線は震えて不揃いで、下の段へ進むほど、なめらかで迷いのない輪になっていく。
    「愛は落ちるものではなく、学び、練習していく技術」というアルバムの問いを、
    手習いの反復で言う図案。ところどころの輪だけが温かい赤土色で塗られている=実際に行われた愛。
    実在のジャケットや、着想源となった美術作品の図案は用いない。
    色はクリーム＋深い緑＋赤土色＋芥子色。"""
    img = vgradient([(0.00, (244, 236, 218)), (1.00, (232, 220, 196))])
    d = ImageDraw.Draw(img)
    rnd = random.Random(2025)          # 発表年で固定

    # 罫線
    for y in range(int(S * 0.08), int(S * 0.70), int(S * 0.064)):
        d.line([S * 0.07, y, S * 0.93, y], fill=(206, 196, 170), width=3)
    d.line([S * 0.12, S * 0.05, S * 0.12, S * 0.72], fill=(214, 150, 120), width=4)

    green, clay, mustard = (34, 74, 62), (186, 92, 62), (214, 164, 64)
    rows, cols = 9, 9
    for r in range(rows):
        k = r / (rows - 1)                 # 0=ぎこちない … 1=なめらか
        jit = (1 - k) ** 1.6
        cy = S * (0.11 + r * 0.064)
        for c in range(cols):
            cx = S * (0.17 + c * 0.093)
            rad = S * 0.024
            pts = []
            p1, p2, sq = rnd.uniform(0, 6.3), rnd.uniform(0, 6.3), rnd.uniform(-0.3, 0.3) * jit
            cx += rnd.uniform(-1, 1) * S * 0.008 * jit
            cy_ = cy + rnd.uniform(-1, 1) * S * 0.008 * jit
            for j in range(73):
                t = j / 72 * math.pi * 2
                rr = rad * (1 + jit * (0.22 * math.sin(2 * t + p1) + 0.12 * math.sin(3 * t + p2)))
                # 輪の終わりを少し伸ばして、筆の払いにする
                tail = (t / (math.pi * 2)) ** 6 * rad * 0.6
                pts.append((cx + (rr + tail) * math.cos(t - math.pi / 2), cy_ + rr * (0.82 + sq) * math.sin(t - math.pi / 2)))
            filled = rnd.random() < 0.05 + 0.18 * k
            if filled:
                d.polygon(pts, fill=clay)
            d.line(pts, fill=green, width=int(6 + 3 * k))

    # 芥子色の、ひとつだけ大きな輪(いちばん下で、ようやく書けた一筆)
    cx, cy, rad = S * 0.5, S * 0.705, S * 0.035
    pts = [(cx + rad * 1.3 * math.cos(t / 72 * math.pi * 2 - math.pi / 2), cy + rad * 0.9 * math.sin(t / 72 * math.pi * 2 - math.pi / 2)) for t in range(73)]
    d.line(pts, fill=mustard, width=12)

    d.rectangle([0, S * 0.775, S, S], fill=(30, 58, 50))
    d.line([0, S * 0.775, S, S * 0.775], fill=mustard, width=5)

    cream, muted = (246, 238, 220), (170, 186, 172)
    Stack(d, S * 0.025).text("SERIES 15", font(F_FUTURA, 58, 0), (150, 130, 100), tracking=40)
    s = Stack(d, S * 0.806)
    s.text("OLIVIA DEAN", font(F_FUTURA, 86, 0), mustard, tracking=52)
    s.gap(52).text("THE ART OF LOVING", font(F_DIDOT, 168, 2), cream, tracking=12)
    s.gap(56).rule(S * 0.080, (90, 120, 108), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  art_of_loving type bottom:", int(s.y))

    vignette(img, 0.35, 0.90)
    return grain(img, 0.05)


def make_pet_sounds():
    """夕暮れの太平洋。浜辺には誰もいない。崖の上の家に、窓がひとつだけ灯っている。

    空には、何本もの細い波形が重なり合って横に流れる=何十もの楽器と声を重ねた編曲。
    海と太陽のバンドが、浜辺を離れ、部屋の中で心の中の音を組み立てた作品を、
    人のいない浜と、ひとつの灯った窓で言う図案。
    実在のジャケット(動物園で動物と並ぶメンバーの写真)は複製しない。
    色は夕焼けの珊瑚色＋1960年代の青緑＋芥子色。"""
    img = vgradient([
        (0.00, (40, 70, 96)), (0.30, (88, 118, 138)), (0.50, (222, 150, 120)),
        (0.62, (246, 196, 130)), (0.64, (34, 84, 100)), (0.80, (20, 54, 70)), (1.00, (14, 38, 50)),
    ])
    horizon = S * 0.63
    glow(img, S * 0.36, horizon, S * 0.30, (255, 214, 150), falloff=2.0)
    d = ImageDraw.Draw(img)
    # 沈む太陽
    d.ellipse([S * 0.30, horizon - S * 0.06, S * 0.42, horizon + S * 0.06], fill=(252, 214, 150))
    d.rectangle([0, horizon, S, S * 0.80], fill=(34, 84, 100))

    # 空の波形(重なり合う編曲)
    waves = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    wd = ImageDraw.Draw(waves)
    cols = [(246, 236, 214), (252, 200, 140), (180, 222, 214), (238, 170, 150), (214, 196, 110)]
    rnd = random.Random(1966)          # 発表年で固定
    for k in range(13):                # 13曲
        y0 = S * (0.10 + k * 0.030)
        f1, f2, ph = rnd.uniform(2, 7), rnd.uniform(9, 17), rnd.uniform(0, 6.3)
        amp = S * rnd.uniform(0.004, 0.012)
        pts = [(x, y0 + amp * math.sin(x / S * f1 * math.pi + ph) + amp * 0.4 * math.sin(x / S * f2 * math.pi))
               for x in range(int(S * 0.06), int(S * 0.94), 6)]
        c = cols[k % len(cols)]
        wd.line(pts, fill=(*c, 150), width=5)
    img = Image.alpha_composite(img.convert("RGBA"), waves).convert("RGB")
    d = ImageDraw.Draw(img)

    # 海面のきらめき
    for i in range(40):
        y = horizon + S * 0.006 + i * S * 0.004
        w = S * (0.02 + 0.006 * i)
        d.line([S * 0.36 - w, y, S * 0.36 + w, y], fill=(250, 210, 150), width=2)

    # 右の崖と家、灯った窓ひとつ
    dark = (16, 28, 36)
    d.polygon([(S * 0.66, S * 0.80), (S * 0.70, horizon - S * 0.02), (S * 0.78, horizon - S * 0.07),
               (S, horizon - S * 0.09), (S, S * 0.80)], fill=dark)
    hx, hy = S * 0.84, horizon - S * 0.085
    d.rectangle([hx - S * 0.05, hy - S * 0.05, hx + S * 0.05, hy], fill=dark)
    d.polygon([(hx - S * 0.062, hy - S * 0.05), (hx, hy - S * 0.09), (hx + S * 0.062, hy - S * 0.05)], fill=dark)
    d.rectangle([hx - S * 0.016, hy - S * 0.034, hx + S * 0.010, hy - S * 0.012], fill=(255, 214, 140))
    glow(img, hx, hy - S * 0.023, S * 0.05, (255, 200, 120), falloff=2.6)
    d = ImageDraw.Draw(img)

    # 手前の浜(誰もいない)
    d.polygon([(0, S * 0.80), (0, S * 0.74), (S * 0.30, S * 0.765), (S * 0.66, S * 0.80)], fill=(196, 160, 120))
    d.rectangle([0, S * 0.80, S, S], fill=(18, 40, 50))
    d.line([0, S * 0.80, S, S * 0.80], fill=(246, 196, 130), width=4)

    cream, coral, muted = (248, 238, 220), (246, 170, 130), (150, 176, 180)
    Stack(d, S * 0.040).text("SERIES 16", font(F_FUTURA, 58, 0), (236, 236, 228), tracking=40)
    s = Stack(d, S * 0.828)
    s.text("THE BEACH BOYS", font(F_FUTURA, 86, 0), coral, tracking=52)
    s.gap(52).text("PET SOUNDS", font(F_DIDOT, 196, 2), cream, tracking=18)
    s.gap(56).rule(S * 0.080, (80, 120, 128), 3).gap(46)
    s.text("全曲解説", font(F_JP, 72, 0), muted, tracking=26)
    print("  pet_sounds type bottom:", int(s.y))

    vignette(img, 0.45, 0.86)
    return grain(img, 0.06)


def save(img, path, quality=88):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=quality, subsampling=1, optimize=True, progressive=True)
    print(f"{path.name}: {img.size[0]}x{img.size[1]} {path.stat().st_size/1024:.0f} KB")


if __name__ == "__main__":
    save(make_channel_cover(), OUT / COVER_FILE)
    save(make_lux(), OUT / "art" / "lux.jpg")
    save(make_gkmc(), OUT / "art" / "gkmc.jpg")
    save(make_lemonade(), OUT / "art" / "lemonade.jpg")
    save(make_dtmf(), OUT / "art" / "dtmf.jpg")
    save(make_okc(), OUT / "art" / "okc.jpg")
    save(make_barrio(), OUT / "art" / "barrio.jpg")
    save(make_illmatic(), OUT / "art" / "illmatic.jpg")
    save(make_velvet(), OUT / "art" / "velvet.jpg")
    save(make_tdf(), OUT / "art" / "tdf.jpg")
    save(make_blonde(), OUT / "art" / "blonde.jpg")
    save(make_rdj(), OUT / "art" / "rdj.jpg")
    save(make_homogenic(), OUT / "art" / "homogenic.jpg")
    save(make_1989(), OUT / "art" / "1989.jpg")
    save(make_art_of_loving(), OUT / "art" / "artofloving.jpg")
    save(make_pet_sounds(), OUT / "art" / "petsounds.jpg")
