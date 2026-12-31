# roughcut

Turns one talking clip into a rough cut for DaVinci Resolve: silences out, takes grouped, captions timed.

**This was built with AI.** A person set the goal and made the decisions. Claude wrote the code, tests, proofs and this page.

Your clip is only read, never changed. Everything runs on your computer. The tool suggests takes from the words alone and
never throws one away, so choosing by ear is still your job.

## Use it

Needs a Mac, because it uses Apple's audio encoder. Install the free tools it calls, and one speech model (148 MB):

    brew install python ffmpeg auto-editor whisper-cpp
    mkdir -p ~/Models/whisper
    curl -L -o ~/Models/whisper/ggml-base.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin

Set `WHISPER_MODEL` to keep the model elsewhere. The model hears English only. Then:

    ./roughcut clip.mov                        # makes the folder clip-rough
    ./roughcut clip.mov --script script.txt    # match takes to your script, one spoken line per text line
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

Do not move the folder before importing, as the timeline holds the full path to the MP4. When a chosen take has to be cut
out of unbroken speech, the tool prints CHECK BY EAR with the time.

## What was checked

**Proven in Lean** ([proofs/RoughCut.lean](proofs/RoughCut.lean)), for a model of the timing rules: moving from clip time to
cut time never puts words out of order, kept and removed time add up to the whole clip, and kept parts play at normal
speed. A timeline that is accepted has sections in order that do not overlap. Captions stay inside the cut and do not
overlap, also after chosen takes are joined.

**Tested:** the real code agrees with the model on thousands of random cuts. Four clips at different frame rates, one of
them uneven, were cut within a frame of an answer worked out by hand. Every word of a short computer-voiced recording was
kept in the right place.

**Not checked by the tests:** the import into Resolve, real voices in noisy rooms, and whether the suggested take is the
best performance. Nothing checks how wide a caption is on screen, and a cut inside unbroken speech is only warned about.
Whisper can mishear words, so read the captions.

    python3 test_roughcut.py         # about 25 seconds; needs Lean 4 in ~/.elan/bin
    lean proofs/RoughCut.lean

## Licence

MIT. The tools it calls are installed separately and have their own licences.
