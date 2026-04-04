from typing import Literal
from langchain_community.chat_models import ChatOllama, ChatAnthropic, ChatOpenAI

import os, sys, json
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from config import OPENAI_API_KEY

LLMSource = Literal["openai", "anthropic", "ollama"]

class LLMProviderSelector:
    @staticmethod
    def get_llm(source: LLMSource, model: str):
        if source == "openai":
            return ChatOpenAI(model=model, api_key=OPENAI_API_KEY, temperature=0.3)
        elif source == "anthropic":
            return ChatAnthropic(model=model)
        elif source == "ollama":
            return ChatOllama(model=model)
        else:
            raise ValueError(f"Unsupported LLM provider: {source}")