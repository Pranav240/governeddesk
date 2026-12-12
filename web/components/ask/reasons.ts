// Why an answer was refused, in words for staff. Keys are the API's `reason` values.
export const REASONS: Record<string, string> = {
  weak_match: "No document matched closely enough.",
  not_in_sources: "The closest documents don't contain the answer.",
  bad_citations: "The answer could not be tied to a source, so it was withheld.",
  model_declined: "The model declined to answer.",
  model_output_incomplete: "The answer was cut off, so it was withheld.",
  model_unavailable: "No answer model is reachable right now. Try again later.",
};
