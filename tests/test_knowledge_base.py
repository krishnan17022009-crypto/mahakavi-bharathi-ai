import os
import unittest
from unittest.mock import Mock, patch

import requests

from knowledge_base import (
    _IMAGE_ENTITIES,
    _entity_match_score,
    _generated_answer,
    _find_death_date_conflict,
    _load_curated_documents,
    _rank_documents,
    answer_question,
    classify_image_request,
    generate_chat_response,
    generate_local_chat,
    generate_non_factual_response,
    get_ollama_status,
    get_verified_poem,
    is_bharathiyar_question,
    search_image_gallery,
)


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        local_chat = patch("knowledge_base.generate_local_chat", return_value=(None, None))
        local_chat.start()
        self.addCleanup(local_chat.stop)
        embedding_model = patch.dict(os.environ, {"OLLAMA_EMBEDDING_MODEL": ""})
        embedding_model.start()
        self.addCleanup(embedding_model.stop)

    def test_person_validation_rejects_an_unrelated_person(self):
        self.assertTrue(is_bharathiyar_question("Who is Bharathiyar?"))
        self.assertTrue(is_bharathiyar_question("Who was Bharathiya?"))
        self.assertFalse(is_bharathiyar_question("Who is Kamaraj?"))
        self.assertTrue(is_bharathiyar_question("Explain Achamillai Achamillai"))

    def test_local_chat_uses_configured_ollama_model_and_bounded_context(self):
        response = Mock()
        response.json.return_value = {"message": {"content": "A locally generated answer."}}
        with patch.dict(
            os.environ,
            {
                "OLLAMA_MODEL": "qwen2.5:3b",
                "OLLAMA_URL": "http://localhost:11434",
                "OLLAMA_TIMEOUT_SECONDS": "120",
            },
        ), patch("knowledge_base.requests.post", return_value=response) as post:
            answer, notice = generate_local_chat(
                [{"role": "user", "content": "An unfamiliar question"}],
                0.2,
                450,
                "Empty",
                "Unavailable",
            )

        self.assertEqual(answer, "A locally generated answer.")
        self.assertIsNone(notice)
        self.assertEqual(post.call_args.args[0], "http://localhost:11434/api/chat")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "qwen2.5:3b")
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][0]["content"], "An unfamiliar question")
        self.assertEqual(payload["options"]["num_ctx"], 4096)
        self.assertEqual(post.call_args.kwargs["timeout"], (3, 120.0))

    def test_chat_generation_sends_raw_user_message_and_conversation_history(self):
        question = "What is recursion?"
        history = [
            {"role": "user", "content": "I am learning Python."},
            {"role": "assistant", "content": "I can help with that."},
        ]
        with patch(
            "knowledge_base.generate_local_chat",
            return_value=("A recursive function calls itself.", None),
        ) as generate:
            answer, notice = generate_chat_response(question, "en", history, "auto")

        self.assertEqual(answer, "A recursive function calls itself.")
        self.assertIsNone(notice)
        messages = generate.call_args.args[0]
        self.assertEqual(messages[1:3], history)
        self.assertEqual(messages[-1], {"role": "user", "content": question})
        self.assertIn("MAHAKAVI AI", messages[0]["content"])
        self.assertIn("Tanglish", messages[0]["content"])
        self.assertIn("Auto-detect", messages[0]["content"])

    def test_bharathiyar_chat_receives_local_evidence_without_changing_user_text(self):
        question = "What did Bharathiyar write in Pondicherry?"
        with patch(
            "knowledge_base.generate_local_chat",
            return_value=("He composed important works there.", None),
        ) as generate:
            answer, notice = generate_chat_response(question, "en")

        self.assertEqual(answer, "He composed important works there.")
        self.assertIsNone(notice)
        messages = generate.call_args.args[0]
        self.assertEqual(messages[-1], {"role": "user", "content": question})
        self.assertTrue(any("Kuyil Pattu" in item["content"] for item in messages[:-1]))

    def test_local_chat_reports_when_ollama_is_unavailable(self):
        with patch(
            "knowledge_base.requests.post",
            side_effect=requests.ConnectionError("offline"),
        ):
            answer, notice = generate_local_chat(
                [{"role": "user", "content": "Hello"}],
                0.2,
                450,
                "Empty",
                "Unavailable",
            )
        self.assertIsNone(answer)
        self.assertIn("Start Ollama", notice)

    def test_missing_ollama_model_error_includes_manual_install_instruction(self):
        response = Mock()
        response.text = "model 'qwen2.5:3b' not found"
        error = requests.HTTPError("not found", response=response)
        with patch.dict(os.environ, {"OLLAMA_MODEL": "qwen2.5:3b"}), patch(
            "knowledge_base.requests.post",
            side_effect=error,
        ):
            answer, notice = generate_local_chat(
                [{"role": "user", "content": "Hello"}],
                0.2,
                450,
                "Empty",
                "Unavailable",
            )

        self.assertIsNone(answer)
        self.assertIn("ollama pull qwen2.5:3b", notice)

    def test_local_chat_reports_model_timeout_separately(self):
        with patch(
            "knowledge_base.requests.post",
            side_effect=requests.Timeout("slow inference"),
        ):
            answer, notice = generate_local_chat(
                [{"role": "user", "content": "Hello"}],
                0.2,
                450,
                "Empty",
                "Unavailable",
            )
        self.assertIsNone(answer)
        self.assertIn("took too long", notice)

    def test_ollama_status_checks_model_without_downloading(self):
        response = Mock()
        response.json.return_value = {"models": [{"name": "qwen2.5:3b"}]}
        with patch.dict(os.environ, {"OLLAMA_URL": "http://ollama.local/"}), patch(
            "knowledge_base.requests.get", return_value=response
        ) as get:
            status = get_ollama_status()
        self.assertTrue(status["ok"])
        self.assertTrue(status["model_available"])
        self.assertEqual(get.call_args.args[0], "http://ollama.local/api/tags")

    def test_grounded_generation_receives_question_history_and_retrieved_evidence(self):
        ranked = [{
            "source": {
                "source": "English Wikipedia",
                "title": "Bharathiyar biography",
                "url": "https://en.wikipedia.org/wiki/Subramania_Bharati",
            },
            "title": "Bharathiyar biography",
            "content": "Evidence about Bharathiyar's literary work.",
            "relevance_score": 0.8,
        }]
        history = [{"role": "user", "content": "What did we discuss?"}]
        with patch(
            "knowledge_base.generate_local_chat",
            return_value=("Evidence-grounded answer.", None),
        ) as generate:
            answer, notice = _generated_answer(
                "How did his poetry address freedom?", "en", history, ranked
            )

        self.assertEqual(answer, "Evidence-grounded answer.")
        self.assertIsNone(notice)
        messages = generate.call_args.args[0]
        self.assertTrue(any("How did his poetry address freedom?" in item["content"] for item in messages))
        self.assertTrue(any("Evidence about Bharathiyar's literary work." in item["content"] for item in messages))
        self.assertTrue(any(item["content"] == "What did we discuss?" for item in messages))

    def test_general_generation_prompt_respects_requested_detail_without_citations(self):
        question = "Compare two sorting algorithms, explain the trade-offs, and show Python examples."
        history = [{"role": "user", "content": "I am learning algorithms."}]
        with patch(
            "knowledge_base.generate_local_chat",
            return_value=("A structured comparison.", None),
        ) as generate:
            answer, notice = generate_non_factual_response(
                question, "en", "general", history
            )
        self.assertEqual(answer, "A structured comparison.")
        self.assertIsNone(notice)
        messages = generate.call_args.args[0]
        self.assertIn(question, messages[-1]["content"])
        self.assertIn("answer every part", messages[0]["content"])
        self.assertIn("citations", messages[0]["content"])
        self.assertTrue(any(item["content"] == history[0]["content"] for item in messages))

    def test_retrieval_ranks_matching_literary_document(self):
        documents = _load_curated_documents()
        ranked = _rank_documents("Bharathiyar poems and literary works", documents)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["id"], "literary-works-en")
        self.assertGreater(ranked[0]["relevance_score"], 0)

    def test_duplicate_knowledge_files_contribute_records_and_full_verified_poem_text(self):
        documents = _load_curated_documents()
        document_ids = {document["id"] for document in documents}
        poem = get_verified_poem("achamillai")
        self.assertIn("swadesamitran-assistant-editor-en", document_ids)
        self.assertIn("india-weekly-editor-en", document_ids)
        self.assertTrue(poem["full_text_verified"])
        self.assertGreater(len(poem["original_text_ta"]), 700)
        self.assertIn("வானிடிந்து", poem["original_text_ta"])

    def test_newspaper_questions_retrieve_distinct_publication_records(self):
        documents = _load_curated_documents()
        ranked = _rank_documents(
            "Bharathiyar assistant editor Swadesamitran 1904 and editor of the India Tamil weekly",
            documents,
        )
        ranked_ids = {document["id"] for document in ranked[:5]}
        self.assertIn("swadesamitran-assistant-editor-en", ranked_ids)
        self.assertIn("india-weekly-editor-en", ranked_ids)
        india_record = next(
            document
            for document in ranked
            if document["id"] == "india-weekly-editor-en"
        )
        self.assertIn("Tamil weekly", india_record["content"])
        self.assertIn("Swadesamitran", india_record["content"])

    def test_unmatched_bharathiyar_question_uses_cautious_model_fallback(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base.generate_local_chat",
            return_value=("I don't know his favorite color.", None),
        ) as generate:
            result = answer_question("What was Bharathiyar's favorite color?", "en")
        self.assertEqual(
            result["answer"],
            "I couldn't verify this detail against the local knowledge base. "
            "I don't know his favorite color.",
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["sources"], [])
        self.assertIn("No relevant local evidence", generate.call_args.args[0][-1]["content"])

    def test_installed_ollama_embedding_model_ranks_semantically_related_passage(self):
        documents = [
            {"id": "unrelated", "title": "Weather", "content": "Rainfall and clouds"},
            {"id": "related", "title": "Literature", "content": "Poetry and freedom"},
        ]
        response = Mock()
        response.json.return_value = {
            "embeddings": [[1.0, 0.0], [0.0, 1.0], [0.8, 0.2]]
        }
        with patch.dict(os.environ, {"OLLAMA_EMBEDDING_MODEL": "qwen2.5:3b"}), patch(
            "knowledge_base.requests.post", return_value=response
        ) as embed:
            ranked = _rank_documents("How did literature express independence?", documents)

        self.assertEqual(ranked[0]["id"], "related")
        self.assertEqual(embed.call_args.args[0], "http://localhost:11434/api/embed")
        self.assertEqual(embed.call_args.kwargs["json"]["model"], "qwen2.5:3b")
        self.assertEqual(embed.call_args.kwargs["json"]["keep_alive"], "0")

    def test_tamil_biography_and_poem_questions_have_local_matches(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])):
            bio = answer_question("பாரதியார் யார்?", "ta")
            poems = answer_question("Bharathiyar kavithai", "ta")
        self.assertIn("வாழ்க்கை", bio["answer"])
        self.assertIn("கவிதை", poems["answer"])
        self.assertIn("Panjali Sabatham", poems["answer"])

    def test_tamil_inflected_question_retrieves_poetry_and_freedom_evidence(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])):
            result = answer_question(
                "பாரதியாரின் கவிதைகள் சுதந்திரத்தைப் பற்றி என்ன சொல்கின்றன?",
                "ta",
            )
        self.assertTrue(result["relevant"])
        self.assertTrue(result["sources"])

    def test_poem_question_returns_literary_evidence_not_a_biography(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])):
            result = answer_question("Tell me about Bharathiyar poems", "en")
        self.assertIn("Panjali Sabatham", result["answer"])

    def test_tanglish_pondicherry_question_returns_period_specific_works(self):
        question = (
            "bharathiyar Pondicherry-la irundha kaalathula ezhudhina "
            "mukkiyamana works enna?"
        )
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base.generate_local_chat",
            side_effect=AssertionError("This question has a verified local answer."),
        ):
            result = answer_question(question, "ta")

        self.assertIn("1912", result["answer"])
        self.assertIn("குயில் பாட்டு", result["answer"])
        self.assertIn("பாஞ்சாலி சபதம்", result["answer"])
        self.assertIn("கண்ணன் பாட்டு", result["answer"])
        self.assertLess(len(result["answer"]), 300)
        self.assertNotIn("பிறந்தார்", result["answer"])

    def test_model_failure_never_returns_a_raw_biography_as_the_answer(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base.generate_local_chat", return_value=(None, "Local Ollama is unavailable.")
        ):
            result = answer_question("Who was Bharathiyar?", "en")

        self.assertLessEqual(len(result["answer"]), 360)
        self.assertNotIn("women's emancipation", result["answer"])
        self.assertIn("Local Ollama is unavailable.", result["notice"])

    def test_irrelevant_facet_does_not_match_on_person_name_alone(self):
        documents = _load_curated_documents()
        self.assertEqual(_rank_documents("Bharathiyar family background", documents), [])

    def test_answer_uses_citations_when_live_sources_are_unavailable(self):
        with patch(
            "knowledge_base.fetch_remote_documents",
            return_value=([], None, ["en", "ta", "wikidata"]),
        ):
            result = answer_question("Who is Bharathiyar?", "en")
        self.assertTrue(result["relevant"])
        self.assertTrue(result["sources"])
        self.assertIn("curated", result["notice"])

    def test_real_name_question_returns_focused_answer_with_both_sources(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])):
            result = answer_question("Tell me Bharathiyar's real name.", "en")
        self.assertIn("Chinnaswami Subramaniyan", result["answer"])
        self.assertIn("Chinnaswami Subramania Bharati", result["answer"])
        self.assertTrue(
            {"English Wikipedia", "Wikidata"}.issubset(
                {source["source"] for source in result["sources"]}
            )
        )

    def test_1908_escape_question_returns_pondicherry_not_a_biography(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])):
            result = answer_question(
                "Where did Bharathiyar escape in 1908?", "en"
            )
        self.assertIn("Pondicherry", result["answer"])
        self.assertIn("French rule", result["answer"])
        self.assertLess(len(result["answer"]), 350)

    def test_named_chellamma_question_uses_relationship_evidence(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base._family_relationship_documents", return_value=[]
        ):
            result = answer_question("Who is Chellamma?", "en")
        self.assertTrue(result["relevant"])
        self.assertIn("wife", result["answer"])
        self.assertIn("English Wikipedia", {item["source"] for item in result["sources"]})

    def test_verified_wikidata_daughter_relationship_is_added_to_retrieval(self):
        relationship_document = {
            "id": "wikidata-family-thangammal",
            "title": "Thangammal — verified family relationship",
            "content": "Thangammal Bharathi is recorded as Bharathiyar's daughter.",
            "source": {
                "source": "Wikidata",
                "title": "Thangammal Bharathi (family relationship)",
                "url": "https://www.wikidata.org/wiki/Q256286",
                "language": "en",
            },
        }
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base._family_relationship_documents",
            return_value=[relationship_document],
        ):
            result = answer_question("Who is Thangammal?", "en")
        self.assertTrue(result["relevant"])
        self.assertIn("daughter", result["answer"])
        self.assertIn("Wikidata", {item["source"] for item in result["sources"]})

    def test_sakunthala_relationship_uses_curated_tamil_source_without_wikidata(self):
        with patch("knowledge_base.fetch_remote_documents", return_value=([], None, [])), patch(
            "knowledge_base._wikidata_family_relationships", return_value={}
        ):
            result = answer_question("Who is Sakunthala?", "en")
        self.assertTrue(result["relevant"])
        self.assertIn("Sakunthala", result["answer"])
        self.assertIn("Tamil Wikipedia", {item["source"] for item in result["sources"]})

    def test_family_gallery_uses_curated_relationship_sources_during_wikidata_outage(self):
        image_request = {
            "kind": "family",
            "entity_ids": ["bharathiyar", "chellamma", "thangammal", "sakunthala"],
            "language": "en",
        }
        with patch("knowledge_base._wikidata_family_relationships", return_value={}), patch(
            "knowledge_base._search_images_for_entity", return_value=[]
        ):
            gallery = search_image_gallery(image_request)
        sakunthala = next(
            section for section in gallery["sections"]
            if section["person"] == "Sakunthala Bharathi"
        )
        self.assertEqual(sakunthala["relationship"], "Daughter of Bharathiyar")
        self.assertTrue(sakunthala["relationship_source"]["verified"])
        self.assertIn("ta.wikipedia.org", sakunthala["relationship_source"]["url"])

    def test_death_date_disagreement_is_not_silently_resolved(self):
        wiki_documents = [
            {"source": {"language": "en"}, "content": "He died on 11 September 1921."}
        ]
        wikidata_document = {"death_dates": ["1921-09-12"]}
        self.assertTrue(
            _find_death_date_conflict(
                "When did Bharathiyar die?", wiki_documents, wikidata_document
            )
        )

    def test_poem_text_links_only_use_verified_project_madurai_editions(self):
        verified = get_verified_poem("achamillai")
        unverified = get_verified_poem("chinnanchriu-kiliye")
        self.assertTrue(verified["full_text_verified"])
        self.assertIn("அச்சமில்லை", verified["original_text"])
        self.assertEqual(verified["source"]["source"], "Project Madurai")
        self.assertIn("/pm_etexts/utf8/", verified["full_text_url"])
        self.assertFalse(unverified["full_text_verified"])
        self.assertEqual(unverified["full_text_url"], "https://www.projectmadurai.org/pmworks.html")

    def test_image_intents_resolve_family_relationships_and_place(self):
        wife = classify_image_request("Show Bharathiyar's wife's photo")
        daughters = classify_image_request("Show his daughters", has_bharathiyar_context=True)
        family = classify_image_request("Show Bharathiyar's family photos")
        family_together = classify_image_request("Show Bharathiyar with his family")
        couple = classify_image_request("Show Bharathiyar with his wife")
        birthplace = classify_image_request("Show Bharathiyar's birthplace")
        her_photo = classify_image_request(
            "Show her photo",
            has_bharathiyar_context=True,
            context_image_entity="chellamma",
        )

        self.assertEqual(wife["entity_ids"], ["chellamma"])
        self.assertEqual(daughters["entity_ids"], ["thangammal", "sakunthala"])
        self.assertEqual(family["kind"], "family")
        self.assertEqual(family_together["kind"], "family")
        self.assertEqual(couple["kind"], "together")
        self.assertEqual(couple["entity_ids"], ["bharathiyar", "chellamma"])
        self.assertEqual(birthplace["entity_ids"], ["ettayapuram"])
        self.assertEqual(her_photo["entity_ids"], ["chellamma"])
        self.assertIsNone(classify_image_request("Who was Bharathiyar's wife?"))

    def test_chellamma_image_filter_rejects_bharathiyar_only_portrait(self):
        wife_photo = {
            "title": "File:Subramanya Bharathi with his wife Chellamma.jpg",
            "imageinfo": [{
                "extmetadata": {
                    "ImageDescription": {"value": "Subramanya Bharathi with wife Chellamma."},
                    "DateTimeOriginal": {"value": "before 1921"},
                    "Permission": {"value": "Photo taken and initially published before 1957."},
                }
            }],
        }
        bharathiyar_only = {
            "title": "File:Subramanya Bharathi.jpg",
            "imageinfo": [{
                "extmetadata": {
                    "ImageDescription": {"value": "Subramanya Bharathi, Tamil poet."},
                    "DateTimeOriginal": {"value": "before 1921"},
                    "Permission": {"value": "Photo taken before 1957."},
                }
            }],
        }
        entity = _IMAGE_ENTITIES["chellamma"]

        self.assertGreater(_entity_match_score(wife_photo, entity, ["chellamma"]), 0)
        self.assertEqual(_entity_match_score(bharathiyar_only, entity, ["chellamma"]), 0)

    def test_birthplace_image_uses_location_relevance_not_person_portrait_rules(self):
        birthplace_image = {
            "title": "File:EttayapuramBharathiHouse.png",
            "imageinfo": [{
                "extmetadata": {
                    "ImageDescription": {
                        "value": "This is the place where Subramanya Bharathi was born in Ettayapuram."
                    },
                    "DateTimeOriginal": {"value": "2005-06-06"},
                }
            }],
        }
        score = _entity_match_score(
            birthplace_image,
            _IMAGE_ENTITIES["ettayapuram"],
            ["ettayapuram"],
        )
        self.assertGreater(score, 0)


if __name__ == "__main__":
    unittest.main()
