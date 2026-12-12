"""TLS settings for calls to Google. Certificate checks stay on; we use the certifi bundle so it works on every computer."""
import ssl


def tls_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()
