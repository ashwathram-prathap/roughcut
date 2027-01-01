/-! Model of `new_time`, `gaps`, `read_cut`, `phrases`, `captions`, `within`, `word_times` and the joining step of `choose` in roughcut. Times are whole frames, `keep` is the list of
(start, stop) sections left in the cut. The first theorems need auto-editor's sections to be in order and
not overlap; `accepted_is_valid` below proves `read_cut` refuses the timeline otherwise. -/

abbrev Cut := List (Nat × Nat)

/-- Natural subtraction stops at 0, which is Python's `max(0, min(t, b) - a)`. -/
def newTime (t : Nat) : Cut → Nat
  | [] => 0
  | (a, b) :: rest => (min t b - a) + newTime t rest

def gaps (at_ total : Nat) : Cut → Cut
  | [] => if total > at_ then [(at_, total)] else []
  | (a, b) :: rest => if a > at_ then (at_, a) :: gaps b total rest else gaps b total rest

def len : Cut → Nat
  | [] => 0
  | (a, b) :: rest => (b - a) + len rest

/-- In order, not overlapping, between `lo` and `total`. -/
def Valid (lo total : Nat) : Cut → Prop
  | [] => lo ≤ total
  | (a, b) :: rest => lo ≤ a ∧ a ≤ b ∧ Valid b total rest

/-- Later in the clip is never earlier in the cut. -/
theorem monotone (keep : Cut) {s t : Nat} (h : s ≤ t) : newTime s keep ≤ newTime t keep := by
  induction keep with
  | nil => simp [newTime]
  | cons x r ih => obtain ⟨a, b⟩ := x; simp only [newTime]; omega

theorem valid_le {total : Nat} (keep : Cut) : ∀ {lo}, Valid lo total keep → lo ≤ total := by
  induction keep with
  | nil => intro lo h; exact h
  | cons x r ih => obtain ⟨a, b⟩ := x; intro lo h; have := ih h.2.2; have := h.1; have := h.2.1; omega

/-- Before a section starts, nothing of it or of later ones has been kept. -/
theorem zero_before {total t : Nat} (keep : Cut) : ∀ {lo}, Valid lo total keep → t ≤ lo → newTime t keep = 0 := by
  induction keep with
  | nil => intros; rfl
  | cons x r ih =>
    obtain ⟨a, b⟩ := x; intro lo h ht
    have h1 := h.1; have h2 := h.2.1
    have := ih h.2.2 (by omega : t ≤ b)
    simp only [newTime]; omega

/-- The end of the clip lands on the length of the cut. -/
theorem end_is_kept {total : Nat} (keep : Cut) : ∀ {lo}, Valid lo total keep → newTime total keep = len keep := by
  induction keep with
  | nil => intros; rfl
  | cons x r ih =>
    obtain ⟨a, b⟩ := x; intro lo h
    have := ih h.2.2; have := valid_le r h.2.2
    simp only [newTime, len]; omega

theorem parts_sum {total : Nat} (keep : Cut) : ∀ {lo}, Valid lo total keep →
    lo + len keep + len (gaps lo total keep) = total := by
  induction keep with
  | nil => intro lo h; have : lo ≤ total := h; simp only [gaps]; split <;> simp only [len] <;> omega
  | cons x r ih =>
    obtain ⟨a, b⟩ := x; intro lo h
    have h1 := h.1; have h2 := h.2.1; have := ih h.2.2
    simp only [gaps]; split <;> simp only [len] <;> omega

/-- Kept plus removed time is the whole clip. -/
theorem conserved {total : Nat} {keep : Cut} (h : Valid 0 total keep) :
    newTime total keep + len (gaps 0 total keep) = total := by
  have := parts_sum keep h; have := end_is_kept keep h; omega

/-- Inside a kept section the cut runs at normal speed: d frames later is d frames later. -/
theorem normal_speed {total a b d : Nat} (keep : Cut) : ∀ {lo}, Valid lo total keep → (a, b) ∈ keep → a + d ≤ b →
    newTime (a + d) keep = newTime a keep + d := by
  induction keep with
  | nil => intro lo _ m; simp at m
  | cons x r ih =>
    obtain ⟨p, q⟩ := x; intro lo h m hd
    have h2 := h.2.1
    rcases List.mem_cons.mp m with e | m
    · obtain ⟨rfl, rfl⟩ := Prod.mk.inj e
      have := zero_before r h.2.2 hd
      have := zero_before r h.2.2 (by omega : a ≤ b)
      simp only [newTime]; omega
    · have := ih h.2.2 m hd
      have : ∀ {l : Cut} {lo}, Valid lo total l → (a, b) ∈ l → lo ≤ a := by
        intro l; induction l with
        | nil => intro lo _ m; simp at m
        | cons y l ih2 =>
          obtain ⟨u, v⟩ := y; intro lo h m
          have := h.1; have := h.2.1
          rcases List.mem_cons.mp m with e | m
          · obtain ⟨rfl, rfl⟩ := Prod.mk.inj e; assumption
          · have := ih2 h.2.2 m; omega
      have := this h.2.2 m
      simp only [newTime]; omega

/-! ## The three steps around the map: reading the timeline, joining phrases, timing captions -/

/-- `read_cut`: (offset, start, length) of each clip, already checked to be whole frames. -/
def readCut (total : Nat) (at_ lo : Int) : List (Int × Int × Int) → Option Cut
  | [] => some []
  | (o, s, l) :: rest =>
    if o = at_ ∧ lo ≤ s ∧ 1 ≤ l ∧ s + l ≤ total then
      (readCut total (at_ + l) (s + l) rest).map ((s.toNat, (s + l).toNat) :: ·)
    else none

theorem readCut_from {total : Nat} (clips) : ∀ {at_ lo : Int} {keep}, 0 ≤ lo → lo ≤ total →
    readCut total at_ lo clips = some keep → Valid lo.toNat total keep := by
  induction clips with
  | nil => intro at_ lo keep h0 h1 h; simp [readCut] at h; subst h; simp only [Valid]; omega
  | cons c r ih =>
    obtain ⟨o, s, l⟩ := c
    intro at_ lo keep h0 h1 h
    simp only [readCut] at h
    split at h
    · rename_i ok
      simp only [Option.map_eq_some_iff] at h
      obtain ⟨k, hk, rfl⟩ := h
      have := ih (by omega) (by omega) hk
      simp only [Valid]
      exact ⟨by omega, by omega, this⟩
    · simp at h

/-- Every timeline the tool accepts is a cut all the theorems above apply to. -/
theorem accepted_is_valid {total : Nat} {clips} {keep : Cut} (h : readCut total 0 0 clips = some keep) :
    Valid 0 total keep := readCut_from clips (by omega) (by omega) h

/-- `phrases`, with the pause limit in whole frames; (c, d) is the phrase being grown. -/
def join (p : Nat) (c d : Nat) : Cut → Cut
  | [] => [(c, d)]
  | (a, b) :: rest => if a - d < p then join p c b rest else (c, d) :: join p a b rest

def phrases (p : Nat) : Cut → Cut
  | [] => []
  | (a, b) :: rest => join p a b rest

theorem join_ok {p total : Nat} (keep : Cut) : ∀ {lo c d}, lo ≤ c → c ≤ d → Valid d total keep →
    Valid lo total (join p c d keep) ∧ (∃ y ∈ join p c d keep, y.1 ≤ c ∧ d ≤ y.2) ∧
    ∀ x ∈ keep, ∃ y ∈ join p c d keep, y.1 ≤ x.1 ∧ x.2 ≤ y.2 := by
  induction keep with
  | nil => intro lo c d h1 h2 h; simp only [Valid] at h; simp [join, Valid, h1, h2, h]
  | cons x r ih =>
    obtain ⟨a, b⟩ := x
    intro lo c d h1 h2 h
    simp only [Valid] at h
    simp only [join]
    split
    · obtain ⟨v, ⟨y, hy, y1, y2⟩, w⟩ := ih (lo := lo) (c := c) (d := b) h1 (by omega) h.2.2
      refine ⟨v, ⟨y, hy, y1, by omega⟩, ?_⟩
      intro x hx
      rcases List.mem_cons.1 hx with rfl | hx
      · exact ⟨y, hy, by simp only; omega, y2⟩
      · exact w x hx
    · obtain ⟨v, ⟨y, hy, y1, y2⟩, w⟩ := ih (lo := d) (c := a) (d := b) h.1 h.2.1 h.2.2
      refine ⟨⟨h1, h2, v⟩, ⟨(c, d), by simp, Nat.le_refl _, Nat.le_refl _⟩, ?_⟩
      intro x hx
      rcases List.mem_cons.1 hx with rfl | hx
      · exact ⟨y, List.mem_cons_of_mem _ hy, y1, y2⟩
      · obtain ⟨z, hz, q⟩ := w x hx; exact ⟨z, List.mem_cons_of_mem _ hz, q⟩

/-- Phrases are in order without overlap, and every kept section lies whole inside one: nothing said is left unheard. -/
theorem phrases_cover {p total : Nat} {keep : Cut} (h : Valid 0 total keep) :
    Valid 0 total (phrases p keep) ∧ ∀ x ∈ keep, ∃ y ∈ phrases p keep, y.1 ≤ x.1 ∧ x.2 ≤ y.2 := by
  cases keep with
  | nil => exact ⟨h, by simp⟩
  | cons x r =>
    obtain ⟨a, b⟩ := x
    simp only [Valid] at h
    obtain ⟨v, ⟨y, hy, q⟩, w⟩ := join_ok (p := p) r h.1 h.2.1 h.2.2
    refine ⟨v, ?_⟩
    intro x hx
    rcases List.mem_cons.1 hx with rfl | hx
    · exact ⟨y, hy, q⟩
    · exact w x hx

/-- Caption starts in `captions`; the list holds each caption's (first word start, last word end) in the cut. -/
def starts (total next : Nat) : Cut → List Nat
  | [] => []
  | (x, _) :: rest => let s := min (max x next) (total - (rest.length + 1)); s :: starts total (s + 1) rest

/-- `hold` is the shortest showing time in frames. -/
def ends (hold total : Nat) : Cut → List Nat → Cut
  | (_, y) :: rest, s :: more => (s, min (max y (s + hold)) (more.head?.getD total)) :: ends hold total rest more
  | _, _ => []

def captions (hold total : Nat) (words : Cut) : Cut := ends hold total words (starts total 0 words)

/-- In order, each shown for at least a frame, none overlapping, all inside the cut. -/
def Shown (lo total : Nat) : Cut → Prop
  | [] => lo ≤ total
  | (a, b) :: rest => lo ≤ a ∧ a < b ∧ Shown b total rest

theorem captions_from {hold total : Nat} (hh : 1 ≤ hold) (words : Cut) : ∀ {next}, next + words.length ≤ total →
    (∀ lo, lo ≤ (starts total next words).head?.getD total → Shown lo total (ends hold total words (starts total next words))) ∧
    next ≤ (starts total next words).head?.getD total ∧ (ends hold total words (starts total next words)).length = words.length := by
  induction words with
  | nil => intro next h; simp [starts, ends, Shown] at *; exact h
  | cons w r ih =>
    obtain ⟨x, y⟩ := w
    intro next h
    simp only [List.length_cons] at h
    obtain ⟨i1, i2, i3⟩ := ih (next := min (max x next) (total - (r.length + 1)) + 1) (by omega)
    simp only [starts, ends, List.head?_cons, Option.getD_some, List.length_cons, i3]
    refine ⟨?_, by omega, trivial⟩
    intro lo hlo
    simp only [Shown]
    exact ⟨hlo, by omega, i1 _ (by omega)⟩

/-- As long as there are not more captions than frames, which the code checks. -/
theorem captions_shown {hold total : Nat} (hh : 1 ≤ hold) (words : Cut) (h : words.length ≤ total) :
    Shown 0 total (captions hold total words) ∧ (captions hold total words).length = words.length := by
  have := captions_from hh words (next := 0) (total := total) (by omega)
  exact ⟨this.1 0 (Nat.zero_le _), this.2.2⟩

/-- The part of the cut between two frames of the clip: `within`. -/
def within (lo hi : Nat) : Cut → Cut
  | [] => []
  | (a, b) :: rest => if max a lo < min b hi then (max a lo, min b hi) :: within lo hi rest else within lo hi rest

theorem valid_from {total : Nat} (keep : Cut) {l m : Nat} (h : l ≤ m) (v : Valid m total keep) : Valid l total keep := by
  cases keep with
  | nil => simp only [Valid] at *; omega
  | cons x r => obtain ⟨a, b⟩ := x; simp only [Valid] at *; exact ⟨by omega, v.2⟩

/-- A chosen take is still a proper cut, so the theorems above apply to it. -/
theorem within_valid {total lo hi : Nat} (keep : Cut) : ∀ {l}, Valid l total keep → Valid l total (within lo hi keep) := by
  induction keep with
  | nil => intro l h; exact h
  | cons x r ih =>
    obtain ⟨a, b⟩ := x; intro l h
    have h1 := h.1; have h2 := h.2.1; have i := ih h.2.2
    simp only [within]; split
    · simp only [Valid]; exact ⟨by omega, by omega, valid_from _ (by omega) i⟩
    · exact valid_from _ (by omega) i

/-- It holds exactly the frames the rough cut had kept between its two ends: none lost, none added. -/
theorem within_len {lo hi : Nat} (h : lo ≤ hi) (keep : Cut) :
    newTime lo keep + len (within lo hi keep) = newTime hi keep := by
  induction keep with
  | nil => rfl
  | cons x r ih =>
    obtain ⟨a, b⟩ := x
    simp only [within, newTime]; split <;> (try simp only [len]) <;> omega

def shift (d : Nat) (c : Cut) : Cut := c.map fun g => (g.1 + d, g.2 + d)

theorem shown_shift {d total : Nat} (c : Cut) : ∀ {lo}, Shown lo total c → Shown (lo + d) (total + d) (shift d c) := by
  induction c with
  | nil => intro lo h; simp only [shift, List.map_nil, Shown] at *; omega
  | cons x r ih =>
    obtain ⟨a, b⟩ := x; intro lo h
    simp only [shift, List.map_cons, Shown] at *
    exact ⟨by omega, by omega, ih h.2.2⟩

/-- Captions of one take followed by those of the next, moved along by the first take's length. -/
theorem join_shown {m total : Nat} (c d : Cut) : ∀ {lo}, Shown lo m c → Shown m total d → Shown lo total (c ++ d) := by
  induction c with
  | nil =>
    intro lo h k; simp only [Shown, List.nil_append] at *
    cases d with
    | nil => simp only [Shown] at *; omega
    | cons y s => obtain ⟨a, b⟩ := y; simp only [Shown] at *; exact ⟨by omega, k.2⟩
  | cons x r ih => obtain ⟨a, b⟩ := x; intro lo h k; simp only [List.cons_append, Shown] at *; exact ⟨h.1, h.2.1, ih h.2.2 k⟩

/-- Each take is (its length, its captions' words). `at_` is where it starts in the final cut. -/
def joined (hold at_ : Nat) : List (Nat × Cut) → Cut
  | [] => []
  | (n, words) :: rest => shift at_ (captions hold n words) ++ joined hold (at_ + n) rest

def size : List (Nat × Cut) → Nat
  | [] => 0
  | (n, _) :: rest => n + size rest

/-- However many takes, in whatever order: captions in order, none overlapping, all inside the final cut. -/
theorem joined_shown {hold : Nat} (hh : 1 ≤ hold) (takes : List (Nat × Cut)) : ∀ {at_},
    (∀ t ∈ takes, t.2.length ≤ t.1) → Shown at_ (at_ + size takes) (joined hold at_ takes) := by
  induction takes with
  | nil => intro at_ _; simp [joined, size, Shown]
  | cons x r ih =>
    obtain ⟨n, words⟩ := x; intro at_ h
    have one := shown_shift (d := at_) _ (captions_shown hh words (h (n, words) (by simp))).1
    have two := ih (at_ := at_ + n) (fun t m => h t (by simp [m]))
    simp only [joined, size]
    rw [← Nat.add_assoc]
    refine join_shown _ _ ?_ two
    simpa [Nat.add_comm] using one

/-- `word_times`: (mark on the first sound, mark on the last sound) of each word, in hundredths of a second, to (start, end).
`last` is the latest mark so far. The code starts it at 20, so its -1 for "no mark" acts like 0 here. -/
def wordTimes (last : Nat) : Cut → Cut
  | [] => []
  | (f, s) :: rest =>
    let more := wordTimes (max (max f last) s) rest
    (min (max f last) (max (last + 10) (max f last - 30)),
     min (max (max f last) s + 10) (more.head?.elim (max (max f last) s + 10) (·.1))) :: more

/-- Words come in order, none ends before it starts, and none runs into the next. -/
def InOrder (lo : Nat) : Cut → Prop
  | [] => True
  | (a, b) :: rest => lo ≤ a ∧ a ≤ b ∧ InOrder b rest

theorem inOrder_from {l m : Nat} (c : Cut) (v : InOrder l c) (h : ∀ x, c.head? = some x → m ≤ x.1) : InOrder m c := by
  cases c with
  | nil => trivial
  | cons x r => obtain ⟨a, b⟩ := x; exact ⟨h (a, b) rfl, v.2⟩

/-- Whatever marks whisper gives, even out of order or missing. -/
theorem words_in_order (marks : Cut) : ∀ last, InOrder last (wordTimes last marks) ∧ (wordTimes last marks).length = marks.length := by
  induction marks with
  | nil => intro last; exact ⟨trivial, rfl⟩
  | cons x r ih =>
    obtain ⟨f, s⟩ := x; intro last
    obtain ⟨o, n⟩ := ih (max (max f last) s)
    simp only [wordTimes, List.length_cons, n, and_true, InOrder]
    cases e : wordTimes (max (max f last) s) r with
    | nil => simp only [List.head?_nil, Option.elim_none, InOrder, and_true]; omega
    | cons y t =>
      obtain ⟨a, b⟩ := y
      rw [e] at o
      simp only [InOrder] at o
      simp only [List.head?_cons, Option.elim_some, InOrder]
      exact ⟨by omega, by omega, by omega, o.2⟩

/-- Each word starts at its own first mark or up to 0.3 s before it. -/
def Near : Cut → Cut → Prop
  | [], [] => True
  | (f, _) :: marks, (a, _) :: words => a ≤ f ∧ f ≤ a + 30 ∧ Near marks words
  | _, _ => False

/-- When the marks are in order, a word starts at its own mark or up to 0.3 s before it. -/
theorem words_near (marks : Cut) : ∀ last, InOrder last marks →
    Near marks (wordTimes last marks) := by
  induction marks with
  | nil => intro last _; trivial
  | cons x r ih =>
    obtain ⟨f, s⟩ := x; intro last h
    simp only [InOrder] at h
    simp only [wordTimes, Near]
    refine ⟨by omega, by omega, ih _ ?_⟩
    · have : max (max f last) s = s := by omega
      rw [this]; exact h.2.2

/-! Clock text. Frame `f` at `n/d` frames a second is shown as minutes and hundredths of a second. It is rounded once
to the nearest hundredth and then split, so the seconds never read 60.00. -/
def hundredths (f n d : Nat) : Nat := (200 * f * d + n) / (2 * n)
def clock (f n d : Nat) : Nat × Nat := (hundredths f n d / 6000, hundredths f n d % 6000)

/-- The seconds shown are under 60.00. -/
theorem clock_under_a_minute (f n d : Nat) : (clock f n d).2 < 6000 := Nat.mod_lt _ (by decide)

/-- Minutes and seconds together are the rounded time: nothing is lost in the split. -/
theorem clock_whole (f n d : Nat) : (clock f n d).1 * 6000 + (clock f n d).2 = hundredths f n d := by
  simp only [clock]; omega

/-- The time shown is the nearest hundredth: at most half a hundredth from the true time `100 * f * d / n`. -/
theorem clock_nearest (f n d : Nat) (h : 0 < n) :
    2 * n * hundredths f n d ≤ 200 * f * d + n ∧ 200 * f * d + n < 2 * n * hundredths f n d + 2 * n := by
  have a := Nat.div_add_mod (200 * f * d + n) (2 * n)
  have b := Nat.mod_lt (200 * f * d + n) (show 0 < 2 * n by omega)
  simp only [hundredths]; omega

/-- A later frame never shows an earlier time. -/
theorem clock_in_order (n d : Nat) {f g : Nat} (h : f ≤ g) : hundredths f n d ≤ hundredths g n d := by
  apply Nat.div_le_div_right
  have := Nat.mul_le_mul_right d (Nat.mul_le_mul_left 200 h); omega

#print axioms monotone
#print axioms conserved
#print axioms normal_speed
#print axioms accepted_is_valid
#print axioms phrases_cover
#print axioms captions_shown
#print axioms within_valid
#print axioms within_len
#print axioms joined_shown
#print axioms words_in_order
#print axioms words_near
#print axioms clock_under_a_minute
#print axioms clock_whole
#print axioms clock_nearest
#print axioms clock_in_order

def pairs : List Nat → Cut
  | a :: b :: r => (a, b) :: pairs r
  | _ => []

def triples : List Int → List (Int × Int × Int)
  | a :: b :: c :: r => (a, b, c) :: triples r
  | _ => []

def flat (c : Cut) : String := " ".intercalate (c.flatMap (fun g => [toString g.1, toString g.2]))

/-- Each input line is a letter, then numbers; prints the model's answer to compare with Python.
m: total, t, sections. r: total, clips. p: pause, sections. c: hold, total, (start, end) of each caption's words.
w: lo, hi, sections. j: hold, then for each take its length, how many numbers follow, and those (start, end) numbers.
d: the two marks of each word, -1 for none. -/
partial def takesOf : List Nat → List (Nat × Cut)
  | n :: k :: r => (n, pairs (r.take k)) :: takesOf (r.drop k)
  | _ => []

def main : IO Unit := do
  for line in (← (← IO.getStdin).readToEnd).splitOn "\n" do
    let w := line.splitOn " "
    let xs := w.tail.filterMap String.toNat?
    match w.head?, xs with
    | some "m", total :: t :: xs => IO.println s!"{newTime t (pairs xs)} {flat (gaps 0 total (pairs xs))}"
    | some "r", total :: _ =>
      match readCut total 0 0 (triples (w.tail.tail.filterMap String.toInt?)) with
      | none => IO.println "refused"
      | some k => IO.println s!"kept {flat k}"
    | some "p", p :: xs => IO.println (flat (phrases p (pairs xs)))
    | some "w", lo :: hi :: xs => IO.println (flat (within lo hi (pairs xs)))
    | some "j", h :: xs => IO.println (flat (joined h 0 (takesOf xs)))
    | some "d", _ => IO.println (flat (wordTimes 20 (pairs (w.tail.filterMap (·.toInt?.map Int.toNat)))))
    | some "c", h :: total :: xs => IO.println (flat (captions h total (pairs xs)))
    | some "k", f :: n :: d :: _ => IO.println s!"{(clock f n d).1} {(clock f n d).2}"
    | _, _ => pure ()
