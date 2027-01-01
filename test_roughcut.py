#!/usr/bin/env python3
"""Rough-cut kit checked against answers worked out by hand. Run: python3 test_roughcut.py"""
import atexit, contextlib, hashlib, io, json, importlib.util, math, os, random, re, shutil, subprocess, sys, tempfile, tracemalloc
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

LEAN = next((x for x in (os.environ.get("LEAN"), Path.home()/".elan/bin/lean", shutil.which("lean")) if x and Path(x).is_file()), None)

def absent(what, found={}):
    """Why a test cannot run on this computer, or nothing."""
    if what == "lean": return "" if LEAN else "no Lean 4 in ~/.elan/bin, on PATH or in $LEAN"
    if what == "say": return "" if Path("/usr/bin/say").exists() else "no /usr/bin/say, the Mac's voice"
    if what == "ffmpeg": return "" if shutil.which("ffmpeg") and shutil.which("ffprobe") else "no ffmpeg"
    if "kit" not in found:                                # everything a new kit needs, as the tool itself asks for it
        lost = [t for t in ("ffmpeg", "ffprobe", "auto-editor", "whisper-cli") if not shutil.which(t)] + [m.name for m in (rc.MODEL, rc.SECOND) if not m.is_file()]
        if not lost and subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc", "-t", "0.1", "-c:a", "aac_at", str(tmp/"probe.m4a")], capture_output=True).returncode:
            lost = ["Apple's audio encoder aac_at in ffmpeg (Mac only)"]
        found["kit"] = "no " + ", ".join(lost) if lost else ""
    return found["kit"]

def needs(*what):
    """The test is skipped, with a line saying why, where something it needs is not installed."""
    def wrap(test):
        def run():
            lack = [why for w in what if (why := absent(w))]
            if lack: print(f"SKIP {test.__name__} - {'; '.join(lack)}"); return
            return test()
        run.__name__, run.__doc__ = test.__name__, test.__doc__; return run
    return wrap

def sh(*a, text=True, **k):
    """No command here should take long. One that hangs fails with its name and what it had printed, instead of holding the run."""
    try: return subprocess.run([str(x) for x in a], capture_output=True, text=text, **{"timeout": 900, **k})
    except subprocess.TimeoutExpired as e:
        said = e.stderr or e.stdout or ""; said = said if isinstance(said, str) else said.decode(errors="replace")
        raise AssertionError(f"still running after {e.timeout} s: {' '.join(str(x) for x in a)}\n{said[-2000:]}")
def ff(*a): r = sh("ffmpeg", "-v", "error", "-y", *a); assert r.returncode == 0, r.stderr
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def sections(folder, fps):
    """Read the timeline here, not with the tool's own reader."""
    n = lambda c, k: round(F(c.get(k, "0s")[:-1]) * fps)
    return [(n(c, "start"), n(c, "start") + n(c, "duration"), n(c, "offset")) for c in ET.parse(folder/"cut.fcpxml").getroot().iter("asset-clip")]

@needs("lean")
def test_map():
    lean = LEAN; proof = HERE/"proofs/RoughCut.lean"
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
    assert len(axioms) == 15 and all("does not depend on any axioms" in x or set(re.search(r"\[(.*)\]", x)[1].split(", ")) <= {"propext", "Classical.choice", "Quot.sound"} for x in axioms), axioms
    assert len(answers) == len(cases)
    for (total, x, keep), line in zip(cases, answers):
        cut = rc.gaps(keep, total)
        assert [rc.new_time(x, keep), *(v for g in cut for v in g)] == list(map(int, line.split())), (total, x, keep)
        inside = [any(a <= f < b for a, b in keep) for f in range(total)]        # third way: count frames one by one
        assert rc.new_time(x, keep) == sum(inside[:x]) and sum(b - a for a, b in cut) == total - sum(inside)
    print("\n".join(axioms)); print("PASS time map - 3000 random cuts: Python, the Lean model and a frame-by-frame count agree")

@needs("lean")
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
    r = sh(LEAN, "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
    model = [x.strip() for x in r.stdout.splitlines() if "axioms" not in x]
    assert len(model) == len(real) and min(seen.values()) > 300, seen
    for i, a, b in zip(lines, model, real): assert a == b.strip(), (i, a, b)
    print(f"PASS Lean steps - {len(lines)} answers agree: {seen['kept']} timelines read, {seen['refused']} refused, phrases and captions")

@needs("lean")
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
    r = sh(LEAN, "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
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

@needs("kit")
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

def test_split():
    """Every way to cut a sentence into 1, 2 or 3 word captions, listed here by recursion. By hand: words at 0, 0, 1, 9 and 12, the next
    sentence at 30. 2 then 3 words gives 1 and 29 frames. 3 then 2 gives 9 and 21, so that one."""
    assert rc.split([0, 0, 1, 9, 12, 30]) == [(0, 3), (3, 5)] and rc.split([5, 9]) == [(0, 1)] and rc.split([5]) == []
    def ways(n): return [[]] if n == 0 else [[k] + r for k in (1, 2, 3) if k <= n for r in ways(n - k)]
    for _ in range(3000):
        n = rng.randint(1, 12); at = sorted(rng.choices(range(rng.choice([8, 60, 300])), k=n + 1)); got = rc.split(at)
        def shortest(sizes):
            ends = [sum(sizes[:i]) for i in range(len(sizes) + 1)]; return min(at[b] - at[a] for a, b in zip(ends, ends[1:]))
        fair = [w for w in ways(n) if 1 not in w or n == 1]; few = min(map(len, fair)); sizes = [b - a for a, b in got]
        assert sizes in fair and len(sizes) == few and [i for a, b in got for i in range(a, b)] == list(range(n)), (at, got)
        assert shortest(sizes) == max(shortest(w) for w in fair if len(w) == few), (at, got)
    print("PASS caption split - 3,000 random sentences: no other way to split keeps the shortest caption up longer")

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

@needs("lean")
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
    r = sh(LEAN, "--run", HERE/"proofs/RoughCut.lean", input="\n".join(lines)); assert r.returncode == 0, r.stdout + r.stderr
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

@needs("say", "kit")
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

@needs("kit")
def test_full():
    """Sound from first to last frame, HDR picture: one section, all 90 frames, nothing removed."""
    clip = tmp/"full.mov"
    ff("-f", "lavfi", "-i", "testsrc=s=180x320:r=30:d=3", "-f", "lavfi", "-i", "aevalsrc='0.5*sin(880*PI*t)':d=3.2", "-vf", "setparams=color_trc=arib-std-b67",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", clip)
    r = sh(TOOL, clip, "--out", tmp/"full"); assert r.returncode == 0, r.stderr
    assert sections(tmp/"full", 30) == [(0, 90, 0)] and "0 silences removed" in r.stdout and "HDR" in r.stdout, r.stdout
    print("PASS full clip - sound to the last frame, nothing removed, HDR flagged")

@needs("ffmpeg")
def test_failures():
    clip = tmp/"quiet.mov"; ff("-f", "lavfi", "-i", "testsrc=s=64x64:r=30:d=2", "-f", "lavfi", "-i", "anullsrc", "-t", "2", "-c:v", "libx264", "-c:a", "aac", clip)
    mute = tmp/"mute.mov"; ff("-i", clip, "-an", "-c", "copy", mute); (tmp/"a.txt").write_text("x")
    for bad in (clip, mute, tmp/"a.txt", tmp/"none.mov"):
        r = sh(TOOL, bad, "--out", tmp/"no"); assert r.returncode and "Traceback" not in r.stderr and not (tmp/"no").exists(), (bad, r.stderr)
    r = sh(sys.executable, TOOL, clip, "--out", tmp/"no", env={"PATH": "/nowhere", "HOME": str(tmp)})     # nothing installed
    assert r.returncode and r.stderr.startswith("Missing: ffmpeg, ffprobe, auto-editor, whisper-cli, the whisper model at ") and not (tmp/"no").exists(), r.stderr
    r = sh(TOOL, tmp, "--use", "1a", "--names", "Ada"); assert r.returncode and "--use needs" in r.stderr, r.stderr
    print("PASS failures - silent, no sound, wrong type, missing file, missing tools: clear message, nothing left behind")

# --- correction pass ---
def kit_of(phrases_, heard, fps=30):
    """A kit by hand: each word lasts 10 frames, each phrase starts 30 frames after the last one's end."""
    words, spans, at = [], [], 0
    for n, text in enumerate(phrases_):
        a = at
        for t in text.split(): words.append({"text": t, "start": at, "end": at + 10, "p": 1.0, "phrase": n}); at += 10
        at = max(at, a + 20); spans.append([a, at]); at += 30
    return {"fps": str(fps), "spans": spans, "words": words, "heard": [{"tag": t, "text": x, "from": spans[n][0], "to": spans[n][1], "phrases": [n, n]} for n, t, x in heard]}

def test_numbers():
    """Every pair worked out by hand: what was said, and the digits it means."""
    for said, means in (("144p", "144 p"), ("a hundred and 40 4 p", "144 p"), ("one forty four p", "144 p"), ("two thousand fifteen", "2015"), ("twenty fifteen", "2015"), ("a hundred thousand people", "100000 people"),
                        ("3 million 200 thousand", "3200000"), ("fifteen hundred dollars", "1500 dollars"), ("$1,500", "1500 dollars"), ("a thousand and one", "1001"), ("a dog", "a dog"), ("a dog and 2 cats", "a dog and 2 cats"), ("gonna", "going to")):
        assert "".join(rc.spoken(rc.parts(said))) == means.replace(" ", ""), (said, rc.spoken(rc.parts(said)), means)
    for n in range(1000):                                                          # numbers written out by a rule of its own, not the tool's table
        ones = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(); tens = "0 0 twenty thirty forty fifty sixty seventy eighty ninety".split()
        small = lambda m: ones[m] if m < 20 else tens[m // 10] + (" " + ones[m % 10] if m % 10 else "")
        text = small(n) if n < 100 else ones[n // 100] + " hundred" + (" and " + small(n % 100) if n % 100 else "")
        assert rc.spoken(rc.parts(text)) == [str(n)], (text, rc.spoken(rc.parts(text)))
    print("PASS numbers - 13 worked by hand, 0 to 999 in words")

def test_compare():
    """The comparison against a plain search of every alignment, and its differences must rebuild the other reading."""
    from functools import lru_cache
    for _ in range(4000):
        a, b = ([rng.choice("abcd") for _ in range(rng.randrange(7))] for _ in "ab"); loose = rng.choice([(False, False), (True, False), (False, True), (True, True)])
        @lru_cache(None)
        def least(i, j):                                                           # cheapest way to finish from here
            if j == len(b) and (loose[1] or i == len(a)): return 0
            ways = [(a[i] != b[j]) * 4 + least(i + 1, j + 1)] if i < len(a) and j < len(b) else []
            return min(ways + ([3 + least(i + 1, j)] if i < len(a) else []) + ([3 + least(i, j + 1)] if j < len(b) else []))
        best = min(least(i, 0) for i in (range(len(a) + 1) if loose[0] else [0]))
        lo, hi, diff = rc.compare(a, b, loose); out, at, cost = [], lo, 0
        for i, j, k, l in diff:
            assert at <= i <= j <= hi; out += a[at:i]; assert len(out) == k; out += b[k:l]; at = j; n, m = j - i, l - k; cost += min(4 * min(n, m) + 3 * abs(n - m), 3 * (n + m))
        assert out + a[at:hi] == b and cost == best, (a, b, loose, diff, cost, best)
    print("PASS comparison - 4,000 random pairs, as cheap as a full search finds, differences rebuild the other reading")

def test_places():
    words = "so the code base costs 20 bucks and i know".split()
    assert rc.line_up(words, [("A", "So the codebase costs $20 and I know.", 0, 10, False, False)]) == [(5, 7, {"20 bucks": "", "$20": "A"})]
    assert rc.line_up(words, [("A", "so the code base costs twenty bucks and uh i know", 0, 10, False, False)]) == [(8, 8, {"": "", "uh": "A"})]
    assert rc.line_up(words, [("A", "ase costs 20 books and i kn", 3, 10, True, True)]) == [(6, 7, {"bucks": "", "books": "A"})]       # cut words at the edges of a window are not trusted
    got = rc.line_up("oh no".split(), [("A", "oh no no", 0, 2, False, False)]); assert len(got) == 1 and len(rc.apply_fixes("oh no".split(), got, {0: list(got[0][2])[1]})) == 3
    for _ in range(3000):                                                          # one listener: taking its reading at every place gives its words back
        W = ["a", "the", "um", "so", "cat", "don't", "code"]; words, other = ([rng.choice(W) for _ in range(rng.randrange(10))] for _ in "ab")
        places = rc.line_up(words, [("A", " ".join(other), 0, len(words), False, False)]); ends = [(-1, -1)] + [(i, j) for i, j, _ in places]
        assert all(b[0] > a[1] for a, b in zip(ends[1:], ends[2:])), places       # never touching, so no word is answered twice
        full = rc.apply_fixes(words, places, {q: next(t for t, g in p[2].items() if "A" in g) for q, p in enumerate(places)})
        assert [t for t, _ in full] == other, (words, other, places)
    k = {"words": [{"text": t, "phrase": n} for n, p in enumerate(["it is odd", "", "what now"]) for t in p.split()], "heard": [{"tag": "A", "text": "it is so odd what", "phrases": [0, 2], "words": [0, 1], "open": [False, True]}]}
    assert [rc.readings(k, n)[0][1] for n in range(3)] == ["it is so odd", "", "what"]           # by hand: cut where the phrases meet
    for _ in range(5000):                                                          # a window over several phrases: every heard word goes to one phrase, in order
        said = [[rng.choice(W) for _ in range(rng.randrange(5))] for _ in range(4)]; sizes = [len(p) for p in said]; text = [rng.choice(W) for _ in range(rng.randrange(9))]
        k = {"words": [{"text": t, "phrase": n} for n, p in enumerate(said) for t in p], "heard": [{"tag": "A", "text": " ".join(text), "phrases": [0, 3], "words": [rng.randint(0, sizes[0]), rng.randint(0, sizes[3])], "open": [rng.random() < .5, rng.random() < .5]}]}
        got = [rc.readings(k, n)[0] for n in range(4)]; assert " ".join(g[1] for g in got).split() == text, (k, got)
        rc.line_up(said[1], rc.readings(k, 1))
    print("PASS places - 5 worked by hand, 3,000 random pairs, 5,000 windows over several phrases")

@needs("lean")
def test_guard():
    """The real guard against the Lean model of it, and the proof itself."""
    lean = LEAN; proof = HERE/"proofs/Fix.lean"; source = re.sub(r"/-.*?-/", "", proof.read_text(), flags=re.S)
    assert not re.search(r"\b(sorry|axiom|native_decide)\b", source.replace("#print axioms", ""))
    W = ["a", "the", "um", "so", "C7P1", "don't"]; enc = lambda l: "|".join(x or "-" for x in l) if l else "."; lines, real = [], []
    for _ in range(20000):
        words = [rng.choice(W) for _ in range(rng.randrange(9))]; at, places = 0, []; names = [rng.choice(["Stella", "the um"])] if rng.random() < .4 else []
        for _ in range(rng.randrange(4)):
            i = rng.randint(at, len(words)); j = rng.randint(i, min(len(words), i + 3)); own = " ".join(words[i:j]); i = max(0, i - 1) if rng.random() < .06 else i      # sometimes overlapping
            heard = [own] + [" ".join(rng.choice(W) for _ in range(rng.randrange(4))) for _ in range(rng.randrange(3))]; r = rng.random()
            places.append((i, j, heard, None if r < .25 else rng.choice(heard) if r < .85 else rng.choice(names) if names and r < .95 else "zzz")); at = j
        lines.append("\t".join([enc(names), enc(words)] + [x for i, j, h, a in places for x in (str(i), str(j), enc(h), "?" if a is None else a or "-")]))
        try: real.append("ok " + " ".join(f"{t}@{'new' if k is None else k}" for t, k in rc.apply_fixes(words, [(i, j, dict.fromkeys(h, "T")) for i, j, h, _ in places], {q: p[3] for q, p in enumerate(places)}, names)))
        except ValueError: real.append("stop")
    r = subprocess.run([lean, "--run", proof], input="\n".join(lines), capture_output=True, text=True); assert r.returncode == 0, r.stderr
    used = set(re.findall(r"propext|Classical\.choice|Quot\.sound|sorryAx|\w*[Aa]x\w*", " ".join(re.findall(r"depends on axioms: \[(.*?)\]", r.stdout + r.stderr, re.S)))); assert used <= {"propext", "Classical.choice", "Quot.sound"} and (r.stdout + r.stderr).count("axioms") == 5, r.stdout[:900]
    model = [x.strip() for x in r.stdout.split("\n") if x.startswith("ok") or x == "stop"]
    assert model == [x.strip() for x in real] and 1000 < real.count("stop") < 15000
    print("PASS guard - proof has no gaps, 20,000 random cases the same as the Lean model,", real.count("stop"), "of them stopped")

def test_suggested_takes():
    """False starts, worked out by hand. The line has 8 words, so leaving out 2 is a quarter (kept) and 3 is more (only part of it)."""
    fps, line = F(30), "we built a robot that folds your laundry"; full = line.split()
    def say(*tries):
        ws, at = [], 0
        for n, t in enumerate(tries):
            for w in t.split(): ws.append({"text": w, "start": at, "end": at + 8, "p": .9, "phrase": n}); at += 10
            at += 60
        takes = rc.find_takes(ws, [line], fps)[0][0]
        return [t["text"] for t in takes], [t["text"] for t in rc.suggested(takes)]
    six, five = " ".join(full[:6]), " ".join(full[:5])
    every, got = say(five, line); assert sorted(every) == sorted([five, line]) and got == [line], (every, got)              # the false start is listed, not suggested
    every, got = say(six, line); assert got == [line, six], got                                                              # exactly a quarter missing still counts
    every, got = say(five); assert got == [five], got                                                                        # all there is
    rng = random.Random(8)
    for _ in range(3000):
        takes = [{"line": (n := rng.randint(1, 20)), "missed": rng.randint(0, n), "extra": rng.randint(0, 3), "id": k} for k in range(rng.randint(0, 5))]
        takes.sort(key=lambda t: t["missed"] + t["extra"]); got = rc.suggested(takes); whole = [t for t in takes if t["missed"] / t["line"] <= .25]
        assert bool(got) == bool(takes) and len(got) <= 3 and (not whole or all(t in whole for t in got)) and len(got) >= min(2, len(whole))
    print("PASS suggested takes - a false start is not suggested next to a whole take; 3,000 random sets")

def test_suggest():
    """Changes only on clear evidence. Expected scores are added up here in exact fractions."""
    Q = lambda x: F(str(x)); W = dict(L=".459", A=".592", M=".268", P="1.176", t=".16", l=".407", a=".737")
    assert rc.suggest({"cat": "", "bat": "P"}) == "bat" and rc.suggest({"cat": "", "bat": "A"}) == "cat"          # leads by 1.043, and by .459
    assert rc.suggest({"um": "", "": "P"}) == "um" and rc.suggest({"um": "t", "": "LP"}) == ""                    # leaving a word out leads by .36 - .083 = .277, and by .819 - .243 = .576
    for _ in range(20000):
        reads = list(dict.fromkeys(rng.choice(["", "a", "b c", "d", "e f g"]) for _ in range(rng.randint(2, 5)))); found = dict.fromkeys(reads, "")
        for t in "LAMPtla": r = rng.choice(reads); found[r] += t * rng.randint(1, 2) + rng.choice(["", "'", "*", "T", "p"])
        pts = {r: sum(Q(W[c]) for c in W if c in found[r]) - Q(".0497") * len(r.split()) + (Q(".133") if r == reads[0] else 0) - (0 if r else Q(".816")) - (Q(".183") if "P" in found[r] and {"A", "a"} & set(found[r]) else 0) for r in reads}
        got = rc.suggest(found); lead = {r: pts[r] - pts[reads[0]] for r in reads}; top = max(lead.values())
        if abs(top - F(1, 2)) > F(1, 10**9): assert got == reads[0] if top < F(1, 2) else lead[got] == top, (found, got, pts)
        d = rc.doubt(found); share = math.exp(pts[got]) / sum(math.exp(p) for p in pts.values()); assert 0 <= d <= 1 and abs(d - (1 - share)) < 1e-9
    print("PASS suggest - by hand, and 20,000 random places: the caption stays unless another reading leads by half a point")

def test_page():
    """The listening page: every place once, most doubtful first, sound times inside the clip, nothing in the text can break out of it."""
    for _ in range(300):
        said = lambda: " ".join(rng.choice(["a", "the", "</script>", "don't", '"hi"', "cat"]) for _ in range(rng.randrange(7)))
        kit = kit_of([said() for _ in range(rng.randint(1, 4))], []); kit["heard"] = [{"tag": t, "text": said(), "from": s[0], "to": s[1], "phrases": [n, n]} for n, s in enumerate(kit["spans"]) for t in "LAP"]
        folder = tmp/"a page"; folder.mkdir(exist_ok=True); (folder/"my clip #1.mp4").touch(); places = rc.find_places(kit); page = rc.listen_page(folder, kit, places, str)
        assert page.count("</script>") == 1; data = json.loads(re.search(r"const D=(.*?);const a=", page, re.S)[1]); got = data["places"]
        assert data["sound"] == "my%20clip%20%231.mp4" and data["key"] == rc.places_key(places) and "'" in data["command"]
        assert sorted(p["at"] for p in got) == sorted(f"{n}.{i}" for n in places for i, _, _ in places[n])
        by = {f"{n}.{i}": r for n in places for i, _, r in places[n]}; worry = [rc.doubt(by[p["at"]]) for p in got]; assert worry == sorted(worry, reverse=True)
        for p in got: assert p["readings"] == list(by[p["at"]]) and p["readings"][p["pick"]] == rc.suggest(by[p["at"]]) and 0 <= p["from"] < p["to"]
    print("PASS listening page - 300 random kits: every place once, most doubtful first")

def test_corrected():
    kit = kit_of(["so the cat sat", "", "we can go"], [(0, "L", "so the cat sat down"), (0, "A", "so the bat sat down"), (1, "A", "um yes"), (1, "L", ""), (2, "L", "we can't go"), (2, "A", "we can go")])
    places = rc.find_places(kit)
    assert places == {0: [(2, 3, {"cat": "L", "bat": "A"}), (4, 4, {"": "", "down": "LA"})], 1: [(0, 0, {"": "L", "um yes": "A"})], 2: [(1, 2, {"can": "A", "can't": "L"})]}, places
    text = lambda ans, names=(): " ".join(w["text"] for w in rc.corrected(kit, places, ans, names)[0])
    # by hand from the weights: bat .592 leads the caption's cat .459+.133 by nothing, so cat stays; down 1.051 beats nothing .133-.816; um yes .592-.099 beats .459+.133-.816 by .717; can .725 > can't .459
    assert text({}) == "so the cat sat down um yes we can go"
    assert text({(0, 2): "=", (0, 4): "-", (1, 0): "?", (2, 1): "can't"}) == "so the cat sat um yes we can't go"
    assert text({(0, 2): "bat"}) == "so the bat sat down um yes we can go"                                  # a given answer is always obeyed
    assert text({(0, 2): "Kat"}, ["Kat"]) == "so the Kat sat down um yes we can go"
    for bad in ({(0, 2): "hat"}, {(0, 1): "bat"}, {(9, 0): "-"}):
        try: text(bad); assert False, bad
        except ValueError: pass
    words, slots, asked = rc.corrected(kit, places, {(1, 0): "?"})
    assert slots == [0, 1, 2, 3, 3, None, None, 4, 5, 6] and [(a, b) for a, b, _ in asked] == [(5, 7)]
    for bad in ("3: um", "3.1 um", "3.1: um\n3.1: uh", "3.1:"):
        try: rc.read_answers(bad); assert False, bad
        except ValueError: pass
    assert rc.read_answers("# note\n3.1: um yeah  # why\n\n 4.0: -\n") == {(3, 1): "um yeah", (4, 0): "-"}
    W = ["a", "the", "um", "so", "cat", "don't", "code"]; said = lambda: " ".join(rng.choice(W) for _ in range(rng.randrange(8)))
    for _ in range(3000):
        kit = kit_of([said() for _ in range(rng.randint(1, 4))], []); kit["heard"] = [{"tag": t, "text": said() if rng.random() < .5 else " ".join(w["text"] for w in kit["words"] if w["phrase"] == n), "from": s[0], "to": s[1], "phrases": [n, n]} for n, s in enumerate(kit["spans"]) for t in "LAP"]
        places = rc.find_places(kit); same = rc.corrected(kit, places, {(n, i): "=" for n in places for i, _, _ in places[n]})
        assert same[0] == kit["words"] and same[1] == list(range(len(kit["words"])))                           # "keep" everywhere changes nothing at all
        ans = {(n, i): rng.choice([*(t or "-" for t in r), "?", "="]) for n in places for i, _, r in places[n] if rng.random() < .7}; words, slots, asked = rc.corrected(kit, places, ans)
        inside = {k for n in places for i, j, _ in places[n] for k in range(i, j)}; number = {}
        for k, w in enumerate(kit["words"]): number.setdefault(w["phrase"], []).append(k)
        safe = [w for n in number for q, k in enumerate(number[n]) if not any(i <= q < j for i, j, _ in places[n]) for w in [kit["words"][k]]]
        left = iter(words); assert all(any(w is x for x in left) for w in safe)                                  # words outside places: the same ones, in order, times too
        for w in words: a, b = kit["spans"][w["phrase"]]; assert a <= w["start"] <= w["end"] <= b, (w, a, b)
        assert all(x["start"] <= y["start"] for x, y in zip(words, words[1:])), words
        real = [s for s in slots if s is not None]; assert real == sorted(real) and len(slots) == len(words)
        keep = [tuple(s) for s in kit["spans"]]; assert " ".join(t for *_, t in rc.captions(words, keep, F(30))).split() == [w["text"] for w in words]
    print("PASS corrected captions - worked by hand, and 3,000 random kits: words outside places untouched, times in order, captions hold every word")

@needs("say", "kit")
def test_pass():
    """The whole pass on recorded speech: check, hear again, refuse, fix, then choose takes."""
    a, b = tmp/"p1.aiff", tmp/"p2.aiff"; said = ["The quick brown fox jumps over the lazy dog.", "We sell twelve green apples every morning."]
    for f, t in ((a, said[0]), (b, said[1])): sh("/usr/bin/say", "-v", "Samantha", "-o", f, t)
    clip = tmp/"pass.mov"; ff("-i", a, "-i", b, "-f", "lavfi", "-i", "testsrc=s=180x320:r=30:d=9", "-filter_complex", "[0]aresample=48000,apad=pad_dur=1.5[x];[1]aresample=48000[y];[x][y]concat=n=2:v=0:a=1[s]", "-map", "2:v", "-map", "[s]", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", clip)
    out = tmp/"passkit"; r = sh(TOOL, clip, "--out", out); assert r.returncode == 0, r.stderr
    r = sh(TOOL, out, "--fix", tmp/"none.txt"); assert r.returncode and "Traceback" not in r.stderr
    held = {p.name: digest(p) for p in out.iterdir()}; r = sh(TOOL, out, "--check")
    if "No second listener" in r.stderr: print("SKIP whole pass - no second listener on this Mac. Set ROUGHCUT_MODELS"); return
    assert r.returncode == 0, r.stderr
    r = sh(TOOL, out, "--again", "0.3"); assert r.returncode == 0 and "fox" in r.stdout, (r.stdout, r.stderr)
    for bad in ("0.99", "7.1", "fox"): r = sh(TOOL, out, "--again", bad); assert r.returncode and "Traceback" not in r.stderr, r.stderr
    top = (out/"places.txt").read_text().splitlines()[0]; answers = tmp/"answers.txt"
    for text in ("places: 0000000000\n", top + "\n0.3: wolf\n", top + "\n5.5: -\n", "0.3: -\n"):       # an old list, a word nobody heard, no such place, no first line
        answers.write_text(text); r = sh(TOOL, out, "--fix", answers); assert r.returncode and "Traceback" not in r.stderr and not (out/"fixed.json").exists(), (text, r.stderr)
    kit = json.loads((out/"check.json").read_text()); kit["heard"].append({**kit["heard"][0], "tag": "A", "text": said[0].replace("fox", "box")}); (out/"check.json").write_text(json.dumps(kit))     # a listener that misheard
    places = rc.find_places(kit); answers.write_text(f"places: {rc.places_key(places)}\n0.3: ?\n"); r = sh(TOOL, out, "--fix", answers); assert r.returncode == 0 and "ASK: 0.3" in r.stdout, r.stderr
    flat = lambda p: " ".join(x for c in p.read_text().strip().split("\n\n") for x in rc.plain(c.split("\n")[2]))
    assert flat(out/"captions-fixed.srt") in {" ".join(rc.plain(" ".join(said).replace("fox", w))) for w in ("fox", "box")} and (out/"ask/0.3.wav").stat().st_size > 10000
    answers.write_text(f"places: {rc.places_key(places)}\n0.3: =\n"); r = sh(TOOL, out, "--fix", answers); assert r.returncode == 0 and "ASK" not in r.stdout and not (out/"ask.txt").exists(), r.stdout
    assert flat(out/"captions-fixed.srt") == " ".join(rc.plain(" ".join(said))), flat(out/"captions-fixed.srt")
    r = sh(TOOL, out, "--use", "2a", "1a"); assert r.returncode == 0 and "correction pass" in r.stdout and flat(out/"chosen-1.srt") == " ".join(rc.plain(said[1] + " " + said[0])), (r.stdout, r.stderr)
    assert all(digest(out/n) == h for n, h in held.items())                        # the first kit is as it was
    (out/"takes.json").write_text((out/"takes.json").read_text() + " "); r = sh(TOOL, out, "--use", "1a"); assert r.returncode and "another takes.json" in r.stderr
    print("PASS whole pass - check, hear again, four bad answer files refused, fix, ask with a snippet, chosen takes use the fixed words, first kit unchanged")

# --- found by an outside check, January 2027 ---
def tone_clip(path, length, tones, noise=0, rate=30, size="160x120", video=("-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p")):
    """A 0.5 tone at the given (from, to) seconds, over white noise of the given size or over digital silence."""
    on = "+".join(f"between(t,{float(a)},{float(b)})" for a, b in tones)
    ff("-f", "lavfi", "-i", f"testsrc=s={size}:r={rate}:d={length}", "-f", "lavfi", "-i", f"aevalsrc='0.5*sin(880*PI*t)*({on})+{noise}*(random(0)*2-1)':s=48000:d={length}",
       *video, *(("-c:a", "aac", "-b:a", "192k") if noise else ("-c:a", "alac")), path)      # ffmpeg's AAC encoder on macOS never finished on exact silence with one short tone; ALAC keeps the silence exact

def by_hand_clock(f, fps):
    """Minutes:seconds to the nearest hundredth in whole-number steps, not the tool's way: count whole hundredths, then round on the rest."""
    whole, rest = divmod(100 * f * fps.denominator, fps.numerator)
    c = whole + (2 * rest >= fps.numerator); m, c = divmod(c, 6000)
    return f"{m}:{c // 100:02d}.{c % 100:02d}"

def test_clock():
    """Times on the page. At 29.97 fps frame 8991 is 8991 * 1001 / 30000 = 299.9997 s, which is 5:00.00 and was printed as 4:60.00."""
    assert by_hand_clock(8991, F(30000, 1001)) == "5:00.00" and by_hand_clock(1, F(25)) == "0:00.04" and by_hand_clock(1799, F(30)) == "0:59.97"
    cases = []                                            # the last frame before a whole minute, where it is under half a hundredth away
    for fps in (F(30000, 1001), F(24000, 1001), F(60000, 1001)):
        for minute in range(1, 200):
            f = math.ceil(60 * minute * fps) - 1
            if 0 < 60 * minute - f / fps < F(1, 200): cases.append((fps, f, f"{minute}:00.00"))
    assert (F(30000, 1001), 8991, "5:00.00") in cases and len(cases) > 20
    for n, (fps, f, want) in enumerate(cases[:4] + cases[-2:]):      # through the tool itself: a made-up kit whose doubtful word starts on that frame
        d = tmp/f"clock{n}"; d.mkdir(); total = f + 100
        words = [{"text": "hello", "start": 0, "end": 20, "p": 1.0, "phrase": 0}, {"text": "wurld.", "start": f, "end": f + 30, "p": 1.0, "phrase": 0}]
        (d/"takes.json").write_text(json.dumps({"fps": str(fps), "total": total, "keep": [[0, total]], "words": words, "checks": [[1, 1, "world."]], "loud": [-30] * total, "takes": {"1a": [0, 1]}}))
        (d/"cut.fcpxml").write_text(f'<fcpxml><sequence><spine><asset-clip name="x" ref="r2" offset="0s" start="0s" duration="{F(total) / fps}s"/></spine></sequence></fcpxml>')
        r = sh(sys.executable, TOOL, d, "--use", "1a"); assert r.returncode == 0, r.stderr
        assert r.stdout.strip().splitlines()[-1].endswith(f" at {want}"), (fps, f, want, r.stdout)
    count = 0
    for fps in rc.RATES:
        frames = {f for second in range(0, 3 * 3600 + 1) for f in range(max(0, math.floor(second * fps) - 2), math.floor(second * fps) + 3)}
        frames |= {rng.randrange(10**7) for _ in range(3000)}
        for f in frames:
            got = rc.mmss(f, fps); m = re.fullmatch(r"(\d+):(\d\d)\.(\d\d)", got); count += 1
            assert m and int(m[2]) < 60 and got == by_hand_clock(f, fps), (f, fps, got)
            assert abs(int(m[1]) * 60 + F(int(m[2] + m[3]), 100) - f / fps) <= F(1, 200), (f, fps, got)         # reads back to within half a hundredth
    print(f"PASS clock - {len(cases)} frames just under a whole minute at the NTSC rates, 6 of them through --use; {count:,} frames at 8 rates equal a count in whole numbers, seconds always under 60")
    if absent("lean"): print(f"SKIP clock against the Lean model - {absent('lean')}"); return
    some = [(rng.randrange(10**6), fps) for fps in rc.RATES for _ in range(400)] + [(f, fps) for fps, f, _ in cases]
    r = sh(LEAN, "--run", HERE/"proofs/RoughCut.lean", input="\n".join(f"k {f} {fps.numerator} {fps.denominator}" for f, fps in some)); assert r.returncode == 0, r.stdout + r.stderr
    answers = [x for x in r.stdout.splitlines() if "axioms" not in x]; assert len(answers) == len(some)
    for (f, fps), line in zip(some, answers):
        m, c = map(int, line.split()); assert rc.mmss(f, fps) == f"{m}:{c // 100:02d}.{c % 100:02d}", (f, fps, line)
    print(f"PASS clock against the Lean model - {len(some):,} frames")

def test_speech_level():
    """Frame levels made here: a sound of known size on known frames, over a floor that is quieter than the gate for that sound
    (4% of full scale, or 8% of the sound if it is under half scale). Whatever share of the clip the sound fills, the gate must
    fall between the two, so exactly the frames with sound count as speech. It used to fall under the floor below a 2% share."""
    def made(fps, share=None, floor=None):
        n = rng.randint(300, 20000); few = math.ceil(fps / 4); size = rng.uniform(.02, 1); hand_gate = .04 if size >= .5 else .08 * size
        m = max(few, round(share * n)) if share else min(n // 2, round(few * math.exp(rng.uniform(0, math.log(n / 2 / few)))))
        floor = rng.choice([0, rng.uniform(.01, .8) * hand_gate]) if floor is None else floor * hand_gate
        quiet = [rng.uniform(.5, 1) * floor for _ in range(n - m)]; sound = [rng.uniform(.9, 1) * size for _ in range(m)]
        clicks = [rng.uniform(size, 1) for _ in range(rng.choice([0, 0, 1, 2]))]       # shorter than a quarter second, so never the speech
        levels = quiet + sound + clicks; rng.shuffle(levels)
        return levels, quiet, sound, m / n
    low = 0; shares = [.005, .01, .015, .019, .021, .025, .05, .1, .3, .5]
    real = rc.run
    try:
        for n in range(3000):                             # through threshold itself, with auto-editor's answer made here
            levels, quiet, sound, share = made(30, shares[n % 10] if n < 1000 else None, (0, .5)[n % 2] if n < 1000 else None)
            rc.run = lambda *a: "\n@start\n" + "\n".join(f"{x:.5f}" for x in levels) + "\n"
            gate = rc.threshold("clip")[0]; low += share < .02
            assert max(quiet) < gate <= min(sound) - .00001, (n, share, gate, max(quiet), min(sound))
    finally: rc.run = real
    for n in range(3000):                                 # every rate: the quarter second is a different number of frames
        fps = rc.RATES[n % 8]; levels, quiet, sound, share = made(fps); loud, sparse = rc.speech_level(levels, fps)
        assert max(quiet) < rc.gate(loud) <= min(sound), (n, fps, share)
        if len(sound) >= .02 * len(levels) + 3: assert not sparse and loud == sorted(levels)[int(.98 * len(levels))], (n, share)      # an ordinary clip is measured as before
    assert rc.speech_level([], 30) == (0, False) and rc.speech_level([0.0] * 500, 30) == (0, False)                                    # silence is still silence
    print(f"PASS speech level - 6,000 made-up clips, sound in 0.1% to 50% of the frames ({low} under 2%), over silence and over noise: the gate is between the floor and the sound")

@needs("kit")
def test_sparse():
    """A 0.5 tone starting at 10 s of a 60 s clip, filling 0.5% to 50% of it, over faint noise and over digital silence.
    auto-editor keeps 0.2 s each side, so by hand the cut is 9.8 s to the tone's end + 0.2 s, whatever the share."""
    for share in (F(1, 200), F(1, 100), F(19, 1000), F(1, 40), F(1, 10), F(1, 2)):
        for noise in (0.004, 0):
            stop = 10 + 60 * share; clip, out = tmp/f"sparse {float(share)} {noise}.mp4", tmp/f"sparse {float(share)} {noise}"
            tone_clip(clip, 60, [(10, stop)], noise)
            r = sh(TOOL, clip, "--out", out); assert r.returncode == 0, (share, noise, r.stderr)
            got = sections(out, 30); want = (F(98, 10) * 30, (stop + F(2, 10)) * 30)
            assert len(got) == 1 and abs(got[0][0] - want[0]) <= 1 and abs(got[0][1] - want[1]) <= 1, (float(share), noise, got, want)
            assert ("under 2% of the clip" in (out/"next.md").read_text()) == (share < F(2, 100)), (share, noise)
    print("PASS sparse sound - 12 clips, a tone in 0.5% to 50% of the clip, over noise and over silence: cut within a frame of the hand answer")

@needs("kit")
def test_sizes_and_rates():
    """Odd picture sizes, and rates a timeline cannot have. Read back with ffprobe, not with the tool."""
    def seen(path):
        v = json.loads(sh("ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames", "-of", "json", path).stdout)["streams"][0]
        return v["width"], v["height"], F(v["r_frame_rate"]), int(v["nb_read_frames"])
    for size, video in (("1280x719", ("-c:v", "mpeg4")), ("321x241", ("-c:v", "mpeg4")), ("320x241", ("-c:v", "mpeg4")), ("321x240", ("-c:v", "mpeg4")), ("1279x720", ("-c:v", "mpeg4")), ("320x240", ("-c:v", "mpeg4"))):
        clip, out = tmp/f"size{size}.mov", tmp/f"size{size}"; tone_clip(clip, 4, [(1, 3)], size=size, video=video)
        w, h = map(int, size.split("x")); assert seen(clip)[:2] == (w, h)
        r = sh(TOOL, clip, "--out", out); assert r.returncode == 0, (size, r.stderr)
        cw, ch, rate, frames = seen(out/(clip.stem + ".mp4"))
        assert ch == h - h % 2 and cw % 2 == 0 and abs(cw - F(w * ch, h)) <= 1, (size, cw, ch)      # by hand: an odd height loses a line, and the width is the even number nearest the same shape
        assert rate == 30 and frames == 120 and sections(out, 30) == [(24, 96, 0)], (size, rate, frames, sections(out, 30))      # 4 s at 30 fps, tone 1-3 s kept with 0.2 s each side
    for rate, copy, text in ((15, F(24000, 1001), "The clip is 15.00 fps and the copy is 23.98 fps"), (48, F(50), "The clip is 48.00 fps and the copy is 50.00 fps"),
                             (120, F(60), "The clip is 120.00 fps and the copy is 60.00 fps"), (25, F(25), "The clip is 25.00 fps. Set the editing timeline to match")):
        clip, out = tmp/f"rate{rate}.mp4", tmp/f"rate{rate}"; tone_clip(clip, 4, [(1, 3)], rate=rate)
        assert seen(clip)[2] == rate
        r = sh(TOOL, clip, "--out", out); assert r.returncode == 0, (rate, r.stderr)
        got = seen(out/(clip.stem + ".mp4")); notes = (out/"next.md").read_text()
        assert got[2] == copy and abs(got[3] - 4 * copy) <= 1 and text in notes and notes.count("The clip is") == 1, (rate, got, notes)
    print("PASS sizes and rates - 5 odd picture sizes give an even copy of the same length, 3 unusual rates are reported as they are")

def test_missing():
    """A listener whose model is there but whose program is not, no ffmpeg, and a script that cannot be read: one clear line, nothing lost."""
    bin_, models, kit = tmp/"fakebin", tmp/"fakemodels", tmp/"fakekit"
    for d in (bin_, models, kit): d.mkdir()
    (bin_/"ffmpeg").write_text(f"#!{sys.executable}\nimport sys\nopen(sys.argv[-1], 'wb').write(b'RIFF')\n")                 # stand-ins: they only make the files the tool reads next
    (bin_/"whisper-cli").write_text(f"#!{sys.executable}\nimport sys, json\nfor f in sys.argv[1:]:\n    if f.endswith('.wav'): json.dump({{'transcription': [{{'text': ' one too', 'tokens': "
                                    "[{'text': ' one', 't_dtw': 40, 'p': .9}, {'text': ' too', 't_dtw': 80, 'p': .9}]}]}, open(f + '.json', 'w'))\n")
    for t in ("ffprobe", "auto-editor"): (bin_/t).write_text("#!/bin/sh\nexit 1\n")
    for f in bin_.iterdir(): f.chmod(0o755)
    for m in ("ggml-large-v3-turbo-q5_0.bin", "ggml-base.en.bin", "ggml-large-v3-q5_0.bin", "ggml-medium.en-q5_0.bin", "parakeet-v3-q8.bin"): (models/m).write_text("x")
    words = [{"text": t, "start": 10 * i, "end": 10 * i + 8, "p": 1.0, "phrase": 0} for i, t in enumerate(("one", "two"))]
    (kit/"takes.json").write_text(json.dumps({"fps": "30", "total": 60, "keep": [[0, 60]], "words": words, "checks": [], "loud": [-30] * 60, "takes": {"1a": [0, 1]}}))
    (kit/"clip.mp4").write_text("x"); env = {"PATH": str(bin_), "HOME": str(tmp), "WHISPER_MODELS": str(models)}
    r = sh(sys.executable, TOOL, kit, "--check", env=env)                                    # parakeet's model without parakeet-cli
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr
    assert "parakeet-v3-q8.bin (the parakeet-cli program is missing)" in r.stdout and "doubtful places" in r.stdout, r.stdout
    heard = json.loads((kit/"check.json").read_text())["heard"]
    assert {h["tag"] for h in heard} == {"L", "M", "t", "l"} and all(h["text"] == "one too" for h in heard), heard      # the listeners that could run were kept
    assert "one {1: two T | *too LMtl}" in (kit/"places.txt").read_text()        # by hand: two has .133 - .0497, too has .459 + .268 + .16 + .407 - .0497, over the margin
    (kit/"check.json").unlink(); (kit/"places.txt").unlink(); (kit/"listen.html").unlink(); held = {f.name: digest(f) for f in kit.iterdir()}
    (bin_/"whisper-cli").rename(tmp/"whisper-cli")                                            # models, but no program that reads any of them
    r = sh(sys.executable, TOOL, kit, "--check", env=env); assert r.returncode and r.stderr.startswith("No second listener found") and "whisper-cli program is missing" in r.stderr, r.stderr
    (tmp/"whisper-cli").rename(bin_/"whisper-cli"); (bin_/"ffmpeg").rename(tmp/"ffmpeg")      # no ffmpeg
    for how in (["--check"], ["--again", "0.1"]):
        r = sh(sys.executable, TOOL, kit, *how, env=env); assert r.returncode and r.stderr.strip() == "Missing: ffmpeg. The README says how to install it.", (how, r.stderr)
    assert held == {f.name: digest(f) for f in kit.iterdir()}
    (tmp/"ffmpeg").rename(bin_/"ffmpeg")
    clip = tmp/"any.mp4"; clip.write_text("x"); (tmp/"latin.txt").write_bytes("Caf\xe9 one two three\n".encode("latin-1")); (tmp/"adir").mkdir()
    for bad, say in (("nope.txt", "cannot be read"), ("latin.txt", "not plain text in UTF-8"), ("adir", "cannot be read")):
        r = sh(sys.executable, TOOL, clip, "--script", tmp/bad, "--out", tmp/"no", env=env)
        assert r.returncode and "Traceback" not in r.stderr and say in r.stderr.splitlines()[-1] and not (tmp/"no").exists(), (bad, r.stderr)
    print("PASS missing things - a listener without its program is left out and named, the others are kept; no ffmpeg and an unreadable script each give one line")

def test_take_memory():
    """Matching takes kept a tuple for every pair of spoken word and script word. Two small arrays a row hold the same in 5 bytes a pair."""
    vocab = [f"{a}{b}{c}" for a in "bdfgk" for b in "aeiou" for c in "lm"]; lines = [[rng.choice(vocab) for _ in range(10)] for _ in range(60)]
    said = [w for _ in range(60) for w in rng.choice(lines)]; rc.align(said[:50], lines)      # 600 spoken words against 600 script words: 360,000 pairs
    tracemalloc.start(); takes = rc.align(said, lines); peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
    assert len(takes) >= 50 and all(0 <= a <= b < 600 for _, a, b, _ in takes)
    assert peak < 360000 * 12, peak                       # it was about 80 bytes a pair
    print(f"PASS take memory - 600 words against a 600-word script: {peak / 360000:.1f} bytes a pair of words")

if __name__ == "__main__":
    test_clock(); test_speech_level(); test_missing(); test_take_memory(); test_sparse(); test_sizes_and_rates()
    test_split(); test_numbers(); test_compare(); test_places(); test_guard(); test_suggested_takes(); test_suggest(); test_page(); test_corrected(); test_pass(); test_map(); test_steps_match_lean(); test_choose(); test_cuts(); planted(); random_captions(); test_plain(); test_word_times(); test_differences(); test_speech(); test_full(); test_failures()
