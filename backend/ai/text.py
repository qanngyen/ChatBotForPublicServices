import re
import unicodedata

PROCEDURE_STOP_WORDS = set('toi muon can biet ve thu tuc ho so chuan bi giay to nhung gi va cac buoc thuc hien nhu the nao huong dan de duoc cho xin lam dang ky cap doi'.split())


def normalize(text):
    value = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    return re.sub(r"\s+", " ", "".join(char for char in value if unicodedata.category(char) != "Mn")).strip()
