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

## Correct the captions

An optional second pass. More speech models listen, the tool lists every place they disagree, and a person or an AI assistant
picks the reading that makes sense. It needs more free downloads, 2.3 GB in all. Leave any out and it uses the ones it finds.

    cd ~/Models/whisper
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-q5_0.bin
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.en-q5_0.bin
    curl -L -o parakeet-v3-q8.bin https://huggingface.co/ggml-org/parakeet-GGUF/resolve/main/ggml-parakeet-tdt-0.6b-v3-q8_0.bin

- `parakeet-v3-q8.bin` is read by the `parakeet-cli` program from whisper.cpp.
- `apple`, Apple's own speech recogniser on a recent macOS. Build it from the roughcut folder with
  `swiftc -O -parse-as-library apple-listen.swift -o ~/Models/whisper/apple`.

Then:

    ./roughcut clip-rough --check             # lists doubtful places in places.txt, the suggested reading starred
    ./roughcut clip-rough --again 7.23 9.4-6  # listens to those words again, wider and slower
    ./roughcut clip-rough --fix answers.txt   # writes captions-fixed.srt, and --use then takes its words from there

answers.txt starts with the first line of places.txt. Each line after that is a place and its answer, such as `7.23: program`.
Write `=` to keep the words, `-` for nothing said, or `?` to get a sound snippet to listen to. An answer must be something a
model heard there, or one of `--names`, so nothing can be invented. Places left out take the starred reading.

## What was checked

**Proven in Lean** ([proofs/RoughCut.lean](proofs/RoughCut.lean)), for a model of the timing rules: moving from clip time to
cut time never puts words out of order, kept and removed time add up to the whole clip, and kept parts play at normal
speed. Words come in order and none overlaps the next, whatever times the speech model gives. A timeline that is
accepted has sections in order that do not overlap. Captions stay inside the cut and do not overlap, also after chosen
takes are joined.

**Proven in Lean** ([proofs/Fix.lean](proofs/Fix.lean)), for a model of the correction pass: words outside the changed places stay
the same and in order, every new word was heard by a model or given as a name, and a bad answer stops the whole pass.

**Tested:** the real code agrees with both models on thousands of random cases. Four clips at different frame rates, one of
them uneven, were cut within a frame of an answer worked out by hand. A short computer-voiced recording kept its
words in the right place, and any word heard wrong was on the list to check. Captions are split so that the shortest one is
up as long as it can be, checked against every other way to split 3,000 random sentences.

**Measured, captions without the correction pass** (December 2026, on an M5 Mac), on about 9.5 minutes of three openly licensed
English videos, against subtitles that Claude corrected from the text: 0.9% of words wrong. The timing rule put 94% of words
within 0.15 seconds of the truth on the same computer-voiced sentences it was tuned on, so expect a little less.

**Measured, captions with the correction pass,** on four other recordings of harder speech that were not used for tuning. Claude gave
the answers, and they were frozen before the human transcripts were opened:

| Speech | Words | Wrong before | Wrong after |
|---|---|---|---|
| One fast presenter | 1,271 | 61 | 53 |
| One speaker | 734 | 38 | 33 |
| A game photo mode overview | 656 | 24 | 19 |
| Casual chat between two people | 910 | 122 | 76 |
| All | 3,571 | 245 (6.9%) | 181 (5.1%) |

These counts are strict. They include spelling differences and places where the transcript tidied up what was said, so the
true number is lower, but nobody has listened to find out by how much. The pass also made 27 right words wrong. In the chat it kept more
"um" and repeated words than before, 63 against 43. So it helps, and it does not make captions free of mistakes. It cannot list a word that every
model hears the same wrong way, which happens most with names and small words. It adds about 65 to 110 seconds of listening per minute of speech.

**Not checked:** the correction pass on a clip with a script, real voices in noisy rooms, and whether the suggested take is the
best performance. Nobody checked any of the accuracy numbers by ear. Nothing checks how wide a caption is on screen, and a cut inside
unbroken speech is only warned about. Read the captions against the sound before you publish.

    python3 test_roughcut.py         # a few minutes; needs Lean 4 in ~/.elan/bin
    lean proofs/RoughCut.lean
    lean proofs/Fix.lean

## Licence

MIT. The tools it calls are installed separately and have their own licences.
