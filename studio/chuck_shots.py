"""Ručno složeni kadrovi za gotove scenarije iz chuck_ideas (ključ = tema)."""
from .chuck_examples import C


def D(*keys, x=None, flip=False, **kw):
    d = {"keys": [dict(zip(("do", "at"), k if isinstance(k, tuple) else (k,))) for k in keys], **kw}
    return d if x is None else {**d, "fix": x, "flip": flip}


def K(f, x=None, y=0, size=1, do="still", at=None, **kw):
    """Rekvizit: ime iz spiska ili lista oblika; x/y tačno mjesto ili slot=..."""
    p = {"size": size, "do": do, **({"f": f} if isinstance(f, str) else {"shapes": f}), **kw}
    if x is not None:
        p.update(x=x, y=y)
    if at:
        p["at"] = at
    return p


def S(at, place, cam, c=None, d=None, *p, **kw):
    return {"at": at, "set": place, "cam": cam, **({"chuck": c} if c else {}), **({"dog": d} if d else {}), "props": list(p), **kw}


def N(at, until, text, red=False): return {"at": at, "until": until, "text": text, "red": red}
def E(shots, numbers=(), music="", fx=""):
    two = lambda s, k: [dict(zip(("at", k), x.split(":"))) for x in s.split()]
    return {"shots": shots, "numbers": list(numbers), "music": two(music, "style"), "fx": two(fx, "name")}


def e(c, *v): return {"s": "ellipse", "c": c, "v": list(v)}
def r(c, *v): return {"s": "rect", "c": c, "v": list(v)}
def q(c, *v): return {"s": "poly", "c": c, "v": list(v)}
def l(c, *v): return {"s": "line", "c": c, "v": list(v)}
def eyes(*v): return {"s": "eyes", "c": "white", "v": list(v)}


# ---- rekviziti nacrtani za ove epizode (kutija -110..110, dno = 110)
def person(top, skin="sand", hair="brown", hat=None):
    return [l("navy", -20, 60, -20, 100, 26), l("navy", 20, 60, 20, 100, 26), r(top, -42, -20, 84, 96, 26), l(top, -36, 0, -62, 42, 20), l(top, 36, 0, 62, 42, 20),
            e(skin, 0, -58, 44, 46), e(hat or hair, 0, -88, 42, 22)] + ([r(hat, -46, -88, 74, 14, 6)] if hat else []) + [eyes(0, -58, .55), e("dark", 0, -32, 7, 6)]


PIZZA_GUY = person("red", hat="red")
BOSS = person("dark", hair="grey") + [q("red", 0, -14, 10, 30, 0, 44, -10, 30)]
GRANDMA = person("purple", hair="white") + [e("white", 0, -116, 20, 16)]
FRIEND = person("teal", hair="yellow")
HOODIE = [l("navy", -24, 50, -26, 92, 34), l("navy", 24, 50, 26, 92, 34), r("white", -50, 90, 44, 20, 9), r("white", 8, 90, 44, 20, 9), l("red", -44, -40, -84, 18, 30),
          r("orange", -54, -62, 108, 120, 26), l("red", 44, -40, 92, -64, 30), e("dark", 0, -62, 34, 12), r("red", -26, 6, 52, 32, 12), l("cream", -12, -48, -12, -18, 5), l("cream", 12, -48, 12, -18, 5)]
CINEMA = [r("dark", -110, -110, 220, 220, 12), r("red", -100, -100, 200, 60, 10), *[e("yellow", x, -106, 7, 7) for x in range(-90, 100, 30)], *[e("yellow", x, -36, 7, 7) for x in range(-90, 100, 30)],
          q("cream", -22, -88, -22, -52, 20, -70), r("yellow", -44, -14, 88, 124, 6), l("dark", 0, -14, 0, 110, 5), r("navy", -96, -10, 40, 60, 6), r("navy", 56, -10, 40, 60, 6)]
SHOE = [r("white", -90, -30, 120, 80, 36), r("white", -60, 0, 150, 52, 26), r("orange", -92, 44, 184, 20, 8), l("grey", -10, -12, 20, 2, 7), l("grey", -28, -22, 2, -8, 7)]
KEYHOLE = [r("grey", -110, -110, 220, 220, 30), e("dark", 0, 0, 84, 84), e("sky", 0, 0, 70, 70), l("white", -36, 20, 10, -40, 10)]
OVEN = [r("grey", -105, -110, 210, 220, 14), r("dark", -105, -110, 210, 44, 12), *[e("red", x, -88, 11, 11) for x in (-70, -25, 20, 65)], r("dark", -84, -46, 168, 120, 12), r("orange", -72, -34, 144, 96, 8),
        q("yellow", -44, 0, 44, 0, 0, 50), r("brown", -50, -12, 100, 16, 8), e("red", -14, 14, 7, 7), e("red", 14, 16, 7, 7), r("white", -70, -60, 140, 10, 5)]
BURNT = [r("grey", -105, -110, 210, 220, 14), r("dark", -105, -110, 210, 44, 12), r("dark", -84, -46, 168, 120, 12), q("red", -60, 62, -40, -20, -16, 30, 4, -44, 26, 24, 46, -14, 62, 62), q("yellow", -34, 62, -16, 14, 2, 40, 18, 8, 36, 62),
         e("grey", -40, -130, 34, 26), e("grey", 6, -150, 44, 34), e("grey", 54, -128, 32, 24)]
PILLOW = [r("white", -110, -60, 220, 120, 52), q("white", -104, -56, -118, -76, -80, -60), q("white", 104, -56, 118, -76, 80, -60), q("white", -104, 56, -118, 76, -80, 60), q("white", 104, 56, 118, 76, 80, 60), l("sky", -60, -20, -20, -8, 7), l("sky", 30, 22, 70, 10, 7)]
CHUTE = [l("cream", -96, -20, 0, 100, 5), l("cream", 96, -20, 0, 100, 5), l("cream", -34, -20, 0, 100, 5), l("cream", 34, -20, 0, 100, 5), e("orange", 0, -30, 108, 78), e("cream", 0, -30, 62, 78), e("orange", 0, -30, 22, 78)]
BACKPACK = [r("teal", -62, -70, 124, 150, 34), r("navy", -44, 6, 88, 58, 14), l("navy", -30, -70, 30, -70, 16), l("yellow", 20, -30, 44, 4, 9), e("red", 46, 10, 12, 12)]
COCOA = [r("brown", -12, -10, 24, 120, 8), e("green", -48, -40, 54, 44), e("green", 48, -44, 56, 46), e("green", 0, -80, 62, 40), e("brown", -44, -2, 17, 30), e("brown", 46, -4, 17, 30), e("orange", 0, 8, 17, 30), l("yellow", -44, -22, -44, 16, 4), l("yellow", 46, -24, 46, 14, 4)]
APPLE = [e("red", -24, 10, 58, 66), e("red", 24, 10, 58, 66), l("brown", 0, -46, 8, -84, 10), e("green", 32, -74, 26, 13), e("pink", -40, -14, 12, 18)]
FLOWER = [l("green", 0, 20, 0, 110, 12), e("green", 28, 72, 26, 12), *[e("pink", a, b, 30, 30) for a, b in ((0, -62), (42, -32), (26, 16), (-26, 16), (-42, -32))], e("yellow", 0, -20, 24, 24)]
FLY = [e("sky", -34, -36, 40, 24), e("sky", 34, -36, 40, 24), e("dark", 0, 0, 40, 30), eyes(0, -8, .5), l("dark", -20, 24, -30, 46, 5), l("dark", 20, 24, 30, 46, 5)]
BEETLE = [l("dark", -60, 30, -84, 56, 8), l("dark", 60, 30, 84, 56, 8), l("dark", 0, 40, 0, 62, 8), e("teal", 0, 10, 76, 50), l("dark", 0, -38, 0, 56, 5), e("dark", 0, -42, 34, 24), eyes(0, -46, .5)]
POOP = [e("brown", 0, 80, 92, 32), e("brown", 0, 44, 68, 30), e("brown", 0, 10, 44, 26), q("brown", -26, 0, 14, -50, 28, 4), e("sand", -30, 72, 16, 7)]
SHELL = [*[q("pink" if i % 2 else "cream", 0, 80, -96 + i * 32, -30 - (18 if 1 < i < 4 else 0), -64 + i * 32, -30 - (18 if 0 < i < 4 else 0)) for i in range(6)], r("pink", -24, 70, 48, 26, 10)]
def fan(a, b, c): return [q(c if i % 2 else "cream", a, b, a - 42 + i * 14, b - 50 - (8 if 1 < i < 4 else 0), a - 28 + i * 14, b - 50 - (8 if 0 < i < 4 else 0)) for i in range(6)]
SHELLS = sum((fan(*v) for v in ((-60, 106, "pink"), (0, 108, "orange"), (60, 106, "purple"), (0, 56, "pink"))), [])
SHIP = [q("brown", -110, 20, 110, -10, 76, 92, -70, 100), l("dark", -40, 16, -62, -100, 12), l("dark", 30, 4, 20, -86, 12), q("cream", -60, -90, -50, -10, 6, -30), q("cream", 22, -76, 28, -12, 78, -26), *[e("dark", x, 50, 10, 10) for x in (-50, 0, 50)], q("dark", 20, 66, 54, 60, 44, 92)]
GOLD = [*[e("yellow", x, y, 32, 15) for x, y in ((-44, 0), (0, -12), (44, 0), (-20, -26), (24, -28))], r("brown", -88, 4, 176, 100, 12), r("yellow", -88, 34, 176, 12, 0), r("yellow", -14, 24, 28, 36, 6), e("dark", 0, 42, 6, 8)]
COIN = [e("orange", 0, 6, 60, 60), e("yellow", 0, 0, 60, 60), e("cream", -18, -20, 12, 14)]
WINGS = [q("brown", -20, -30, -110, -90, -104, -20, -84, -44, -70, 16, -52, -14, -30, 34), q("brown", 20, -30, 110, -90, 104, -20, 84, -44, 70, 16, 52, -14, 30, 34), l("sand", -24, -18, -96, -74, 6), l("sand", 24, -18, 96, -74, 6)]
HEATER = [r("red", -80, -70, 160, 150, 18), r("dark", -62, -52, 124, 96, 10), *[l("yellow", -48, y, 48, y, 10) for y in (-36, -6, 24)], r("dark", -66, 80, 26, 24, 4), r("dark", 40, 80, 26, 24, 4)]
DOORS = [r("grey", -110, -110, 220, 220, 2), r("white", -104, -104, 102, 214, 2), r("white", 2, -104, 102, 214, 2), l("grey", -50, -96, -50, 104, 2), l("grey", 50, -96, 50, 104, 2), r("dark", -30, -109, 60, 5, 1)]
PANEL = [r("dark", -70, -110, 140, 220, 16), r("teal", -52, -96, 104, 38, 8), *[e("yellow" if (x, y) == (30, 84) else "cream", x, y, 19, 19) for y in (-30, 8, 46, 84) for x in (-30, 30)]]
SANDWICH = [q("sand", -90, 40, 90, 40, 0, -70), q("brown", -96, 46, 96, 46, 90, 62, -90, 62), r("green", -86, 30, 172, 14, 6), r("red", -76, 20, 152, 12, 5), q("cream", -66, 16, 66, 16, 0, -52)]
NOTE = [l("dark", -34, 60, -34, -60, 14), l("dark", 46, 40, 46, -80, 14), q("dark", -40, -66, 52, -90, 52, -60, -40, -36), e("dark", -54, 62, 28, 22), e("dark", 26, 42, 28, 22)]
TORCH = [q("yellow", 20, -20, 200, -90, 200, 90, 20, 20), r("red", -80, -18, 90, 36, 10), r("dark", 0, -28, 26, 56, 8)]
ELEPHANT = [r("grey", -80, 20, 40, 90, 12), r("grey", 20, 20, 40, 90, 12), e("grey", -14, -8, 100, 66), e("grey", 80, -40, 46, 46), e("dark", 62, -40, 26, 36), e("grey", 58, -42, 24, 34), l("grey", 112, -24, 118, 60, 22), eyes(92, -52, .36), l("white", 98, -12, 122, 2, 9)]
PHOTO = [r("white", -110, -110, 220, 220, 8), r("navy", -94, -94, 188, 156, 4), e("orange", 52, -50, 34, 14), e("dark", 52, -50, 18, 18), r("orange", -54, 20, 92, 42, 10), e("sand", -8, -12, 46, 46), e("dark", -8, -44, 44, 22), l("dark", -32, -10, -16, -10, 6), l("dark", 0, -10, 16, -10, 6), e("dark", -8, 14, 12, 7)]
TEDDY = [e("brown", 0, 50, 56, 54), e("brown", -50, 32, 20, 28), e("brown", 50, 32, 20, 28), e("brown", -32, 98, 26, 18), e("brown", 32, 98, 26, 18), e("sand", 0, 54, 34, 34), e("brown", -38, -74, 22, 22), e("brown", 38, -74, 22, 22), e("brown", 0, -36, 54, 48), e("sand", 0, -20, 24, 18), eyes(0, -46, .45), e("dark", 0, -26, 9, 7), q("red", 0, 8, -26, -4, -26, 20), q("red", 0, 8, 26, -4, 26, 20)]
SOUP = [q("white", -90, 0, 90, 0, 54, 76, -54, 76), e("orange", 0, 0, 90, 22), e("green", -24, -2, 12, 5), e("green", 26, 4, 12, 5), l("white", -30, -30, -22, -66, 8), l("white", 14, -30, 24, -70, 8)]
TIE = [r("dark", -76, -40, 152, 110, 14), l("dark", -28, -44, 28, -44, 14), r("yellow", -14, 2, 28, 22, 4)]   # aktovka
TAN = [r("sand", -76, -48, 70, 88, 30), r("sand", 6, -48, 70, 88, 30), r("sand", -14, -12, 28, 12, 4), eyes(0, -6, 1.1)]
RULES = [r("cream", -76, -110, 152, 210, 8), *[l("grey", -52, y, 52 if y % 40 else 20, y, 8) for y in (-80, -50, -20, 10)], r("red", -56, 36, 112, 34, 6), l("white", -38, 54, 38, 54, 9)]
CAKE = [r("cream", -80, 0, 160, 90, 14), r("pink", -80, -6, 160, 34, 14), *[l("teal", x, -40, x, -8, 10) for x in (-40, 0, 40)], *[e("yellow", x, -52, 8, 12) for x in (-40, 0, 40)], r("white", -100, 86, 200, 16, 8)]
DRIP = [e("blue", 0, 20, 34, 38), q("blue", -30, 6, 30, 6, 0, -64), e("white", -12, 22, 8, 12)]
ROAD = [q("dark", -34, -110, 34, -110, 110, 110, -110, 110), *[l("cream", 0, y, 0, y + 22, 7) for y in (-92, -50, -6, 40, 84)]]
SIGN7 = [l("brown", 0, 0, 0, 110, 12), r("sand", -90, -60, 180, 66, 10), q("red", 50, -46, 84, -26, 50, -6), l("red", -66, -26, 50, -26, 14)]

SHOTS = {}

SHOTS["time stops for everyone except Chuck"] = E([
    S("0", "street", "wide", C("left", ("stand", "happy")), D("stand"), K("clock", 250, 470, 1.3, "shake")),
    S("0.stopped", "city", "wide", C("center", ("point_up", "excited")), None, K("bird", 250, 480, 1.1), K("car", 860, 0, 1.3), K("crowd", 170, 0, .9), weather="freeze", flash=True),
    S("1", "street", "medium", C("left", ("hips", "smug")), D("stand")),
    S("2", "street", "close", C("left", ("think", "smug"), ("cheer", "excited", "2.free")), None, K("pizza", 405, 790, .5, "pop", "2.free")),
    S("3", "street", "wide", C("left", ("sneak", "smug")), None, K(PIZZA_GUY, 800, 0, 2), K("pizza", 650, 1290, .65), weather="freeze"),
    S("3.street", "city", "wide", C("left", ("dance", "excited")), None, K("car", 800, 0, 1.3), K("bird", 760, 560, 1.1), weather="freeze"),
    S("4", "city", "wide", C("center", ("point_up", "looking_up")), None, K("sun", 540, 480, 1.3), weather="freeze"),
    S("5", "city", "close", C("center", ("stand", "confused"), ("hold_head", "shocked", "5.see")), weather="dark"),
    S("6", "street", "wide", C("left", ("sneak", "confused")), None, K(PIZZA_GUY, 830, 0, 2), K("pizza", 680, 1290, .65), weather="dark"),
    S("7", "street", "feet", C("left", ("sneak", "confused")), weather="dark"),
    S("7.stuck", "street", "medium", C("left", ("push", "straining")), weather="dark", shake=.5),
    S("8", "street", "wide", C("left", ("push", "straining")), None, K("ice", 560, 0, 1.3, "shake"), weather="dark"),
    S("9", "street", "close", C("left", ("lean", "worried")), None, K("pizza", 455, 1180, .5), weather="dark"),
    S("10", "street", "wide", C("left", ("cheer", "excited")), None, K(PIZZA_GUY, 830, 0, 2), K("bird", 300, 500, 1.1, "fly_right"), flash=True),
    S("11", "street", "dog", None, D("stand", x=470), K("pizza", 670, 1385, .6, "shrink")),
    S("12", "street", "wide", C("left", ("hold_head", "shocked"), ("shrug", "deadpan", "12.still")), D("on_back"))],
    [N("7.one", "7.two", "1"), N("7.two", "7.and", "2"), N("9.inch", "9.end", "1 inch", True)],
    "0:bouncy 3:sneaky 4:tense 10:bouncy 11:silence 12:bouncy", "0.stopped:freeze 1:pop 2.free:ding 3:freeze 5:down 7.one:tick 7.stuck:thud 8:squeak 10:sparkle 11.eats:gulp")

SHOTS["waking up invisible"] = E([
    S("0", "bedroom", "wide", C("left", ("stand", "sleepy"), ("hold_head", "shocked", "0.invisible")), D("stand")),
    S("1", "bedroom", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "city", "wide", C("left", ("walk_in", "smug"), ("sneak", "smug", "2.cinema")), None, K(CINEMA, 800, 0, 2.4)),
    S("2.without", "city", "close", C("left", ("stand", "smug")), None, K(CINEMA, 800, 0, 2.4), move="crash"),
    S("3", "city", "medium", C("center", ("stand", "deadpan"), ("think", "confused", "3.problem"))),
    S("4", "lab", "wide", C("left", ("think", "confused")), None, K("sun", 850, 500, 1), K("arrow", 690, 780, .8, "bounce", "4.catching")),
    S("5", "lab", "close", C("left", ("hold_head", "shocked")), None, K("bolt", 480, 860, .9, "fly_left"), weather="heat"),
    S("6", "city", "wide", C("center", ("wave", "excited")), None, K(FRIEND, 190, 0, 1.9), K(BOSS, 890, 0, 1.9)),
    S("6.and", "city", "close", C("center", ("hold_head", "terrified")), weather="dark", move="crash"),
    S("7", "night", "wide", C("left", ("wave", "happy")), None, K("lamp", 640, 0, 1.4)),
    S("8", "park", "wide", C("left", ("shrug", "worried")), None, K("tree", 650, 0, 1.3)),
    S("9", "park", "medium", C("left", ("stand", "confused")), D("look")),
    S("9.clothes", "park", "prop", None, None, K(HOODIE, 540, 0, 2, "pop"), flash=True),
    S("10", "park", "wide", None, None, K("tree", 720, 0, 1.3), K(HOODIE, 430, 0, 2.1, "bounce"), K("crowd", 120, 0, .8), K("crowd", 990, 0, .8)),
    S("11", "park", "wide", None, D("look", ("jump", "11.smells"), x=330), K(HOODIE, 720, 0, 2.1)),
    S("12", "bedroom", "wide", None, D("look", x=300), K(HOODIE, 660, 0, 2.3, "swing"))],
    [], "0:sneaky 3:silence 4:floaty 7:bouncy 9.clothes:silence 10:bouncy", "0.invisible:sparkle 1:pop 2.cinema:whoosh 3.problem:down 5:zap 6.and:alarm 7:clink 9.clothes:pop 10.hoodie:boing 11.smells:squeak")

SHOTS["friction disappears for an hour"] = E([
    S("0", "street", "wide", C("left", ("stand", "happy")), D("stand")),
    S("1", "street", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "city", "wide", C("left", ("lean", "happy")), None, K("arrow", 760, 1000, 1.1, "bounce")),
    S("3", "city", "feet", C("left", ("stand", "happy"), ("run", "shocked", "3.step")), move="hold"),
    S("3.foot", "city", "wide", C("left", ("run", "terrified"), ("tumble", "terrified", "3.slides")), weather="wind"),
    S("4", "city", "prop", None, None, K(SHOE, 540, 1250, 2, "swing"), K("arrow", 540, 820, 1, "bounce")),
    S("5", "city", "wide", C("center", ("sit", "deadpan")), D("on_back")),
    S("6", "city", "close", C("center", ("think", "confused"), ("point_up", "excited", "6.idea"))),
    S("6.pushes", "city", "wide", C("left", ("push", "straining")), D("look", x=620, flip=False), shake=.4),
    S("7", "city", "wide", C("center", ("sit", "excited")), weather="wind"),
    S("8", "park", "wide", None, D("on_back", x=540), K("cow", 880, 0, 1, behind=True), weather="wind"),
    S("9", "city", "close", C("center", ("sit", "worried")), weather="wind", shake=.3),
    S("10", "street", "wide", C("left", ("sit", "worried")), weather="wind", whip=True),
    S("10.city", "city", "wide", C("center", ("sit", "shocked")), weather="wind", whip=True),
    S("10.beach", "beach", "wide", C("right", ("sit", "terrified")), weather="wind", whip=True),
    S("11", "beach", "medium", C("left", ("think", "confused"), ("point_up", "excited", "11.forward")), weather="wind"),
    S("12", "beach", "wide", C("left", ("cheer", "straining")), None, K(SHOE, 760, 950, .7, "fly_right", "12.throws"), K(SHOE, 700, 1180, .7, "fly_right", "12.shoes")),
    S("13", "beach", "wide", C("left", ("sit", "deadpan")), D("on_back", x=830))],
    [], "0:bouncy 4:sneaky 7:epic 10:bouncy 12:silence 13:bouncy", "1:pop 3.slides:whoosh 5:thud 6.idea:ding 6.pushes:boing 8:squeak 10.city:whoosh 10.beach:splash 12.throws:whoosh 13.barefoot:squeak")

SHOTS["jumping off the space station"] = E([
    S("0", "orbit", "wide", C("left", ("float", "happy"), wear="helmet"), D("float", helmet=True), K("satellite", 700, 560, 1.9, "hover"), K("sign", 230, 300, .8, "hover", behind=True)),
    S("1", "orbit", "medium", C("left", ("float", "smug"), wear="helmet")),
    S("2", "kitchen", "wide", C("left", ("sit", "happy")), None, K("pizza", 620, 1180, 1.1, "pop", "2.dinner")),
    S("3", "orbit", "close", C("center", ("float", "excited"), wear="helmet"), None, K("satellite", 540, 620, 1.9, behind=True)),
    S("3.jump", "orbit", "wide", C("center", ("launch", "excited"), wear="helmet"), None, K("satellite", 300, 700, 1.8, behind=True), shake=.5),
    S("4", "orbit", "far", C("center", ("float", "confused"), wear="helmet"), None, K("satellite", 870, 860, 1.8), move="hold"),
    S("5", "orbit", "medium", C("left", ("float", "deadpan"), wear="helmet"), None, K("satellite", 690, 900, 1.3, "hover")),
    S("6", "earthview", "wide", None, None, K("satellite", slot="up", size=.7, do="orbit")),
    S("7", "orbit", "close", C("center", ("float", "shocked"), wear="helmet"), weather="wind", move="crash"),
    S("8", "space", "wide", C("center", ("tumble", "dizzy"), wear="helmet"), None, K("earth", 540, 760, 2.4, "still", behind=True)),
    S("9", "earthview", "wide", None, None, K("satellite", slot="up", size=.7, do="orbit"), K("clock", 170, 300, .8, "shake")),
    S("9.then", "orbit", "wide", C("left", ("tumble", "dizzy"), wear="helmet"), None, K("sun", 850, 420, .9, "pop"), whip=True),
    S("10", "kitchen", "prop", None, None, K("pizza", 540, 1240, 1.5, "still"), K("cold", 760, 1180, 1, "pop", "10.cold")),
    S("11", "orbit", "wide", C("left", ("wave", "worried"), wear="helmet"), None, K("satellite", 740, 800, 2, "hover")),
    S("12", "lab", "prop", None, D("look", x=450), K(KEYHOLE, 710, 1200, 1, behind=True)),
    S("13", "lab", "wide", None, D("on_back", x=330), K(KEYHOLE, 740, 850, 2.4, behind=True), K(person("orange", hair="dark"), 740, 870, 1.1, "swing"))],
    [N("3.three", "3.two", "3"), N("3.two", "3.one", "2"), N("3.one", "3.jump", "1"), N("6.seventeen", "6.end", "17,000 mph"), N("9.ninety", "9.then", "90 min")],
    "0:floaty 3:tense 4:silence 6:epic 8:floaty 11:sneaky 12:silence 13:bouncy", "1:pop 3.three:tick 3.two:tick 3.jump:boing 4:down 6.racing:whoosh 8.around:whistle 9.ninety:ding 10.cold:freeze 11:squeak 12.locked:clink")

SHOTS["driving a car to the Moon"] = E([
    S("0", "street", "wide", C("left", ("stand", "happy")), None, K("car", 770, 0, 1.7)),
    S("0.moon", "night", "wide", C("center", ("point_up", "excited")), None, K("moon", 830, 360, 1.5, "grow")),
    S("1", "street", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "kitchen", "wide", C("left", ("lean", "happy"), ("wave", "happy", "2.he'll")), D("look", x=930, flip=True), K(OVEN, 620, 0, 1.9)),
    S("3", "clouds", "wide", C("center", ("cheer", "excited")), D("float", x=800), K(ROAD, 540, 1500, 2.6, behind=True), K("car", 540, 1230, 2.3, "shake", front=True), weather="speed_up"),
    S("4", "space", "wide", C("center", ("cheer", "excited")), None, K("earth", 200, 1560, 1.8, behind=True), K("car", 540, 1230, 2.3, "hover", front=True)),
    S("5", "space", "close", C("center", ("hips", "smug")), None, K("car", 540, 1290, 2.3, front=True)),
    S("6", "space", "far", C("center", ("float", "deadpan")), None, K("moon", 860, 520, .25), K("earth", 540, 1500, 2, behind=True), K("car", 540, 1230, 2.3, front=True), move="pull"),
    S("7", "earthview", "wide", None, None, K("moon", 930, 1330, .35)),
    S("8", "space", "wide", C("center", ("hold_head", "shocked")), None, K("car", 540, 1230, 2.3, front=True), K("clock", 840, 560, 1.2, "spin")),
    S("9", "space", "dog", None, D("shiver", x=540)),
    S("10", "moon", "wide", C("center", ("cheer", "excited"), wear="helmet"), D("jump", helmet=True), K("car", 250, 0, 1.5, behind=True), flash=True),
    S("11", "moon", "medium", C("left", ("stand", "happy"), ("hips", "smug", "11.proud"), wear="helmet"), None, K("car", 760, 0, 1.6)),
    S("12", "moon", "close", C("center", ("stand", "happy"), ("hold_head", "terrified", "12.pizza"), wear="helmet"), move="crash"),
    S("12.pizza", "kitchen", "prop", None, None, K(BURNT, 540, 0, 2.2, "shake"), weather="heat"),
    S("13", "moon", "wide", C("left", ("shrug", "deadpan"), wear="helmet"), D("look", helmet=True), K("car", 560, 0, 1.3, behind=True))],
    [N("3.sixty", "3.end", "60 mph"), N("4.hour", "4.already", "1 hour"), N("7.two", "7.end", "240,000 mi"), N("8.five", "8.without", "5 months", True)],
    "0:bouncy 3:epic 6:silence 7:sneaky 10:epic 12:silence 13:bouncy", "0.moon:sparkle 1:pop 2.oven:ding 3:whoosh 4.space:sparkle 6.not:down 7.two:ding 9.pee:squeak 10.arrive:thud 12.remembers:gulp 12.pizza:alarm")

SHOTS["one single day on Venus"] = E([
    S("0", "space", "wide", C("left", ("float", "happy"), wear="helmet"), None, K([e("orange", 0, 0, 108, 108), e("sand", -10, -44, 84, 14), e("yellow", 14, -8, 90, 12), e("sand", -16, 34, 84, 13), e("brown", 20, 64, 56, 9)], 730, 620, 2)),
    S("1", "lava", "medium", C("left", ("hips", "smug")), weather="heat"),
    S("2", "room", "wide", C("left", ("stand", "excited")), D("look", x=880, flip=True), K("pizza", 620, 620, 1.2, "pop", "2.pizza")),
    S("3", "room", "close", C("center", ("shrug", "smug"), wear="sunglasses")),
    S("4", "lava", "wide", C("left", ("panic", "hot"), ("hips", "hot", "4.isn't"), wear="sunglasses"), None, K("thermo", 820, 800, 1.7, "shake"), weather="heat"),
    S("5", "lava", "wide", C("left", ("sit", "hot"), wear="sunglasses"), None, K("sun", 780, 520, 1.1, "hover"), weather="heat"),
    S("6", "lava", "medium", C("left", ("think", "hot")), None, K("clock", 690, 800, 1, "shake"), weather="heat"),
    S("6.waits", "lava", "close", C("left", ("sit", "sleepy")), weather="heat"),
    S("7", "space", "prop", None, None, K([e("orange", 0, 0, 108, 108), e("sand", -10, -44, 84, 14), e("yellow", 14, -8, 90, 12), e("sand", -16, 34, 84, 13), e("brown", 20, 64, 56, 9)], 540, 860, 2.2, "swing")),
    S("8", "lava", "close", C("center", ("hold_head", "terrified")), weather="heat", move="crash"),
    S("9", "lava", "wide", C("left", ("sit", "sleepy")), None, K(TIE, 780, 620, 1.4, "pop"), weather="heat"),
    S("9.birthday", "lava", "wide", C("left", ("stand", "deadpan")), None, K(CAKE, 760, 0, 1.7, "pop"), weather="heat"),
    S("10", "room", "wide", None, D("look", x=330), K(RULES, 740, 1200, 2, "pop")),
    S("11", "room", "dog", None, D("stand", x=470), K("pizza", 670, 1385, .6, "shrink")),
    S("12", "lava", "wide", C("center", ("shrug", "hot")), None, K(RULES, 850, 1150, 1.4, "drop"), weather="heat")],
    [N("4.nine", "4.but", "900°F", True), N("8.four", "8.end", "4 months", True)],
    "0:sneaky 4:tense 6:silence 7:floaty 9:sad 10:sneaky 11:silence 12:bouncy", "1:pop 2.pizza:ding 4.nine:alarm 5.down:whistle 6.waits:tick 8.four:down 9.birthday:sparkle 10.rules:ding 11.pizza:gulp 12:pop")

SHOTS["jumping onto a cloud"] = E([
    S("0", "clouds", "wide", C("left", ("fall", "excited")), None, K("cloud", 600, 1900, 2.6)),
    S("1", "park", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "park", "wide", C("left", ("point_up", "happy")), None, K("cloud", 640, 480, 2.4, "hover")),
    S("3", "park", "wide", C("center", ("think", "confused"), ("cheer", "excited", "3.strong")), None, K("cloud", 540, 430, 2, "hover"), K("weight", 850, 0, 1.3, "drop", "3.million")),
    S("4", "room", "medium", C("left", ("lean", "excited")), None, K(PILLOW, 560, 1180, 1.3)),
    S("4.jumps", "clouds", "wide", C("left", ("tumble", "excited")), None, K("plane", 620, 520, 2, "fly_right"), K(PILLOW, 600, 1250, 1)),
    S("5", "clouds", "wide", C("center", ("fall", "shocked")), None, K("cloud", 540, 1800, 2.6, front=True), weather="speed_up"),
    S("6", "clouds", "prop", None, None, K([*[e("navy" if i % 3 else "white", (i * 53) % 200 - 100, (i * 87) % 200 - 100, 9, 12) for i in range(20)]], 540, 860, 3, "hover")),
    S("7", "clouds", "medium", C("center", ("fall", "shocked"), ("hide_face", "deadpan", "7.shower")), weather="rain"),
    S("8", "clouds", "wide", C("left", ("shiver", "freezing")), None, K("house", 850, 1500, .35), K("tree", 930, 1500, .25)),
    S("9", "clouds", "close", C("center", ("think", "confused"), ("hold_head", "terrified", "9.parachute")), move="crash"),
    S("9.make", "clouds", "prop", None, None, K(BACKPACK, 540, 980, 1.7, "swing"), K("plane", 540, 620, 2.4, "hover")),
    S("10", "clouds", "wide", None, D("float", x=540), K(CHUTE, 560, 900, 2.3, "hover", behind=True)),
    S("11", "clouds", "close", C("center", ("float", "deadpan")), None, K(PILLOW, 540, 1130, 1, front=True), weather="speed_up")],
    [N("3.million", "3.so", "1,000,000"), N("8.mile", "8.end", "1 mile up", True)],
    "0:floaty 3:bouncy 5:silence 6:floaty 8:tense 9:silence 10:bouncy", "1:pop 2:sparkle 3.million:thud 4.jumps:boing 5.straight:whoosh 7.shower:splash 8.cold:freeze 9.parachute:gulp 10:pop 11:whistle")

SHOTS["every insect disappears"] = E([
    S("0", "night", "wide", C("left", ("stand", "happy")), None, K(FLY, 700, 700, .9, "shrink"), K(FLY, 850, 900, .7, "shrink"), K(FLY, 560, 560, .7, "shrink")),
    S("1", "park", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "park", "wide", C("center", ("dance", "excited")), D("jump")),
    S("3", "beach", "wide", C("left", ("stand", "excited"), hold="icecream"), D("look"), K("umbrella", 820, 980, 1.9, behind=True)),
    S("4", "park", "prop", None, None, K(COCOA, 540, 0, 2.6)),
    S("5", "park", "wide", None, None, K(FLOWER, 540, 0, 2.6), K(FLY, 800, 700, .9, "orbit")),
    S("6", "beach", "close", C("center", ("stand", "shocked")), None, K("icecream", 665, 1000, .8, "shrink"), move="crash"),
    S("6.more", "beach", "wide", C("center", ("hide_face", "worried")), D("look")),
    S("7", "kitchen", "wide", C("left", ("shrug", "smug")), None, K(APPLE, 700, 1000, 1.5, "pop", "7.apples")),
    S("8", "kitchen", "close", C("left", ("stand", "deadpan")), None, K(APPLE, 480, 950, .55, "shrink")),
    S("9", "park", "wide", C("left", ("walk_in", "deadpan")), None, K("cow", 820, 0, 1.5)),
    S("10", "park", "wide", None, None, K("cow", 760, 0, 1.6), K(POOP, 380, 0, 1, "pop", "10.clean")),
    S("10.beetles", "park", "prop", None, None, K(BEETLE, 540, 0, 2, "shrink")),
    S("11", "park", "wide", C("center", ("shrug", "deadpan")), D("look"), K("cow", 170, 0, 1, behind=True)),
    S("11.dirty", "park", "feet", C("center", ("stand", "shocked")), None, K(POOP, 590, 0, .55, front=True), move="crash"),
    S("12", "park", "wide", C("left", ("point_up", "worried")), D("on_back"), K(FLY, 600, 620, .8, "orbit"))],
    [], "0:sneaky 2:bouncy 4:floaty 6:silence 7:bouncy 8:silence 9:sneaky 11:sad 12:bouncy", "0.disappeared:pop 1:pop 2:sparkle 3.ice:ding 5:tick 6.more:down 7.apples:pop 8.bees:down 10.clean:thud 10.beetles:pop 11.dirty:splash 12:ding")

SHOTS["the Moon is twice as close"] = E([
    S("0", "night", "wide", C("left", ("point_up", "looking_up")), D("look"), K("moon", 800, 440, 1.7, "grow"), K("sign", 230, 330, .8, "hover", behind=True)),
    S("1", "night", "medium", C("left", ("hips", "smug")), D("stand")),
    S("2", "beach", "wide", C("left", ("sit", "happy"), wear="sunglasses"), D("stand"), K("moon", 620, 480, 2.4)),
    S("3", "beach", "close", C("left", ("stand", "happy")), None, K("moon", 620, 480, 2.4)),
    S("3.pulls", "ocean", "wide", None, None, K("moon", 540, 480, 2.3), K([q("red", -34, 110, 34, 110, 34, -10, 80, -10, 0, -110, -80, -10, -34, -10)], 540, 1000, 1.3, "bounce")),
    S("4", "earthview", "wide", None, None, K("moon", 860, 330, .9, "grow")),
    S("4.and", "ocean", "wide", C("center", ("swim", "shocked")), None, K("moon", 540, 420, 2.4), shake=.6),
    S("5", "beach", "wide", C("left", ("stand", "confused")), D("look"), K("moon", 620, 480, 2.4), K("wave", 800, 850, .7, "shrink")),
    S("6", "desert", "wide", C("left", ("cheer", "excited")), None, K(SHELL, 660, 0, .8), K(SHELL, 840, 0, 1), K("moon", 700, 420, 2)),
    S("7", "desert", "medium", C("left", ("walk_in", "happy")), None, K(SHELLS, 680, 0, 1.3)),
    S("7.two", "desert", "far", C("center", ("run", "excited")), None, K("moon", 540, 400, 2.4), K(SHELL, 200, 0, 1), K(SHELL, 860, 0, 1)),
    S("8", "desert", "wide", C("left", ("sit", "happy")), D("run", x=800), K(SHELLS, 520, 0, 1)),
    S("9", "ocean", "wide", None, None, K("moon", 540, 420, 2.2), K("wave", 560, 900, 2.2, "grow"), shake=.5),
    S("10", "desert", "close", C("center", ("stand", "happy"), ("stand", "terrified", "10.one")), None, K(SHELLS, 540, 1400, 1.4, front=True)),
    S("11", "desert", "wide", C("right", ("stand", "terrified")), None, K("wave", 60, 950, 2.4, "grow"), K(SHELLS, 800, 1330, 1.1, front=True), shake=.5)],
    [N("4.eight", "4.end", "8x"), N("7.one", "7.two", "1 mile"), N("7.two", "7.end", "2 miles"), N("10.forty", "10.and", "40")],
    "0:floaty 4:tense 5:floaty 6:bouncy 8:sneaky 9:epic 11:tense", "1:pop 2:sparkle 3.pulls:whoosh 4.eight:ding 5.goes:whoosh 6.shells:sparkle 7.one:tick 8.running:squeak 9:rumble 10.forty:ding 10.wave:gulp 11:rumble")

SHOTS["rain without air to slow it down"] = E([
    S("0", "city", "wide", C("left", ("stand", "looking_up")), D("look"), K("cloud", 600, 430, 2.2, "hover"), K("sign", 860, 900, .8, behind=True), weather="rain"),
    S("1", "park", "medium", C("left", ("hips", "smug")), D("stand")),
    S("2", "park", "wide", C("left", ("stand", "happy"), ("dance", "smug", "2.umbrella")), D("stand"), K("umbrella", 440, 950, 1.7), weather="rain"),
    S("3", "clouds", "wide", None, None, K(DRIP, 540, 900, 2.6, "hover"), K("umbrella", 540, 420, 1.5, "swing", behind=True)),
    S("3.twenty", "park", "close", C("left", ("stand", "happy")), weather="rain"),
    S("4", "clouds", "prop", None, None, K(DRIP, 540, 900, 1.8, "shake"), weather="speed_up"),
    S("5", "space", "wide", None, None, K("earth", 540, 1500, 2.4), K(DRIP, 540, 820, 1.5, "shake"), move="pull"),
    S("5.four", "clouds", "prop", None, None, K(DRIP, 540, 900, 1.8, "shake"), weather="speed_up", shake=1),
    S("6", "park", "wide", C("left", ("stand", "looking_up")), None, K("umbrella", 440, 950, 1.7), K(DRIP, 440, 300, .8, "fall", "6.first")),
    S("7", "park", "wide", C("left", ("stand", "deadpan")), D("look"), K([l("dark", 0, -110, 0, 110, 12), l("dark", -60, -100, 0, -110, 7), l("dark", 60, -80, 0, -110, 7), q("purple", 0, -110, -60, -100, -40, -60)], 440, 1060, 1.5, "swing"), flash=True, shake=.6),
    S("8", "park", "wide", C("center", ("sit", "smug")), None, K([r("cream", x, -115, 22, 192) for x in (-125, -74, 46, 98)], 540, 1220, 2, behind=True), K("cow", 520, 760, 2.5, front=True)),
    S("9", "park", "wide", C("left", ("sit", "confused")), D("look"), K("cow", 700, 0, 1.6, "fly_right", "9.leaves")),
    S("10", "park", "close", C("left", ("stand", "deadpan"), ("stand", "looking_up", "10.looks"))),
    S("11", "city", "wide", C("center", ("hold_head", "terrified")), None, K("cloud", 250, 380, 1.8), K("cloud", 800, 420, 2), weather="rain", shake=.5),
    S("12", "park", "wide", C("center", ("run", "terrified")), D("run", x=250), K("cow", 860, 0, 1.3), weather="rain")],
    [N("3.twenty", "3.end", "20 mph"), N("5.one", "5.drop", "1 mile"), N("5.four", "5.end", "400 mph", True)],
    "0:bouncy 3:floaty 5:tense 6:silence 8:sneaky 10:silence 11:epic", "1:pop 2.umbrella:ding 4:whoosh 5.four:alarm 6.first:whistle 7:thud 9.leaves:squeak 10.looks:gulp 11:rumble")

SHOTS["all the ocean water disappears"] = E([
    S("0", "beach", "wide", C("left", ("stand", "happy")), D("stand")),
    S("0.ocean", "desert", "wide", C("left", ("hold_head", "shocked")), D("look"), flash=True),
    S("1", "desert", "medium", C("left", ("hips", "smug")), D("stand")),
    S("2", "desert", "wide", C("left", ("walk_in", "excited")), None, K(SHIP, 760, 0, 2.3)),
    S("2.about", "desert", "far", C("center", ("point_up", "excited")), None, K(SHIP, 80, 0, 1.3), K(SHIP, 860, 0, 1.5), K(SHIP, 1150, 0, 1)),
    S("3", "desert", "prop", None, None, K(GOLD, 540, 0, 2, "pop")),
    S("4", "desert", "wide", C("left", ("dance", "excited")), D("stand"), K(COIN, 200, 1210, .5), K(COIN, 420, 1210, .5), K(COIN, 310, 1130, .45, "pop", "4.hoodie")),
    S("4.dog", "desert", "dog", None, D("look", x=540), K(COIN, 500, 1330, .5, "drop", front=True), K(COIN, 590, 1325, .5, "drop", front=True)),
    S("5", "mars", "wide", C("left", ("run", "excited")), D("run"), K(SHIP, 860, 0, 1, behind=True)),
    S("6", "underground", "wide", C("center", ("float", "looking_down")), None, K("arrow", 910, 800, 1.1, "bounce")),
    S("7", "night", "wide", C("center", ("cheer", "excited")), D("stand"), K(GOLD, 220, 0, 1.5), K(COIN, 480, 1150, .5, front=True), K(COIN, 600, 1150, .5, front=True)),
    S("8", "night", "close", C("center", ("stand", "happy"), ("stand", "looking_up", "8.drips")), None, K(DRIP, 540, 900, .35, "fall", "8.something")),
    S("9", "ocean", "wide", None, None, K("wave", 560, 900, 2.3, "grow"), shake=.7),
    S("10", "night", "wide", C("center", ("push", "straining")), None, K(GOLD, 800, 0, 1.7, "shake"), K("wave", 40, 1000, 1.7, "grow", behind=True)),
    S("11", "night", "wide", None, D("run", ("run_out", "11.dropped"), x=480), K(COIN, 260, 0, .6), K(COIN, 360, 0, .6, "bounce"), K("wave", 0, 1000, 1.8, "grow", behind=True)),
    S("12", "night", "close", C("center", ("stand", "terrified")), None, K(GOLD, 540, 1390, 1.1, "shake", front=True))],
    [N("2.three", "2.end", "3 million"), N("6.seven", "6.end", "7 miles")],
    "0:bouncy 3:epic 5:sneaky 7:epic 8:silence 9:epic 12:tense", "0.ocean:pop 1:pop 2.ships:ding 3:sparkle 4.pockets:clink 4.hoodie:clink 4.dog:clink 6.seven:down 7.richest:sparkle 8.drips:tick 9:rumble 10.gold:thud 11:whoosh 12:gulp")

SHOTS["flying by flapping your arms"] = E([
    S("0", "clouds", "wide", C("center", ("float", "excited")), None, K(WINGS, 540, 1020, 2.5, "shake", behind=True)),
    S("1", "park", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "park", "wide", C("left", ("panic", "straining")), D("look"), K("crowd", 820, 0, .8, behind=True)),
    S("2.embarrassing", "park", "close", C("left", ("stand", "deadpan"))),
    S("3", "space", "wide", None, None, K([q("sand", -110, 24, 110, -40, 110, -24, -110, 44), e("yellow", 0, 0, 64, 64), e("sand", 0, -16, 60, 8), e("sand", 0, 18, 58, 8), q("sand", -110, 34, 110, -32, 110, -22, -110, 44)], 420, 560, 2.6), K([e("orange", 0, 0, 80, 80), e("yellow", -24, -24, 34, 26)], 820, 1120, 1, "pop", "3.titan")),
    S("4", "mars", "wide", C("left", ("jump", "excited")), D("jump"), K("scale", 560, 0, 1.3, "pop", "4.weigh")),
    S("5", "mars", "wide", C("center", ("stand", "excited"), ("panic", "straining", "5.flaps")), None, K(WINGS, 540, 1200, 2.3, "shake", behind=True)),
    S("6", "gasgiant", "wide", C("center", ("float", "excited")), D("float", x=870, flip=True), K(WINGS, 540, 1020, 2.5, "shake", behind=True), weather="wind"),
    S("6.actually", "gasgiant", "close", C("center", ("float", "excited")), None, K(WINGS, 540, 1020, 2.5, "shake", behind=True)),
    S("7", "gasgiant", "wide", C("left", ("float", "freezing")), None, K(WINGS, 310, 1020, 2.2, behind=True), K("cold", 830, 700, 1.9, "shake"), weather="snow"),
    S("8", "gasgiant", "medium", C("center", ("float", "freezing")), None, K(WINGS, 540, 1020, 2.3, behind=True), weather="snow"),
    S("8.and", "gasgiant", "close", C("center", ("float", "freezing"), ("float", "sleepy", "8.slower")), weather="snow"),
    S("9", "gasgiant", "wide", C("center", ("shiver", "freezing")), None, K("ice", 540, 1010, 2.5, "still", front=True), weather="snow"),
    S("10", "gasgiant", "wide", None, None, K([r("sky", -110, -110, 220, 220, 20), r("white", -92, -92, 30, 120, 12), r("orange", -40, -10, 80, 90, 20), e("sand", 0, -46, 46, 46), e("dark", 0, -76, 46, 24), eyes(0, -44, .6), l("sky", -100, 104, 100, 104, 10)], 540, 900, 2, "fall"), weather="speed_up"),
    S("11", "mars", "prop", None, D("stand", x=390), K(HEATER, 610, 0, 1)),
    S("12", "mars", "wide", C("left", ("shiver", "freezing")), D("look"), K("ice", 310, 1190, 2.4, front=True), K(HEATER, 1010, 0, .8))],
    [N("4.seven", "4.end", "7x lighter"), N("7.three", "7.end", "-290°F", True)],
    "0:floaty 2:bouncy 3:floaty 5:epic 7:tense 9:silence 11:sneaky", "1:pop 2.embarrassing:squeak 3.titan:sparkle 4.seven:ding 5.flaps:whoosh 6:sparkle 7.three:freeze 9.ice:freeze 10:whistle 11.heater:ding 12:squeak")

SHOTS["Earth squeezed to the size of a marble"] = E([
    S("0", "space", "wide", None, None, K("earth", 540, 860, 2.6, "shrink"), K("sign", 850, 330, .8, "hover", behind=True)),
    S("1", "space", "medium", C("left", ("float", "smug"), wear="helmet")),
    S("2", "space", "wide", C("left", ("float", "excited"), wear="helmet"), D("float", helmet=True), K("earth", 560, 960, .28, "hover")),
    S("3", "space", "prop", None, None, K("earth", 540, 860, 1.5, "still")),
    S("3.mountain", "space", "wide", None, None, K([q("grey", -100, 90, -10, -80, 90, 90), q("white", -36, -30, -10, -80, 20, -24, -6, -40)], 210, 560, 1.4, "pop"), K("whale", 720, 760, 1, "pop", "3.ocean"), K("cow", 400, 1180, 1.3, "pop", "3.cow")),
    S("4", "space", "wide", None, None, K("weight", 540, 860, 2.2, "shrink")),
    S("4.black", "space", "prop", None, None, K("blackhole", 540, 860, 1.3, "pop"), shake=.5),
    S("5", "space", "close", C("left", ("float", "smug"), wear="helmet"), move="push"),
    S("6", "space", "wide", C("left", ("tumble", "excited"), wear="helmet"), None, K("blackhole", 830, 1340, 1.2)),
    S("7", "space", "wide", C("center", ("float", "confused"), wear="helmet"), D("float", x=880, helmet=True), K("blackhole", 540, 1560, 1.6, behind=True), K("arrow", 250, 1100, 1.1, "bounce")),
    S("8", "space", "medium", C("center", ("float", "shocked"), ("stretch", "shocked", "8.feet"), wear="helmet"), None, K("blackhole", 540, 1560, 1.6, behind=True), shake=.3),
    S("9", "space", "wide", C("center", ("stretch", "terrified")), None, K("blackhole", 540, 1500, 1.7, behind=True)),
    S("10", "space", "close", C("center", ("stretch", "deadpan"), ("stretch", "happy", "10.tall"))),
    S("11", "space", "dog", None, D("look", x=540)),
    S("11.born", "space", "wide", None, D("stretch", x=540), K("moon", 880, 420, 1)),
    S("12", "space", "wide", C("left", ("stretch", "dizzy")), D("look", helmet=True), K("blackhole", 560, 620, 1.2, behind=True))],
    [], "0:floaty 2:bouncy 4:tense 4.black:epic 9:epic 10:silence 11:sneaky 12:bouncy", "0.squeezed:down 1:pop 2.pocket:squeak 3.mountain:pop 3.cow:pop 4.black:rumble 6:whoosh 7.harder:whoosh 9:whistle 10.tall:ding 11.born:squeak")

SHOTS["an elevator to space"] = E([
    S("0", "city", "wide", C("left", ("point_up", "looking_up")), D("look"), K([r("grey", -40, -110, 80, 220, 2), l("white", -20, -110, -20, 110, 4), l("white", 20, -110, 20, 110, 4)], 620, 700, 2.6), K([r("grey", -40, -110, 80, 220, 2), l("white", -20, -110, -20, 110, 4), l("white", 20, -110, 20, 110, 4)], 620, 1180, 2.5), K(DOORS, 620, 0, 1.6)),
    S("1", "city", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "room", "wide", C("left", ("walk_in", "happy")), D("stand"), K(DOORS, slot="backdrop", size=2.6), K(SANDWICH, 560, 760, 1.2, "pop", "2.sandwich")),
    S("3", "orbit", "wide", None, None, K([r("grey", -40, -110, 80, 220, 2), l("white", -20, -110, -20, 110, 4), l("white", 20, -110, 20, 110, 4)], 540, 1290, 1.6), K([r("grey", -40, -110, 80, 220, 2), l("white", -20, -110, -20, 110, 4), l("white", 20, -110, 20, 110, 4)], 540, 960, 1.6), K(DOORS, 540, 700, 1.4, "bounce")),
    S("4", "room", "prop", None, None, K(PANEL, 540, 860, 2)),
    S("4.ride", "room", "close", C("center", ("stand", "happy"), ("stand", "shocked", "4.twenty-three")), None, K(DOORS, slot="backdrop", size=2.6), move="crash"),
    S("5", "room", "wide", C("center", ("shrug", "worried")), D("look"), K(DOORS, slot="backdrop", size=2.6), K(SANDWICH, 250, 860, .9, "shrink")),
    S("6", "room", "medium", C("left", ("dance", "happy")), None, K(DOORS, slot="backdrop", size=2.6), K(NOTE, 560, 760, .6, "hover"), K(NOTE, 740, 900, .5, "bounce")),
    S("7", "room", "wide", C("left", ("cheer", "excited")), D("look"), K(DOORS, slot="backdrop", size=2.6), K(NOTE, 540, 620, .7, "swing"), K(NOTE, 720, 760, .6, "bounce")),
    S("8", "room", "dog", None, D("look", x=540), K(DOORS, slot="backdrop", size=2.6)),
    S("9", "room", "medium", C("center", ("sit", "sleepy"), ("stand", "shocked", "9.ding")), None, K(DOORS, slot="backdrop", size=2.6)),
    S("9.doors", "orbit", "wide", C("center", ("float", "excited"), wear="helmet"), None, K("moon", 830, 420, .9), K(DOORS, 180, 1050, 2, behind=True), flash=True),
    S("10", "room", "prop", None, D("stand", ("jump", "10.pushes"), x=450), K(PANEL, 690, 1270, 1)),
    S("11", "room", "close", C("center", ("stand", "deadpan"), ("hold_head", "terrified", "11.stairs")), None, K(DOORS, slot="backdrop", size=2.6), weather="speed_up")],
    [N("3.twenty-two", "3.end", "22,000 mi"), N("4.forty", "4.an", "40 mph"), N("4.twenty-three", "4.end", "23 days", True), N("5.one", "5.the", "1 hour"), N("6.one", "6.chuck", "1 day"), N("7.one", "7.he's", "1 week"), N("8.three", "8.the", "3 weeks"), N("9.twenty-three", "9.ding", "Day 23")],
    "0:epic 2:bouncy 4:sneaky 6:bouncy 8:silence 9.doors:epic 10:silence 11:bouncy", "1:pop 2.sandwich:pop 3:whoosh 4.twenty-three:down 5.gone:gulp 6.song:sparkle 7.singing:squeak 8.stops:down 9.ding:ding 9.made:sparkle 10.button:clink 11:whistle")

SHOTS["sinking five miles into the ocean"] = E([
    S("0", "ocean", "wide", C("left", ("swim", "happy"), wear="scuba"), D("swim")),
    S("1", "ocean", "close", C("center", ("swim", "smug"), wear="scuba")),
    S("2", "underwater", "wide", C("left", ("swim", "smug"), wear="scuba"), D("swim", helmet=True), K(TORCH, 560, 1060, .9, front=True)),
    S("3", "underwater", "wide", C("center", ("sink", "looking_up"), wear="scuba"), None, K("weight", 540, 480, 1.3, "hover"), K("arrow", 250, 760, 1.1, "bounce", "3.deeper")),
    S("3.more", "underwater", "medium", C("center", ("sink", "worried"), wear="scuba"), None, K("weight", 540, 620, 1.1)),
    S("4", "underwater", "wide", C("center", ("sink", "confused"), wear="scuba"), D("float", helmet=True), weather="dark"),
    S("5", "deepsea", "wide", C("left", ("squash", "deadpan")), D("look", helmet=True), move="push"),
    S("6", "deepsea", "feet", C("center", ("stand", "worried")), None, K(ELEPHANT, 585, 1372, .42, "drop", "6.elephant", front=True)),
    S("7", "deepsea", "wide", C("center", ("squash", "straining")), None, K(ELEPHANT, 230, 0, 1.2, "drop", "7.toe"), K(ELEPHANT, 850, 0, 1.2, "drop", "7.rest"), shake=.5),
    S("8", "deepsea", "medium", C("center", ("squash", "dizzy")), None, K([q("yellow", -20, -10, 20, -14, 30, 10, -14, 12)], 540, 1190, 1.3, "drop", "8.pancake")),
    S("9", "deepsea", "wide", C("left", ("squash", "deadpan")), None, K("fish", 700, 1080, 1.2, "fly_right")),
    S("9.it's", "deepsea", "prop", None, None, K("fish", 540, 960, 1.4, "hover")),
    S("10", "deepsea", "wide", C("right", ("squash", "confused")), None, K("fish", 300, 1240, 1.2, "hover")),
    S("11", "deepsea", "prop", None, None, K("fish", 540, 960, 1.9, "hover"), K([q("red", 0, 60, -60, -6, -30, -46, 0, -20, 30, -46, 60, -6)], 760, 700, 1, "pop", "11.sorry")),
    S("12", "deepsea", "wide", C("right", ("squash", "happy")), None, K("fish", 260, 1080, 1.1, "hover"))],
    [N("4.one", "4.it's", "1 mile"), N("5.three", "5.chuck", "3 miles"), N("6.five", "6.it's", "5 miles", True)],
    "0:bouncy 3:sneaky 4:tense 8:silence 9:floaty 11:silence 12:bouncy", "0.sank:splash 1:pop 2.flashlight:clink 4:down 5.shorter:squeak 6.elephant:thud 7.toe:thud 7.rest:thud 8.pancake:squeak 9.fish:pop 10.chuck:tick 11.sorry:ding")

SHOTS["a photo next to a black hole"] = E([
    S("0", "space", "wide", C("left", ("float", "excited"), wear="helmet"), None, K("blackhole", 690, 600, 1.7)),
    S("1", "space", "medium", C("left", ("float", "smug"), wear="helmet")),
    S("2", "room", "wide", C("left", ("stand", "happy"), hold="phone"), D("look", x=930, flip=True), K(FRIEND, 640, 0, 1.7)),
    S("2.he'll", "space", "wide", C("center", ("launch", "excited"), wear="helmet")),
    S("3", "space", "wide", C("left", ("float", "happy"), wear="helmet"), None, K("blackhole", 760, 640, 2), K("clock", 250, 480, 1.2, "swing")),
    S("4", "space", "close", C("center", ("float", "happy"), wear="helmet"), None, K("blackhole", 820, 820, .9, behind=True)),
    S("5", "room", "wide", None, D("on_back", x=850), K(FRIEND, 300, 0, 1.9), K("clock", 750, 620, 1.5, "spin")),
    S("6", "room", "prop", None, None, K("pizza", 540, 0, 1.6), K("cold", 740, 1180, 1, "pop", "6.cold"), weather="freeze"),
    S("7", "city", "wide", None, None, K("house", 240, 0, 1.7), K(FRIEND, 640, 0, 1.9), K(person("pink", hair="brown"), 850, 0, 1.9, "pop", "7.married")),
    S("7.dog", "lab", "dog", None, D("stand", x=540), K(TIE, 690, 1400, .55, front=True), K([q("red", -10, -30, 10, -30, 20, 30, 0, 50, -20, 30)], 640, 1440, .6, front=True)),
    S("8", "room", "wide", C("center", ("drop_in", "excited")), D("look", x=880, flip=True), K(FRIEND, 180, 0, 1.9), shake=.4),
    S("9", "room", "medium", C("left", ("point_up", "excited")), None, K(PHOTO, 620, 1000, 1, "swing"), K(FRIEND, 800, 0, 1.9, behind=True)),
    S("10", "room", "prop", None, None, K(PHOTO, 540, 860, 2, "still"), move="crash"),
    S("11", "space", "wide", C("center", ("launch", "excited"), wear="helmet"), None, K("blackhole", 820, 620, 1.3, behind=True)),
    S("12", "room", "wide", None, D("stand", x=560), K(FRIEND, 220, 0, 1.9), K("clock", 760, 620, 1.3, "spin"))],
    [N("2.five", "2.end", "5 min"), N("4.five", "4.end", "5 min"), N("5.five", "5.end", "5 years", True)],
    "0:epic 2:bouncy 3:floaty 5:sneaky 6:silence 7:bouncy 8:epic 10:silence 11:bouncy", "0.black:rumble 1:pop 2.photo:ding 2.he'll:whoosh 4:tick 5.five:down 6.cold:freeze 7.married:sparkle 7.dog:squeak 8:thud 9:pop 10.closed:down 11:boing")

SHOTS["sound disappears for one day"] = E([
    S("0", "city", "wide", C("left", ("stand", "confused")), D("stand"), K("car", 800, 0, 1.2, "fly_left", behind=True)),
    S("1", "street", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "bedroom", "wide", C("center", ("sit", "sleepy")), D("on_back", x=200), K("clock", 840, 1080, 1.1, "shake", front=True)),
    S("2.great", "bedroom", "close", C("center", ("stand", "happy"), ("cheer", "excited", "2.day"))),
    S("3", "city", "wide", C("center", ("panic", "terrified")), None, K(FRIEND, 200, 0, 1.8), K(BOSS, 880, 0, 1.8)),
    S("4", "street", "close", C("left", ("think", "smug"))),
    S("5", "lab", "wide", C("left", ("point_up", "smug")), None, K(BOSS, 740, 0, 2.1)),
    S("6", "kitchen", "wide", C("left", ("shrug", "smug")), None, K(GRANDMA, 740, 0, 2.1), K(SOUP, 540, 1110, .8)),
    S("7", "kitchen", "wide", C("left", ("wave", "happy")), None, K(GRANDMA, 560, 0, 2.1, "swing"), K(BOSS, 790, 0, 2, "swing")),
    S("8", "stadium", "wide", C("center", ("walk_in", "smug"))),
    S("8.screams", "stadium", "close", C("center", ("cheer", "terrified")), shake=.6),
    S("9", "stadium", "wide", C("center", ("cheer", "terrified")), None, K(NOTE, 250, 500, 1, "pop", "9.sound"), K(NOTE, 840, 500, 1, "pop", "9.sound"), flash=True),
    S("10", "stadium", "medium", C("center", ("stand", "shocked"), ("stand", "deadpan", "10.now")), move="crash"),
    S("10.sleeps", "bedroom", "prop", None, None, K(TEDDY, 540, 0, 2.2, "pop")),
    S("11", "stadium", "wide", C("left", ("hide_face", "worried")), D("look"), K(TEDDY, 560, 0, 1.3, behind=True))],
    [N("10.fifty", "10.now", "50,000")],
    "0:silence 2:bouncy 4:sneaky 8:tense 9:silence 11:bouncy", "1:pop 2.great:sparkle 5.boring:squeak 6.terrible:down 8.stadium:whoosh 9.sound:zap 10.fifty:ding 10.teddy:boing 11:gulp")

SHOTS["standing on the Sun for one second"] = E([
    S("0", "space", "wide", C("left", ("float", "excited"), wear="helmet"), None, K("sun", 740, 700, 2.2)),
    S("1", "room", "medium", C("left", ("hips", "smug")), D("look")),
    S("2", "night", "wide", C("left", ("sneak", "smug")), None, K("rocket", 820, 0, 1.8)),
    S("3", "sun", "wide", C("left", ("stand", "smug"), ("stand", "deadpan", "3.not")), None, K("moon", 800, 520, .9, "drop"), K([l("red", -90, -90, 90, 90, 30), l("red", 90, -90, -90, 90, 30)], 800, 520, 1.3, "pop", "3.not")),
    S("4", "sun", "close", C("center", ("stand", "smug"), wear="sunglasses"), move="crash"),
    S("5", "sun", "wide", C("left", ("panic", "hot"), wear="sunglasses"), None, K("thermo", 820, 640, 1.8, "shake"), weather="heat"),
    S("5.so", "sun", "prop", None, None, K([r("dark", -96, -40, 84, 58, 22), r("dark", 12, -40, 84, 58, 22), r("dark", -16, -30, 32, 12, 4), e("dark", -50, 40, 12, 24), e("dark", 60, 48, 10, 28), e("dark", 30, 30, 9, 18)], 540, 1000, 2, "swing")),
    S("6", "sun", "feet", C("center", ("stand", "hot"), ("run", "hot", "6.sun")), weather="heat"),
    S("6.giant", "space", "wide", None, None, K("sun", 540, 860, 2.6)),
    S("7", "gasgiant", "wide", C("center", ("sink", "worried")), None, weather="heat"),
    S("8", "gasgiant", "wide", C("center", ("float", "terrified")), None, K("bus", 540, 620, 1.6, "shake", "8.weighs"), weather="heat"),
    S("9", "room", "wide", C("center", ("drop_in", "dizzy")), D("look"), flash=True, shake=.5),
    S("10", "room", "medium", C("left", ("hips", "hot")), D("look")),
    S("10.except", "room", "close", C("center", ("stand", "hot")), None, K(TAN, 540, 1072, 1.05, front=True), move="crash"),
    S("11", "sun", "wide", C("left", ("shrug", "hot"), wear="sunglasses"), D("run_out"), weather="heat")],
    [N("5.ten", "5.so", "10,000°F", True), N("9.one", "9.chuck", "1 second")],
    "0:epic 2:sneaky 3:silence 4:bouncy 5:tense 7:epic 9:silence 10:bouncy", "1:pop 2.night:ding 3.not:down 4.sunglasses:sparkle 5.ten:alarm 5.end:pop 7.sink:whistle 8.small:thud 9.home:thud 10.best:sparkle 10.except:squeak")
