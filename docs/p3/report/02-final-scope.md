# 2 Final scope

## 2.1 Delivered scope

| Req ID | Requirement, in one line | Delivered? |
|---|---|---|
| FR-01 | Import a PDF into a chosen course | Yes |
| FR-02 | Import a PowerPoint (.pptx) into a chosen course | Yes |
| FR-03 | Reject a file with no extractable text, naming it | Yes |
| FR-04 | Create a course with a name of the student's choice | Yes |
| FR-05 | Courses and materials survive closing and reopening | Yes |
| FR-06 | Remove a material so it is no longer used | Yes |
| FR-07 | Answer only from the selected course's passages | Yes |
| FR-08 | Show file and page or slide for every passage used | Yes |
| FR-09 | Refuse when no material in the course covers the question | Yes |
| FR-10 | Multiple-choice quiz of 1 to 20 questions | Partly (20-question requests come back short; defect D6) |
| FR-11 | Short-answer questions with a model answer (COULD) | No |
| FR-12 | Limit quiz questions to the chosen materials | Yes |
| FR-13 | Report the score out of the total | Yes |
| FR-14 | Show each correct answer with its source | Yes |
| FR-15 | Tell the student, with steps, when the runtime is not running | Yes |
| FR-16 | Reject a file that cannot be opened, naming it | Yes |
| FR-17 | Keep each submitted quiz and its score for later review | Yes |
| FR-18 | Replace a material with the same name only after confirmation | Yes |
| QR-01 | 90% of answers within 20 s on the reference laptop | Partly (met on 24 GB and 18 GB Macs; not met CPU-only; reference laptop not tested) |
| QR-02 | 50-page PDF ready within 90 s | Yes |
| QR-03 | 17 of 20 benchmark answers correct and supported | No (9/20) |
| QR-04 | 24 of 30 quiz questions with exactly one defensible answer | No (11/30) |
| QR-05 | 4 of 5 first-time testers get a cited answer in 10 minutes | No (not measured) |
| CON-01 | Nothing leaves the device | Partly (loopback binding and proxy handling built and tested; no traffic capture run) |
| CON-02 | No paid service, subscription or key | Yes |
| CON-03 | Runs on student laptops without a discrete GPU | Partly (runs; too slow CPU-only for QR-01) |
| CON-04 | Only freely licensed components | Yes |

## 2.2 Dropped or deferred, and why

| Req ID | What we dropped or deferred | Why, and what we did instead |
|---|---|---|
| FR-11 | Short-answer quizzes | COULD priority, and Q6 (how to mark them) was never settled. Multiple choice covers UC-03; the UI says short answer is not available yet. |
| UC-06 | Guided first-time setup | Depends on Q5 (who installs the model). The README gives the steps for macOS/Linux and Windows, and the FR-15 banner tells the student what to run. |
| QR-05 | Usability sessions with five non-team students | Not run in the time left. The Windows clean clone is the only first-time-use evidence; QR-05 stays unmeasured. |
| QR-01 (reference laptop) | 16 GB reference-laptop measurement | The benchmark was not run on Lavanya's 16 GB laptop, the one machine matching the reference specification, and the 8 GB laptop is gone. Measured on stronger and weaker machines instead and reported both. |
| Q1 / CH-19 | Labelled general-knowledge answers | Team decision: the system stays materials-only, so FR-07/FR-09 and SH3 (academic integrity) stand as baselined. |
