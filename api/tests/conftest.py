"""Keep tests away from real keys (week 8).

pytest loads this file before any test module, so it runs before `app` or `litellm` is imported.
- litellm calls load_dotenv() on import unless LITELLM_MODE is set to something other than DEV.
  That pulled api/.env (real Supabase and Anthropic keys) into every local test run.
- Tests fake every Supabase and model call, so they get fake settings instead. Same as CI.
"""

import os

os.environ["LITELLM_MODE"] = "PRODUCTION"  # stops litellm from loading api/.env
os.environ.update({
    "SUPABASE_URL": "http://supabase.invalid",
    "SUPABASE_PUBLISHABLE_KEY": "dummy",
    "SUPABASE_SECRET_KEY": "dummy",
})
for name in ("ANTHROPIC_API_KEY", "OPS_HMAC_SECRET", "PINECONE_API_KEY"):
    os.environ.pop(name, None)  # set by `uv run --env-file .env`; no test should reach a real service
