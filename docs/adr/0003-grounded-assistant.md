# 0003. The assistant answers only through tools over the model

Status: accepted

## Context

Operators want to ask questions ("which cast iron mains in DMA-B are older than 1960?") without SQL. A wrong number
from a language model sends a crew to the wrong street.

## Decision

The assistant has four tools: find pipes, explain a value's lineage, DMA status, today's plan. The answer text is
written from the tool result, and the citations are the object IDs the tool touched. A deterministic router runs by
default, so the assistant works air-gapped. With `UDT_LLM_BASE_URL` an OpenAI-compatible model (for example one hosted
inside the utility) chooses the tool and arguments; tools, answers and citations do not change. Questions no tool
covers are refused.

## Consequences

The evaluation scores wrong answers separately from refusals. On hand-written wordings the pattern router refuses
half the questions and answers none wrongly; that is the gap an LLM router should close, measured on the same file.
