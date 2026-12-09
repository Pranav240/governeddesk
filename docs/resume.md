# GovernedDesk: resume lines

Every line below points at a measured result in this repo. Numbers come from small synthetic sets
(and two small pilots with real people); they show the work was measured, not that it generalises.

**GovernedDesk** - multi-tenant support copilot with human approval (Next.js, FastAPI, Supabase, Cloud Run)
- Built a multi-tenant RAG service on Supabase Postgres/pgvector where Row Level Security keeps each
  company's documents, answers and approvals apart; 52 automated isolation checks, 0 cross-tenant leaks
  in every eval.
- Answers cite their sources or refuse: three gates (weak match, model says not in sources, every
  citation must point at a sent chunk); 15/15 correct and 5/5 correct refusals on a held-out dev set.
- Measured before choosing: a cross-encoder reranker (BentoML) raised hit@1 from 23 to 28 of 28; hybrid
  search and Pinecone were no better than pgvector, so they were left out.
- Compared a plain tool-calling loop, the OpenAI Agents SDK and CrewAI on the same routing task (27/27
  each) and kept the plain loop; NeMo Guardrails stopped 12/12 prompt-injection attacks with 1/27
  false blocks.
- Risky actions (refunds over $500) pause for a person to approve, edit or reject; GovernedDesk calls a
  separate Ops agent over HMAC-signed HTTP and receives signed webhooks; end-to-end in the cloud 6/6
  cases, 24/24 checks.
- Fine-tuned Qwen2.5-0.5B with SFT then DPO (LoRA, free Kaggle T4): 26/44 -> 43/44 on rule checks, DPO
  worse (40/44, a length shortcut); kept Claude Haiku (44/44) and reported the negative result.
- Deployed on Google Cloud Run and Vercel with keyless CI/CD (Workload Identity), per-user and daily
  spend caps, a budget kill switch, and Gemini on Vertex AI as a failover model (20/20 answered with the
  main model down).
- Ran two pilots with real people (3 staff testers, 3 approvers): found and fixed a duplicate approval,
  a missing failure reason, a routing gap (8/12 -> 12/12) and an item-category refusal (3/5 -> 5/5),
  each judged on a fresh test set.

**Say carefully**
- LangChain: only its text splitter. Ragas: faithfulness/recall on a small synthetic set.
- Tuning data: synthetic; the approver pilot produced 0 edits, so no real preference pairs yet.
- Not used (decision 26): Weaviate, Azure AI Search, LangSmith.
