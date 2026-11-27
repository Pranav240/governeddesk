"""Supabase clients.

- user_client(token): publishable key + the user's login token. RLS applies. Used for every read
  that decides what a user may see, including search.
- admin_client(): secret key. Bypasses RLS. Only for ingestion writes, after the caller has been
  checked with user_client.
"""

from supabase import Client, ClientOptions, create_client
from supabase_auth.errors import AuthApiError

from .config import get_settings

_OPTS = dict(auto_refresh_token=False, persist_session=False)


def admin_client() -> Client:
    s = get_settings()
    return create_client(s.supabase_url, s.secret_key, options=ClientOptions(**_OPTS))


def user_client(token: str) -> Client:
    s = get_settings()
    client = create_client(s.supabase_url, s.publishable_key, options=ClientOptions(**_OPTS))
    client.postgrest.auth(token)
    return client


class AuthUnavailable(Exception):
    """Supabase Auth could not be reached (network or config problem), as opposed to a bad token."""


def user_id_from_token(token: str) -> str | None:
    """Ask Supabase Auth who owns this token. None if invalid or expired."""
    s = get_settings()
    client = create_client(s.supabase_url, s.publishable_key, options=ClientOptions(**_OPTS))
    try:
        res = client.auth.get_user(token)
    except AuthApiError:
        return None  # Supabase answered: token rejected
    except Exception as e:
        raise AuthUnavailable(str(e)) from e
    return res.user.id if res and res.user else None


def first_row(res) -> dict | None:
    """maybe_single() returns None or a response with data=None when there is no row."""
    return res.data if res is not None and res.data else None
