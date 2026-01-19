"""
user_guide_agent.py — FastAPI app that exposes a /chat endpoint.
Flow per request:
1) Retrieve top-k chunks from PGVector via Retriever.search
2) Build a grounded prompt using the retrieved contexts
3) Call OpenAI (if key present) or return an extractive fallback
"""
#TODO base agent'a uygun düzenlenecek

from typing import List, Dict
from backend.common.vectorstore import get_retriever
from config import OPENAI_API_KEY, TOP_K, EMBEDDING_MODEL
from openai import OpenAI
# from retriever import Retriever

from transformers import AutoTokenizer
# tokenizer = AutoTokenizer.from_pretrained("bert-base-uncased")

# Aynı modelin tokenizer’ını kullan (ölçüm doğru olsun)
tokenizer = AutoTokenizer.from_pretrained(EMBEDDING_MODEL)
vectorstore_search = get_retriever().search


def build_prompt(question: str, contexts: List[Dict]) -> str:
    """Create a prompt that includes the question + retrieved snippets, token limit aware."""
    base_prompt = (
        "You are a helpful assistant answering strictly from the provided documentation.\n"
        "If the answer is not contained in the context, say you don't know and suggest where to look.\n\n"
        "Always use user's language. For example, if user asks in Turkish use formal Turkish; if user uses Arabic use formal Arabic."
        f"QUESTION: {question}\n\nCONTEXT:\n"
    )
    max_tokens = 1000
    blocks = []
    total_tokens = len(tokenizer.encode(base_prompt, add_special_tokens=False))
    for i, ctx in enumerate(contexts, 1):
        block = f"[Source {i} | {ctx['source_path']} (chunk {ctx['chunk_id']})]\n{ctx['text']}"
        block_tokens = len(tokenizer.encode(block, add_special_tokens=False))
        if total_tokens + block_tokens > max_tokens - 150:  # 32 token buffer for answer
            break
        blocks.append(block)
        total_tokens += block_tokens
    context_str = "\n\n".join(blocks)
    return (
        base_prompt + context_str + "\n\nAnswer concisely and add source numbers like [1], [2] when citing."
    )

# Explicitly pass the key so it works even if .env wasn’t loaded yet
client = OpenAI(api_key=OPENAI_API_KEY)



def answer_fallback(question: str, contexts: List[Dict]) -> str:
    """If there's no LLM key, return top excerpts so you still get value."""
    summary_lines = ["No OpenAI key provided; returning top relevant excerpts:"]
    for i, ctx in enumerate(contexts, 1):
        excerpt = ctx["text"]
        if len(excerpt) > 600:
            excerpt = excerpt[:600] + "…"
        summary_lines.append(f"[{i}] {excerpt}")
    return "\n\n".join(summary_lines)


def user_guide_chat(message: str, llm=None, k: int = None):
    """
    Finds the contexts according to the question, creates the prompt, and returns the answer.
    Args:
        message (str): The question coming from the user
        llm: The externally provided LLM/chat model object (e.g., OpenAI, ChatOpenAI, etc.)
        k (int, optional): How many contexts to retrieve. If None, TOP_K will be used.

    Returns:
        dict: {'answer': response, 'contexts': context_list}
    """
    k = k or TOP_K
    docs = vectorstore_search(message, k=k)
    contexts = [
        {
            "text": d.page_content,
            "source_path": d.metadata.get("source_path"),
            "chunk_id": d.metadata.get("chunk_id"),
        }
        for d in docs
    ]
    prompt = build_prompt(message, contexts)
    if llm is not None:
        try:
            answer = llm.invoke(prompt)
            if hasattr(answer, 'content'):
                answer = answer.content
            elif isinstance(answer, dict) and 'content' in answer:
                answer = answer['content']
            answer = str(answer).strip()
        except Exception as e:
            answer = f"LLM error: {e}\n\n" + answer_fallback(message, contexts)
    else:
        answer = answer_fallback(message, contexts)
    return {"response": answer, "contexts": contexts}

