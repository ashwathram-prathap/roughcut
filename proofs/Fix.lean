/-! Model of `apply_fixes` in roughcut, the guard of the correction pass. `words` are the caption words, a place is (first, stop, heard, answer):
words first..stop-1, every reading a listener gave there, and the chosen text, or `none` to ask a person. An output word carries `some k` if it
is caption word k copied, and `none` if it is new. `split` and `join` are Python's `text.split()` and `" ".join`. Nothing about them is assumed. -/

structure Place where
  first : Nat
  stop : Nat
  heard : List String
  answer : Option String

abbrev Out := List (String × Option Nat)

/-- Caption words lo..hi-1, copied. -/
def copy (words : List String) (lo hi : Nat) : Out :=
  (List.range' lo (hi - lo)).map fun k => (words.getD k "", some k)

/-- Whether the place keeps the words it has: nothing was chosen, or what was chosen is what is written. -/
def keeps (join : List String → String) (words : List String) (p : Place) : Bool :=
  match p.answer with
  | none => true
  | some a => a == join ((words.drop p.first).take (p.stop - p.first))

def body (split : String → List String) (join : List String → String) (words : List String) (p : Place) : Out :=
  if keeps join words p then copy words p.first p.stop else (split (p.answer.getD "")).map fun w => (w, none)

def allowed (names : List String) (p : Place) : Bool :=
  match p.answer with
  | none => true
  | some a => p.heard.contains a || names.contains a

/-- `none` is the ValueError. -/
def fix (split : String → List String) (join : List String → String) (names words : List String) : Nat → List Place → Option Out
  | at_, [] => if at_ ≤ words.length then some (copy words at_ words.length) else none
  | at_, p :: rest =>
    if at_ ≤ p.first ∧ p.first ≤ p.stop ∧ p.stop ≤ words.length ∧ allowed names p then
      (fix split join names words p.stop rest).map fun r => copy words at_ p.first ++ body split join words p ++ r
    else none

/-- Word k is in a place that was changed. -/
def changed (join : List String → String) (words : List String) (ps : List Place) (k : Nat) : Bool :=
  ps.any fun p => !keeps join words p && decide (p.first ≤ k) && decide (k < p.stop)

variable {split : String → List String} {join : List String → String} {names words : List String}

theorem copy_marks (lo hi : Nat) : (copy words lo hi).filterMap (·.2) = List.range' lo (hi - lo) := by
  simp [copy, List.filterMap_map, Function.comp_def]

theorem new_marks (l : List String) : (l.map fun w => (w, (none : Option Nat))).filterMap (·.2) = [] := by
  induction l with
  | nil => rfl
  | cons a t ih => simp

theorem places_later {ps : List Place} : ∀ {at_ out}, fix split join names words at_ ps = some out → at_ ≤ words.length ∧ ∀ p ∈ ps, at_ ≤ p.first := by
  induction ps with
  | nil => intro at_ out h; simp only [fix] at h; split at h <;> simp_all
  | cons p rest ih =>
    intro at_ out h; simp only [fix] at h; split at h
    · rename_i c
      cases hr : fix split join names words p.stop rest with
      | none => simp [hr] at h
      | some r =>
        have := ih hr
        refine ⟨by omega, ?_⟩
        intro q hq; rcases List.mem_cons.mp hq with rfl | hq
        · exact c.1
        · have := this.2 q hq; omega
    · simp at h

/-- Every caption word outside the changed places comes out once, in its old order, and no changed one does. -/
theorem untouched {ps : List Place} : ∀ {at_ out}, fix split join names words at_ ps = some out →
    out.filterMap (·.2) = (List.range' at_ (words.length - at_)).filter fun k => !changed join words ps k := by
  induction ps with
  | nil =>
    intro at_ out h; simp only [fix] at h; split at h
    · simp only [Option.some.injEq] at h; subst h; rw [copy_marks]; symm; exact List.filter_eq_self.mpr (by intro k _; rfl)
    · simp at h
  | cons p rest ih =>
    intro at_ out h; simp only [fix] at h; split at h
    · rename_i c
      obtain ⟨c1, c2, c3, _⟩ := c
      cases hr : fix split join names words p.stop rest with
      | none => simp [hr] at h
      | some r =>
        simp only [hr, Option.map_some, Option.some.injEq] at h; subst h
        have later := (places_later hr).2
        have e : List.range' at_ (words.length - at_) =
            List.range' at_ (p.first - at_) ++ List.range' p.first (p.stop - p.first) ++ List.range' p.stop (words.length - p.stop) := by
          have h1 := List.range'_append_1 (s := at_) (m := p.first - at_) (n := p.stop - p.first)
          have h2 := List.range'_append_1 (s := at_) (m := p.first - at_ + (p.stop - p.first)) (n := words.length - p.stop)
          rw [show at_ + (p.first - at_) = p.first by omega] at h1
          rw [show at_ + (p.first - at_ + (p.stop - p.first)) = p.stop by omega] at h2
          rw [h1, h2]; congr 1; omega
        rw [e, List.filter_append, List.filter_append, List.filterMap_append, List.filterMap_append, copy_marks, ih hr]
        have before : (List.range' at_ (p.first - at_)).filter (fun k => !changed join words (p :: rest) k) = List.range' at_ (p.first - at_) := by
          apply List.filter_eq_self.mpr
          intro k hk; have hk := List.mem_range'_1.mp hk
          simp only [changed, List.any_cons, Bool.not_eq_true', Bool.or_eq_false_iff, List.any_eq_false]
          refine ⟨by simp; intros; omega, ?_⟩
          intro q hq; have := later q hq; simp; intros; omega
        have after : (List.range' p.stop (words.length - p.stop)).filter (fun k => !changed join words (p :: rest) k) =
            (List.range' p.stop (words.length - p.stop)).filter (fun k => !changed join words rest k) := by
          apply List.filter_congr
          intro k hk; have hk := List.mem_range'_1.mp hk
          have : (!keeps join words p && decide (p.first ≤ k) && decide (k < p.stop)) = false := by simp; intros; omega
          simp only [changed, List.any_cons, this, Bool.false_or]
        have mid : (body split join words p).filterMap (·.2) = (List.range' p.first (p.stop - p.first)).filter fun k => !changed join words (p :: rest) k := by
          unfold body; split
          · rename_i hk
            rw [copy_marks]; symm; apply List.filter_eq_self.mpr
            intro k hr'; have hr' := List.mem_range'_1.mp hr'
            simp only [changed, List.any_cons, hk, Bool.not_true, Bool.false_and, Bool.false_or, Bool.not_eq_true', List.any_eq_false]
            intro q hq; have := later q hq; simp; intros; omega
          · rename_i hk
            rw [new_marks]; symm; apply List.filter_eq_nil_iff.mpr
            intro k hr'; have hr' := List.mem_range'_1.mp hr'
            have : (!keeps join words p && decide (p.first ≤ k) && decide (k < p.stop)) = true := by simp [hk]; omega
            simp only [changed, List.any_cons, this, Bool.true_or]; decide
        rw [before, after, mid]
    · simp at h

/-- A copied word is the caption's own word, letter for letter. -/
theorem copied_exactly {ps : List Place} : ∀ {at_ out}, fix split join names words at_ ps = some out → ∀ t k, (t, some k) ∈ out → words[k]? = some t := by
  have one : ∀ lo hi, hi ≤ words.length → ∀ t k, (t, some k) ∈ copy words lo hi → words[k]? = some t := by
    intro lo hi hh t k h
    simp only [copy, List.mem_map, Prod.mk.injEq, Option.some.injEq] at h
    obtain ⟨m, hm, rfl, rfl⟩ := h
    have hm := List.mem_range'_1.mp hm
    have : m < words.length := by omega
    simp [List.getD, List.getElem?_eq_getElem this]
  induction ps with
  | nil =>
    intro at_ out h; simp only [fix] at h; split at h
    · simp only [Option.some.injEq] at h; subst h; exact one _ _ (Nat.le_refl _)
    · simp at h
  | cons p rest ih =>
    intro at_ out h; simp only [fix] at h; split at h
    · rename_i c
      cases hr : fix split join names words p.stop rest with
      | none => simp [hr] at h
      | some r =>
        simp only [hr, Option.map_some, Option.some.injEq] at h; subst h
        intro t k hm; rcases List.mem_append.mp hm with hm | hm
        · rcases List.mem_append.mp hm with hm | hm
          · exact one _ _ (by omega) t k hm
          · unfold body at hm; split at hm
            · exact one _ _ (by omega) t k hm
            · simp at hm
        · exact ih hr t k hm
    · simp at h

/-- A new word comes from a chosen text that a listener heard at that place, or that is a given name. -/
theorem new_was_heard {ps : List Place} : ∀ {at_ out}, fix split join names words at_ ps = some out → ∀ t, (t, none) ∈ out →
    ∃ p ∈ ps, ∃ a, p.answer = some a ∧ (a ∈ p.heard ∨ a ∈ names) ∧ t ∈ split a := by
  induction ps with
  | nil =>
    intro at_ out h; simp only [fix] at h; split at h
    · simp only [Option.some.injEq] at h; subst h; intro t hm; simp [copy] at hm
    · simp at h
  | cons p rest ih =>
    intro at_ out h; simp only [fix] at h; split at h
    · rename_i c
      cases hr : fix split join names words p.stop rest with
      | none => simp [hr] at h
      | some r =>
        simp only [hr, Option.map_some, Option.some.injEq] at h; subst h
        intro t hm; rcases List.mem_append.mp hm with hm | hm
        · rcases List.mem_append.mp hm with hm | hm
          · simp [copy] at hm
          · unfold body at hm; split at hm
            · simp [copy] at hm
            · rename_i hk
              cases ha : p.answer with
              | none => simp [keeps, ha] at hk
              | some a =>
                have ok := c.2.2.2
                simp only [allowed, ha, Bool.or_eq_true, List.contains_iff_mem] at ok
                simp only [ha, Option.getD_some, List.mem_map, Prod.mk.injEq, and_true] at hm
                obtain ⟨w, hw, rfl⟩ := hm
                exact ⟨p, List.mem_cons_self, a, ha, ok, hw⟩
        · obtain ⟨q, hq, rest'⟩ := ih hr t hm
          exact ⟨q, List.mem_cons_of_mem _ hq, rest'⟩
    · simp at h

/-- If anything at all comes out, no answer was something nobody heard. So one bad answer stops the whole pass. -/
theorem bad_answer_stops {ps : List Place} {p : Place} {a : String} (hp : p ∈ ps) (ha : p.answer = some a) (h1 : a ∉ p.heard) (h2 : a ∉ names) :
    ∀ at_, fix split join names words at_ ps = none := by
  induction ps with
  | nil => simp at hp
  | cons q rest ih =>
    intro at_; simp only [fix]; split
    · rename_i c
      rcases List.mem_cons.mp hp with rfl | hp
      · have := c.2.2.2; simp [allowed, ha, h1, h2] at this
      · simp [ih hp]
    · rfl

/-- Asking everywhere gives the caption back unchanged. -/
theorem ask_changes_nothing {ps : List Place} {out : Out} (ask : ∀ p ∈ ps, p.answer = none) (h : fix split join names words 0 ps = some out) :
    out.filterMap (·.2) = List.range' 0 words.length := by
  rw [untouched h]; simp only [Nat.sub_zero]; apply List.filter_eq_self.mpr
  intro k _; simp only [changed, Bool.not_eq_true', List.any_eq_false]
  intro p hp; simp [keeps, ask p hp]

#print axioms untouched
#print axioms copied_exactly
#print axioms new_was_heard
#print axioms bad_answer_stops
#print axioms ask_changes_nothing

/-- One case a line, tab separated: names, words, then first, stop, heard, answer for each place. Lists are joined by |, and ? asks. -/
def main : IO Unit := do
  let input ← (← IO.getStdin).readToEnd
  let list (s : String) := if s == "." then [] else (s.splitOn "|").map fun x => if x == "-" then "" else x
  let rec places : List String → List Place
    | i :: j :: h :: a :: rest => ⟨i.toNat!, j.toNat!, list h, if a == "?" then none else some (if a == "-" then "" else a)⟩ :: places rest
    | _ => []
  for line in input.splitOn "\n" do
    if line != "" then
      match line.splitOn "\t" with
      | n :: w :: rest =>
        match fix (fun a => (a.splitOn " ").filter (· != "")) (String.intercalate " ") (list n) (list w) 0 (places rest) with
        | none => IO.println "stop"
        | some out => IO.println ("ok " ++ " ".intercalate (out.map fun (t, k) => t ++ "@" ++ (match k with | some k => toString k | none => "new")))
      | _ => IO.println "bad line"
