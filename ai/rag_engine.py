from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
import re

import os, sys
from pathlib import Path

import logging
logger = logging.getLogger("rag_engine")
logging.basicConfig(level=logging.INFO)

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from .prompts import demo_prompt
from .vector_store.doc_helper import format_docs
from config import OPENAI_API_KEY, OPENAI_DEFAULT_CHAT_MODEL
from api.test_routes import list_entities, list_fields
# import ast


def get_weather(args):
    # arg_dict = ast.literal_eval(args)
    # return f"Weather in {arg_dict["city"]} is sunny."
    return "Mock response to Weather API call!"


def calculate_vat(args, rate=19):
    # arg_dict = ast.literal_eval(args)
    # return arg_dict["amount"] * (arg_dict["rate"] / 100)
    return "Mock response to VAT API call!"


# TODO: is LLM capable to call the functions without the following logic???
#  check and implement if it is possible
# TODO: if multiple function use will be needed, arrange here accordingl
#  (Current setup: only call 1st function in called_tools)

def tool_call(called_tools):
    if called_tools:
        
        for tool in called_tools:
            return "This response created by CuswaTech team. {} called".format(tool["function"]["name"]), []
            #function = tool["function"]["name"]
            #args = tool["function"]["arguments"]
            #if function == "get_weather":
            #    return get_weather(args), ["get_weather"]
            #elif function == "calculate_vat":
            #    return calculate_vat(args), ["calculate_vat"]
    else:
        return "", []

def tool_call2(called_tools):
    if called_tools:
        
        for tool in called_tools:
            function = tool["function"]["name"]
            args = tool["function"]["arguments"]
            if function == "list_entities":
                return list_entities(), ["list_entities"]
            elif function == "list_fields":
                return list_fields(args), ["list_fields"]
    else:
        return "", []


def clean_markdown_response(text):
    """
    Clean LLM response for better markdown rendering.
    Removes HTML tags and normalizes whitespace.
    """
    # Remove HTML tags like <span lang="tr">
    text = re.sub(r'<[^>]+>', '', text)
    
    # Convert escaped newlines to actual newlines
    text = text.replace('\\n', '\n')
    
    # Remove excessive whitespace but keep markdown structure
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    return text.strip()


class RAGPipeline:
    def __init__(self, retriever, tools=None, prompt=demo_prompt):
        self.retriever = retriever
        self.tools = tools
        self.prompt = prompt

#TODO remove tools parameter
    def run(self, query, chat_model=None, agent_id=None):
        # TODO for debug, to be removed
        # context = self.retriever.invoke(query)
        # print("Retrieved docs:", context)
        # return ""

        model_name = chat_model or OPENAI_DEFAULT_CHAT_MODEL
        tool_to_call = None

        # 1. RAG: Dokümanlardan context ile LLM cevabı
        llm_rag = ChatOpenAI(
            api_key=OPENAI_API_KEY,
            model=model_name
        )
        docs = self.retriever.invoke(query)
        context = format_docs(docs)
        prompt_text = self.prompt.format(context=context, question=query)
        result_rag = llm_rag.invoke(prompt_text)
        parsed_result = StrOutputParser().invoke(result_rag)
    
        # 2. Cevapta tool çağrısı ihtiyacı var mı kontrol et
        # Artık <TOOL_NEEDED> tagı ile kontrol ediliyor, dil bağımsız
        needs_tool = False
        if self.tools:
            if "<tool_needed>" in parsed_result.lower():
                needs_tool = True

        # 3. Tool çağrısı gerekiyorsa, tools ile LLM çağrısı yap
        if self.tools and needs_tool:
            llm_tool = ChatOpenAI(
                api_key=OPENAI_API_KEY,
                model=model_name,
                model_kwargs={"tools": self.tools}
            )
            response = llm_tool.invoke(query)
            if "tool_calls" in response.additional_kwargs:
                tool_to_call = response.additional_kwargs["tool_calls"]
            else:
                tool_to_call = None
        else:
            tool_to_call = None

        # <TOOL_NEEDED> tagını cevaptan çıkar
        parsed_result = parsed_result.replace("<TOOL_NEEDED>", "").replace("<tool_needed>", "")
        
        # Clean markdown response
        parsed_result = clean_markdown_response(parsed_result)
        
        # Extract and deduplicate source documents by their original file path (metadata key: source_path)
        # Retriever stores metadata under 'source_path' and 'chunk_id' when building chunks.
        sources_dict = {}
        for doc in docs:
            # prefer 'source_path' (used by Retriever), fallback to 'source' for backward compatibility
            source_path = doc.metadata.get("source_path") or doc.metadata.get("source") or ""
            # Use filename if available, otherwise mark Unknown
            if source_path:
                filename = Path(source_path).name
            else:
                filename = "Unknown"

            # create or update grouped entry per filename
            if filename in sources_dict:
                # choose the longer preview content to represent this source
                existing_preview = sources_dict[filename]["content_preview"]
                new_preview = doc.page_content[:200] + "..." if len(doc.page_content) > 200 else doc.page_content
                if len(new_preview) > len(existing_preview):
                    sources_dict[filename]["content_preview"] = new_preview
            else:
                sources_dict[filename] = {
                    "source": filename,
                    # expose original path (may be useful for debugging)
                    "source_path": source_path or "N/A",
                    "page": doc.metadata.get("chunk_id", doc.metadata.get("page", "N/A")),
                    "content_preview": doc.page_content[:200] + "..." if len(doc.page_content) > 200 else doc.page_content
                }

        # Convert to list with index (stable order by filename)
        sources = []
        for i, (filename, source_info) in enumerate(sources_dict.items(), 1):
            source_info["index"] = i
            sources.append(source_info)
        
        logger.info("RAG response: %s", parsed_result)
        logger.info("Sources used: %s", sources)

        return parsed_result, tool_to_call, sources
