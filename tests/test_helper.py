import pytest

from pr_agent.github_tools import parse_issue_url, parse_pr_url
from pr_agent.text_utils import as_list, message_text, to_json, to_text


def test_parse_pr_url():
    assert parse_pr_url("https://github.com/acme/shop/pull/42") == ("acme", "shop", 42)


def test_parse_issue_url():
    assert parse_issue_url("https://github.com/acme/shop/issues/7") == ("acme", "shop", 7)


def test_bad_url_raises():
    with pytest.raises(ValueError):
        parse_pr_url("https://example.com/nope")


def test_to_text_handles_content_blocks():
    assert to_text([{"type": "text", "text": "hello"}]) == "hello"
    assert to_text("plain") == "plain"


def test_to_json_reads_text_blocks():
    assert to_json([{"type": "text", "text": '{"a": 1}'}]) == {"a": 1}


def test_to_json_bad_text_raises():
    with pytest.raises(ValueError):
        to_json("not json")


def test_message_text_handles_blocks():
    class Msg:
        content = [{"type": "text", "text": "hi"}]
    assert message_text(Msg()) == "hi"


def test_as_list():
    assert as_list([1], "x") == [1]
    assert as_list({"issues": [1, 2]}, "issues") == [1, 2]
    assert as_list({"other": 1}, "issues") == []