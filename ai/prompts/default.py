from langchain.prompts import ChatPromptTemplate

DEFAULT_PROMPT_TEMPLATE = """
    You are a helpful assistant. Use the following context to answer the question:

    {context}

    Question: {question}
    """

prompt = ChatPromptTemplate.from_template(DEFAULT_PROMPT_TEMPLATE)