import secrets

def generate_qr_code(type_prefix, identifier):
    """
    Generates a QR code string.
    Matches the logic in src/lib/qrcode.ts
    """
    random_hex = secrets.token_hex(6)
    return f"{type_prefix}:{identifier}:{random_hex}"
