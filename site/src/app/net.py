"""One place that builds the secure-connection settings for calls to Google.

Certificate checks are ALWAYS on. We ship our own certificate bundle (certifi) so it
works on every computer, including Macs whose Python has no certificates installed.
"""
import ssl


def tls_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()
