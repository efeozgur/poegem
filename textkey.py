"""Sayıları yer tutucuya çevirir: aynı cümle her seviyede tek kez çevrilsin."""
import re

NUMBER = re.compile(r'\d+(?:\.\d+)?')
SLOT = re.compile(r'\{(\d+)\}')


def split(text):
    """'Chains 5 times' -> ('Chains {0} times', ['5'])"""
    numbers = []

    def repl(m):
        numbers.append(m.group(0))
        return '{%d}' % (len(numbers) - 1)

    return NUMBER.sub(repl, text), numbers


def fill(template, numbers):
    return SLOT.sub(lambda m: numbers[int(m.group(1))] if int(m.group(1)) < len(numbers) else m.group(0), template)


def valid(source, translated):
    """Çeviri, kaynaktaki her yer tutucuyu tam olarak bir kez içermeli."""
    return bool(translated.strip()) and sorted(SLOT.findall(source)) == sorted(SLOT.findall(translated))
