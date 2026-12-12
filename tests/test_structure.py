from retenos.structure import is_back_matter, is_front_matter, main_content_range


def units(labels, titles=None):
    titles = titles or [""] * len(labels)
    return [
        {"idx": i, "label": lab, "title": t}
        for i, (lab, t) in enumerate(zip(labels, titles, strict=True))
    ]


def toc(*entries):
    return [{"title": t, "unit_index": i, "level": lvl} for t, i, lvl in entries]


def test_classifies_titles():
    for title in ["Preface", "Table of Contents", "1. Foreword", "Acknowledgments", "Cover"]:
        assert is_front_matter(title), title
    for title in ["Index", "Bibliography", "Notes", "About the Author", "References (part 2)"]:
        assert is_back_matter(title), title
    for title in ["Introduction", "Chapter 1: Cells", "Appendix A", "Glossary", "Prologue"]:
        assert not is_front_matter(title) and not is_back_matter(title), title


def test_roman_labels_mark_front_matter_in_pdfs():
    us = units(["i", "ii", "iii", "1", "2", "3"])
    assert main_content_range("pdf", us, []) == (3, 5)


def test_toc_skips_front_and_back_matter():
    us = units([str(n) for n in range(1, 21)])
    entries = toc(
        ("Cover", 0, 1),
        ("Contents", 1, 1),
        ("Preface", 3, 1),
        ("Chapter 1", 5, 1),
        ("Section 1.1", 6, 2),
        ("Chapter 2", 10, 1),
        ("Appendix A", 14, 1),
        ("Bibliography", 16, 1),
        ("Index", 18, 1),
    )
    assert main_content_range("pdf", us, entries) == (5, 15)


def test_section_titles_without_toc():
    us = units(["1", "2", "3", "4"], ["Dedication", "Introduction", "Cells", "Index"])
    assert main_content_range("epub", us, []) == (1, 2)


def test_full_range_when_nothing_is_detected():
    assert main_content_range("pdf", units(["1", "2", "3"]), []) == (0, 2)
    us = units(["1", "2"], ["Preface", "Index"])
    assert main_content_range("epub", us, []) == (0, 1)
    assert main_content_range("video", units(["0:00", "2:00"], ["Preface", "x"]), []) == (0, 1)
