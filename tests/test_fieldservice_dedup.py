from src.fieldservice_dedup import is_near_duplicate


def test_same_visit_clears_duplicate_threshold_but_unrelated_record_does_not() -> None:
    assert is_near_duplicate([{"score": 0.91}]) is True
    assert is_near_duplicate([{"score": 0.42}]) is False
    assert is_near_duplicate([]) is False
