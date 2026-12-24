from typing import Optional

def decode_plus(value: Optional[str]) -> Optional[str]:
    """Декодирует '+' как пробел для клиентов с form-стилем кодирования."""
    if value is None:
        return None
    return value.replace("+", " ")