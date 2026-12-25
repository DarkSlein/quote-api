from typing import Optional

def decode_plus(value: Optional[str]) -> Optional[str]:
    """Декодирует '+' как пробел для клиентов с form-стилем кодирования."""
    if value is None:
        return None
    return value.replace("+", " ")

def normalize_optional_str(value: Optional[str]) -> Optional[str]:
    """strip; пустая/whitespace-only строка → None."""
    if value is None:
        return None
    value = value.strip()
    return value or None