-- Week 6 fix: an edit also carries the reply the approver approved.
-- The Ops agent's draft reply was written for the original arguments (for example the full refund
-- amount), so after an edit it could tell the customer the wrong thing. The approver now edits the
-- reply with the arguments, and both are kept: proposed_action holds the draft, edited_reply the
-- approved text (preference data for week 7).
-- Users still cannot write this table (no grant); only the backend inserts decisions.

alter table public.decisions
  add column edited_reply text
    check (edited_reply is null or char_length(edited_reply) between 1 and 4000);

alter table public.decisions
  add constraint decisions_edit_has_reply check ((decision = 'edit') = (edited_reply is not null));
