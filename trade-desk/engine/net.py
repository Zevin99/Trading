"""HTTPS for the app. Trusts the certifi CA bundle shipped inside the app AND the Windows certificate store, so a PC
whose Windows store is missing a root (Windows fetches roots lazily) still verifies GitHub and Yahoo. Verification is
never turned off."""
import ssl, urllib.request

_CTX = None


def context():
    global _CTX
    if _CTX is None:
        ctx = ssl.create_default_context()               # Windows store (or the OS defaults)
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())   # plus the bundled Mozilla CA list
        except Exception:
            pass
        _CTX = ctx
    return _CTX


def urlopen(req, timeout=30):
    return urllib.request.urlopen(req, timeout=timeout, context=context())
