"""Suggest an editable code following the most recently created procedure."""
import re

from sqlalchemy import select

from extensions import db
from models.procedure import Procedure


def increment_code(code):
    numeric = re.search(r'([0-9]+)$', code)
    if numeric:
        suffix = numeric.group(1)
        result = code[:numeric.start()] + str(int(suffix) + 1).zfill(len(suffix))
    else:
        letters = re.search(r'([A-Za-z]+)$', code)
        if letters:
            suffix = letters.group(1)
            number = 0
            for letter in suffix.upper():
                number = number * 26 + ord(letter) - ord('A') + 1
            number += 1
            value = ''
            while number:
                number, remainder = divmod(number - 1, 26)
                value = chr(ord('A') + remainder) + value
            result = code[:letters.start()] + (value.lower() if suffix.islower() else value)
        else:
            result = code + '001'
    if len(result) > 100:
        raise ValueError('Mã kế tiếp vượt 100 ký tự. Hãy rút gọn mã của thủ tục gần nhất.')
    return result


def suggest():
    latest = db.session.scalar(select(Procedure).order_by(Procedure.created_at.desc(), Procedure.id.desc()).limit(1))
    candidate = increment_code(latest.code) if latest else 'TTHC-0001'
    while db.session.scalar(select(Procedure.id).where(Procedure.code == candidate)):
        candidate = increment_code(candidate)
    return candidate
