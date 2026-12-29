import datetime
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import time_machine

from wzdx.experimental_combination import field_devices
from wzdx.models.field_device_feed.field_device_feature import FieldDeviceFeature


def test_get_direction_from_route_details():
    route_details = {"Direction": "a"}
    expected = "a"

    actual = field_devices.get_direction_from_route_details(route_details)

    assert actual == expected


def test_get_direction():
    street = "I-25N"
    coords = [
        [-106.07316970825195, 39.190971392168045],
        [-106.07331991195677, 39.18659739731203],
    ]
    route_details = {"Direction": "northbound"}

    expected = "northbound"
    actual = field_devices.get_direction(street, [])
    assert actual == expected

    expected = "southbound"
    actual = field_devices.get_direction("", coords)
    assert actual == expected

    expected = "northbound"
    actual = field_devices.get_direction("", [], route_details)
    assert actual == expected

    expected = "northbound"
    actual = field_devices.get_direction(street, coords, route_details)
    assert actual == expected


def test_get_combined_events_valid():
    icone_msgs = [
        field_devices.pre_process_field_device_feature(
            FieldDeviceFeature.model_validate_json(
                open(
                    "./tests/data/experimental_combination/field_devices/field_device_hwy-159.json"
                ).read()
            )
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/field_devices/wzdx_combination_hwy-159.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = field_devices.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 1


def test_get_combined_events_invalid():
    icone_msgs = [
        field_devices.pre_process_field_device_feature(
            FieldDeviceFeature.model_validate_json(
                open(
                    "./tests/data/experimental_combination/field_devices/field_device_hwy-159.json"
                ).read()
            )
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/field_devices/wzdx_combination_nowhere.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = field_devices.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


def test_get_combined_events_invalid_no_regeneration():
    icone_msgs = [
        field_devices.pre_process_field_device_feature(
            FieldDeviceFeature.model_validate_json(
                open(
                    "./tests/data/experimental_combination/field_devices/field_device_hwy-159.json"
                ).read()
            )
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/field_devices/wzdx_combination_hwy-159.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = field_devices.get_combined_events(icone_msgs, wzdx, generate_missing_route_details=False)
    assert len(expected) == 0


def test_get_combined_events_invalid_different_routes():
    icone_msgs = [
        field_devices.pre_process_field_device_feature(
            FieldDeviceFeature.model_validate_json(
                open(
                    "./tests/data/experimental_combination/field_devices/field_device_hwy-159.json"
                ).read()
            )
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/field_devices/wzdx_combination_co-9.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = field_devices.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


def test_get_combined_events_invalid_no_routes():
    icone_msgs = [
        field_devices.pre_process_field_device_feature(
            FieldDeviceFeature.model_validate_json(
                open(
                    "./tests/data/experimental_combination/field_devices/field_device_nowhere.json"
                ).read()
            )
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/field_devices/wzdx_combination_nowhere_2.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = field_devices.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


@pytest.fixture
def overlapping_event_and_device(monkeypatch):
    fixture_dir = Path("tests/data/experimental_combination/field_devices")
    event = json.loads((fixture_dir / "wzdx_combination_hwy-159.json").read_text())
    device = json.loads((fixture_dir / "field_device_hwy-159.json").read_text())
    monkeypatch.setattr(
        field_devices.combination,
        "get_route_details",
        lambda lat, lon: {"Route": "159A", "Measure": 5},
    )
    return event, device


@pytest.mark.parametrize(
    "update_dates, wrap_in_list", [("false", False), ("true", False), ("false", True)]
)
def test_cli_combines_each_road_event_in_a_feature_collection(
    monkeypatch, tmp_path, overlapping_event_and_device, update_dates, wrap_in_list
):
    event, device = overlapping_event_and_device
    feature = event["features"][0]
    feature["id"] = "first-event"
    feature["properties"]["start_date"] = "2022-07-28T22:00:00Z"
    feature["properties"]["end_date"] = "2022-07-30T22:00:00Z"
    other_feature = deepcopy(feature)
    other_feature["id"] = "second-event"
    event["features"].append(other_feature)

    event_file = tmp_path / "events.geojson"
    event_file.write_text(json.dumps([event] if wrap_in_list else event))
    device_file = tmp_path / "devices.geojson"
    device_feed = {
        "type": "FeatureCollection",
        "feed_info": event["feed_info"],
        "features": [device],
    }
    device_file.write_text(json.dumps(device_feed))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "field_devices",
            str(event_file),
            str(device_file),
            "--outputDir",
            str(tmp_path),
            "--updateDates",
            update_dates,
        ],
    )

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc), tick=False
    ):
        field_devices.main()

    result = json.loads((tmp_path / "wzdx_experimental.geojson").read_text())
    assert [message["features"][0]["id"] for message in result] == [
        "first-event",
        "second-event",
    ]
    for message in result:
        assert len(message["features"]) == 1
        properties = message["features"][0]["properties"]
        if update_dates == "true":
            assert properties["end_date"] == "2022-07-28T00:00:00Z"
        else:
            assert properties["start_date"] == "2022-07-27T22:00:00Z"


@pytest.mark.parametrize(
    "pattern, stowed",
    [("blank", False), ("four-corners-flashing", True), ("unknown", False)],
)
def test_inactive_arrow_board_does_not_start_pending_event(
    overlapping_event_and_device, pattern, stowed
):
    event, device = overlapping_event_and_device
    properties = event["features"][0]["properties"]
    properties["start_date"] = "2022-07-28T22:00:00Z"
    properties["end_date"] = "2022-07-30T22:00:00Z"
    device["properties"]["pattern"] = pattern
    device["properties"]["is_in_transport_position"] = stowed
    device_feature = field_devices.pre_process_field_device_feature(
        FieldDeviceFeature.model_validate(device)
    )

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc)
    ):
        assert field_devices.get_combined_events([device_feature], [event]) == []
    assert properties["start_date"] == "2022-07-28T22:00:00Z"


@pytest.mark.parametrize("omit_event_description", [False, True])
def test_extend_event_with_optional_descriptions(
    overlapping_event_and_device, omit_event_description
):
    event, device = overlapping_event_and_device
    properties = event["features"][0]["properties"]
    properties["start_date"] = "2022-07-24T22:00:00Z"
    properties["end_date"] = "2022-07-26T22:00:00Z"
    if omit_event_description:
        properties["core_details"].pop("description")
        expected_description = device["properties"]["core_details"]["description"]
    else:
        device["properties"]["core_details"].pop("description")
        expected_description = properties["core_details"]["description"]
    device_feature = field_devices.pre_process_field_device_feature(
        FieldDeviceFeature.model_validate(device)
    )

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc), tick=False
    ):
        result = field_devices.get_combined_events([device_feature], [event])

    assert len(result) == 1
    properties = result[0]["features"][0]["properties"]
    assert properties["end_date"] == "2022-07-28T00:00:00Z"
    assert properties["core_details"]["description"] == expected_description
