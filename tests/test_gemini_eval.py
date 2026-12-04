"""Gemini's saved answers must keep passing the evaluation gates on the frozen golden set (no network, ~2 s)."""
from evaluation.gemini_eval import GOLDEN, evaluate, load_golden, order_agreement, score_synthetic
from title_tier.providers import load_answers


def test_the_golden_set_is_committed_and_covers_every_source():
    assert GOLDEN.exists()
    sources = {r["source"] for r in load_golden()}
    assert sources == {"main", "stress", "uk_tune", "uk_test", "adventureworks"}


def test_saved_gemini_answers_pass_every_gate():
    res = evaluate(load_answers("gemini", raw=True), "saved")
    failed = {k: v for k, v in res["gates"].items() if not v["passed"]}
    assert not failed, failed


def test_the_guardrails_never_make_an_answer_worse_on_the_golden_set():
    res = evaluate(load_answers("gemini", raw=True), "saved")
    before, after = res["as_given"]["synthetic"], res["after_guardrails"]["synthetic"]
    assert after["has_left"]["precision"] >= before["has_left"]["precision"]
    assert after["board"]["precision"] >= before["board"]["precision"]
    assert after["level"] == before["level"] and after["function"] == before["function"]


def test_the_product_reads_guarded_answers_and_the_saved_file_stays_raw():
    raw, product = load_answers("gemini", raw=True), load_answers("gemini")
    assert set(raw) == set(product)
    unsupported = [k for k in raw if raw[k].get("is_former") and not product[k]["is_former"]]
    assert unsupported and all("|" in k or "Interim" in k for k in unsupported)


def test_order_agreement_counts_right_reversed_and_tied_pairs():
    # grades 0 (most senior) to 2; levels: right order, then a tie, then one pair reversed
    assert order_agreement([0, 1, 2], [0, 1, 2])["concordant"] == 1.0
    tied = order_agreement([3, 3], [0, 1])
    assert tied["tied"] == 1.0 and tied["right_when_ordered"] is None
    mixed = order_agreement([0, 2, 1], [0, 1, 2])     # pairs: (0,1) right, (0,2) right, (1,2) reversed
    assert mixed["pairs"] == 3 and mixed["reversed"] == round(1 / 3, 4) and mixed["right_when_ordered"] == round(2 / 3, 4)


def test_synthetic_scoring_on_a_hand_made_example():
    rows = [dict(key="k1", rank=7, func="sales", status="active", rules_rank=None, rules_func=None),
            dict(key="k2", rank=4, func="engineering", status="former", rules_rank=None, rules_func=None)]
    answers = {"k1": dict(level="ic", function="sales", is_former=False, is_board=False),
               "k2": dict(level="ic", function="sales", is_former=True, is_board=False)}
    s = score_synthetic(rows, answers)
    assert s["level"]["gap_exact"] == 0.5 and s["function"]["gap_exact"] == 0.5
    assert s["has_left"]["precision"] == 1.0 and s["has_left"]["recall"] == 1.0
