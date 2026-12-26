import pytest

from app import rag


@pytest.mark.parametrize("question", [
    "show me the figures",
    "Show me the remaining figures",
    "how many figures are present?",
    "any figures on page 40?",
])
def test_figure_requests_are_recognised(question):
    assert rag.figure_request(question)


@pytest.mark.parametrize("question", [
    "what does the figure on page 27 show?",
    "what is a buck converter",
])
def test_other_questions_go_to_search(question):
    assert rag.figure_request(question) is None


def test_page_number_is_read():
    assert rag.figure_request("show me the figures on page 30")["page"] == "30"


def test_question_history_is_answered_in_order(monkeypatch):
    history = [
        {"role": "user", "content": "first one", "kind": "document"},
        {"role": "user", "content": "second one", "kind": "document"},
    ]
    monkeypatch.setattr(rag, "get_history", lambda session_id: history)

    assert "first one" in rag.answer_by_position("s", "what was my first question?")["answer"]
    assert "second one" in rag.answer_by_position("s", "what was my last question?")["answer"]


def test_chat_without_documents_says_so():
    result = rag.answer_about_documents("s", "what is this?", [])
    assert result["answer"] == rag.NO_DOCUMENTS


def test_asks_which_document_when_several_are_attached():
    result = rag.answer_about_documents("s", "summarize the file", ["a.pdf", "b.pdf"])
    assert result["answer"].startswith("Which document?")