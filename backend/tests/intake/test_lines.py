from app.intake.evaluation import PageText, evaluate_lines
from app.intake.schemas import ExtractedDiagnosis, ExtractedItem

TEXT_PAGE = PageText(
    number=1,
    text="1. M19.071 Primary osteoarthritis, right ankle\nL3020 Custom Molded Arch Supp LT 1",
    has_reliable_text=True,
)
SCANNED_PAGE = PageText(number=2, text="", has_reliable_text=False)
PAGES = (TEXT_PAGE, SCANNED_PAGE)


def item(code: str | None, page: int | None = 1, **extra) -> ExtractedItem:
    values = {"description": "Custom Molded Arch Supp", "side": "LT", "quantity": 1} | extra
    return ExtractedItem(code=code, page=page, **values)


def test_item_on_text_page_is_verified() -> None:
    items, _ = evaluate_lines([item("L3020")], [], PAGES)

    assert items == [
        {
            "code": "L3020",
            "description": "Custom Molded Arch Supp",
            "side": "LT",
            "quantity": 1,
            "page": 1,
            "verified": True,
        }
    ]


def test_item_code_not_on_its_text_page_is_dropped() -> None:
    """A code the document does not contain is never saved."""
    items, _ = evaluate_lines([item("E0601")], [], PAGES)

    assert items == []


def test_item_on_scanned_page_is_kept_but_not_verified() -> None:
    items, _ = evaluate_lines([item("L3020", page=2)], [], PAGES)

    assert items[0]["verified"] is False


def test_line_without_code_or_without_real_page_is_dropped() -> None:
    items, _ = evaluate_lines(
        [item(None), item("  "), item("L3020", page=None), item("L3020", page=7)], [], PAGES
    )

    assert items == []


def test_bad_quantity_becomes_null() -> None:
    items, _ = evaluate_lines(
        [item("L3020", quantity=0), item("L3020", quantity=-2, side="RT")], [], PAGES
    )

    assert [line["quantity"] for line in items] == [None, None]


def test_diagnoses_follow_the_same_rules() -> None:
    diagnoses = [
        ExtractedDiagnosis(code="M19.071", description="Primary osteoarthritis", page=1),
        ExtractedDiagnosis(code="Z99.9", description="Invented", page=1),
        ExtractedDiagnosis(code="M79.671", description="Pain in right foot", page=2),
    ]

    _, checked = evaluate_lines([], diagnoses, PAGES)

    assert [(line["code"], line["verified"]) for line in checked] == [
        ("M19.071", True),
        ("M79.671", False),
    ]


def test_repeated_lines_are_kept_once() -> None:
    _, checked = evaluate_lines(
        [],
        [
            ExtractedDiagnosis(code="M19.071", description="Primary osteoarthritis", page=1),
            ExtractedDiagnosis(code="m19.071", description="Primary osteoarthritis", page=2),
        ],
        PAGES,
    )

    assert len(checked) == 1
