# P3 benchmark: the 20 benchmark questions through the real system

Owner: Nandhan Alahari. Requirements: QR-01 (answer time), FR-09 (off-topic refusal), and the material for QR-03
(answer correctness, scored by two reviewers).

## What it runs

`run_benchmark.py` builds the real Study-Wise system:
- a fresh, temporary `LocalStore`
- `OllamaGateway`
- `PassageIndex`
- `MaterialIngestor`
- `AnswerService`

It imports the two lecture decks, then asks the 20 questions in `docs/benchmark/benchmark.csv` followed by the 5
off-topic questions in `docs/benchmark/README.md`. Unlike spike S-01, which called Ollama directly, every question goes
through `AnswerService.ask`. The timed span (submission to complete answer, as QR-01 defines it) therefore includes:
- the question embedding
- the ADR-06 similarity gate
- the yes/no relevance call
- the answer call
- the ADR-05 citation repair call, when it runs

The cold start (the first question, which loads the model) is timed separately, as in S-01.

```bash
pip install -r requirements.txt
ollama pull llama3.2:3b && ollama pull nomic-embed-text      # the 3B default (ADR-04); never the 8B model here
python benchmark/run_benchmark.py --deck <folder>/SEKER_L13_L14_Use_Case_Analysis.pdf \
                                  --deck <folder>/SEKER_L15_L16_High_Level_Design.pdf
```

**The decks are instructor material and are not committed (SH2, CH-15).** Results go to `benchmark/results/`:
- `<date>_<machine>.csv`: one row per question, with the time, the number of model calls, refused or not, the pages
  cited, the pages retrieved, and the full answer for the QR-03 reviewers.
- `<date>_<machine>_summary.json`

## Results: 10 Dec 2026, next to 5 Dec

**Use the 10 Dec run.** The 5 Dec run predates two fixes to the extracted deck text (8374086 for R9, 5360c9f for the
font maps). They are the only changes to the answering, retrieval or import code between the two runs.

**Machine (both runs):**
- MacBook Pro (Mac17,9), Apple M5 Pro, **24 GB RAM**, macOS 27.0
- Ollama 0.40.19
- `llama3.2:3b` and `nomic-embed-text`
- Code: `main` at 159ff83 (10 Dec) and d4f3b7c (5 Dec)

**This is not the reference laptop.** P2 1.3 defines it as 16 GB RAM with no discrete GPU, and P2 uses it for every
performance measurement. A 24 GB M5 Pro is faster, so these times do not show that QR-01 holds on the reference laptop
or on an 8 GB laptop.

| Measure | **10 Dec** | 5 Dec | Lokesh's smoke-test preview (M3 Pro, 18 GB) | S-01 (M3 Air, 8 GB; P2 section 8) | Requirement |
|---|---|---|---|---|---|
| Import, both decks (71 pages) | 1.0 s + 0.9 s | 1.4 s + 1.2 s | 3.5 s together | 5.5 s (indexing only) | QR-02: 50 pages in 90 s |
| Cold start | 2.5 s | 3.4 s | n/a | 13.2 s | (not one of the 20) |
| Median answer | 1.62 s | 2.56 s | 4.1 s | 7.4 s | |
| **18th-fastest answer** | **2.34 s** | 3.66 s | 6.6 s | 15.1 s | QR-01: at most 20 s |
| Answers under 20 s | 20 / 20 | 20 / 20 | n/a | 20 / 20 | |
| Answered, not refused | 16 / 20 | 14 / 20 | 14 / 20 | n/a | |
| **Expected page cited** | **14 / 20** | 11 / 20 | 11 / 20 | n/a | QR-03 needs 17 / 20 correct *and* cited at the listed page |
| Expected page among the 3 retrieved | 16 / 20 | 16 / 20 | n/a | 17 / 20 | |
| **Off-topic refused** | **5 / 5**, all at the gate | 5 / 5, all at the gate | 5 / 5 | 4 / 5 | FR-09: 5 / 5 |

S-01 timed one model call per question. The app makes 2 calls (relevance check and answer) for every answered
question, and 3 when the citation repair runs. It is still faster here, because of the machine.

The 10 Dec times are also lower on questions whose answer did not change, so the speed difference between the two runs
is the state of the laptop and not the fixes.

**Per question, 10 Dec:**
- **Expected page cited (14):** B03, B05, B07, B08, B11 to B20
- **Answered, citing another page (2):**
  - B02 cited p.17 (expected p.6, not retrieved)
  - B09 cited p.4 (expected p.11, not retrieved)
- **Refused (4):**
  - B04 at the gate (best score 0.462; the expected page was not retrieved)
  - B06 and B10 by the ADR-06 relevance check (B10's expected page was not retrieved)
  - B01 after the ADR-05 citation repair still had no valid citation (3 model calls)

**Changed since 5 Dec (3):** B12 and B18 were refused by the relevance check, and B14 cited p.32. All three now cite
the expected page. All three are in the High-Level Design deck, whose text the fixes changed. No question got worse.

## Findings

1. **QR-01 and FR-09 pass on this machine. QR-03 cannot pass on this run:** it needs 17 answers citing the expected
   page, and 14 do. Two reviewers still have to score the 14 for correctness, so the final number is 14 or lower.
2. **Retrieval is the main cause of what is left.** For four of the six misses (B02, B04, B09, B10) the expected page
   was not among the three retrieved. For B01 and B06 it was, and the app still refused.
3. **The app's retrieval is one question behind the spike's:** 16/20 against 17/20, on the same decks and the same
   `top_k`. Two differences could explain it:
   - S-01 extracts with PyMuPDF and the app with pypdf. That switch is a licence decision and stays.
   - S-01 sends `nomic-embed-text` its task prefixes (`search_document:` for pages, `search_query:` for questions), and
     `PassageIndex` does not. The 0.55 gate was measured *with* the prefixes in S-01, so the app runs the gate on a
     slightly different score scale.

   Adding the prefixes is a two-line change in `PassageIndex`. It needs its own before-and-after run and a recheck of
   the gate against the 5 off-topic questions, so it is a candidate for after P3.
4. **The off-topic margin is thin.** OT3's best score rose from 0.538 to 0.550 (rounded) after the text fixes, just
   under the 0.55 gate. It is still refused, but a small text change could push it past the gate and leave it to the
   ADR-06 relevance check.
5. **The time budget is large.** The 18th-fastest answer used 2.3 of QR-01's 20 s on this machine and 6.6 s on the
   18 GB M3 Pro. On faster laptops, ADR-04's "retrieval fixes before a larger model" has room for more pages or a
   second retrieval pass. The 8 GB case is unmeasured with the app (below).

## Not measured

- **The 16 GB reference laptop:** no team member has reported running it there yet.
- **An 8 GB laptop with the app:** untested. S-01 measured an 8 GB MacBook Air with one model call per question. The app
  now makes a second call for every answered question (the ADR-06 relevance check) and sometimes a third (ADR-05 repair),
  so S-01's 15.1 s says nothing about the app on 8 GB. The 8 GB MacBook Air used for S-01 in P2 is no longer
  available to the team; Nandhan's MacBook Pro (24 GB) replaced it. Anyone with an 8 GB laptop can settle it by running
  this script there with `llama3.2:3b` only.
- **QR-03:** two reviewers must mark each 10 Dec answer in `docs/p3/qr03/qr03-scoring.csv` (`docs/benchmark/README.md`).
  "Expected page cited" here is only the citation half of that rule.
