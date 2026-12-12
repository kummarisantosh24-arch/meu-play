# ============================================
# Meu Play AI Assistant
# Video Summary, Explanation & Language Detection
# ============================================

import unittest

from ai_assistant import (  # pyright: ignore[reportMissingImports]
    generate_summary,
    explain_video,
    detect_video_language
)

# Sample video transcript
transcript = """
Welcome to MeuTube. This platform helps creators
share videos, discover Telugu content, and connect
with audiences around the world.
"""


class AIAssistantTests(unittest.TestCase):
    def test_summary_handles_empty_transcript(self):
        self.assertEqual(
            generate_summary(""),
            "Please provide a video transcript."
        )

    def test_summary_limits_output_to_eighty_words(self):
        words = [f"word{index}" for index in range(81)]
        summary = generate_summary(" ".join(words))
        self.assertEqual(len(summary.removesuffix("...").split()), 80)
        self.assertTrue(summary.endswith("..."))

    def test_explanation_requires_question(self):
        self.assertEqual(
            explain_video(transcript, ""),
            "Please enter your question."
        )

    def test_language_detection(self):
        self.assertEqual(detect_video_language("te"), "Telugu")
        self.assertEqual(detect_video_language("unknown"), "Other")


if __name__ == "__main__":
    print("=" * 40)
    print("           Meu Play AI Assistant")
    print("=" * 40)

    print("\nVIDEO SUMMARY")
    print("-" * 40)
    print(generate_summary(transcript))

    print("\nVIDEO EXPLANATION")
    print("-" * 40)
    print(explain_video(transcript, "What is Meu Play?"))

    print("\nVIDEO LANGUAGE")
    print("-" * 40)
    print(detect_video_language("te"))

    print("\n" + "=" * 40)
    print("       Meu Play AI Assistant Test Completed")
    print("=" * 40)