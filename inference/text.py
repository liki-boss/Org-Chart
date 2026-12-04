"""Small text helpers shared by the parsers."""
import unicodedata


def fold_accents(s):
    """'Thành phố' -> 'Thanh pho'. None becomes ''."""
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))
