# 6 Limitations, risks, and what we would do next

| Limitation | Risk it creates | First thing we would do next |
|---|---|---|
| A 3B model gives wrong or incomplete answers (QR-03 9/20) and flawed quiz keys (QR-04 11/30) | Students trust a confident, cited but wrong explanation | Add the nomic-embed-text query prefixes and smaller passages, rerun the benchmark, then try the 8B model on laptops with 16 GB or more (ADR-04) |
| Correctness checks cover form, not meaning (ADR-05) | Wrong answers pass every automated test (§4.6) | Add a second model pass that checks each quiz key against its passage, and score it with the QR-04 method |
| Speed depends on hardware: 36 to 55 s on CPU-only laptops | Timeouts and abandonment on the cheapest student laptops | Measure the benchmark on a CPU-only laptop and a 16 GB reference laptop; raise the timeout or offer a smaller model per machine |
| Setup still needs a terminal and Ollama (UC-06 not built; one Windows hang) | Non-technical students cannot start the app (R4) | Run the two setup trials and five usability sessions (QR-05), then build guided setup |
| No packet capture behind CON-01 | The privacy claim rests on code and tests, not on observed traffic | Run the scripted 30-minute QAS-03 capture and commit it |
