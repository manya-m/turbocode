"""Recursive Language Model (RLM) querying.

Instead of pasting a huge text into the prompt, the text lives in a Python variable `context`.
The model only sees its size and a preview, writes code to inspect it, and can call
llm_query(prompt) on pieces. If a piece is itself too big, llm_query recurses into another RLM.
Idea from "Recursive Language Models" (Zhang & Khattab, 2025).
"""

import contextlib
import io
import json
import re

SUB_CALL_LIMIT = 120_000   # characters a plain sub-call may receive; bigger prompts recurse
MAX_DEPTH = 2
MAX_STEPS = 12

SYSTEM = """You answer a question about a large text that is stored in the Python variable `context` \
(a str of {size} characters). You cannot read it directly; you explore it with code.

Write Python inside ```python blocks. The code runs in a persistent namespace with `context`, `re`, `json`, \
and `llm_query(prompt: str) -> str`, which asks a helper model (put the chunk text inside the prompt; keep \
each call under ~100k characters; batch work, e.g. one call per chunk). print() what you need; output is \
truncated to 4000 characters.

Strategy: peek at the structure first (length, first/last lines, delimiters), use regex/string search for \
exact facts, and use llm_query over chunks for fuzzy or semantic questions. Combine the results in code.
When you are sure, reply with FINAL(your answer) outside any code block. Answer precisely and concisely."""


def rlm_answer(llm, context: str, question: str, depth: int = 0) -> str:
    def llm_query(prompt: str) -> str:
        if len(prompt) > SUB_CALL_LIMIT and depth < MAX_DEPTH:
            return rlm_answer(llm, prompt, "Do what the beginning of this text asks, about the rest of it.", depth + 1)
        return llm.complete([{"role": "user", "content": prompt[: SUB_CALL_LIMIT * 2]}])

    namespace = {"context": context, "re": re, "json": json, "llm_query": llm_query}
    preview = context[:1500]
    messages = [
        {"role": "system", "content": SYSTEM.format(size=len(context))},
        {"role": "user", "content": f"Question: {question}\n\nFirst 1500 characters of context:\n{preview}"},
    ]
    for _ in range(MAX_STEPS):
        reply = llm.complete(messages)
        messages.append({"role": "assistant", "content": reply})
        code_blocks = re.findall(r"```(?:python)?\n(.*?)```", reply, re.S)
        final = re.search(r"FINAL\((.*)\)\s*$", reply.strip(), re.S)
        if final and not code_blocks:
            return final.group(1).strip()
        if not code_blocks:
            messages.append({"role": "user", "content": "Write a ```python block, or answer with FINAL(...)."})
            continue
        outputs = []
        for code in code_blocks:
            buffer = io.StringIO()
            try:
                with contextlib.redirect_stdout(buffer):
                    exec(code, namespace)
            except Exception as e:  # show the error to the model so it can fix its code
                print(f"{type(e).__name__}: {e}", file=buffer)
            outputs.append(buffer.getvalue()[:4000])
        messages.append({"role": "user", "content": "Output:\n" + "\n---\n".join(outputs)})
    return llm.complete(messages + [{"role": "user", "content": "Give your best final answer now, in plain text."}])
