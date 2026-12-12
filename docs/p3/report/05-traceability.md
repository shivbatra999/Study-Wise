# 5 End-to-end traceability

## 5.1 The matrix

| ID | Requirement or decision | Design element | Code | Evidence | Status |
|---|---|---|---|---|---|
| FR-01 | Import a PDF | MaterialIngestor | `ingest.py` (`extract_pdf_pages`, `ingest`) | N1, I1, I2; PR #50, #54 | OK |
| FR-02 | Import a PPTX | MaterialIngestor | `pptx_reader.py` (`extract_slides`) | D1, D9, D12; PR #64 | OK |
| FR-03 | Reject files with no text | MaterialIngestor | `ingest.py` | N7, I4 | OK |
| FR-04 | Create a course | CourseLibrary | `store.py` (`create_course`) | L1–L5, L19; PR #49 | OK |
| FR-05 | Survive restart | LocalStore | `store.py`; `ingest.py` recovery | L18, E5, N20 | OK |
| FR-06 | Remove a material | CourseLibrary, PassageIndex | `store.py` (`remove_material`), cascade | F1, F2, P12; PR #63 | OK |
| FR-07 | Answer only from the course | AnswerService, PassageIndex | `passage_index.py`, `answer_service.py` | P7, P9, E3 | OK |
| FR-08 | Cite file and page | AnswerService | `answer_service.py` | A12, A15, A16, D10 | OK |
| FR-09 | Refuse off-topic questions | AnswerService, ADR-06 | `answer_service.py` | A3–A8, E2; benchmark 5/5 | OK |
| FR-10 | Quiz of 1 to 20 questions | QuizService | `quiz_service.py` | Q1, Q2, Q18; defect D6 | PARTIAL |
| FR-11 | Short-answer questions | QuizService | — | — | NOT IMPLEMENTED |
| FR-12 | Quiz from chosen materials | QuizService, PassageIndex | `quiz_service.py`, `passage_index.py` | Q6, P8, P19–P22 | OK |
| FR-13 | Report score | QuizService | `quiz_service.py` (`submit`) | Q24, Z2 | OK |
| FR-14 | Correct answer with source | QuizService | `quiz_service.py`, `api.py` | Q29, Z2, Z3 | OK |
| FR-15 | Runtime-down message | RuntimeGateway, LocalApi, StudyUI | `runtime_gateway.py`, `api.py`, `index.html` | S3, A20, G3, N18, U4 | OK |
| FR-16 | Reject unopenable files | MaterialIngestor | `pptx_reader.py` (`open_check_pdf`), `ingest.py` | I8, I9, D6, D8 | OK |
| FR-17 | Keep quiz history | CourseLibrary | `store.py` | F4, F5, F7, Q26 | OK |
| FR-18 | Replace only when confirmed | MaterialIngestor | `text_cleanup.py`, `ingest.py`, `store.py` | N11–N16, L22, K2 | OK |
| QR-01 | Answers within 20 s | AnswerService, RuntimeGateway | — | Benchmark 2.34 s (24 GB, 159ff83); 6.6 s on the 18 GB M3 Pro (5 Dec code, `docs/p3/notes-smoke-test.md`); 36–55 s CPU-only; reference laptop untested | PARTIAL |
| QR-02 | 50 pages within 90 s | MaterialIngestor, PassageIndex | — | Benchmark: 38 pages in 0.9 s; CPU-only Windows: 33 pages in 19.3 s; a 50-page file not timed (NONE, §4.2) | OK |
| QR-03 | 17/20 answers correct | AnswerService | — | `docs/p3/qr03/`: 9/20, not met | PARTIAL |
| QR-04 | 24/30 valid quiz questions | QuizService, quiz checker | — | `docs/p3/qr04/`: 11/30, not met | PARTIAL |
| QR-05 | Usability, 4 of 5 testers | StudyUI | `index.html` | — | NO EVIDENCE |
| CON-01 | Nothing leaves the device | LocalApi, RuntimeGateway (ADR-01, ADR-02) | `config.py` host, `runtime_gateway.py` | S1, G14, G15, U2; no traffic capture; `STUDYWISE_OLLAMA_URL` can point off-device (D11) | PARTIAL |
| CON-03 | Runs without a discrete GPU | RuntimeGateway (ADR-04) | `config.py` | Runs CPU-only on Windows (Appendix B notes), but 36–55 s per answer | PARTIAL |
| CON-04 | Free licences only | All | `requirements.txt` | pypdf instead of PyMuPDF (§3.3) | OK |
| ADR-04 | 3B model by default | RuntimeGateway | `config.py` | S2; S-01 rerun (PR #60) | OK |
| ADR-05 | Check runtime output | AnswerService, QuizService | `answer_service.py`, `quiz_checker.py` | A13, A14, Q9–Q14; mutation 96.7% | OK |
| R9 | Broken ligatures in a real deck | MaterialIngestor | `text_cleanup.py`, `pdf_font_cleanup.py` | test_real_broken_files, font-cleanup tests | DRIFTS |

## 5.2 Gap analysis

| ID | What the gap is | What it means for the user, and what we would do next |
|---|---|---|
| FR-10 | Large quizzes come back short and slow | A 20-question request may give about 14; next: a larger model on capable laptops, then re-measure |
| FR-11 | Short-answer quizzes not built | Only multiple choice is available; next: decide Q6 with a small agreement spike, then build |
| QR-01 | Not measured on a 16 GB reference laptop; fails on CPU-only | Fast on Apple-silicon laptops, slow on CPU-only Windows; next: run the benchmark set on Lavanya's 16 GB laptop and on CPU-only |
| QR-03 | 9/20 correct and supported | Some answers are refused or explained wrongly; next: `search_document:`/`search_query:` prefixes for nomic-embed-text, smaller passages, then rerun |
| QR-04 | 11/30 valid questions | Some quiz keys are wrong or ambiguous; next: a second model check on each question's key |
| QR-05 | Usability not measured | First-time use by non-technical students is unknown; next: five moderated sessions |
| CON-03 | Usable but slow on CPU-only laptops | Students without Apple silicon or a GPU wait 36–55 s; next: measure on Lavanya's 16 GB laptop and size the model per machine |
| CON-01 | No network capture was run (QAS-03) | Loopback binding and proxy handling are tested, but no packet capture proves zero outbound traffic; next: the scripted 30-minute capture |
| R9 | Font-map repair goes beyond the P2 design and changed `ingest.py` without review | Works for the verified deck only; next: review it properly and add maps only with verification |
