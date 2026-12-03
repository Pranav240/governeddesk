# Webhook receiver (week 6)

Receives signed events from the Ops Automation Agent's HTTP API (`run.paused`, `run.committed`,
`run.rejected`, `run.failed`) and updates `assist_requests` in Supabase. Realtime then pushes the
change to the `/approvals` page.

For each event it:

1. checks the HMAC-SHA256 signature over `<timestamp>.<raw body>` and refuses calls more than
   5 minutes old (replay);
2. records the `event_id` once (`webhook_events`), so a retried or replayed event changes nothing;
3. finds the request by our row id (`request_id`), and checks the run id and that the company is
   linked to that Ops tenant (`ops_links`);
4. reads the run again with a signed `GET /runs/{run_id}` and stores that view. The webhook body
   is only a signal: stored actions and draft replies always come from the Ops agent, and a late
   event cannot bring back an old status.

On a failure after step 2 the event is released, so the Ops agent's retry (3 tries) can succeed.
If all tries fail, the `/assist` page's "Check status" button reads the run directly
(`POST /requests/{id}/refresh` on the API).

```powershell
cd webhooks
npm ci
copy .env.example .env   # then fill it in yourself
npm start                # http://127.0.0.1:8200/ops-webhook
npm test
```

Secrets: the Supabase secret key and the HMAC secret shared with the Ops agent. Backend only.
Logs show event id, HTTP status and time, never bodies or headers.
