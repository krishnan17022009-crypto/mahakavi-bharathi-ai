MAHAKAVI AI UPGRADE - DECEMBER 2026

This is a replacement-file pack for your EXISTING project, not a complete
standalone website. Keep your existing templates/, static/, .env and other
project files.

REPLACE these four files in your existing project folder:
  1. app.py
  2. assistant.py
  3. knowledge_base.py
  4. bharathiyar.json

The knowledge loader now supports either:
  - bharathiyar.json beside knowledge_base.py, OR
  - knowledge/bharathiyar.json

WHAT CHANGED
- Added a separate, sourced record for the India Tamil weekly and Bharati's
  editorial work, distinguishing it from Swadesamitran.
- Improved newspaper-question focus detection to avoid mixing the two papers.
- Included assistant.py in the replacement pack because app.py imports it.
- Preserved the general-question route: non-Bharathiyar questions are sent to
  the configured local Ollama model in general-knowledge mode.
- Preserved Tamil/English detection, follow-up handling, maths, poems and
  image-related features already present in the project.

IMPORTANT FOR GENERAL KNOWLEDGE
General questions need the Ollama service and the model configured by your
existing OLLAMA_MODEL setting. If Ollama is stopped or the model is missing,
the app cannot generate general answers. The app does not automatically
install or download models.

CHECK BEFORE RUNNING
- Keep your existing templates/index.html and static assets.
- Keep your existing environment configuration.
- Run: python -m py_compile app.py assistant.py knowledge_base.py
- Start the project using your existing run command.
- Test a Bharathiyar question, a general question, a Tamil question and a
  follow-up question.

The files were syntax-checked. The Flask web route could not be executed in
the packaging environment because Flask is not installed here. Please test
in your configured project environment.
