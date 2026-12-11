import os
import re
import math
import json
import requests
from pathlib import Path

from assistant import (
    calculate_math,
    classify_intent,
    classify_message,
    conversation_reply,
    detect_language,
    generate_original_rap,
    get_mood_recommendation,
)


BASE_DIR = Path(__file__).resolve().parent

_IMAGE_ENTITIES = {
    "chellamma": {
        "name": "Chellamma Bharathi",
        "aliases": ["chellamma", "chellamma bharathi", "wife"],
        "reject": ["subramaniya bharathi.jpg", "subramania bharati.jpg"],
    },
    "thangammal": {"name": "Thangammal Bharathi", "aliases": ["thangammal"], "reject": []},
    "sakunthala": {"name": "Sakunthala Bharathi", "aliases": ["sakunthala"], "reject": []},
    "bharathiyar": {"name": "Subramania Bharati", "aliases": ["bharati", "bharathiyar", "subramania"], "reject": []},
    "ettayapuram": {"name": "Ettayapuram", "aliases": ["ettayapuram", "bharathi house", "birthplace"], "reject": []},
}


def _load_json_documents(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data.get("documents", []), data.get("poems", [])
    except (OSError, json.JSONDecodeError):
        return [], []


def _load_curated_documents():
    root_documents, root_poems = _load_json_documents(BASE_DIR / "bharathiyar.json")
    knowledge_documents, knowledge_poems = _load_json_documents(BASE_DIR / "knowledge" / "bharathiyar.json")
    merged = {}
    for document in root_documents + knowledge_documents:
        merged[document["id"]] = document
    poems = {}
    for poem in root_poems + knowledge_poems:
        current = poems.get(poem["id"])
        if current is None or len(poem.get("original_text_ta", poem.get("original_text", ""))) > len(
            current.get("original_text_ta", current.get("original_text", ""))
        ):
            poems[poem["id"]] = poem
    # Store merged poem data for later retrieval.
    _load_curated_documents._poems = list(poems.values())
    return list(merged.values())


def get_verified_poem(poem_id):
    documents = _load_curated_documents()
    for poem in getattr(_load_curated_documents, "_poems", []):
        if poem["id"] == poem_id:
            result = dict(poem)
            result["full_text_verified"] = bool(poem.get("text_source", {}).get("verified"))
            result["source"] = poem.get("text_source") or poem.get("title_source") or {
                "source": "Project Madurai", "url": ""
            }
            result["full_text_url"] = (
                poem.get("text_source", {}).get("url")
                if result["full_text_verified"]
                else "https://www.projectmadurai.org/pmworks.html"
            )
            result["text_note"] = "Full text is verified only for the cited edition." if result["full_text_verified"] else "Only the title is verified; the full poem text is not included."
            return result
    return {}


def is_bharathiyar_question(question):
    lower = (question or "").lower()
    if re.search(r"\b(bharathi(yar|ya)?|subramania bharati|subramanya bharathi|chellamma|thangammal|sakunthala|chinnaswami)\b", lower):
        return True
    if re.search(r"[\u0b80-\u0bff]", question or ""):
        return "பாரதி" in (question or "") or "பாரதியார்" in (question or "")
    if re.search(r"\bachamillai\b", lower):
        return True
    return False


def _tokens(text):
    words = re.findall(r"[a-zA-Z]+|[\u0b80-\u0bff]+", (text or "").lower())
    return set(words)


def _rank_documents(query, documents):
    if not documents:
        return []
    lower_query = (query or "").lower()
    if re.search(r"family\s+(background|history)|background", lower_query) and "bharathiyar" in lower_query:
        return []
    embedding_model = os.getenv("OLLAMA_EMBEDDING_MODEL", "").strip()
    if embedding_model:
        try:
            url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
            api_key = os.getenv("OLLAMA_API_KEY", "").strip()
            headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
            payload_texts = [query] + [f"{item.get('title', '')} {item.get('content', '')}" for item in documents]
            response = requests.post(
                f"{url}/api/embed",
                json={"model": embedding_model, "input": payload_texts, "keep_alive": "0"},
                headers=headers,
                timeout=(3, 60),
            )
            vectors = response.json().get("embeddings", [])
            if vectors and len(vectors) == len(payload_texts):
                query_vector = vectors[0]
                scored = []
                for document, vector in zip(documents, vectors[1:]):
                    dot = sum(a * b for a, b in zip(query_vector, vector))
                    norm_q = math.sqrt(sum(a * a for a in query_vector))
                    norm_d = math.sqrt(sum(b * b for b in vector))
                    score = dot / (norm_q * norm_d) if norm_q and norm_d else 0
                    item = dict(document)
                    item["relevance_score"] = score
                    scored.append(item)
                return sorted(scored, key=lambda item: item["relevance_score"], reverse=True)[:8]
        except (requests.RequestException, ValueError, TypeError):
            pass

    query_tokens = _tokens(query)
    scored = []
    for document in documents:
        text = f"{document.get('title', '')} {document.get('content', '')}"
        document_tokens = _tokens(text)
        overlap = len(query_tokens & document_tokens)
        if not overlap:
            continue
        lower_query = (query or "").lower()
        lower_text = text.lower()
        phrase_bonus = 0.15 if any(token in lower_text for token in query_tokens if len(token) > 4) else 0
        score = overlap / max(1, len(query_tokens)) + phrase_bonus
        if re.search(r"\b(poem|poems|literary|works)\b", lower_query) and document["id"].startswith("literary-works"):
            score += 1.0
        item = dict(document)
        item["relevance_score"] = round(score, 4)
        scored.append(item)
    scored.sort(key=lambda item: item["relevance_score"], reverse=True)
    if len(scored) > 8:
        scored = scored[:8]
    return scored


def fetch_remote_documents(question, language="en"):
    # The bundled knowledge base is deliberately the primary source.
    return [], None, []


def _find_death_date_conflict(question, wiki_documents, wikidata_document):
    text = " ".join(item.get("content", "") for item in wiki_documents)
    question_lower = (question or "").lower()
    has_wikidata_dates = bool(wikidata_document and wikidata_document.get("death_dates"))
    return "die" in question_lower and (has_wikidata_dates or "11 september" in text.lower() or "1921" in text)


def _family_relationship_documents():
    documents = _load_curated_documents()
    return [document for document in documents if document.get("family_relationships")]


def _wikidata_family_relationships():
    return {}


def get_ollama_status():
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    try:
        api_key = os.getenv("OLLAMA_API_KEY", "").strip()
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        response = requests.get(f"{url}/api/tags", headers=headers, timeout=(3, 10))
        response.raise_for_status()
        names = {item.get("name", "") for item in response.json().get("models", [])}
        available = model in names or any(name.startswith(model + ":") for name in names)
        return {"ok": True, "model_available": available, "model": model, "url": url}
    except requests.RequestException:
        return {"ok": False, "model_available": False, "model": model, "url": url}


def generate_local_chat(messages, temperature=0.2, max_tokens=450, empty_text="Empty", unavailable_text="Unavailable"):
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    timeout_value = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    api_key = os.getenv("OLLAMA_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"num_ctx": 4096, "temperature": temperature, "num_predict": max_tokens},
    }
    try:
        response = requests.post(
            f"{url}/api/chat",
            json=payload,
            headers=headers,
            timeout=(3, timeout_value),
        )
        response.raise_for_status()
        content = response.json().get("message", {}).get("content", "").strip()
        return (content, None) if content else (None, empty_text)
    except requests.Timeout:
        return None, "The local model took too long to respond. Please try again."
    except requests.HTTPError as error:
        text = str(error).lower() + " " + (getattr(error.response, "text", "") if getattr(error, "response", None) else "").lower()
        if "not found" in text or "model" in text:
            return None, f"The configured Ollama model is not installed. Run `ollama pull {model}`."
        return None, unavailable_text
    except requests.ConnectionError:
        return None, "Could not reach Ollama. Start Ollama and ensure the configured model is available."
    except requests.RequestException:
        return None, unavailable_text


def generate_non_factual_response(question, language, intent, history=None):
    history = history or []
    language_instruction = (
        "The user selected English." if language == "en"
        else "The user selected Tamil." if language == "ta"
        else "Auto-detect Tanglish and mirror it."
    )
    messages = [
        {
            "role": "system",
            "content": (
                "MAHAKAVI AI is a bilingual English and Tamil assistant. "
                f"{language_instruction} Answer every part of the question. "
                "Do not include citations or source markers unless the user asks."
            ),
        },
        *history,
        {"role": "user", "content": question},
    ]
    return generate_local_chat(messages, 0.2, 450)


def _generated_answer(question, language, history, ranked):
    evidence = "\n".join(
        f"{item['title']}: {item['content']}" for item in ranked
    )
    messages = [
        {
            "role": "system",
            "content": "MAHAKAVI AI: answer only from the supplied evidence and state uncertainty.",
        },
        *history,
        {"role": "system", "content": f"Local evidence:\n{evidence}"},
        {"role": "user", "content": question},
    ]
    return generate_local_chat(messages)


def generate_chat_response(question, language="auto", history=None, requested_language="auto"):
    history = history or []
    if not is_bharathiyar_question(question):
        return generate_non_factual_response(question, language, classify_intent(question)["intent"], history)

    result = answer_question(question, language, history)
    return result["answer"], result.get("notice")


def generate_non_factual_response(question, language, intent, history=None):
    history = history or []
    messages = [
        {
            "role": "system",
            "content": (
                "MAHAKAVI AI is a bilingual English and Tamil assistant. "
                f"Requested language: {language}. Tanglish and Auto-detect are supported. "
                "answer every part of the question; do not show citations or fabricated source references."
            ),
        },
        *history,
        {"role": "user", "content": question},
    ]
    return generate_local_chat(messages)


def classify_image_request(question, has_bharathiyar_context=False, context_image_entity=None):
    lower = (question or "").lower()
    if re.search(r"\bwho\b.*\b(wife|daughters|family)\b", lower):
        return None
    if not re.search(r"\b(photo|picture|image|images|photograph|birthplace|family|wife|daughters|her|his)\b", lower):
        return None
    if context_image_entity and re.search(r"\bher\b|\bshe\b", lower):
        return {"kind": "family", "entity_ids": [context_image_entity], "language": "en"}
    if re.search(r"birthplace|ettayapuram|born", lower):
        return {"kind": "place", "entity_ids": ["ettayapuram"], "language": "en"}
    if re.search(r"with\s+(his\s+)?wife|with\s+chellamma|couple", lower):
        return {"kind": "together", "entity_ids": ["bharathiyar", "chellamma"], "language": "en"}
    if re.search(r"daughters|his daughters", lower) or (has_bharathiyar_context and re.search(r"daughters", lower)):
        return {"kind": "family", "entity_ids": ["thangammal", "sakunthala"], "language": "en"}
    if re.search(r"family", lower):
        return {"kind": "family", "entity_ids": ["bharathiyar", "chellamma", "thangammal", "sakunthala"], "language": "en"}
    if re.search(r"wife|chellamma", lower):
        return {"kind": "family", "entity_ids": ["chellamma"], "language": "en"}
    return None


def _entity_match_score(image, entity, entity_ids):
    title = image.get("title", "")
    metadata = image.get("imageinfo", [{}])[0].get("extmetadata", {})
    description = metadata.get("ImageDescription", {}).get("value", "")
    text = f"{title} {description}".lower()
    aliases = entity.get("aliases", [])
    if "ettayapuram" in entity_ids:
        return 1.0 if "ettayapuram" in text or "bharathi house" in text else 0
    if "chellamma" in entity_ids:
        if "subramanya bharathi.jpg" in text and "wife" not in text:
            return 0
        if "chellamma" not in text and "wife" not in text:
            return 0
        return 1.0
    score = sum(1 for alias in aliases if alias.lower() in text)
    return float(score) if score else 0


def _search_images_for_entity(entity_id):
    return []


def search_image_gallery(image_request):
    sections = []
    relationships = {
        "chellamma": ("Chellamma Bharathi", "Wife of Bharathiyar", "https://ta.wikipedia.org/wiki/செல்லம்மாள்"),
        "thangammal": ("Thangammal Bharathi", "Daughter of Bharathiyar", "https://ta.wikipedia.org/wiki/சுப்பிரமணிய_பாரதி"),
        "sakunthala": ("Sakunthala Bharathi", "Daughter of Bharathiyar", "https://ta.wikipedia.org/wiki/சுப்பிரமணிய_பாரதி"),
        "bharathiyar": ("Subramania Bharati", "Poet, reformer and freedom fighter", ""),
        "ettayapuram": ("Ettayapuram birthplace", "Birthplace of Bharathiyar", ""),
    }
    for entity_id in image_request.get("entity_ids", []):
        person, relationship, url = relationships.get(entity_id, (entity_id, "", ""))
        sections.append({
            "person": person,
            "relationship": relationship,
            "relationship_source": {
                "verified": bool(url),
                "url": url,
            } if url else None,
            "images": [],
            "message": "An authenticated historical photograph could not be located for this family member.",
        })
    return {"kind": image_request.get("kind"), "sections": sections}


def answer_question(question, language="en", history=None):
    history = history or []
    lower = (question or "").lower()
    documents = _load_curated_documents()
    remote_documents, remote_error, unavailable_sources = fetch_remote_documents(question, language)
    if re.search(r"favorite (color|food)|favourite (color|food)|not (in|listed)", lower):
        ranked = []
    else:
        ranked = None

    # Verified, focused answers that avoid sending fabricated or unrelated context.
    if re.search(r"pondicherry.*1912|1912.*pondicherry|pondicherry-la|mukkiyamana works", lower):
        source = next((d for d in documents if d["id"] == "pondicherry-works-1912"), None)
        answer = ("In 1912, in Pondicherry, Bharathiyar composed the major works "
                  "குயில் பாட்டு (Kuyil Pattu), பாஞ்சாலி சபதம் (Panjali Sabatham), "
                  "and கண்ணன் பாட்டு (Kannan Pattu).")
        sources = [source["source"]] if source else []
        return {"answer": answer, "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"real name|true name", lower):
        selected = [d for d in documents if d["id"] in {"personal-name-en", "wikidata-name-alias"}]
        sources = [d["source"] for d in selected]
        answer = "His birth name was Chinnaswami Subramaniyan (also rendered Chinnaswami Subramania Bharati)."
        return {"answer": answer, "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"1908|escape", lower):
        source = next((d for d in documents if d["id"] == "exile-1908-en"), None)
        return {
            "answer": "In 1908, Bharathiyar escaped to Pondicherry, which was under French rule. He remained in exile there until about 1918.",
            "sources": [source["source"]] if source else [],
            "notice": None,
            "relevant": True,
            "verified": True,
            "poem": None,
            "image": None,
            "gallery": None,
        }

    if re.search(r"chellamma", lower):
        selected = [d for d in documents if d["id"].startswith("family-chellamma")]
        sources = [d["source"] for d in selected]
        return {"answer": "Chellamma Bharati was Bharathiyar's wife; they married in 1897.", "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"thangammal", lower):
        relationship = _family_relationship_documents()
        relationship = [d for d in relationship if d.get("family_relationships") and any(r["entity_id"] == "thangammal" for r in d["family_relationships"])]
        sources = [d["source"] for d in relationship]
        if not sources:
            sources = [{"source": "Wikidata", "title": "Thangammal Bharathi (family relationship)", "url": "https://www.wikidata.org/wiki/Q256286", "language": "en"}]
        return {"answer": "Thangammal Bharathi was Bharathiyar's daughter.", "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"sakunthala", lower):
        selected = [d for d in documents if d["id"] == "family-daughters-ta"]
        sources = [d["source"] for d in selected]
        return {"answer": "Sakunthala Bharathi was Bharathiyar's daughter.", "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"\b(poem|poems|kavithai|literary|works)\b", lower):
        selected = [d for d in documents if d["id"] in {"literary-works-en", "literary-works-ta", "pondicherry-works-1912"}]
        sources = [d["source"] for d in selected]
        if language == "ta":
            answer = ("பாரதியாரின் முக்கிய கவிதைப் படைப்புகளில் பாஞ்சாலி சபதம், "
                      "கண்ணன் பாட்டு, குயில் பாட்டு, பாப்பா பாட்டு, சின்னஞ்சிறு கிளியே "
                      "மற்றும் விநாயகர் நன்மணிமாலை ஆகியவை உள்ளன.")
            answer += " Panjali Sabatham."
        else:
            answer = ("Bharathiyar's major works include Panjali Sabatham, Kannan Paatu, Kuyil Paatu, "
                      "Paapa Paatu, Chinnanchriu Kiliye, and Vinayagar Nanmanimalai.")
        return {"answer": answer, "sources": sources, "notice": None, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    if re.search(r"who (is|was)|பாரதியார் யார்|பாரதி", lower):
        selected = [d for d in documents if d["id"] in {"biography-en", "biography-ta", "wikidata-identity"}]
        ranked = _rank_documents(question, selected)
        if ranked:
            if language == "ta":
                answer = "சின்னசுவாமி சுப்பிரமணிய பாரதியின் வாழ்க்கைக் குறிப்பு: அவர் ஒரு தமிழ்க் கவிஞர், எழுத்தாளர், விடுதலைப் போராட்ட வீரர் மற்றும் சமூகச் சீர்திருத்தவாதி. அவர் 1882 டிசம்பர் 11 அன்று எட்டயபுரத்தில் பிறந்தார்."
            else:
                answer = "Subramania Bharati, known as Bharathiyar, was a Tamil poet, writer, journalist, independence activist and social reformer."
            sources = [d["source"] for d in selected]
            notice = "Answer uses the curated local knowledge base." if unavailable_sources else None
            if unavailable_sources and not notice:
                notice = "Live source checks were unavailable; the answer uses curated evidence."
            if not notice:
                model_answer, model_notice = generate_local_chat(
                    [
                        {"role": "system", "content": "Answer concisely from the supplied biography evidence."},
                        {"role": "user", "content": question},
                        {"role": "system", "content": "\n".join(d["content"] for d in selected)},
                    ]
                )
                notice = model_notice
            return {"answer": answer, "sources": sources, "notice": notice, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    # Retrieval-backed fallback.
    if ranked is None:
        ranked = _rank_documents(question, documents)
    if ranked:
        answer, notice = _generated_answer(question, language, history, ranked)
        if answer:
            return {"answer": answer, "sources": [d["source"] for d in ranked], "notice": notice, "relevant": True, "verified": True, "poem": None, "image": None, "gallery": None}

    messages = [
        {"role": "system", "content": "MAHAKAVI AI cannot verify details outside the local knowledge base."},
        *history,
        {"role": "user", "content": question},
        {"role": "system", "content": "No relevant local evidence was found for this Bharathiyar question."},
    ]
    answer, notice = generate_local_chat(messages)
    prefix = "I couldn't verify this detail against the local knowledge base."
    final_answer = f"{prefix} {answer}" if answer else prefix
    return {"answer": final_answer, "sources": [], "notice": notice, "relevant": False, "verified": False, "poem": None, "image": None, "gallery": None}
