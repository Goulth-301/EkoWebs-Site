"""Starts Firebase once. Same setup as the shop, so both use the same settings."""
import base64
import json
import os


def ensure_app():
    """On Azure it uses FIREBASE_SERVICE_ACCOUNT_B64. On your computer leave it empty
    and log in with: gcloud auth application-default login"""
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
    from firebase_admin import firestore

    ensure_app()
    return firestore.client()