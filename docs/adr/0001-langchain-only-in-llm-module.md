# All LangChain code is in `llm.py`

The app uses LangChain to change the model provider and to run the tool loop of the question call. All LangChain code is in `src/german_practice/llm.py`. The other modules call only the functions of `llm.py` and get our own Pydantic schemas back. If we remove LangChain or change to a different framework, only `llm.py` changes. The app uses only the small set of LangChain features in `DESIGN-M1.md` §3, so that the calls behave the same way on each provider.
