from services.visual.slide import key_numbers, strip_markdown


def test_strip_markdown_removes_emphasis_and_code():
    assert strip_markdown("use **bold**, *italic* and `code`") == "use bold, italic and code"


def test_strip_markdown_removes_heading_marks():
    assert strip_markdown("## Ohm's law\nV = IR") == "Ohm's law\nV = IR"


def test_strip_markdown_keeps_multiplication():
    assert strip_markdown("H = I * I * R * t") == "H = I * I * R * t"
    assert strip_markdown("2 ** 3 is *eight*") == "2 ** 3 is eight"


def test_strip_markdown_handles_empty():
    assert strip_markdown("") == ""
    assert strip_markdown(None) == ""


def test_key_numbers_picks_quantities_with_units():
    script = "A 12 V battery drives 2 A through 6 ohms, so it uses 24 W."
    assert key_numbers(script) == ["12 V", "2 A", "6 ohms", "24 W"]


def test_key_numbers_respects_limit_and_empty_script():
    assert key_numbers("1 V, 2 V, 3 V", limit=2) == ["1 V", "2 V"]
    assert key_numbers("") == []
