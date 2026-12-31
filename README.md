# roughcut

Turns one talking clip into a rough cut for DaVinci Resolve: silences out, takes grouped, captions timed.

**This was built with AI.** A person set the goal and made the decisions. Claude wrote the code, tests, proofs and this page.

Your clip is only read, never changed. Everything runs on your computer. The tool suggests takes from the words alone and
never throws one away, so choosing by ear is still your job.

## Use it

Needs a Mac, because it uses Apple's audio encoder. Install the free tools it calls, and two speech models (574 MB and 148 MB):

    brew install python ffmpeg auto-editor whisper-cpp
    mkdir -p ~/Models/whisper
    cd ~/Models/whisper
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin

Set `WHISPER_MODELS` to keep that folder elsewhere. The tool is set up for English only. Then, from the roughcut folder:

    ./roughcut clip.mov                        # makes the folder clip-rough
    ./roughcut clip.mov --script script.txt    # match takes to your script, one spoken line per text line
    ./roughcut clip.mov --names "Ada, Qiskit"  # people, brands and terms said in this clip, so they are spelled right
    ./roughcut clip-rough --use 1b 2a 3a       # the final cut and its captions, from the takes you chose

| File | What it is |
|---|---|
| clip.mp4 | a steady frame rate copy, which the timeline points at |
| cut.fcpxml | the timeline to import, silences out and every take kept |
| captions.srt | captions of 2 or 3 words that fit that timeline |
| takes.md | every take of every line, best match first |
| next.md | what a person still has to decide |
| chosen-1.fcpxml, chosen-1.srt | made by `--use` |
| transcript.tsv, takes.json | word times, and what `--use` reads |

The larger model writes the captions. The smaller one listens too, and next.md lists the words the two heard differently, so
those are the ones to check. `--use` prints the same list as CHECK THE WORDS, timed for the final cut. Give `--names` only
names that are really said: a name that is not said can be written in by mistake.

Do not move the folder before importing, as the timeline holds the full path to the MP4. When a chosen take has to be cut
out of unbroken speech, the tool prints CHECK BY EAR with the time.

## What was checked

**Proven in Lean** ([proofs/RoughCut.lean](proofs/RoughCut.lean)), for a model of the timing rules: moving from clip time to
cut time never puts words out of order, kept and removed time add up to the whole clip, and kept parts play at normal
speed. Words come in order and none overlaps the next, whatever times the speech model gives. A timeline that is
accepted has sections in order that do not overlap. Captions stay inside the cut and do not overlap, also after chosen
takes are joined.

**Tested:** the real code agrees with the model on thousands of random cuts. Four clips at different frame rates, one of
them uneven, were cut within a frame of an answer worked out by hand. A short computer-voiced recording kept its
words in the right place, and any word heard wrong was on the list to check.

**Measured once** (December 2026, on an M5 Mac), on about 9.5 minutes of three openly licensed English videos, against
the videos' own subtitles. Claude corrected those from the text and by comparing speech models; no person checked them by
ear. 0.9% of words were wrong, where the smaller model alone got 3.3% wrong. The list to check
held 43 of 1,426 words and 9 of the 11 wrong ones. It misses a word both models get wrong, usually a name, and it cannot
show a word both left out. On 18 computer-voiced sentences with known times, 94% of words started within 0.15 seconds
of the truth. The timing rule was tuned on those same sentences, so expect a little less. Listening took about 42 seconds
for all 9.5 minutes.

**Not checked by the tests:** the import into Resolve, real voices in noisy rooms, and whether the suggested take is the
best performance. Nothing checks how wide a caption is on screen, and a cut inside unbroken speech is only warned about.
Both models can mishear the same word, so names still deserve a look.

    python3 test_roughcut.py         # about a minute; needs Lean 4 in ~/.elan/bin
    lean proofs/RoughCut.lean

## Licence

MIT. The tools it calls are installed separately and have their own licences.
