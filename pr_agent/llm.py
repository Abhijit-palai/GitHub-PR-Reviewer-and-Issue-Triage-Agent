"""llm.py - Creates the chat model from MODEL_NAME like 'anthropic:model-name'."""

import os

KEY_NAMES = {
    "google_genai": "GOOGLE_API_KEY"
}


def get_llm(model_name: str):
    provider = model_name.split(":", 1)[0] if ":" in model_name else None
    key_name = KEY_NAMES.get(provider)
    if key_name and not os.getenv(key_name):
        raise RuntimeError(f"{key_name} is missing. Add it to your .env file.")
    from langchain.chat_models import init_chat_model

    return init_chat_model(model_name)