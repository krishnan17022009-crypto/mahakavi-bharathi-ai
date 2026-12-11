MAHAKAVI AI - Achamillai poem request fix

This is a replacement-file update for the existing MAHAKAVI AI project.

Files included:
- app.py
- assistant.py
- knowledge_base.py
- bharathiyar.json

What this update fixes:
1. Questions that directly mention Achamillai / அச்சமில்லை are classified as poem questions.
2. The chat route returns the verified Tamil text and a plain-English explanation instead of sending the request to the general Ollama response.
3. The knowledge loader accepts bharathiyar.json either inside the knowledge folder or in the project root.
4. The poem source is Project Madurai, C. Subramaniya Bharathiyar Paadalkal - Part II, Gnanap Paadalkal, poem 1.

Install:
1. Stop the running Flask app in VS Code terminal with Ctrl+C.
2. Make a backup copy of your current project folder.
3. Extract this ZIP.
4. Copy the four files into the existing project folder and choose Replace files.
5. Keep your templates folder, static folder, .env file, and all other project files.
6. Start the app again using your usual command (for example: python app.py).

Test prompts:
- Give me the full Tamil text and English meaning of Achamillai Achamillai, and cite the verified edition.
- அச்சமில்லை அச்சமில்லை பாடலின் முழு வரிகளையும் ஆங்கிலப் பொருளையும் கூறு.

Notes:
- The English section is a plain-language explanation of the poem's ideas, not a word-for-word scholarly translation.
- The verified source link is included in the answer.
- Python syntax compilation and English/Tamil intent + poem-data checks passed. The full Flask UI was not launched in this environment.
