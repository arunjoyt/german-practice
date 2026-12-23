-- A spelling mistake of an accepted answer is wrong, with no tutor check (SPEC v1.32 §6.4).
-- exact_spelling stays for old turns: it was a correct answer before spelling counted.
ALTER TABLE turns DROP CONSTRAINT turns_checked_by_check;
ALTER TABLE turns ADD CONSTRAINT turns_checked_by_check
    CHECK (checked_by IN ('exact', 'spelling', 'exact_spelling', 'tutor', 'none', 'gave_up'));
