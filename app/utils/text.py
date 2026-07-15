import re


def normalize_text(text: str) -> str:
    """
    Нормализует текст статьи перед дальнейшей обработкой.
    """

    if not text:
        return ""

    text = text.replace("\xa0", " ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()
