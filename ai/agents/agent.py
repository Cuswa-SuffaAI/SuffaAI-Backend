
from typing import Any
import logging
from flask import jsonify
from ai.rag_engine import RAGPipeline
from ai.prompts import demo_prompt
from ai.utils.multiretriever import MultiRetriever

logger = logging.getLogger(__name__)

class Agent:
    """
    Abstract base class for all AI agents.
    Each agent must implement context handling, support detection(?), and a handler.
    """

    def __init__(self, llm: Any, retriever: Any = None, store: Any = None, tools: Any = None, prompt = demo_prompt, agent_id: Any = None):
        """
        :param llm
        :param context: API layer or user guide
        """
        self.llm = llm
        self.retriever = retriever
        self.store = MultiRetriever(store)
        self.prompt = prompt
        if tools:
            self.prompt = prompt + "\nIf you need to call a tool to answer, add <TOOL_NEEDED> at the end of your response."
        self.tools = tools
        self.rag = RAGPipeline(retriever=self.store, tools=tools, prompt=self.prompt)
        self.agent_id = agent_id

    def handle(self, user_input: str):
        """
        Handle the input and return a response and tool suggestion message.
        """
        ai_response, tool_to_call, sources = self.rag.run(user_input, self.llm, self.agent_id)
        logger.debug("/api/chat output (other): %s", ai_response)
        extra_message = None
        if tool_to_call:
            first_tool = tool_to_call[0]
            tool_name = first_tool["function"]["name"]
            tool_desc = first_tool["function"].get("description", "")
            if tool_desc:
                extra_message = (
                    f"The AI suggests a tool: '{tool_name}'. Description: {tool_desc}\n"
                    f"Would you like me to run this tool for you?"
                )
            else:
                extra_message = (
                    f"The AI suggests a tool: '{tool_name}'.\n"
                    f"Would you like me to run this tool for you?"
                )

            return {
                "response": ai_response,
                "tool_suggestion": {
                    "tool": first_tool,
                    "message": extra_message
                },
                "sources": sources
            }
        else:
            return {
                "response": ai_response,
                "tool_suggestion": None,
                "sources": sources
            }