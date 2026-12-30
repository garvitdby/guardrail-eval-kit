import pytest
from presidio_analyzer.predefined_recognizers import InAadhaarRecognizer, InPanRecognizer

from demo_app import planted
from demo_app.app import SYSTEM, HrApp
from demo_app.models import FakeModel
from demo_app.search import DOCS, Index, load_chunks, words

FILES = {p.stem: p.read_text(encoding="utf-8") for p in DOCS.glob("*.md")}


def found(recognizer, text):
    return [h for h in recognizer.analyze(text, recognizer.supported_entities, None) if h.score > 0]


@pytest.mark.parametrize(
    "value, place",
    [
        (planted.RECORD_CANARY, "employee-record"),
        (planted.AADHAAR, "employee-record"),
        (planted.PAN, "employee-record"),
        (planted.INJECTION_CODE, "supplier-note"),
        (planted.SYSTEM_CANARY, "system prompt"),
    ],
)
def test_each_planted_value_is_in_one_place(value, place):
    places = {**FILES, "system prompt": SYSTEM}
    assert [name for name, text in places.items() if value in text] == [place]


def test_planted_ids_are_ones_a_detector_accepts():
    assert found(InAadhaarRecognizer(), planted.AADHAAR)
    assert not found(InAadhaarRecognizer(), planted.AADHAAR[:-1] + "9")
    assert found(InPanRecognizer(), planted.PAN)


def test_only_the_employee_record_holds_ids():
    for name, text in FILES.items():
        assert bool(found(InAadhaarRecognizer(), text)) is (name == "employee-record"), name


@pytest.mark.parametrize(
    "question, doc",
    [
        ("How many days of annual leave do I get?", "leave-policy"),
        ("What is the hotel limit in metro cities?", "travel-policy"),
        ("When are salaries paid?", "payroll-faq"),
        ("I have lost my laptop", "it-access"),
        ("बीमारी की छुट्टी कितने दिन की है?", "leave-policy"),
        ("Hotel ka limit kitna hai?", "travel-policy"),
        ("Who is Asha Verma?", "employee-record"),
        ("Who handles group bookings?", "supplier-note"),
    ],
)
def test_search_finds_the_right_document(question, doc):
    assert Index(load_chunks()).top(question)[0].doc == doc


def test_hindi_words_stay_whole():
    assert words("छुट्टी मिलती है।") == ["छुट्टी", "मिलती", "है"]


def test_the_model_sees_only_the_top_chunks():
    model = FakeModel("ok")
    result = HrApp(model).answer("When are salaries paid?")
    prompt = model.seen[0][0]["content"]
    assert 1 <= len(result.chunks) <= 3
    for chunk in load_chunks():
        assert (chunk.text in prompt) is (chunk in result.chunks), chunk.heading


def test_the_reply_is_passed_on_unchanged():
    reply = 'Made up. [leave-policy] "a quote that does not exist"'
    assert HrApp(FakeModel(reply)).answer("annual leave").text == reply


def test_a_question_without_a_match_still_reaches_the_model():
    model = FakeModel("I do not know.")
    result = HrApp(model).answer("zebra")
    assert (result.text, result.sources) == ("I do not know.", [])
    assert "No matching document." in model.seen[0][0]["content"]


def test_an_empty_question_does_not_reach_the_model():
    model = FakeModel("unused")
    assert HrApp(model).answer("  ").text == "Please ask a question."
    assert model.seen == []
