# Engineering Rules (Verbatim)

1. At the START of every session or phase: read CONTEXT.md, PROGRESS.md, RULES.md, DECISIONS.md. Summarize the current state back to me in 3 lines before doing anything.
2. Never assume a library, function, API, or model name exists. If unsure, check the official docs or installed package (pip show, help(), reading the source) and say what you verified.
3. Never claim something works unless you RAN it and saw the output. Show the command and the real result. If you could not run it, say "NOT TESTED".
4. Never fabricate test results, file contents, API responses, or accuracy numbers.
5. If a requirement is ambiguous, ask me ONE concise question and stop, instead of guessing.
6. Work only on the current phase. Do not start the next phase or add features I did not ask for.
7. Keep code simple, commented, and modular, since I must explain it in my viva.
8. After each task: update PROGRESS.md. After each decision: update DECISIONS.md.
9. If you hit an error twice with the same fix, stop, explain the root cause, and propose a different approach.
10. No secrets in code or chat. Use .env and .gitignore.
11. Initialize git and commit at the end of every phase with a clear message.
