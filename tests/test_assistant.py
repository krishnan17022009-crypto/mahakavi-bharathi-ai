import unittest

from assistant import (
    calculate_math,
    classify_message,
    classify_intent,
    conversation_reply,
    detect_language,
    generate_original_rap,
    get_mood_recommendation,
    is_tamil_text,
    recognize_entities,
)


class ConversationTests(unittest.TestCase):
    def test_small_talk_is_not_misclassified_as_research(self):
        for message in ("Hi", "How are you?", "I'm fine.", "Thank you.", "Good morning"):
            with self.subTest(message=message):
                self.assertEqual(classify_message(message), "smalltalk")

    def test_bharathiyar_and_other_person_are_separated(self):
        self.assertEqual(classify_message("Who is Bharathiyar?"), "biography")
        self.assertEqual(classify_message("Who is Kamaraj?"), "general")

    def test_mood_and_poem_recommendation_are_returned(self):
        self.assertEqual(classify_message("I'm feeling sad today."), "mood")
        recommendation = get_mood_recommendation("I'm feeling sad today.", "en")
        self.assertEqual(recommendation["mood"], "sad")
        self.assertEqual(recommendation["poem_id"], "kannan-paatu")

    def test_tamil_and_tanglish_language_detection(self):
        self.assertEqual(detect_language("பாரதியார் யார்?"), "ta")
        self.assertEqual(detect_language("Bharathiyar pathi sollunga"), "ta")
        self.assertEqual(detect_language("Give me a Tamil rap inspired by Bharathiyar"), "ta")
        self.assertEqual(detect_language("Translate வணக்கம் into English"), "en")
        self.assertEqual(detect_language("AI eppadi work aagum?"), "ta")
        self.assertEqual(
            detect_language("Bharathiyar Pondicherry-la irundha kaalathula ezhudhina mukkiyamana works"),
            "ta",
        )
        self.assertEqual(classify_message("Translate the Tamil rap into English"), "translation")
        self.assertEqual(classify_message("Who was Bharathiya?"), "biography")
        self.assertEqual(detect_language("Who is Bharathiyar?"), "en")
        self.assertEqual(classify_message("எனக்கு ஊக்கம் தேவை"), "mood")

    def test_intent_and_relationship_recognition_cover_family_and_follow_ups(self):
        family = classify_intent("Who is Chellamma?")
        self.assertEqual(family["intent"], "family")
        self.assertIn("chellamma", family["entities"])
        self.assertEqual(
            recognize_entities("his daughters", "bharathiyar")["entities"],
            ["thangammal", "sakunthala"],
        )
        self.assertEqual(classify_message("Chellamma pathi sollu"), "family")
        self.assertEqual(classify_message("What about him?", "bharathiyar"), "follow_up")
        self.assertEqual(classify_message("Why?", "bharathiyar"), "follow_up")
        self.assertEqual(classify_message("Explain further", "bharathiyar"), "follow_up")
        self.assertEqual(
            classify_message("What about the second one?", "bharathiyar"),
            "follow_up",
        )
        self.assertEqual(classify_message("Where did Bharathiyar escape in 1908?"), "historical")
        self.assertEqual(classify_message("Tell me Bharathiyar's real name"), "personal")

    def test_math_parser_is_safe_and_handles_requested_multiplication(self):
        self.assertEqual(classify_message("What is 25 × 4?"), "math")
        self.assertEqual(calculate_math("What is 25 × 4?"), "100")
        self.assertEqual(calculate_math("What is 17% of 240?"), "40.8")
        self.assertEqual(calculate_math("What is the square root of 144?"), "12")
        self.assertEqual(
            calculate_math("calculate __import__('os').system('x') + 1"),
            "I couldn't safely evaluate that arithmetic expression.",
        )
        self.assertEqual(
            calculate_math("What is (-1) ** 0.5?"),
            "I couldn't safely evaluate that arithmetic expression.",
        )

    def test_local_rap_follows_tamil_structure_and_is_not_attributed(self):
        rap = generate_original_rap("ta")
        for section in ("தலைப்பு", "தொடக்கம்", "சரணம் 1", "பல்லவி", "சரணம் 2", "இடைப்பகுதி", "முடிவு"):
            self.assertIn(section, rap)
        self.assertIn("இது பாரதியாரின் கவிதை அல்ல", rap)
        self.assertTrue(is_tamil_text(rap))
        self.assertFalse(is_tamil_text("A rap with English-only lyrics."))

    def test_fine_follow_up_is_friendly(self):
        answer, _ = conversation_reply("I'm fine.", [], "en")
        self.assertIn("lovely to hear", answer)
        self.assertIn("poem", answer)

    def test_time_and_date_use_live_indian_timezone(self):
        time_answer, _ = conversation_reply("What is the time?", [], "en")
        date_answer, _ = conversation_reply("What's today's date?", [], "en")
        self.assertIn("IST", time_answer)
        self.assertIn("India", date_answer)

    def test_joke_and_meme_are_casual_but_rap_has_its_own_intent(self):
        for message in ("Tell me a joke about Bharathiyar", "Make a meme"):
            self.assertEqual(classify_message(message), "smalltalk")
        self.assertEqual(classify_message("Generate a Tamil rap"), "creative_rap")


if __name__ == "__main__":
    unittest.main()
