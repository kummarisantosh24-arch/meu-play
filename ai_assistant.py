def generate_summary(transcript):
    """Create a basic summary from a video transcript."""

    if not transcript or not transcript.strip():
        return "Please provide a video transcript."

    words = transcript.split()

    summary = " ".join(words[:80])

    if len(words) > 80:
        summary += "..."

    return summary


def explain_video(transcript, question):
    """Prepare a video explanation request."""

    if not transcript or not transcript.strip():
        return "Please provide a video transcript."

    if not question or not question.strip():
        return "Please enter your question."

    return (
        "Question: " + question
        + "\n\nVideo content:\n" + transcript
        + "\n\nConnect an AI service to generate "
          "an actual answer based on this content."
    )


def detect_video_language(language):
    """Identify the selected video language."""

    languages = {
        "te": "Telugu",
        "en": "English",
        "hi": "Hindi",
        "ta": "Tamil",
        "kn": "Kannada"
    }

    return languages.get(
        language.lower(),
        "Other"
    )

def get_ai_response(message):
    message = message.lower().strip()

    if "hello" in message or "hi" in message:
        return "Hello! Welcome to Meu Play AI Assistant!"

    elif "your name" in message:
        return "I am Meu Play AI Assistant."

    elif "how are you" in message:
        return "I am doing great! How can I help you?"

    elif "youtube" in message:
        return "Meu Play helps you explore video content!"

    elif "bye" in message:
        return "Goodbye! Have a great day!"

    else:
        return "I am Meu Play AI Assistant. Please tell me more."


if __name__ == "__main__":
    print("Meu Play AI Assistant is running!")
    print("Type 'exit' to stop.")

    while True:
        user_message = input("You: ")

        if user_message.lower().strip() == "exit":
            print("Meu Play AI: Goodbye!")
            break

        response = get_ai_response(user_message)
        print("Meu Play AI:", response)