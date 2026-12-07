# Week 10: pilot with real testers

2026-12-07. Branch `week10-pilot`. Live site https://governeddesk.vercel.app, cloud API revision
`00010-74g` (Haiku main, Gemini backup).

## Setup

- 3 testers, not the builder. Each got the guide (`docs/pilot.md`, pasted into a message because the
  repo is private), one made-up policy file and a question sheet (`docs/pilot-samples/`).
- They signed up themselves, created a company, uploaded the policy and asked questions. Assist was
  optional. Order actions are not connected on the live site (the Ops agent is laptop only).
- 1 of the 3 used the builder's laptop with the builder present (supervised); 2 used their own.
- Numbers: `npm run pilot:report -- 2026-12-07` (counts only; no questions, answers or emails).

## Results

| | |
|---|---|
| Testers / companies | 3 / 3 |
| Documents uploaded | 3, all reached "ready" |
| `/ask` questions | 7: 5 answered, 2 refused (1 "not in the sources", 1 weak match) |
| `/ask` latency | p50 1.87 s, p95 2.54 s (n = 7) |
| Assist | 1 request, routed to "answer", 8.4 s |
| Approver decisions | 0 (no order actions reach the approval step on the live site) |
| Model cost | $0.0017 |
| Errors / limits hit | none |

- Latency is in line with week 8 (`/ask` p50 1.78 s, p95 4.12 s over 16 of my own requests).
- Whether the 2 refusals were right is not known: the report stores no question text, by design,
  and the testers did not report them as wrong.

## Findings

1. **Answers vanished on refresh** (seen by the supervised tester). The Ask page held the answer only
   in page memory, so a refresh lost it. Fixed the same day (decision 22): the last 5 answers are kept
   in the browser tab, tied to the user and company, and cleared on log out or when another user logs
   in. Checked on the laptop and on the live site.
2. **The pilot report hid 2 of the 3 testers.** It left out every `@example.com` user, because that is
   the domain of the test scripts' throwaway accounts, and testers picked the same domain for their
   fake sign-up emails (the guide said "any email"). Fixed: only the script name patterns
   (`rls-`, `storage-`, `cloud-`, `eval-`) are left out. Before the fix the report said 1 user, 2 questions.
3. Sample answers checked by hand from screenshots were correct and cited (express delivery $12.99;
   $6 return fee on a $30 order; 48 hours to report a broken item).

## What this does not show

- **Accuracy.** 7 questions from 3 people, on clean made-up policies close to the eval sets. The evals
  (weeks 2-4) remain the accuracy evidence; the pilot only shows that strangers can sign up, upload
  and get cited answers on the live site without help.
- **Feedback.** No written replies came back (the guide asked for a wrong answer, anything slow or
  confusing, and a 1-5 trust score). The only feedback is finding 1, seen in person.
- **Approvals.** No approver decisions, so the preference data for tuning (decision 19) is still
  synthetic only.
- One tester was supervised, which can soften feedback and hide confusion.

Spend: $0.0017 on the pilot, plus about $0.001 for the local Ask fix check.
