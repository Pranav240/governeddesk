# Week 8 pilot: guide for testers

Thanks for trying GovernedDesk. It takes about 10 minutes. Everything is a demo: use made-up
data only, never real customer or personal information.

## Steps

1. Open https://governeddesk.vercel.app and sign up with any email and a new password.
2. Create a company (any name).
3. **Documents:** upload one or two short policy files (.txt, .md, .pdf or .docx, under 10 MB).
   Your own made-up policy is best, e.g. a returns, shipping or leave policy. Wait for **ready**.
4. **Ask:** ask 5-10 questions, some the policy answers and some it does not.
   A good answer cites the policy; a question the policy does not cover should be refused.
5. **Assist (optional):** type a customer message, e.g. "What is your return window?".
   Order actions (refunds, cancellations) are not connected in the demo and will say so.
6. Tell Pranav what was wrong or confusing: a wrong answer, a refusal that should have been an
   answer, an answer that should have been a refusal, anything slow or unclear.

Limits: 20 questions per person per day, and a shared daily budget. If you see "limit", try tomorrow.

## What is measured (counts only)

The pilot report (`npm run pilot:report -- <start date>`) reads counts from the database: active
users, questions, answers vs refusals (and why), latency p50/p95, model cost, documents, assist
requests and approver decisions. It does not print questions, answers, documents or emails.
Your company's data is visible only to your company (Row Level Security); the owner can delete
your account and data on request.
