import pytest


@pytest.fixture
def make_abstract_record():
    """Factory for a plausible abstract record dict, with the columns of the raw
    per-year files in output/raw/. Shared across test files so a schema change only
    needs updating here, not in every test module that builds a fixture row."""

    def _make(**overrides):
        record = {
            "abstract_id": "1",
            "year": 2024,
            "title": "A real talk",
            "abstract_text": "Some real abstract text.",
            "has_abstract_text": True,
            "first_author": "Jane Doe",
            "authors_affiliations_raw": "<b>Jane Doe</b>, Some University",
            "session_name": "A Session",
            "session_ids": "1000",
            "session_type": "Oral",
            "program_code": "PP",
            "program_title": "Paleoceanography",
            "final_paper_number": "PP001-01",
            "withdrawn": False,
            "abstract_url": "https://agu.confex.com/agu/agu24/meetingapp.cgi/Paper/1",
        }
        record.update(overrides)
        return record

    return _make
