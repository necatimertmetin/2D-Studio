"""ComfyUI olaylarinin yalnizca etkin ise ait oldugunu dogrular."""
from generation import telemetry as t


def test_events_are_scoped_and_cleaned():
    token = t.start_tracking({"run": {"class_type": "SamplerCustomAdvanced"}}, "h3_sampling")
    t.set_connection(True)
    t.record_event({"type": "executing", "data": {"prompt_id": "mine", "node": "run"}})
    t.attach_prompt(token, "mine")
    assert t.snapshot()["sinif"] == "SamplerCustomAdvanced"
    t.record_event({"type": "progress", "data": {"prompt_id": "other", "value": 8, "max": 8}})
    assert t.snapshot()["adim"] is None
    t.record_event({"type": "progress", "data": {"prompt_id": "mine", "node": "run", "value": 3, "max": 8}})
    assert t.snapshot()["adim"] == {"v": 3, "max": 8}
    t.set_connection(False)
    assert not t.snapshot()["bagli"]
    t.finish_tracking(token)
    assert t.snapshot() is None


def test_old_cleanup_does_not_clear_new_work():
    old = t.start_tracking({})
    new = t.start_tracking({})
    t.finish_tracking(old)
    assert t.snapshot() is not None
    t.finish_tracking(new)


def test_waiting_work_does_not_report_another_prompts_progress():
    token = t.start_tracking({"dec": {"class_type": "VAEDecode"}}, "h3_decode")
    t.attach_prompt(token, "studio")
    t.record_event({"type": "execution_start", "data": {"prompt_id": "external"}})
    assert t.snapshot()["basladi"] is False
    t.record_event({"type": "execution_start", "data": {"prompt_id": "studio"}})
    assert t.snapshot()["basladi"] is True
    t.finish_tracking(token)
