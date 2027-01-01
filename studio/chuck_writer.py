"""Pisac za Chuck Goes First. Cilj: nijedan dosadan scenarij.
0) prvo ide zaliha gotovih, ručno napisanih scenarija (chuck_ideas); ostalo važi kad se zaliha potroši ili je zadana tema
1) ideje  2) kompletan scenarij za svaku  3) strogi kritičar boduje
4) "svježi gledalac" čita prvi put: razumije li svaku rečenicu i slijedi li iz prethodne; ako ne, prerada
5) provjera činjenica na internetu  6) režija (kadrovi) i pregled sličica."""
from __future__ import annotations

import copy
import json
import re

from . import animate, openai_api
from .chuck_examples import GRAVITY, HOLE
from .chuck_ideas import READY, by_title, next_ready

MODEL = "gpt-5.5"
PASS = 8.0
WORDS = (78, 112)

SHOW = """THE SHOW: "Chuck Goes First", a vertical YouTube Short, about 30 seconds, flat 2D cartoon with a fast, dry narrator.
One impossible "what if" question. Chuck (ordinary guy, orange hoodie, far too confident) tries it first. His dachshund goes through the same thing and is usually smarter.
The pleasure: real science that turns out FUNNIER or STRANGER than you guessed, and a small story about a person making one bad decision.

RULE NUMBER ONE, ONE SIMPLE STORY. Above jokes, above facts:
- ONE situation from the first line to the last. Chuck wants ONE thing. The whole episode is him trying to get it. If you can't tell the story to a friend in two sentences, it is the wrong story.
- Every line follows from the line before it. Test: put "so", "but" or "then" in front of it, and it must make sense. If a line could be removed or moved somewhere else, delete it.
- ONE scientific idea, told once, in simple words, and everything that goes wrong comes from that one idea. Never add a second or third effect just because it is true.
- Nobody and nothing appears out of nowhere. An object or place that matters is mentioned before it matters.
- Plain sentences you would really say out loud to a friend. They make sense even with the eyes closed. No compressed, clever or poetic wording.
  A REAL REJECTED EPISODE: "What if Chuck became ant-sized at breakfast?" started well, then jumped from crumbs, to a table edge that "looks over dog country", to air that "is basically syrup", to a parachute, to milk as "invisible plastic wrap", to a giant spoon. Six different ideas, no story, viewers had no clue what was going on. Never do this.
  HOW IT SHOULD FLOW: he jumps into the hole, so he falls, so he goes very fast, so he flies out the other side, but he didn't grab the edge, so he falls back in, forever. One thing leads to the next.

WHAT MAKES PEOPLE STAY:
- The first line is the question, maximum 12 words, and you can picture it instantly. Second line is exactly "Chuck goes first."
- It is a STORY, not a list of facts. Chuck wants something, does exactly the thing he should not, and the SAME problem gets worse in three steps. Join the lines with BUT and SO, never with "and then, and also".
- A surprise at least every 5 seconds. The viewer's own guess must turn out WRONG at least once (everybody jumps, and Earth moves less than an atom; the real disaster is the airport).
- Something set up early returns at the end (the coffee, the dog, the edge he should have grabbed).
- Jokes come from character and understatement: "Chuck would like to change his answer." "The dog grabbed the edge." Never puns, never "epic fail", never "spoiler alert", never explaining the joke.
- Every number is turned into something you can see: not "50 m/s squared" but "one floor every second".
- The turn near the end is better than the start. The last story line is the best line. Then ONE short question to the viewer, at most 8 words, easy to answer in a comment, tied to this story.
- Short spoken English a 12 year old gets on first listen. Mix 2-word lines with longer ones. One line = one picture.

BORING, forbidden: "gravity is X times stronger so you weigh Y" as the main idea; a tour of facts about a planet; conditions getting hotter, colder, heavier with nothing happening to Chuck; "scientists say"; "fun fact"; "imagine"; "in reality"; predictable endings; the same structure as the recent episodes.

RULES: science correct and checkable, estimates said as "about". If the situation needs a pretence (no air, a suit), say it in a few words. No blood, injuries or death: stop right BEFORE the impact, Chuck is fine next episode. Nothing a viewer could try at home. No real people, brands, politics, war, tragedies, disasters with victims. No em dashes."""

SHOW_EXAMPLES = "EPISODES THE AUDIENCE LOVED (learn the rhythm, never reuse the topics or jokes):\n" + "\n\n".join(
    f"{e['title']}\n" + "\n".join(l["say"] for l in e["lines"]) for e in [GRAVITY] + READY[:12])

SCRIPT_FORMAT = """JSON object: {"topic": "short name of the idea", "title": "YouTube title, a question, max 60 characters, does not give away the answer",
 "lines": [{"say": "spoken sentence(s), 2-17 words, numbers written as words", "gap": 0.25}],
 "facts": [{"claim": "each number or scientific claim used", "why": "calculation or source"}],
 "description": "one or two funny sentences for YouTube, no spoiler", "tags": ["5-8 tags"]}
gap = silence after the line in seconds: 0.15-0.25 normal, 0.35-0.5 before or after a punchline. 12 to 16 lines, 82-108 words in total."""


def _ask(system, user, prof, **kw):
    return openai_api.chat_json(system, user, model=prof.get("writer_model") or MODEL, timeout=600, **kw)


def _list(xs, n=60):
    return "\n".join(f"- {x}" for x in xs[-n:]) or "- (none yet)"


def check_script(s: dict) -> dict:
    lines = []
    for l in s.get("lines") or []:
        say = re.sub(r"\s*[—–]\s*", ", ", str(l.get("say", "")).strip())
        if say:
            lines.append({"say": say, "gap": max(.1, min(.55, float(l.get("gap") or .22)))})
    n = sum(len(l["say"].split()) for l in lines)
    errs = []
    if not 10 <= len(lines) <= 17:
        errs.append(f"need 12-16 lines, got {len(lines)}")
    if not WORDS[0] <= n <= WORDS[1]:
        errs.append(f"need 82-108 words in total, got {n}")
    if lines:
        if not lines[0]["say"].endswith("?") or len(lines[0]["say"].split()) > 14:
            errs.append("line 0 must be the question, at most 12 words, ending with '?'")
        if len(lines) > 1 and "chuck goes first" not in lines[1]["say"].lower():
            errs.append("line 1 must be 'Chuck goes first.'")
        if not lines[-1]["say"].endswith("?") or len(lines[-1]["say"].split()) > 8:
            errs.append("the last line must be a question to the viewer with at most 8 words")
        long = [l["say"] for l in lines if len(l["say"].split()) > 19]
        if long:
            errs.append(f"too long, split or cut: {long[0]}")
    if any(re.search(r"\d", l["say"]) for l in lines):
        errs.append("write all numbers as words")
    if not str(s.get("title", "")).strip():
        errs.append("title is missing")
    if errs:
        raise ValueError("; ".join(errs))
    return {"topic": str(s.get("topic") or s["title"])[:120], "title": str(s["title"]).strip()[:95], "lines": lines, "facts": s.get("facts") or [],
            "description": str(s.get("description", "")), "tags": [str(t) for t in (s.get("tags") or [])][:10]}


def _fixed(system, user, prof, check, tries=3, **kw):
    """Pitaj AI; ako odgovor ne prolazi provjeru, pošalji mu tačnu grešku i traži ispravku."""
    err, last = "", None
    for _ in range(tries):
        q = user if not err else f"{user}\n\nYOUR PREVIOUS ANSWER:\n{json.dumps(last, ensure_ascii=False)}\n\nIT WAS REJECTED BECAUSE: {err}\nReturn the complete corrected JSON."
        last = _ask(system, q, prof, **kw)
        try:
            return check(last)
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            err = str(e)
    raise ValueError(f"AI ni iz {tries} pokušaja nije dao ispravan odgovor: {err[:400]}")


def ideas(prof, recent, topic) -> list[dict]:
    task = (f'The producer wants this topic: "{topic}". Invent 8 clearly different ANGLES on it (different twist, different bad decision, different ending).'
            if topic else "Invent 12 episode ideas from very different worlds (body, city, ocean, space, animals, time, weather, physics switched off, everyday things made absurd). At most two about planets.")
    seeds = prof.get("topics_seed") or []
    r = _ask(f"{SHOW}\n\n{SHOW_EXAMPLES}", f"""{task}
ALREADY MADE, do not repeat these or anything close:\n{_list(recent)}
{'Producer wishes, use only if they are really strong: ' + '; '.join(map(str, seeds[:15])) if seeds and not topic else ''}
For each idea give the question, what every viewer expects, what REALLY happens (the surprise, must be true), Chuck's bad decision, and the last funny beat.
Then be a cruel judge: "swipe" is the chance in percent that a bored teenager swipes away in the first 3 seconds, "surprise" 0-10, "story" 0-10.
JSON: {{"ideas": [{{"question": "", "expect": "", "truth": "", "decision": "", "ending": "", "swipe": 40, "surprise": 7, "story": 7}}]}}""", prof)
    xs = [i for i in r.get("ideas", []) if isinstance(i, dict) and i.get("question")]
    if not xs:
        raise ValueError("AI nije dao nijednu ideju")
    return sorted(xs, key=lambda i: float(i.get("surprise") or 0) * 1.5 + float(i.get("story") or 0) - float(i.get("swipe") or 50) / 10, reverse=True)[:3]


CRITIC = """You are the toughest editor of YouTube Shorts. You have seen a thousand "what if" videos and you are bored. You did not write this and owe the writer nothing.
Read it as a viewer with a thumb on the screen. For every line decide: stay, or swipe. Most first drafts deserve 5 or 6. 8.5 means you would send it to a friend. 10 almost never happens.
Judge: hook (do I NEED the answer?), surprise (was my guess wrong?), story (one decision, three stages, each worse, cause and effect), funny (did a line actually make you smile? quote it), ending (is the last beat the best one?), clarity (understood on first listen). A script that jumps between unrelated things gets at most 5, however funny or clever the lines are."""


def critique(scripts, prof) -> dict:
    def ok(r):
        r["best"] = int(r["best"])
        if not 0 <= r["best"] < len(scripts):
            raise ValueError("best out of range")
        r["scores"] = [float(x) for x in r["scores"]]
        if len(r["scores"]) != len(scripts):
            raise ValueError("one score per script")
        return r
    txt = "\n\n".join(f"SCRIPT {i}: {s['title']}\n" + "\n".join(f"{j}. {l['say']}" for j, l in enumerate(s["lines"])) for i, s in enumerate(scripts))
    return _fixed(CRITIC, f"""The reference that real viewers loved (this is an 8.8):\n{chr(10).join(l['say'] for l in GRAVITY['lines'])}\n\n{txt}
JSON: {{"scores": [one number 0-10 per script], "best": index of the best script, "swipe_line": "the weakest line of the best script, where you would swipe",
"funniest": "the line that made you smile", "notes": ["3-6 concrete orders for rewriting the best script: which line, what is wrong, what should happen instead"]}}""", prof, ok)


VIEWER = """You are a normal person, tired, scrolling on the phone, English is your second language. You hear this 30 second story once, without rewinding. You know nothing about the topic and you are not trying to be nice."""


def first_listen(s, prof) -> list[str]:
    """Svježi gledalac čuje priču prvi put. Vraća spisak nejasnih rečenica i skokova (prazno = prolazi)."""
    n = len(s["lines"])

    def ok(r):
        rows = {int(x["i"]): x for x in r["lines"]}
        if set(rows) != set(range(n)):
            raise ValueError(f"answer for every line 0..{n - 1}")
        r["lines"] = [rows[i] for i in range(n)]
        return r
    r = _fixed(VIEWER, f"""Listen to the story, line by line:
{chr(10).join(f"{i}. {l['say']}" for i, l in enumerate(s['lines']))}
For each line: "clear" = did you understand at once what it means, in normal words? "follows" = does it come naturally out of what you already heard, or did the story suddenly jump to something else? (A surprise that is explained by the story is fine. Lines 0, 1 and the last one always follow.)
Then retell the story in two sentences and say how many DIFFERENT problems or ideas it contained.
JSON: {{"lines": [{{"i": 0, "clear": true, "follows": true, "why": "only if something is false"}}], "retell": "", "ideas": 1, "one_story": true}}""", prof, ok)
    bad = [f"line {x['i']} \"{s['lines'][x['i']]['say']}\": {'not understood' if not x.get('clear') else 'does not follow from the story'}. {x.get('why', '')}"
           for x in r["lines"] if not (x.get("clear") and x.get("follows"))]
    if not r.get("one_story") or float(r.get("ideas") or 1) > 2:
        bad.insert(0, f"this is not one story but {r.get('ideas')} separate ideas. Keep only the best one and cut everything else")
    return bad


def fact_check(s, prof) -> dict:
    sys_ = "You check the science of a comedy Short. Recalculate every number yourself and look up what you can. Comic exaggeration about Chuck's feelings is fine, false physics, biology or numbers are not."
    usr = f"""{json.dumps({'title': s['title'], 'lines': [l['say'] for l in s['lines']], 'facts': s['facts']}, ensure_ascii=False)}
Answer only with JSON: {{"errors": [{{"line": 0, "wrong": "what is false", "fix": "correct fact in simple words"}}], "sources": [{{"title": "", "url": ""}}]}}. Empty errors if everything is right or reasonably rounded."""
    try:
        return openai_api.web_json(sys_, usr, prof.get("writer_model") or MODEL)
    except Exception as e:  # noqa: BLE001
        print("provjera na internetu nije uspjela, provjeravam bez nje:", e, flush=True)
        return _ask(sys_, usr, prof)


def write_script(prof, recent, topic) -> dict:
    """Dva kruga ideja. Scenarij koji gledalac ne razumije ne ide dalje, ni kad je duhovit."""
    why = ""
    for _ in range(2):
        best, why = _round(prof, recent, topic)
        if best:
            return best
        print("krug ideja odbačen:", why, flush=True)
    raise ValueError(f"Nijedan scenarij nije bio dovoljno jasan i zanimljiv, pokreni ponovo. ({why[:250]})")


def _round(prof, recent, topic) -> tuple[dict | None, str]:
    sys_ = f"{SHOW}\n\n{SHOW_EXAMPLES}"
    picks = ideas(prof, recent, topic)

    def three(r):
        out, errs = [], []
        for x in r.get("scripts") or []:
            try:
                out.append(check_script(x))
            except ValueError as e:
                errs.append(f"script '{x.get('title')}': {e}")
        if not out:
            raise ValueError(" | ".join(errs) or "no scripts")
        return out
    scripts = _fixed(sys_, f"""Write one complete script for EACH of these ideas. "story" is only an outline: tell it in your own simple words, and drop any step that does not grow out of the step before it. Keep the surprise and the ending. Every line in natural, grammatical English with all its little words (a, the, he, it).
{json.dumps(picks, ensure_ascii=False, indent=1)}
JSON: {{"scripts": [script, script, script]}}, every script in this format:\n{SCRIPT_FORMAT}""", prof, three)
    c = critique(scripts, prof)
    best, score, notes = scripts[c["best"]], c["scores"][c["best"]], c
    unclear = first_listen(best, prof)
    for _ in range(4):
        if score >= PASS and not unclear:
            break
        orders = ([f"FIRST OF ALL, a viewer got lost here: {json.dumps(unclear, ensure_ascii=False)}. Fix this by making the story simpler, not by adding explanations."] if unclear else []) + (
            [f"The editor scored it {score}/10 and would swipe at: {notes.get('swipe_line')}. Orders: {json.dumps(notes.get('notes'), ensure_ascii=False)}"] if score < PASS else [])
        new = _fixed(sys_, f"""This script is not good enough for the channel yet.
{json.dumps(best, ensure_ascii=False)}
{chr(10).join(orders)}
Keep what is funny ({notes.get('funniest')}) only if it belongs to the story. Return the whole script in this format:\n{SCRIPT_FORMAT}""", prof, check_script)
        lost = first_listen(new, prof)
        n = critique([best, new], prof)
        if len(lost) < len(unclear) or (len(lost) == len(unclear) and n["best"] == 1):   # jasnoća ima prednost pred dosjetkom
            best, unclear, score = new, lost, n["scores"][1]
        else:
            score = n["scores"][0]
        notes = n
    if unclear or score < PASS - .5:
        return None, f"ocjena {score}; " + "; ".join(unclear)
    best["sources"] = []
    for _ in range(2):
        f = fact_check(best, prof)
        src = [x for x in (f.get("sources") or []) if isinstance(x, dict) and str(x.get("url", "")).startswith("http")][:5]
        best["sources"] = src or best["sources"]
        if not f.get("errors"):
            break
        src = best["sources"]
        best = _fixed(sys_, f"""A fact checker found errors. Correct them, keep the story, the simple words and the length.
{json.dumps(best, ensure_ascii=False)}\nERRORS: {json.dumps(f['errors'], ensure_ascii=False)}\nReturn the whole script in this format:\n{SCRIPT_FORMAT}""", prof, check_script)
        best["sources"] = src
        unclear = first_listen(best, prof)
        if unclear:
            return None, "poslije ispravke činjenica više nije jasno: " + "; ".join(unclear)
        score = critique([best], prof)["scores"][0]
        if score < PASS - .5:    # ispravke znaju izbaciti humor i kraj
            return None, f"poslije ispravke činjenica više nije zanimljivo ({score})"
    else:
        if fact_check(best, prof).get("errors"):
            return None, "ne prolazi provjeru činjenica"
    best["score"] = score
    return best, ""


def guide() -> str:
    V = animate.V
    d = lambda m: "; ".join(f"{k} ({v})" for k, v in m.items())
    return f"""You are the animation director of "Chuck Goes First". You get a finished voice-over and turn it into shots as JSON. A cartoon engine draws exactly what you pick from these lists.

TIME: "3" = when line 3 starts (lines count from 0), "3.end" = when it ends, "3.leaving" = the moment that word of line 3 is spoken.

SHOT: {{"at": time, "set": "", "cam": "", "move": "push|pull|hold|crash", "weather": "", "weightless": false, "shake": 0-1.5, "whip": false, "flash": false, "chuck": {{"pos": "left|center|right", "wear": "", "hold": "", "continue": false, "keys": [{{"at": time, "do": "", "mood": ""}}]}}, "dog": {{"helmet": false, "keys": [{{"at": time, "do": ""}}]}}, "props": [{{"f": "", "slot": "", "size": 0.4-2.6, "do": "", "at": time, "behind": false}}]}}
Leave out what you do not need. chuck, dog and props are optional. The dog stands on the free side by itself.
set: {d({k: v['about'] + ('' if v['ground'] else ' [NO GROUND]') for k, v in V['sets'].items()})}
cam: {d(V['cams'])}
weather: {', '.join(V['weather'])}
chuck.do: {d(V['actions'])}
mood: {', '.join(V['moods'])}
wear: helmet (space), scuba (water), sunglasses, scarf. hold: any small prop.
"continue": true only if he keeps doing the same "rise", "fall" or "float" across the cut.
dog.do: {d(V['dog'])}
props f: {', '.join(V['props'])}
If an important thing is not in the list, draw it: instead of "f" give "shapes": [{{"s": "ellipse", "c": color, "v": [cx, cy, rx, ry]}}, {{"s": "rect", "c": color, "v": [x, y, w, h, radius]}}, {{"s": "poly", "c": color, "v": [x1, y1, x2, y2, x3, y3...]}}, {{"s": "line", "c": color, "v": [x1, y1, x2, y2, thickness]}}, {{"s": "eyes", "c": "white", "v": [x, y, scale 0.3-1]}}], box -110..110, y grows DOWN, later shapes on top, 5-15 shapes, recognisable silhouette, two tones per colour. colors: {', '.join(V['colors'])}
prop slot: left, center, right (on the ground), up_left, up, up_right (in the air), backdrop (huge, behind everything). prop do: {d(V['moves'])}
numbers: big number on screen only when a number is spoken: {{"at": time, "until": time, "text": "35 mph", "red": true for danger}}
music, by section: {', '.join(animate.MUSIC)}. Put "silence" under the big punchline.
fx: {', '.join(animate.FX)}. One every 1.5-3 seconds, exactly on the word where it happens.

DIRECTING RULES
- 12-17 shots, a cut every 1-3 seconds, at least one per line, two for long lines. The picture always SHOWS what the line says at that moment.
- Every shot has a clear action or a strong face. Chuck is never just standing and listening for two shots in a row.
- Alternate wide (action) and close (reaction). Use "crash" zoom or "close" right at a punchline. Use feet, dog, far and prop cameras too.
- Moods follow the story: smug before, shocked when it turns, deadpan on dry jokes, terrified at the end. Change mood in the middle of a shot with a second key.
- Physics must match the story: weightless only without gravity, no fall on a set with ground.
- Change the set when the story moves, 2-6 sets in total.
- The dog has its own small story and appears in at least a third of the shots.
- The channel name hides once in the picture: prop "sign", or the sets street and room have it already.
- Do not put a ground prop in the slot where Chuck or the dog stands, unless behind is true.
- The final shot cuts before the impact."""


def _example(e):
    return json.dumps({"lines": {i: l["say"] for i, l in enumerate(e["lines"])}}, ensure_ascii=False) + "\nANSWER:\n" + json.dumps(e["direction"], ensure_ascii=False)


def direct(s, prof) -> dict:
    return _fixed(guide(), f"""EXAMPLE 1\n{_example(GRAVITY)}\n\nEXAMPLE 2\n{_example(HOLE)}\n
NOW DIRECT THIS EPISODE. Make your own choices for this story, do not copy the examples.
{json.dumps({'title': s['title'], 'lines': {i: l['say'] for i, l in enumerate(s['lines'])}}, ensure_ascii=False)}
JSON: {{"shots": [], "numbers": [], "music": [], "fx": []}}""", prof, lambda r: animate.validate_shots(r, s["lines"]), tries=5)


def review(spec, sheet_path, prof) -> dict | None:
    """AI pogleda sličice prije crtanja cijelog videa i popravi kadrove. Ako ne uspije, ostaje postojeća režija."""
    lines = spec["lines"]
    plan = [{"i": i, **{k: v for k, v in s.items()}} for i, s in enumerate(spec["direction"]["shots"])]

    def ok(r):
        if r.get("ok") is True and not r.get("shots"):
            return None
        return animate.validate_shots({**spec["direction"], **{k: r[k] for k in ("shots", "numbers", "music", "fx") if r.get(k)}}, lines)
    try:
        return _fixed(guide(), f"""You directed this episode. Here are its preview frames: two per shot (early and late), 6 per row, left to right, top to bottom.
LINES: {json.dumps({i: l['say'] for i, l in enumerate(lines)}, ensure_ascii=False)}
SHOTS: {json.dumps(plan, ensure_ascii=False)}
Look at every pair of frames. Problems to fix: the picture does not show what the line says; something important is cut off, hidden or overlapping; a home-made prop is not recognisable (redraw it or use a listed one); empty or dull frame; two neighbouring shots look alike; wrong mood.
If everything is good return {{"ok": true}}. Otherwise return {{"ok": false, "problems": [""], "shots": [the COMPLETE list of shots, unchanged ones too]}}.""", prof, ok, images=[sheet_path])
    except Exception as e:  # noqa: BLE001
        print("pregled sličica preskočen:", e, flush=True)
        return None


def write(profile: dict, recent: list[str], topic: str | None = None) -> dict:
    ready = by_title(topic) if topic else next_ready(recent)
    if ready:
        s = {**check_script(ready), "score": 10, "sources": [], "source": "zaliha"}
        s["description"] = s["lines"][0]["say"] + " Chuck found out."
        s["tags"] = ["what if", "science", "funny", "animation", "Chuck Goes First", "shorts"]
    else:
        s = write_script(profile, recent, topic)
    foot = (profile.get("youtube") or {}).get("description_footer", "")
    s["youtube"] = {"title": s.pop("title"), "description": f"{s.pop('description')}\n\n{foot}".strip(), "tags": s.pop("tags")}
    if ready and ready["direction"]:
        s["direction"], s["reviewed"] = animate.validate_shots(copy.deepcopy(ready["direction"]), s["lines"]), True
    else:
        s["direction"] = direct({"title": s["youtube"]["title"], "lines": s["lines"]}, profile)
    return s
