import re
import unicodedata


def normalize(text):
    value = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    return re.sub(r"\s+", " ", "".join(char for char in value if unicodedata.category(char) != "Mn")).strip()
