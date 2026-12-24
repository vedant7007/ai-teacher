from datetime import date

from services.pedagogy.bkt import (
    MASTERED,
    P_INIT,
    ConceptState,
    Learner,
    decide_action,
    sm2,
    update,
)

TODAY = date(2026, 1, 10)


def test_update_moves_mastery_in_the_right_direction():
    assert update(P_INIT, True) > P_INIT
    assert update(P_INIT, False) < P_INIT


def test_update_clamps_out_of_range_input():
    assert 0.0 <= update(-1.0, False) <= 1.0
    assert update(5.0, True) == 1.0


def test_sm2_lapse_schedules_tomorrow():
    s = sm2(ConceptState("c", repetitions=3, interval_days=20), 1, today=TODAY)
    assert s.repetitions == 0
    assert s.due == "2026-01-11"


def test_sm2_intervals_grow_on_good_answers():
    s = ConceptState("c")
    days = [sm2(s, 5, today=TODAY).interval_days for _ in range(3)]
    assert days[0] == 1 and days[1] == 6 and days[2] > 6


def test_sm2_ease_never_drops_below_floor():
    s = ConceptState("c")
    for _ in range(10):
        sm2(s, 0, today=TODAY)
    assert s.ease == 1.3


def test_learner_tracks_score_weak_and_strong():
    lr = Learner()
    for _ in range(6):
        lr.record("ohms_law", correct=True, today=TODAY)
    lr.record("power", correct=False, misconception_id="power_confusion", today=TODAY)
    assert lr.score() == 86
    assert "ohms_law" in lr.strong_concepts()
    assert lr.weak_concepts() == ["power"]
    assert lr.misconceptions == {"power_confusion": 1}
    assert lr.revision_plan()["power"] == "2026-01-11"


def test_empty_learner_scores_zero():
    assert Learner().score() == 0


def test_decide_action_policy():
    assert decide_action(ConceptState("c", p_known=MASTERED), True) == "level_up"
    assert decide_action(ConceptState("c"), True) == "continue"
    assert decide_action(ConceptState("c", p_known=0.2), False) == "reexplain_analogy"
    assert decide_action(ConceptState("c", p_known=0.6), False) == "reexplain_simpler"
    second = ConceptState("c", p_known=0.2, consecutive_wrong=1)
    assert decide_action(second, False, has_prereq=True) == "step_back_prereq"
    assert decide_action(second, False) == "reexplain_analogy"
