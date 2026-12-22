import re


def normalize_phone(value):
    """One format for every phone number: +233XXXXXXXXX for Ghana numbers."""
    s = (value or '').strip()
    if not s:
        return ''
    digits = re.sub(r'\D', '', s)
    if s.startswith('+'):
        return '+' + digits
    if digits.startswith('00'):
        return '+' + digits[2:]
    if digits.startswith('233') and len(digits) == 12:
        return '+' + digits
    if digits.startswith('0') and len(digits) == 10:
        return '+233' + digits[1:]
    return s
