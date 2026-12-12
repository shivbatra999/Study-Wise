# Mutation testing (P3 §4.5: test strength)

Coverage shows which lines the tests run. Mutation testing shows whether they would *notice* a change. Small changes
(mutants) are made to the code, the whole test suite runs on each one, and a mutant counts as **killed** if any test
fails. Score = killed / mutants.

Run on 10 Dec 2026, `main` at `453af1d` (tag `p3`). No test or code was changed for this run.

## Result

| Module | Owner | Mutants | Killed | Survived | Timed out | Score | Score without equivalent mutants |
|---|---|---|---|---|---|---|---|
| `backend/studywise/quiz_checker.py` | Malik | 81 | 76 | 5 | 0 | **93.8%** | 97.4% (76 / 78) |
| `backend/studywise/answer_service.py` | Lokesh | 129 | 127 | 2 | 0 | **98.4%** | 98.4% (127 / 129) |
| **Both** | | **210** | **203** | **7** | **0** | **96.7%** | **98.1% (203 / 207)** |

Every killed mutant was killed by a failing test. None were killed by an error, a timeout or a crash.

## Surviving mutants

| # | Module, line | Mutation | Why the tests miss it |
|---|---|---|---|
| 1 | `quiz_checker.py:35` | `len(set(normalized)) != 4` → `< 4` | **Equivalent.** Line 28 has already ensured exactly 4 options, so the set has at most 4 entries and `!= 4` means the same as `< 4`. |
| 2 | `quiz_checker.py:41` | `type(source) != int` → `is not int` | **Equivalent.** For a type object, `!=` and `is not` give the same answer. |
| 3 | `quiz_checker.py:38` | `type(correct_index) != int` → `is not int` | **Equivalent.** Same reason as 2. |
| 4 | `quiz_checker.py:28` | `len(options) != 4` → `< 4` | **Real gap, in the assertion.** A 5-option question is still rejected, but by the duplicate check (5 distinct options, a set of 5, "not 4"). `test_option_count` only checks that *some* reason string comes back, so it can't tell which rule rejected it. |
| 5 | `quiz_checker.py:28` | `len(options) != 4` → `> 4` | **Real gap, same cause.** A 3-option question is rejected by the duplicate check instead. Checking the reason text (`== "must have exactly 4 options"`) would kill 4 and 5. |
| 6 | `answer_service.py:29` | `PASSAGE_CHAR_LIMIT = 3000` → `2999` | **Not specified, so nothing to pin.** The page-cap test (`test_answer_service.py:154`) imports `PASSAGE_CHAR_LIMIT` and checks the cut happens at whatever the constant is, so it can't notice the constant changing. P2 fixes no number here (the test's oracle is ADR-04's small context window), so no oracle could pin 3,000. |
| 7 | `answer_service.py:29` | `PASSAGE_CHAR_LIMIT = 3000` → `3001` | Same as 6. |

The question checker still rejects every bad question it is tested on. The only real gap is in how precisely its
tests say *why*. Mutants 4 and 5 are the issue raised in the review of #67 ("tests only check that some reason comes back").

## How to reproduce

The tool is **cosmic-ray 8.9.0**, with Python 3.14.3 and pytest 9.2.0. It isn't in `requirements.txt` because the app
doesn't need it.
mutmut 3.10.0 was tried first, but it found no tests covering any mutant. It names mutated code after the file path
(`backend.studywise...`), while the tests import the package as `studywise`. cosmic-ray edits the file in place, so it
works with this layout.

Run from the repository root, in a clean checkout (cosmic-ray edits the module in place and restores it after each
mutant):

```bash
pip install -r requirements.txt cosmic-ray==8.9.0
cosmic-ray baseline docs/p3/mutation/quiz_checker.toml          # the unmutated suite must pass first
cosmic-ray init docs/p3/mutation/quiz_checker.toml qc.sqlite
cosmic-ray exec docs/p3/mutation/quiz_checker.toml qc.sqlite
cr-report qc.sqlite                                             # totals and every surviving mutant
# the same three steps with answer_service.toml for answer_service.py
```

Each mutant runs the **whole** suite (`tests/`) with `-x`, so any test anywhere can kill it. The runs took 93 s and
173 s on a MacBook Pro M3 Pro (18 GB).
