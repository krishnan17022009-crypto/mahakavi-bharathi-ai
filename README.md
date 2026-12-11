# MAHAKAVI AI

A Flask-based English, Tamil, and Tanglish assistant with focused Bharathiyar knowledge. Every valid chat message is sent to the configured local Ollama chat model (default `qwen2.5:3b`) along with recent conversation turns.

## What changed

- Every submitted message—including small talk, maths, translation, creative requests, and Bharathiyar questions—is sent to Ollama's `/api/chat` endpoint. The original user text is passed as the final `user` message; recent user/assistant turns are included separately as conversation history.
- The MAHAKAVI AI system prompt supports general questions and Bharathiyar topics, follows the language selector, mirrors Tanglish in auto-detect mode, avoids fabricated poem lines, and keeps answers concise without visible citations.
- Bharathiyar questions receive relevant local knowledge-file notes as additional model context. General questions do not retrieve Bharathiyar records. Chat-time fact retrieval is local and does not perform live web searches.
- Conversation history is kept server-side, capped, and expires after one hour. Failed model requests are not added as completed turns. Ollama outages, missing models, timeouts, and empty responses are returned as clear service errors rather than canned answers.
- The existing typing indicator provides a loading state while the app awaits Ollama's JSON response; streaming is not enabled.
- Configure the Ollama server with `OLLAMA_URL` and its installed chat model with `OLLAMA_MODEL` in `.env`. The default model is `qwen2.5:3b`; the app never downloads models automatically.
- Semantic retrieval can use Ollama's local `/api/embed` with an already-installed embedding model selected through `OLLAMA_EMBEDDING_MODEL`; that model is unloaded after each embedding batch to limit RAM use. The installed `qwen2.5:3b` chat model does not support embeddings in this Ollama setup, so the default retriever is the existing local TF-IDF/cosine ranker. If you want semantic embeddings, manually install a small embedding model such as `nomic-embed-text` and configure it; the app never downloads models automatically.
- Language and intent classification help choose the response language and metadata only; they do not short-circuit Ollama chat generation.
- The chat interface is text-only. The model is instructed not to claim it can display images; the existing portrait endpoint is separate from chat.
- The two supported knowledge JSON locations are merged by record ID: missing records from either file are retained, and the longer verified poem text is used. This prevents one stale copy from silently hiding newspaper facts or complete poem data.
- Empty input, malformed requests, oversized messages, Ollama timeouts, and missing models receive user-facing errors. `/health/ai` checks Ollama and the configured model without downloading anything.
- Voice input supports browser SpeechRecognition for Tamil (`ta-IN`) and English (`en-IN`), with start/stop controls, interim preview, edit-before-send, listening state, and permission/error handling.
- Short conversation history is held server-side in memory (not readable from the signed browser cookie), capped per session, and expires after one hour. It resets when the local process stops. Ollama requests use a 4,096-token context and the configured model.

## Source and content limits

- Chat-time Bharathiyar retrieval uses the bundled curated records. Source metadata is retained internally and is not shown in chat.
- The app does not crawl Project Madurai or Tamil Virtual Academy, and no Tamil Virtual Academy search API has been verified. The verified *Achamillai* text is bundled locally; other poem entries remain catalogue-only until their full text is verified.
- The curated collection currently contains concise summaries of the cited Wikipedia pages and a Wikidata identity note. It is not a comprehensive or independently peer-reviewed biography.
- Poem titles and mood matches are stored with their source metadata. Only the verified *Achamillai* text is included; other full texts are not generated or served. Mood-fit explanations are recommendations, not facts about a reader's emotional state.
- Live source checks are best-effort. Conflicting historical claims (including the known death-date discrepancy) remain unresolved. General answers and current-affairs questions depend on the installed local model; this app does not provide live web search.
- There is no Cloudflare embedding integration or vector database configured in this project. The app supports locally generated Ollama embeddings when separately configured and retains TF-IDF as the default local fallback. Live Wikipedia/Wikidata citations and Wikimedia image searches still need an internet connection; Ollama chat itself is local.

## Run on Windows in VS Code

1. Open the project folder in VS Code and open **Terminal → New Terminal**.
2. Create a virtual environment if `.venv` does not already exist:

   ```powershell
   py -m venv .venv
   ```

   In VS Code, press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, and select `.venv\Scripts\python.exe`.

3. Install the project and its runtime dependencies:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -e .
   ```

4. Create local configuration from the example file, then ensure Ollama is running and the model is already installed:

   ```powershell
   Copy-Item .env.example .env
   ollama list
   Invoke-RestMethod http://localhost:11434/api/tags
   ```

   The default model identifier is `qwen2.5:3b`. Edit `.env` to select another installed model. If you choose to install it manually, run `ollama pull qwen2.5:3b`; the website never downloads models on its own.

5. (Recommended) Set a stable Flask session secret and, if desired, configure Ollama in the current terminal:

   ```powershell
   $env:FLASK_SECRET_KEY = [guid]::NewGuid().ToString("N")
   $env:OLLAMA_MODEL = "qwen2.5:3b"
   $env:OLLAMA_URL = "http://localhost:11434"
   $env:OLLAMA_TIMEOUT_SECONDS = "120"
   ```

   To enable semantic retrieval, manually install an embedding-capable model (for example, `ollama pull nomic-embed-text`) and set `$env:OLLAMA_EMBEDDING_MODEL = "nomic-embed-text"`. This is optional; no additional model is required for chat or for the TF-IDF fallback.

6. Start the server:

   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```

7. Open **http://127.0.0.1:5000** in a browser. Check **http://127.0.0.1:5000/health/ai** for local model status. Keep the terminal open while using the app; press **Ctrl+C** there to stop it.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use Flask's in-process test client and mock external APIs; they do not need an API key, internet access, or a running model.
