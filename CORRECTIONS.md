# Correct the captions

An optional second pass. More speech models listen, the tool makes a page of every place they disagree, and you click
what you hear. It needs more free downloads, 2.3 GB in all. Leave any out and it uses the ones it finds.

    cd ~/Models/whisper
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-q5_0.bin
    curl -L -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.en-q5_0.bin
    curl -L -o parakeet-v3-q8.bin https://huggingface.co/ggml-org/parakeet-GGUF/resolve/main/ggml-parakeet-tdt-0.6b-v3-q8_0.bin

- `parakeet-v3-q8.bin` is read by the `parakeet-cli` program from whisper.cpp. Your install of whisper-cpp may not
  have it: run `which parakeet-cli`. If that prints nothing, leave this file out.
- `apple`, Apple's own speech recogniser on a recent macOS. Build it from the roughcut folder with
  `swiftc -O -parse-as-library apple-listen.swift -o ~/Models/whisper/apple`. `swiftc` comes with Apple's command line
  tools: `xcode-select --install`.

A listener whose file is there but whose program is not is left out, and `--check` names it.

Then:

    ./roughcut clip-rough --check             # makes listen.html, a page of the doubtful places
    ./roughcut clip-rough --again 7.23 9.4-6  # listens to those words again, wider and slower
    ./roughcut clip-rough --fix answers.txt   # writes captions-fixed.srt, and --use then takes its words from there

Open `listen.html` in a browser. It works offline and lists the most doubtful places first. Each one plays about a second either
side of the word. Click a reading or type what you hear, save answers.txt, and run the command the page shows. Places you skip
take the suggestion. That is the caption as it was, unless another reading has clearly more evidence behind it.

The same list is in places.txt, to answer by hand or with an AI assistant. answers.txt starts with the first line of places.txt. Each line after that is a place and its answer, such as `7.23: program`.
Write `=` to keep the words, `-` for nothing said, or `?` to get a sound snippet to listen to. An answer must be something a
model heard there, or one of `--names`, so nothing can be invented. Places left out take the starred reading. A comment starts with `#` and a space.
