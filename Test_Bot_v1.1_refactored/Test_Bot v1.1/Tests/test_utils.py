
def test_format_price_basic():
    from utils import extract_price
    assert extract_price("$19.99") == "$19.99"
    assert extract_price("19.99") == "$19.99"
