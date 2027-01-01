# roughcut

Takes one talking clip and gives you a rough cut for DaVinci Resolve, with the silences out, the takes grouped and the captions timed.

It only reads your clip, and everything runs on your computer. It suggests takes from the words alone and never throws one away, so picking by ear is still your job.

I decided what it should do. Claude wrote the code, tests, proofs and this README.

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
| clip.mp4 | a steady frame rate copy, which the timeline points at. A picture over 1920 high is made smaller, and an odd size is made even |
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

## Fixing the captions

There is an optional second pass: more speech models listen, and you get a page of every place they disagree, so you can click what you hear. [CORRECTIONS.md](CORRECTIONS.md) shows how.

## Does it work?

On six recordings it had not seen, the second pass with no answers given took wrong words from 445 to 379 out of 5,143 (8.7% to 7.4%), and broke 50 that were right. Read the captions against the sound before you publish.

[CHECKS.md](CHECKS.md) has every number, the catch in that one, and what was proven and not checked.

## Licence

MIT. The tools it calls are installed separately and have their own licences.
