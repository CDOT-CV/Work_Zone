from wzdx.experimental_combination import navjoy
import json
import os
import os.path
import datetime
import time_machine


def test_get_combined_events_valid():
    navjoy_msgs = [
        json.loads(
            open("./tests/data/experimental_combination/navjoy/wzdx_navjoy.json").read()
        )
    ]
    wzdx = [
        json.loads(
            open("./tests/data/experimental_combination/navjoy/wzdx.json").read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = navjoy.get_combined_events(navjoy_msgs, wzdx)
    assert len(expected) == 1
    assert (
        expected[0]["features"][0]["properties"]["reduced_speed_limit_kph"]
        == navjoy_msgs[0]["features"][0]["properties"]["reduced_speed_limit_kph"]
    )


def test_get_combined_events_invalid_no_regeneration():
    navjoy_msgs = [
        json.loads(
            open("./tests/data/experimental_combination/navjoy/wzdx_navjoy.json").read()
        )
    ]
    wzdx = [
        json.loads(
            open("./tests/data/experimental_combination/navjoy/wzdx.json").read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = navjoy.get_combined_events(navjoy_msgs, wzdx, generate_missing_route_details=False)
    assert len(expected) == 0

def test_overlapping_forms_choose_lowest_speed_and_record_source(monkeypatch):
    event = {"features": [{"id": "event", "properties": {"core_details": {}}}]}
    forms = [
        {"features": [{"id": str(speed), "properties": {"reduced_speed_limit_kph": speed}}]}
        for speed in (45, 65)
    ]
    monkeypatch.setattr(navjoy.wzdx_translator, "filter_active_wzdx", lambda items: items)
    monkeypatch.setattr(
        navjoy.combination, "identify_overlapping_features_wzdx",
        lambda items, events, **kwargs: [(form, event) for form in items],
    )
    for order in (forms, forms[::-1]):
        [result] = navjoy.get_combined_events(order, [event])
        props = result["features"][0]["properties"]
        assert props["reduced_speed_limit_kph"] == 45
        assert props["navjoy_id"] == props["experimental_source_id"] == "45"
        assert "NavJoy 568 45" in props["core_details"]["description"]
        assert "reduced_speed_limit_kph" not in event["features"][0]["properties"]
