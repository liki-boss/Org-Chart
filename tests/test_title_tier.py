"""The Gemini title tier's plumbing. No test calls the network: the API call is replaced by a stand-in."""
import urllib.error

import pytest

import title_tier.fetch as fetch
from title_tier.providers import KeyRefused, output_tag, unread_titles


def _fake_gemini(batch, key):
    rows = [dict(i=i, title=k.split("||", 1)[1], level="ic", function="sales", team_words=[], is_board=False,
                 is_former=False) for i, k in enumerate(batch)]
    return rows, {"promptTokenCount": 1000, "candidatesTokenCount": 500}, 0.01


def test_the_product_files_have_no_suffix():
    assert output_tag("gemini") == ""
    assert output_tag(None) == "rules"
    assert output_tag("jev") == "jev" and output_tag("jev", 0.9) == "jev90"


def test_only_titles_the_rules_cant_read_are_sent():
    rows = [dict(title=t, department="") for t in
            ["Chief Financial Officer", "Software Engineer", "Customer Happiness Hero", "Customer Happiness Hero"]]
    assert unread_titles("Software", rows) == {"Software||Customer Happiness Hero": 2}


def test_live_answers_cover_every_batch_and_stay_in_memory(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "call_gemini", _fake_gemini)
    monkeypatch.setattr(fetch, "log_path", lambda provider: tmp_path / "must_not_be_written.jsonl")
    keys = [f"Software||Title {i}" for i in range(170)]          # five batches of up to 40
    answers, cost = fetch.read_live(keys, "not-a-real-key")
    assert set(answers) == set(keys) and answers[keys[0]]["level"] == "ic"
    assert cost > 0
    assert not list(tmp_path.iterdir())


def test_no_credit_left_is_reported_with_googles_reason(monkeypatch):
    import io
    body = b'{"error": {"code": 402, "message": "Your prepayment credits are depleted. Please go to AI Studio."}}'

    def broke(batch, key):
        raise urllib.error.HTTPError("https://example.invalid", 402, "payment", {}, io.BytesIO(body))

    monkeypatch.setattr(fetch, "call_gemini", broke)
    with pytest.raises(KeyRefused, match=r"HTTP 402: Your prepayment credits are depleted\)"):
        fetch.read_live(["Software||Ninja"], "not-a-real-key")


def test_a_batch_that_keeps_failing_is_counted_not_hidden(monkeypatch):
    def busy(batch, key):
        raise urllib.error.HTTPError("https://example.invalid", 429, "busy", {}, None)

    monkeypatch.setattr(fetch, "call_gemini", busy)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    issues = __import__("collections").Counter()
    answers, cost = fetch.read_live(["Software||Ninja"], "not-a-real-key", issues=issues)
    assert answers == {} and cost == 0 and issues["batch_failed"] == 1


def test_a_refused_key_is_reported_not_retried(monkeypatch):
    calls = []

    def refuse(batch, key):
        calls.append(1)
        raise urllib.error.HTTPError("https://example.invalid", 401, "unauthenticated", {}, None)

    monkeypatch.setattr(fetch, "call_gemini", refuse)
    with pytest.raises(KeyRefused):
        fetch.read_live(["Software||Ninja"], "not-a-real-key")
    assert len(calls) == 1


def test_a_reply_cut_off_at_the_output_limit_is_a_failed_batch_not_a_crash(monkeypatch):
    cut = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '[{"i": 0, "tit'}]}}],
           "usageMetadata": {"candidatesTokenCount": 16384}}
    monkeypatch.setattr(fetch, "post", lambda url, body, headers: (cut, 0.01))
    with pytest.raises(fetch.CutOff):
        fetch.call_gemini(["Software||Ninja"], "not-a-real-key")
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    issues = __import__("collections").Counter()
    answers, _ = fetch.read_live(["Software||Ninja"], "not-a-real-key", issues=issues)
    assert answers == {} and issues["batch_failed_CutOff"] == 1


def test_batches_turned_away_in_a_burst_get_a_second_pass(monkeypatch):
    calls = []

    def busy_then_fine(batch, key):
        calls.append(1)
        if len(calls) <= 4:                                  # every parallel try is rate-limited
            raise urllib.error.HTTPError("https://example.invalid", 429, "busy", {}, None)
        return _fake_gemini(batch, key)

    monkeypatch.setattr(fetch, "call_gemini", busy_then_fine)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    issues = __import__("collections").Counter()
    answers, _ = fetch.read_live(["Software||Ninja"], "not-a-real-key", issues=issues)
    assert set(answers) == {"Software||Ninja"} and issues["batch_recovered"] == 1 and issues["batch_failed"] == 0


def _quota_429(quota_id, delay):
    import io
    import json
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota.",
                      "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                                   "violations": [{"quotaId": quota_id, "quotaValue": "500"}]},
                                  {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]}}
    return urllib.error.HTTPError("https://example.invalid", 429, "quota", {}, io.BytesIO(json.dumps(body).encode()))


def test_a_used_up_daily_limit_is_reported_at_once_not_retried(monkeypatch):
    calls = []

    def used_up(batch, key):
        calls.append(1)
        raise _quota_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "41359s")

    monkeypatch.setattr(fetch, "call_gemini", used_up)
    with pytest.raises(KeyRefused, match=r"daily limit of 500 requests for this key is used up; it resets in about 11"):
        fetch.read_live(["Software||Ninja"], "not-a-real-key")
    assert len(calls) == 1


def test_a_per_minute_limit_waits_as_long_as_google_asks(monkeypatch):
    calls, sleeps = [], []

    def busy_once(batch, key):
        calls.append(1)
        if len(calls) == 1:
            raise _quota_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "17s")
        return _fake_gemini(batch, key)

    monkeypatch.setattr(fetch, "call_gemini", busy_once)
    monkeypatch.setattr(fetch.time, "sleep", sleeps.append)
    answers, _ = fetch.read_live(["Software||Ninja"], "not-a-real-key")
    assert set(answers) == {"Software||Ninja"} and sleeps == [17.0]
