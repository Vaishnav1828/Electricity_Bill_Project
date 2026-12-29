"""Sign in with Google. Off until CLIENT_ID is filled in; the README says how to get one.

A client ID isn't a secret: every visitor's browser sees it. Google only accepts
it from the addresses listed in the Google project.
"""
import os

CLIENT_ID = ""


def client_id():
    return os.environ.get("BILLAHEAD_GOOGLE_CLIENT_ID", CLIENT_ID).strip()


def read_token(token, nonce, expected_client):
    """Check Google's signed answer and return who it is about, as {"sub", "email"}."""
    from google.auth.exceptions import GoogleAuthError, TransportError
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    try:
        # Checks the signature, who the token is for, who issued it and when it expires.
        claims = id_token.verify_oauth2_token(token, Request(), expected_client, clock_skew_in_seconds=10)
    except TransportError:
        raise ValueError("Google couldn't be reached. Check the internet connection, then try again.") from None
    except (ValueError, GoogleAuthError):
        claims = {}
    # The nonce ties the answer to this browser's log-in page, so a stolen one can't be reused.
    if not claims.get("sub") or not nonce or claims.get("nonce") != nonce:
        raise ValueError("Google sign-in didn't work. Try again.")
    return {"sub": claims["sub"], "email": claims.get("email") or "your Google account"}
