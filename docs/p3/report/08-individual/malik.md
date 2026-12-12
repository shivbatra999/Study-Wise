# §8 Individual evidence — Malik Coleman

I implemented the quiz question checker for ADR-05 in quiz_checker.py (PR #67, commit c882288). My implementation checks that each question has exactly four options, no blank or duplicate options, a valid answer index, and a valid source. I also wrote tests in tests/test_quiz_checker.py to verify these requirements, with all 36 of my original test cases passing.

One mistake I made was that my option-count tests only checked whether a question was rejected rather than checking why it was rejected. This was discovered during mutation testing (PR #74). The proposed fix is to check for the specific rejection reason instead of accepting any rejection.
