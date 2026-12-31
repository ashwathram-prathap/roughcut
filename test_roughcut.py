#!/usr/bin/env python3
"""Rough-cut kit checked against answers worked out by hand. Run: python3 test_roughcut.py"""
import atexit, contextlib, hashlib, io, json, importlib.util, math, random, re, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction as F
from importlib.machinery import SourceFileLoader
from pathlib import Path
HERE = Path(__file__).resolve().parent
TOOL = HERE/"roughcut"
loader = SourceFileLoader("roughcut", str(TOOL)); sys.dont_write_bytecode = True
rc = importlib.util.module_from_spec(importlib.util.spec_from_loader("roughcut", loader)); loader.exec_module(rc)
tmp = Path(tempfile.mkdtemp()); atexit.register(shutil.rmtree, tmp, True)
rng = random.Random(7)

def sh(*a, text=True, **k): return subprocess.run([str(x) for x in a], capture_output=True, text=text, **k)
def ff(*a): r = sh("ffmpeg", "-v", "error", "-y", *a); assert r.returncode == 0, r.stderr
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def sections(folder, fps):
    """Read the timeline here, not with the tool's own reader."""
    n = lambda c, k: round(F(c.get(k, "0s")[:-1]) * fps)
    return [(n(c, "start"), n(c, "start") + n(c, "duration"), n(c, "offset")) for c in ET.parse(folder/"cut.fcpxml").getroot().iter("asset-clip")]

def test_map():
    lean = Path.home()/".elan/bin/lean"; proof = HERE/"proofs/RoughCut.lean"
    source = re.sub(r"/-.*?-/", "", proof.read_text(), flags=re.S)
    assert not re.search(r"\b(sorry|axiom|native_decide)\b", source)
    cases = []
    for _ in range(3000):
        total = rng.randint(1, 400); marks = sorted(rng.sample(range(total + 1), 2 * rng.randint(0, min(8, (total + 1) // 2))))
        if len(marks) > 2 and rng.random() < .3: marks[2] = marks[1]             # sections that touch
        cases.append((total, rng.randint(0, total), list(zip(marks[::2], marks[1::2]))))
    r = sh(lean, "--run", proof, input="".join(f"m {t} {x} {' '.join(f'{a} {b}' for a, b in keep)}\n" for t, x, keep in cases))
    assert r.returncode == 0, r.stdout + r.stderr
    axioms, answers = [x for x in r.stdout.splitlines() if "axioms" in x], [x for x in r.stdout.splitlines() if "axioms" not in x]
    assert len(axioms) == 11 and all(set(re.search(r"\[(.*)\]", x)[1].split(", ")) <= {"propext", "Classical.choice", "Quot.sound"} for x in axioms), axioms
    assert len(answers) == len(cases)
    for (total, x, keep), line in zip(cases, answers):
        cut = rc.gaps(keep, total)
        assert [rc.new_time(x, keep), *(v for g in cut for v in g)] == list(map(int, line.split())), (total, x, keep)
        inside = [any(a <= f < b for a, b in keep) for f in range(total)]        # third way: count frames one by one
        assert rc.new_time(x, keep) == sum(inside[:x]) and sum(b - a for a, b in cut) == total - sum(inside)
    print("\n".join(axioms)); print("PASS time map - 3000 random cuts: Python, the Lean model and a frame-by-frame count agree")

def test_steps_match_lean():
    """read_cut, phrases and captions answer like the proven models, on timelines broken in every way the check names too."""
    lines, real, seen = [], [], {"kept": 0, "refused": 0}
    flat = lambda pairs: " ".join(str(v) for p in pairs for v in p)
    for n in range(1500):
        fps, total, at, last, clips = rng.choice([F(30), F(24), F(60), F(30000, 1001)]), rng.randint(20, 300), 0, 0, []
        for _ in range(rng.randint(0, 6)):
            start, length = last + rng.choice([0, 1, 7, 8, 9, 17, 18]), rng.randint(1, 40)
            if start + length > total and rng.random() < .9: break
            clips.append([at, start, length]); at += length; last = start + length
        if clips and rng.random() < .5: rng.choice(clips)[rng.randrange(3)] += rng.choice([-1, 1, -30, 30])      # one number wrong
        if clips and rng.random() < .1: rng.choice(clips)[2] = rng.choice([0, -1])
        if clips and rng.random() < .1: clips[0][1] = -1
        f = tmp/"t.fcpxml"; f.write_text("<x>" + "".join('<asset-clip offset="%ss" start="%ss" duration="%ss"/>' % tuple(v / fps for v in c) for c in clips) + "</x>")
        try: keep = rc.read_cut(f, fps, total); got = f"kept {flat(keep)}"
        except SystemExit: keep, got = None, "refused"
        seen[got.split()[0]] += 1; lines.append(f"r {total} " + " ".join(str(v) for c in clips for v in c)); real.append(got)
        if not keep: continue
        lines.append(f"p {math.ceil(rc.PAUSE * fps)} {flat(keep)}"); real.append(flat(rc.phrases(keep, fps)))
        words, ends, size = [], [], sum(b - a for a, b in keep)
        for g in range(rng.randint(1, min(size, 12))):      # sentences of 1 to 3 words are one caption each
            marks = sorted(rng.choices(range(total + 1), k=2)); k = rng.randint(1, 3); ends.append([rc.new_time(v, keep) for v in marks])
            words += [{"phrase": 0, "text": f"w{g}" + "." * (i == k - 1), "start": marks[0] if i == 0 else 0, "end": marks[1] if i == k - 1 else 0} for i in range(k)]
        lines.append(f"c {round(.3 * fps)} {size} {flat(ends)}"); real.append(flat((a, b) for a, b, _ in rc.captions(words, keep, fps)))
    r = sh(Path.home()/".elan/bin/lean", "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
    model = [x.strip() for x in r.stdout.splitlines() if "axioms" not in x]
    assert len(model) == len(real) and min(seen.values()) > 300, seen
    for i, a, b in zip(lines, model, real): assert a == b.strip(), (i, a, b)
    print(f"PASS Lean steps - {len(lines)} answers agree: {seen['kept']} timelines read, {seen['refused']} refused, phrases and captions")

def test_choose():
    """Takes picked in any order from made-up kits. The answer is a list of clip frames, counted one at a time here."""
    lines, real, tried, flagged = [], [], 0, 0
    for n in range(400):
        fps, total = rng.choice(rc.RATES), rng.randint(300, 900)
        marks = sorted(rng.sample(range(0, total + 1, 5), 2 * rng.randint(2, 7))); keep = list(zip(marks[::2], marks[1::2]))
        spans, words = rc.phrases(keep, fps), []
        for p, (a, b) in enumerate(spans):                                     # a word at most every 5 frames
            at = sorted(rng.sample(range(a, b, 5), rng.randint(1, len(range(a, b, 5)))))
            words += [{"text": f"w{p}x{i}" + "." * (rng.random() < .15), "start": s, "end": min(b, s + rng.randint(0, 5)), "p": 1.0, "phrase": p} for i, s in enumerate(at)]
        bounds = sorted(rng.sample(range(len(words) + 1), min(len(words) + 1, rng.randint(2, 6))))
        loud = [rng.randint(-60, -5) for _ in range(total)]
        takes = {f"{i + 1}a": (x, y - 1) for i, (x, y) in enumerate(zip(bounds, bounds[1:]))}
        folder = tmp/f"k{n}"; folder.mkdir()
        (folder/"takes.json").write_text(json.dumps({"fps": str(fps), "total": total, "keep": keep, "words": words, "takes": takes, "loud": loud}))
        clip = '<asset-clip name="x" ref="r2" offset="%ss" start="%ss" duration="%ss"/>'; at, rows = 0, []
        for a, b in keep: rows.append(clip % (F(at) / fps, F(a) / fps, F(b - a) / fps)); at += b - a
        (folder/"cut.fcpxml").write_text("<fcpxml><sequence><spine>" + "".join(rows) + "</spine></sequence></fcpxml>")
        names = rng.sample(list(takes), rng.randint(1, len(takes)))
        kept = {f for a, b in keep for f in range(a, b)}; want, parts, okay = [], [], True
        for name in names:
            x, y = takes[name]; inside = lambda w, v: 0 <= w < len(words) and words[w]["phrase"] == words[v]["phrase"]
            def quiet(i):                                                      # walk outwards from halfway, keep the quietest seen
                p, q = words[i], words[i + 1]; half = (p["end"] + q["start"]) // 2; best = None
                for d in range(int(fps / 4) + 1):
                    for f in (half - d, half + d):
                        if (p["start"] + p["end"]) // 2 <= f <= (q["start"] + q["end"]) // 2 and f < total and (best is None or loud[f] < loud[best]): best = f
                return best
            lo = quiet(x - 1) if inside(x - 1, x) else spans[words[x]["phrase"]][0]
            hi = quiet(y) if inside(y + 1, y) else spans[words[y]["phrase"]][1]
            frames = [f for f in range(lo, hi) if f in kept]; okay &= bool(frames); parts.append((x, y, frames, len(want))); want += frames
            lines.append(f"w {lo} {hi} " + " ".join(f"{a} {b}" for a, b in keep)); real.append(" ".join(f"{a} {b}" for a, b in rc.within(lo, hi, keep)))
        held = {p: digest(p) for p in folder.iterdir()}
        try:
            with contextlib.redirect_stdout(io.StringIO()) as told: rc.choose(folder, names)
        except SystemExit as e: assert not okay or "More captions" in str(e), e; assert held == {p: digest(p) for p in folder.iterdir()}; continue
        tried += 1; assert okay and all(digest(p) == h for p, h in held.items())
        ears = set()                                                           # cuts inside a breath, unless the next frame of the clip follows anyway
        for i, (x, y, frames, _) in enumerate(parts):
            within_breath = lambda v, w: 0 <= v and w < len(words) and words[v]["phrase"] == words[w]["phrase"]
            if within_breath(x - 1, x) and not (i and parts[i - 1][2][-1] + 1 == frames[0]): ears.add(f"start of {names[i]}")
            if within_breath(y, y + 1) and not (i + 1 < len(parts) and parts[i + 1][2][0] == frames[-1] + 1): ears.add(f"end of {names[i]}")
        warned = [l.split("the ")[1].split(" is cut")[0] for l in told.getvalue().splitlines() if l.startswith("CHECK BY EAR")]
        assert set(warned) == ears and len(warned) == len(ears), (warned, ears); flagged += len(ears)
        num = lambda c, k: F(c.get(k)[:-1]) * fps
        shown = []
        for c in ET.parse(folder/"chosen-1.fcpxml").getroot().iter("asset-clip"):
            assert num(c, "offset") == len(shown) and num(c, "duration") > 0
            shown += range(int(num(c, "start")), int(num(c, "start") + num(c, "duration")))
        assert shown == want and len(set(want)) == len(want), names            # right frames, right order, none twice
        said = [w["text"] for x, y, *_ in parts for w in words[x:y + 1]]
        text = (folder/"chosen-1.srt").read_text(); got = check_captions(text, said, F(len(want)) / fps, alone=set(range(len(said))))
        joined = [rc.captions(words[x:y + 1], rc.within(min(f), max(f) + 1, keep), fps) for x, y, f, _ in parts]
        count = 0                                                              # a caption is up on the frame its first word starts
        for (x, y, frames, base) in parts:
            for w in range(x, y + 1):
                hit = next((t for t, line in got[count:count + 1] if line.split()[0] == words[w]["text"]), None)
                if hit is None: continue
                count += 1; place = base + sum(f < words[w]["start"] for f in frames)
                assert -.05 <= hit * fps - place <= 3 + .05 or place >= base + len(frames) - 12, (hit * fps, place)
        assert count == len(got)
        flatj = []
        for (x, y, frames, _), caps in zip(parts, joined):                     # the same captions through the proven joining step
            firsts, i = [], x
            for _, _, line in caps:
                size = len(line.split()); firsts += [sum(f < words[i]["start"] for f in frames), sum(f < words[i + size - 1]["end"] for f in frames)]; i += size
            flatj += [len(frames), len(firsts), *firsts]
        lines.append(f"j {round(.3 * fps)} " + " ".join(map(str, flatj)))
        real.append(" ".join(f"{a + base} {b + base}" for (_, _, _, base), caps in zip(parts, joined) for a, b, _ in caps))
        assert [(round(a * 1000 / fps), t) for (_, _, _, base), caps in zip(parts, joined) for a, b, t in [(a + base, b, t) for a, b, t in caps]] == [(round(t * 1000), l) for t, l in got]
    r = sh(Path.home()/".elan/bin/lean", "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
    model = [x.strip() for x in r.stdout.splitlines() if "axioms" not in x]
    assert len(model) == len(real) and tried > 300, (len(model), len(real), tried)
    for i, a, b in zip(lines, model, real): assert a == b, (i, a, b)
    with contextlib.redirect_stdout(io.StringIO()): rc.choose(folder, names[:1])                # again: a new number, the first one kept
    assert (folder/"chosen-2.srt").exists() or (folder/"chosen-1.srt").exists()
    for bad in (["9z"], ["1a", "1a"]):
        r = sh(TOOL, folder, "--use", *bad); assert r.returncode and "Traceback" not in r.stderr, r.stderr
    r = sh(TOOL, tmp, "--use", "1a"); assert r.returncode and "no takes.json" in r.stderr
    assert [rc.label(0, 0), rc.label(1, 25), rc.label(2, 26), rc.label(0, 701), rc.label(0, 702)] == ["1a", "2z", "3aa", "1zz", "1aaa"]
    for late in range(-6, 7):                                                  # a 3 frame gap between two words, with word times up to 6 frames out
        real_gap = {50, 51, 52}; level = [-45 if f in real_gap else -14 for f in range(100)]
        w = [{"start": 35 + late, "end": 50 + late}, {"start": 53 + late, "end": 68 + late}]
        assert rc.join(*w, level, F(30)) in real_gap, late
    print(f"PASS chosen takes - {tried} random choices: exact frames, order and caption times by counting, {len(lines)} answers match Lean, {flagged} cuts inside a breath all named, bad choices refused")

def test_cuts():
    """Tone at 1-2, 4-5.5, 7-8, 10-10.5, 11-12 s of 14 s. auto-editor keeps 0.2 s each side, so by hand:
    0.8-2.2, 3.8-5.7, 6.8-8.2, 9.8-12.2. The 0.5 s silence at 10.5 leaves only 0.1 s to cut, under the 0.2 s minimum."""
    want = [(F(8, 10), F(22, 10)), (F(38, 10), F(57, 10)), (F(68, 10), F(82, 10)), (F(98, 10), F(122, 10))]
    on = "between(t,1,2)+between(t,4,5.5)+between(t,7,8)+between(t,10,10.5)+between(t,11,12)"
    for name, rate, extra in (("steady 30.MOV", F(30), []), ("vfr 30.mov", F(30), ["-fps_mode", "vfr"]), ("ntsc.mp4", F(30000, 1001), []), ("sixty.mov", F(60), [])):
        clip, out = tmp/name, tmp/("cut " + name)
        drop = "select='not(eq(mod(n,7),3))'," if "vfr" in name else ""          # a phone's uneven frames
        ff("-f", "lavfi", "-i", f"color=black:s=180x320:r={rate}:d=14,drawbox=c=white:t=fill:enable='{on}',{drop}null",
           "-f", "lavfi", "-i", f"aevalsrc='0.5*sin(880*PI*t)*({on})':s=48000:d=14", *extra, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", clip)
        before = digest(clip)
        r = sh(TOOL, clip, "--out", out); assert r.returncode == 0, r.stderr
        assert digest(clip) == before
        got = sections(out, rate); slack = rate / 30                              # one frame at 30 fps
        assert len(got) == 4 and all(abs(a - x * rate) <= slack and abs(b - y * rate) <= slack for (a, b, _), (x, y) in zip(got, want)), (name, got)
        assert [o for *_, o in got] == [sum(b - a for a, b, _ in got[:i]) for i in range(4)]
        kept = sum(b - a for a, b, _ in got); hand = sum(y - x for x, y in want)   # 7.1 s kept, 6.9 s removed
        assert hand == F(71, 10) and abs(kept - hand * rate) <= 8 * slack
        copy = out/(clip.stem + ".mp4")
        light = sh("ffmpeg", "-v", "error", "-i", copy, "-vf", "scale=1:1,format=gray", "-f", "rawvideo", "-", text=False).stdout
        assert abs(len(light) - 14 * rate) <= slack, len(light)
        for s, e in ((1, 2), (4, F(11, 2)), (7, 8)):                              # picture in the copy still matches the sound
            lit = [f for f in range(len(light)) if light[f] > 128 and (s - F(1, 2)) * rate < f < (e + F(1, 2)) * rate]
            assert abs(lit[0] - s * rate) <= slack and abs(lit[-1] + 1 - e * rate) <= slack + 1, (name, s, lit[0], lit[-1])
        text = (out/"next.md").read_text()
        assert ("timeline to match" in text) == (rate != 30) and text.startswith("# Next steps")
    print("PASS cuts - 4 clips (steady, uneven frames, 29.97, 60 fps) within a frame of the hand answer, picture in step, sources unchanged")

def planted():
    """Takes hidden in filler, at places chosen here."""
    for _ in range(300):
        vocab = [f"{a}{b}{c}" for a in "bdfgk" for b in "aeiou" for c in "lmnrst"]; rng.shuffle(vocab)
        lines = [[vocab.pop() for _ in range(rng.randint(5, 10))] for _ in range(4)]
        said, want = [], []
        for _ in range(rng.randint(1, 9)):
            said += ["zz" + str(rng.random()) for _ in range(rng.randint(0, 4))]
            n = rng.randrange(4); size = rng.choice([len(lines[n]), len(lines[n]), rng.randint(3, len(lines[n]))])
            want.append((n, len(said), len(said) + size - 1, size)); said += lines[n][:size]
        assert rc.align(said, lines) == want, (said, lines)
    print("PASS takes - 300 hidden scripts: every full take, retake and false start found, no filler taken")

def random_captions():
    for _ in range(1000):
        total = rng.randint(200, 900); marks = sorted(rng.sample(range(total + 1), 2 * rng.randint(1, 6)))
        if sum(marks[1::2]) - sum(marks[::2]) < 40: continue
        keep = list(zip(marks[::2], marks[1::2])); fps = rng.choice(rc.RATES)
        at = sorted(rng.randint(0, total) for _ in range(rng.randint(1, 40))); phrase, words = 0, []
        for i, s in enumerate(at):
            phrase += rng.random() < .15
            words.append({"text": f"w{i}" + rng.choice(["", "", "", "."]), "start": s, "end": min(total, s + rng.randint(0, 20)), "phrase": phrase, "p": 1})
        if len(words) > 40: continue
        check_captions(rc.srt(rc.captions(words, keep, fps), fps), [w["text"] for w in words], sum(b - a for a, b in keep) / fps,
                       alone={i for i, w in enumerate(words) if (i == 0 or words[i-1]["text"].endswith(".") or words[i-1]["phrase"] != w["phrase"])
                              and (i == len(words) - 1 or w["text"].endswith(".") or words[i+1]["phrase"] != w["phrase"])})
    print("PASS captions - 1000 random cuts: in order, no overlap, inside the cut, 2 to 3 words, none lost")

def check_captions(text, words, length, alone=()):
    ms = lambda s: sum(int(x) * k for x, k in zip(re.split("[:,]", s), (3600000, 60000, 1000, 1)))
    blocks = [b.split("\n") for b in text.strip().split("\n\n")]; last, n = 0, 0
    for i, (number, times, line) in enumerate(blocks, 1):
        a, b = map(ms, times.split(" --> ")); size = len(line.split())
        assert int(number) == i and last <= a < b <= length * 1000 + 1, (times, last, float(length))
        assert 2 <= size <= 3 or (size == 1 and n in alone), line
        last = b; n += size
    assert " ".join(b[2] for b in blocks).split() == words
    return [(ms(b[1][:12]) / 1000, b[2]) for b in blocks]

def test_plain():
    for a, b in (("Twenty dollars", "$20.00"), ("it's 5%", "It’s five percent."), ("$1,500", "1500 dollars"), ("one-off", "1 off")): assert rc.plain(a) == rc.plain(b), (a, b)

def test_word_times():
    """By hand, in hundredths: speech starts at 30. Marks 50; 100-120; 200: words 30-60, 70-130, 170-210. Then a word right after, marked 205:
    it starts at 205, as 210 is past its own mark, and the word before gives way to it."""
    assert rc.word_times([(50, 50), (100, 120), (200, 200)]) == [[30, 60], [70, 130], [170, 210]]
    assert rc.word_times([(200, 200), (205, 205)]) == [[170, 205], [205, 215]]
    lines, real = [], []
    for n in range(3000):
        at, marks = 20, []
        for _ in range(rng.randint(0, 12)):
            first = at + rng.choice([0, 1, 5, 9, 10, 11, 29, 30, 31, 40, 41, 90]); at = first + rng.choice([0, 0, 3, 25]); marks.append((first, at))
        if n % 2: marks = [tuple(rng.choice([v, v, -1, rng.randint(-1, 400)]) for v in m) for m in marks]      # marks lost or out of order
        out = rc.word_times(marks); lines.append("d " + " ".join(str(v) for m in marks for v in m)); real.append(" ".join(str(v) for w in out for v in w))
        flat = [v for w in out for v in w]; assert flat == sorted(flat) and len(out) == len(marks), (marks, out)
        if n % 2 == 0: assert all(0 <= m[0] - w[0] <= 30 for m, w in zip(marks, out)), (marks, out)
    r = sh(Path.home()/".elan/bin/lean", "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
    model = [x.strip() for x in r.stdout.splitlines() if "axioms" not in x]; assert model == real
    # whisper's own shape: " Hel" marked 0.5 s, "lo" 0.6, "." 2.0 (ignored), then " you" 1.2. 0.3 s of lead comes off, so at 30 fps from frame 90:
    token = lambda text, mark, p: {"text": text, "t_dtw": mark, "p": p}
    data = {"transcription": [{"text": " Hello. you", "tokens": [token("[_BEG_]", -1, 1), token(" Hel", 50, .9), token("lo", 60, .4), token(".", 200, .1), token(" you", 120, .8)]},
                              {"text": " [music]", "tokens": [token(" [music]", 300, .9)]}]}
    assert [(w["text"], w["start"], w["end"], w["p"]) for w in rc.read_words(data, 0, 90, 110, F(30))] == [("Hello.", 90, 102, .4), ("you", 108, 110, .8)]
    print("PASS word times - hand answers, and 3000 random sets of marks: in order, none overlapping, within 0.3 s of the mark, same as Lean")

def test_differences():
    """Words changed, dropped and added at places chosen here."""
    say = lambda text, phrase=0: [{"text": t, "phrase": phrase} for t in text.split()]
    for a, b, want in (("the code base is $20.", "The codebase is twenty dollars", []), ("Kate Botley said", "Kate Bottley said", [(1, 1, "Bottley")]), ("we go now", "we now", [(1, 1, "")]),
                       ("we now", "we all go now", [(0, 0, "all go")]), ("now", "right now", [(0, 0, "right")]), ("a b c d", "", [(0, 3, "")]), ("", "some words", [])):
        assert rc.differences(say(a), say(b)) == want, (a, b, rc.differences(say(a), say(b)))
    vocab = [f"{a}{b}{c}" for a in "bdfgk" for b in "aeiou" for c in "lmnrst"]; total = 0
    for _ in range(1000):
        first, second, want = [], [], []
        for phrase in range(rng.randint(1, 3)):
            words = rng.sample(vocab, rng.randint(1, 20)); k = 0
            while k < len(words):
                first.append({"text": words[k], "phrase": phrase}); at = len(first) - 1; what = rng.choice("====xdi") if k % 2 else "="      # a word both hear between any two changes
                heard = {"=": [words[k]], "x": ["zz"], "d": [], "i": [words[k], "zz", "yy"]}[what]; second += [{"text": t, "phrase": phrase} for t in heard]
                if what != "=": want.append((at, at, " ".join(heard[what == "i":])))
                k += 1
        assert rc.differences(first, second) == want, (first, second); total += len(want)
    for _ in range(2000):                                                      # any two transcripts: a word not listed was heard by both, in the same order
        a, b = (say(" ".join(rng.choices(["pa", "ko", "mi"], k=rng.randint(0, 9)))) for _ in range(2)); found = rc.differences(a, b)
        rest = iter([w["text"] for w in b]); listed = {k for i, j, _ in found for k in range(i, j + 1)}
        if "".join(w["text"] for w in a) != "".join(w["text"] for w in b): assert found or not a
        assert all(w["text"] in rest for k, w in enumerate(a) if k not in listed), (a, b, found)
        assert all(i <= j < x for (i, j, _), (x, *_) in zip(found, found[1:])) or any(o for *_, o in found), found
    lines = rc.to_check(say("Kay met Kay."), [(0, 0, "Kate"), (1, 1, ""), (2, 2, "Kate,")], lambda w: "t" + w["text"])
    assert lines == ["Kay   (second model: Kate) at tKay, tKay.", "met   (second model: nothing) at tmet"], lines
    print(f"PASS second listener - {total} planted changes all found and nothing else, joined words and $20 not counted as different")

def test_speech():
    """Spoken by the Mac's own voice, over faint hiss, with known silences between."""
    script = ["I built a robot that waters my plants.", "The first version flooded my kitchen.", "It cost me twenty dollars and one weekend.", "Follow for part two."]
    said = [script[0], "I built a robot that", script[0], script[1], script[2], "It cost me thirty dollars and one weekend."]
    owner = [0, 0, 0, 1, 2, 2]; gap = 1.5; at, spans, parts = gap, [], []
    for i, s in enumerate(said):
        sh("/usr/bin/say", "-v", "Samantha", "-o", tmp/f"{i}.aiff", s); ff("-i", tmp/f"{i}.aiff", "-ar", "48000", "-ac", "1", tmp/f"{i}.wav")
        size = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", tmp/f"{i}.wav").stdout)
        spans.append((at, at + size)); at += size + gap; parts += ["-i", tmp/f"{i}.wav"]
    delays = ";".join(f"[{i}]adelay={round(a * 1000)}:all=1[a{i}]" for i, (a, _) in enumerate(spans))
    clip = tmp/"src"/"IMG 7 & 'take'.MOV"; clip.parent.mkdir()
    ff(*parts, "-f", "lavfi", "-i", f"anoisesrc=a=0.002:seed=7:r=48000:d={at}", "-f", "lavfi", "-i", f"testsrc=s=480x270:r=30:d={at}",
       "-filter_complex", f"{delays};{''.join(f'[a{i}]' for i in range(6))}[6]amix=inputs=7:normalize=0:duration=longest[a]", "-map", "7:v", "-map", "[a]",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", at, clip)
    (tmp/"script.txt").write_text("# Heading\n\n" + "\n".join(script)); before = digest(clip); out = tmp/"kit"
    r = sh(TOOL, clip, "--script", tmp/"script.txt", "--out", out); assert r.returncode == 0, r.stderr
    assert digest(clip) == before and list(clip.parent.iterdir()) == [clip]
    assert sorted(p.name for p in out.iterdir()) == sorted(["IMG 7 & 'take'.mp4", "captions.srt", "cut.fcpxml", "takes.json", "takes.md", "transcript.tsv", "next.md"])
    rows = [x.split("\t") for x in (out/"transcript.tsv").read_text().splitlines()[1:]]
    flat = lambda text: " ".join(rc.plain(text))
    kit = json.loads((out/"takes.json").read_text()); listed = {k for i, j, _ in kit["checks"] for k in range(i, j + 1)}
    truth = [{"text": t, "phrase": 0} for t in " ".join(said).split()]             # every word I had it say, false start included. Any it got wrong must be on the list to check
    wrong = rc.differences([{**w, "phrase": 0} for w in kit["words"]], truth); assert len(wrong) <= 1 and all(k in listed for i, j, _ in wrong for k in range(i, j + 1)), (wrong, kit["checks"])
    for i, _, right in wrong: rows[i][5] = right
    def where(t): return next((i for i, (a, b) in enumerate(spans) if a - .25 <= t <= b + .25), None)
    heard = [" ".join(x[5] for x in rows if where(float(x[0])) == i) for i in range(6)]
    assert [flat(h) for h in heard] == [flat(s) for s in said], heard              # and inside the right recording
    keep = sections(out, 30); length = sum(b - a for a, b, _ in keep)
    caps = check_captions((out/"captions.srt").read_text(), [w["text"] for w in kit["words"]], F(length, 30))
    for a, b in spans:                                                            # first caption of each take is up as its sound starts
        s = next(o + a * 30 - x for x, y, o in keep if x <= a * 30 + 8 and a * 30 <= y) / 30
        assert min(abs(c - s) for c, _ in caps) <= .35, (a, s, caps)
    part = (out/"takes.md").read_text().split("## ")[1:]
    assert [p.count("\n- ") for p in part] == [3, 1, 2, 1] and "NO TAKE" in part[3], part
    first = [x for x in part[0].splitlines() if x.startswith("- ")]
    assert [x[2:5] for x in first] == ["1a ", "1b ", "1c "]
    r = sh(TOOL, out, "--use", "2a", "1a", "3a"); assert r.returncode == 0, r.stderr     # line 2 moved to the front
    mine = [next(i for i, (a, b) in enumerate(spans) if a * 30 <= (x + y) / 2 <= b * 30) for x, y, _ in [(round(F(c.get("start")[:-1]) * 30), round((F(c.get("start")[:-1]) + F(c.get("duration")[:-1])) * 30), 0) for c in ET.parse(out/"chosen-1.fcpxml").getroot().iter("asset-clip")]]
    assert mine == [3, 2, 4], mine                                                    # the clean retake of line 1, no false start
    assert flat(" ".join(b.split("\n")[2] for b in (out/"chosen-1.srt").read_text().strip().split("\n\n"))) == flat(" ".join(said[i] for i in mine))
    assert "SUGGESTED" in first[0] and "SUGGESTED" in first[1] and "SUGGESTED" not in first[2] and "missed 3" in first[2], first
    assert "word for word" in part[2].splitlines()[1] and "thirty" not in part[2].splitlines()[1], part[2]
    todo = (out/"next.md").read_text(); assert "ear for line 1, 3." in todo and "No take found for line 4" in todo, todo
    assert "wo speech models heard the same words" in todo or "A second speech model heard something else" in todo, todo
    kit["checks"] = [[k, k, "zebra"] for k in range(len(kit["words"]))]; (out/"takes.json").write_text(json.dumps(kit))
    r = sh(TOOL, out, "--use", "2a"); told = [x for x in r.stdout.splitlines() if x.startswith("CHECK THE WORDS")]       # only the chosen take's words, at their new times
    assert flat(" ".join(x.split(": ", 1)[1].split("   (")[0] for x in told)) == flat(script[1]) and all("zebra" in x for x in told), told
    when = [float(x.rsplit(":", 1)[1]) for x in told]; long = float(re.search(r"([\d.]+) s\.", r.stdout)[1])
    assert when == sorted(when) and when[0] < .5 and long / 2 < when[-1] < long, (told, long)
    del kit["checks"]; (out/"takes.json").write_text(json.dumps(kit)); assert sh(TOOL, out, "--use", "2a").returncode == 0       # a kit made before the second listener
    held = {p: digest(p) for p in out.iterdir()}
    r = sh(TOOL, clip, "--out", out); assert r.returncode and "already exists" in r.stderr and held == {p: digest(p) for p in out.iterdir()}
    soft = tmp/"soft.mov"; ff("-i", clip, "-af", "volume=-30dB", "-c:v", "copy", "-c:a", "aac", soft)   # same speech, very quiet
    r = sh(TOOL, soft, "--out", tmp/"soft"); assert r.returncode == 0 and "recording is quiet" in r.stdout, r.stderr
    near = sections(tmp/"soft", 30); assert len(near) == len(keep) and all(abs(a - x) <= 3 and abs(b - y) <= 3 for (a, b, _), (x, y, _) in zip(near, keep)), (near, keep)
    print("PASS speech - 6 recordings, all words kept in the right place, takes ranked as expected, source unchanged, no overwrite")

def test_full():
    """Sound from first to last frame, HDR picture: one section, all 90 frames, nothing removed."""
    clip = tmp/"full.mov"
    ff("-f", "lavfi", "-i", "testsrc=s=180x320:r=30:d=3", "-f", "lavfi", "-i", "aevalsrc='0.5*sin(880*PI*t)':d=3.2", "-vf", "setparams=color_trc=arib-std-b67",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", clip)
    r = sh(TOOL, clip, "--out", tmp/"full"); assert r.returncode == 0, r.stderr
    assert sections(tmp/"full", 30) == [(0, 90, 0)] and "0 silences removed" in r.stdout and "HDR" in r.stdout, r.stdout
    print("PASS full clip - sound to the last frame, nothing removed, HDR flagged")

def test_failures():
    clip = tmp/"quiet.mov"; ff("-f", "lavfi", "-i", "testsrc=s=64x64:r=30:d=2", "-f", "lavfi", "-i", "anullsrc", "-t", "2", "-c:v", "libx264", "-c:a", "aac", clip)
    mute = tmp/"mute.mov"; ff("-i", clip, "-an", "-c", "copy", mute); (tmp/"a.txt").write_text("x")
    for bad in (clip, mute, tmp/"a.txt", tmp/"none.mov"):
        r = sh(TOOL, bad, "--out", tmp/"no"); assert r.returncode and "Traceback" not in r.stderr and not (tmp/"no").exists(), (bad, r.stderr)
    r = sh(sys.executable, TOOL, clip, "--out", tmp/"no", env={"PATH": "/nowhere", "HOME": str(tmp)})     # nothing installed
    assert r.returncode and r.stderr.startswith("Missing: ffmpeg, ffprobe, auto-editor, whisper-cli, the whisper model at ") and not (tmp/"no").exists(), r.stderr
    r = sh(TOOL, tmp, "--use", "1a", "--names", "Ada"); assert r.returncode and "--use needs" in r.stderr, r.stderr
    print("PASS failures - silent, no sound, wrong type, missing file, missing tools: clear message, nothing left behind")

if __name__ == "__main__":
    test_map(); test_steps_match_lean(); test_choose(); test_cuts(); planted(); random_captions(); test_plain(); test_word_times(); test_differences(); test_speech(); test_full(); test_failures()
