"""Guard for tests/conftest.py: after litellm is imported, no real key from api/.env is visible."""

import os

import litellm  # noqa: F401  (its import is what used to load api/.env)


def test_no_real_keys_after_litellm_import():
    assert os.environ["SUPABASE_SECRET_KEY"] == "dummy"
    assert os.environ["SUPABASE_URL"] == "http://supabase.invalid"
    for name in ("ANTHROPIC_API_KEY", "OPS_HMAC_SECRET", "PINECONE_API_KEY"):
        assert name not in os.environ
