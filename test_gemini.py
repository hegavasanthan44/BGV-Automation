
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL")

print("API Key Configured:", bool(key))
print("Selected Model:", model)

if not key or not model:
    print("Check your .env configuration.")
else:
    try:
        client = genai.Client(api_key=key)

        response = client.models.generate_content(
            model=model,
            contents="Say Gemini API connected successfully"
        )

        print(response.text)

    except Exception as e:
        print(str(e).replace(key, "[REDACTED]"))
