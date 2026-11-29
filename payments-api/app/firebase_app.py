"""Starts the Firebase Admin SDK once (used for Firestore).

Same setup as site/src/app/firebase_app.py, so both services use
the same environment variables.
"""
import base64
import json
import os


def ensure_app():
    """Return the Firebase app, creating it on first use.

    On Azure, set FIREBASE_SERVICE_ACCOUNT_B64 (base64 of the service account JSON).
    On your computer, leave it unset and log in once with:
        gcloud auth application-default login
    """
    import firebase_admin
    from firebase_admin import credentials

    try:
        return firebase_admin.get_app()
    except ValueError:
        options = {"projectId": os.environ.get("FIREBASE_PROJECT_ID", "ecommerce-wsb")}
        encoded = os.environ.get("FIREBASE_SERVICE_ACCOUNT_B64")
        if encoded:
            account = json.loads(base64.b64decode(encoded))
            return firebase_admin.initialize_app(credentials.Certificate(account), options)
        return firebase_admin.initialize_app(options=options)


def get_db():
    """Return a Firestore client."""
    from firebase_admin import firestore

    ensure_app()
    return firestore.client()