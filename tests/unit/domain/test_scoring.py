import pytest
from pydantic import ValidationError

from jobagents.domain.scoring import JobScore, keyword_coverage


def test_keyword_coverage_is_whole_word_and_case_insensitive():
    keywords = ["Java", "Go", "AWS", "java"]
    assert keyword_coverage(keywords, ["Java 17, AWS Lambda; Google"]) == (2, 3)


def test_keyword_coverage_handles_symbols_and_several_resumes():
    resumes = ["Node.js and TypeScript", "C++ and Kafka"]
    assert keyword_coverage(["node.js", "c++", "kafka", "rust", " "], resumes) == (3, 4)


def test_keyword_coverage_of_no_keywords():
    assert keyword_coverage([], ["anything"]) == (0, 0)


def test_score_must_be_0_to_100():
    fields = {"reasons": [], "base_resume": "node", "keywords_hit": 0, "keywords_total": 0}
    assert JobScore(score=100, **fields).score == 100
    with pytest.raises(ValidationError):
        JobScore(score=101, **fields)
