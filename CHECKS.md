# What was checked

**Proven in Lean** ([proofs/RoughCut.lean](proofs/RoughCut.lean)), for a model of the timing rules: moving from clip time to
cut time never puts words out of order, kept and removed time add up to the whole clip, and kept parts play at normal
speed. Words come in order and none overlaps the next, whatever times the speech model gives. A timeline that is
accepted has sections in order that do not overlap. Captions stay inside the cut and do not overlap, also after chosen
takes are joined. A time on the page is the nearest hundredth of a second, and its seconds are always under 60.

**Proven in Lean** ([proofs/Fix.lean](proofs/Fix.lean)), for a model of the correction pass: words outside the changed places stay
the same and in order, every new word was heard by a model or given as a name, and a bad answer stops the whole pass.

**Tested:** the real code agrees with both models on thousands of random cases. Four clips at different frame rates, one of
them uneven, were cut within a frame of an answer worked out by hand. So were 12 clips with a tone in 0.5% to 50% of
the clip, over faint noise and over silence. Clips with an odd picture size gave an even copy of the same length. A short computer-voiced recording kept its
words in the right place, and any word heard wrong was on the list to check. Captions are split so that the shortest one is
up as long as it can be, checked against every other way to split 3,000 random sentences. The rule for when a suggestion may replace
the caption was worked out by hand and checked in exact fractions on 20,000 random places. It is tested, not proven. The page was run in
Chrome on one real clip: it played from and stopped at the right times, and its saved answers were accepted.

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

These counts are strict. They include spelling differences and places where the transcript tidied up what was said. That version
also made 27 right words wrong, and in the chat it kept more "um" and repeated words than before, 63 against 43.

**Measured, the version here,** which changes a word only on stronger evidence and needs no answers. Its weights were set on the
recordings above and on two others, then it was run on six new ones:

| Speech | Words | Wrong before | Wrong after | Right words made wrong |
|---|---|---|---|---|
| Four video clips | 2,597 | 89 (3.4%) | 71 (2.7%) | 13 |
| Two casual chats | 2,546 | 356 (14.0%) | 308 (12.1%) | 37 |
| All | 5,143 | 445 (8.7%) | 379 (7.4%) | 50 |

One caution: the weights and the limit were frozen before these transcripts were opened, but the choice to ship this variant, without
an assistant's answers, was made after seeing the scores. A close variant that was frozen and scored once got 383 to 385.

**How many are real mistakes.** Claude sorted the differences that the frozen variant left in the four video clips, by what
the listeners heard and by meaning. 15 were real mistakes, 18 were unclear, 26 were places where the human captions were wrong or
tidied, and 14 were only spelling. So the true rate there is between 1 word in 173 and 1 in 79. Nobody has listened to settle it.

**How much the page catches.** On those four clips it held 14 of the 15 real mistakes, at about 12 places per minute of video. The top
5 per minute held 8 of the 15. The full-page figure was worked out after the scores were seen. So go through the whole page.
It cannot list a word that every model hears the same wrong way. It adds about 65 to 110 seconds of listening per minute of speech.

**Not checked:** the correction pass on a clip with a script, real voices in noisy rooms, and whether the suggested take is the
best performance. Nobody checked any of the accuracy numbers by ear. Nothing checks how wide a caption is on screen, and a cut inside
unbroken speech is only warned about. Read the captions against the sound before you publish.

    python3 test_roughcut.py         # a few minutes. A test that needs a Mac or Lean 4 prints SKIP where that is missing
    lean proofs/RoughCut.lean
    lean proofs/Fix.lean

Lean 4 is installed with [elan](https://github.com/leanprover/elan), which puts it in ~/.elan/bin.
