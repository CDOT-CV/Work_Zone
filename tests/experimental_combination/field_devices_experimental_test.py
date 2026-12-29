import datetime
import json
import sys
import os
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
        datetime.datetime(2022, 7, 27, 22, 0, 0, 0, tzinfo=datetime.timezone.utc)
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
        datetime.datetime(2022, 7, 27, 22, 0, 0, 0, tzinfo=datetime.timezone.utc)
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
        datetime.datetime(2022, 7, 27, 21, 30, 0, 0, tzinfo=datetime.timezone.utc)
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
        lambda lat, lon, **kwargs: {"Route": "159A", "Measure": 5, "Distance": 1},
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


@pytest.mark.parametrize(
    "device_type, state, expected",
    [
        ("flashing-beacon", {"function": "workers-present", "is_flashing": False}, False),
        ("flashing-beacon", {"function": "workers-present", "is_flashing": True}, True),
        ("flashing-beacon", {"function": "queue-warning", "is_flashing": True}, False),
        ("location-marker", {"marked_locations": [{"type": "road-event-start"}]}, False),
        (
            "location-marker",
            {"marked_locations": [{"type": "work-truck-with-lights-flashing"}]},
            True,
        ),
    ],
)
def test_device_state_must_indicate_work(
    overlapping_event_and_device, device_type, state, expected
):
    _, device = overlapping_event_and_device
    core_details = device["properties"]["core_details"]
    core_details["device_type"] = device_type
    device["properties"] = {"core_details": core_details, **state}
    feature = FieldDeviceFeature.model_validate(device)
    report_time = datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc)
    with time_machine.travel(report_time, tick=False):
        assert field_devices.can_adjust_event_dates(feature) is expected


@pytest.mark.parametrize("reason", ["cancelled", "future", "stale", "inactive", "off-road"])
def test_ineligible_inputs_skip_event_route_lookup(
    overlapping_event_and_device, monkeypatch, reason
):
    event, device = overlapping_event_and_device
    properties = event["features"][0]["properties"]
    properties.update(start_date="2022-07-28T22:00:00Z", end_date="2022-07-30T22:00:00Z")
    details = device["properties"]["core_details"]
    if reason == "cancelled":
        properties["event_status"] = "cancelled"
    elif reason == "future":
        details["update_date"] = "2022-07-28T22:00:00Z"
    elif reason == "stale":
        details["update_date"] = "2022-07-27T19:00:00Z"
    elif reason == "inactive":
        device["properties"]["pattern"] = "blank"

    def unexpected_lookup(*args, **kwargs):
        pytest.fail("An ineligible input triggered a GIS lookup")

    monkeypatch.setattr(
        field_devices.combination, "get_route_details_for_wzdx", unexpected_lookup
    )
    feature = FieldDeviceFeature.model_validate(device)
    if reason == "off-road":
        feature.route_details_start = {"Route": "159A", "Measure": 5, "Distance": 5000}
    else:
        monkeypatch.setattr(field_devices.combination, "get_route_details", unexpected_lookup)

    now = datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc)
    with time_machine.travel(now, tick=False):
        assert field_devices.get_combined_events([feature], [event]) == []
    assert properties["start_date"] == "2022-07-28T22:00:00Z"


@pytest.mark.parametrize("header", ["feed_info", "road_event_feed_info"])
def test_reopening_updates_status_provenance_and_matching_source(
    overlapping_event_and_device, monkeypatch, header
):
    event, device = overlapping_event_and_device
    feed_info = event.pop("feed_info")
    event[header] = feed_info
    properties = event["features"][0]["properties"]
    properties["route_details_start"] = {"Route": "159A", "Measure": 4, "Distance": 1}
    properties["route_details_end"] = {"Route": "159A", "Measure": 6, "Distance": 1}
    properties["is_end_date_verified"] = True
    properties["end_date_accuracy"] = "verified"
    first_source = feed_info["data_sources"][0]
    first_update = first_source["update_date"]
    matching_source = {
        **first_source, "data_source_id": properties["core_details"]["data_source_id"]
    }
    feed_info["data_sources"].append(matching_source)
    feature = FieldDeviceFeature.model_validate(device)
    device_lookups = []

    def get_device_route(lat, lon, *, tolerance):
        device_lookups.append(tolerance)
        return {"Route": "159A", "Measure": 5, "Distance": 5}

    monkeypatch.setattr(field_devices.combination, "get_route_details", get_device_route)
    now = datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc)
    with time_machine.travel(now, tick=False):
        assert field_devices.get_combined_events(
            [feature], [event], generate_missing_route_details=False
        ) == []
        assert device_lookups == []
        [result] = field_devices.get_combined_events([feature], [event])

    assert device_lookups == [field_devices.FIELD_DEVICE_ROUTE_TOLERANCE_METERS]
    output = result["features"][0]["properties"]
    assert output["event_status"] == "active"
    assert output["end_date"] == "2022-07-28T00:00:00Z"
    assert output["is_end_date_verified"] is False
    assert output["end_date_accuracy"] == "estimated"
    assert output["experimental_source_type"] == "field-device"
    assert output["experimental_source_id"] == device["id"]
    assert output["field_device_message"]["id"] == device["id"]
    assert result[header]["update_date"] == "2022-07-27T22:00:00Z"
    assert matching_source["update_date"] == result[header]["update_date"]
    assert first_source["update_date"] == first_update


def test_cli_replaces_previous_output_when_no_events_qualify(
    overlapping_event_and_device, monkeypatch, tmp_path
):
    event, device = overlapping_event_and_device
    event["features"][0]["properties"]["end_date"] = "2022-07-28T22:00:00Z"
    event_path = tmp_path / "events.geojson"
    event_path.write_text(json.dumps(event))
    device_path = tmp_path / "devices.geojson"
    device_path.write_text(json.dumps({"feed_info": event["feed_info"], "features": [device]}))
    output_path = tmp_path / "wzdx_experimental.geojson"
    output_path.write_text("previous results")
    output_path.chmod(0o640)
    monkeypatch.setattr(
        field_devices,
        "parse_rtdh_arguments",
        lambda: (event_path, device_path, tmp_path, "false"),
    )

    def unexpected_lookup(*args, **kwargs):
        pytest.fail("The CLI looked up a device route without a candidate event")

    monkeypatch.setattr(field_devices.combination, "get_route_details", unexpected_lookup)
    now = datetime.datetime(2022, 7, 27, 22, tzinfo=datetime.timezone.utc)
    with time_machine.travel(now, tick=False):
        field_devices.main()
    assert json.loads(output_path.read_text()) == []
    if os.name == "posix":
        assert output_path.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize("reason", ["old", "wrong-id", "marker", "missing", "far"])
def test_unrelated_reports_cannot_reopen_event(overlapping_event_and_device, reason):
    event, device = overlapping_event_and_device
    details = device["properties"]["core_details"]
    route = {"Route": "159A", "Measure": 5, "Distance": 1}
    event.update(route_details_start=route, route_details_end=route)
    if reason == "old":
        details["update_date"] = "2022-07-27T21:00:00Z"
    elif reason == "wrong-id":
        details["road_event_ids"] = ["another-event"]
    elif reason == "marker":
        details["device_type"] = "location-marker"
        device["properties"] = {
            "core_details": details,
            "marked_locations": [
                {"type": "work-truck-with-lights-flashing", "road_event_id": "other"},
                {"type": "road-event-start", "road_event_id": event["features"][0]["id"]},
            ],
        }
    elif reason == "far":
        event["route_details_end"] = dict(route, Distance=5000)
    feature = FieldDeviceFeature.model_validate(device)
    feature.route_details_start = dict(route)
    if reason == "missing":
        del feature.route_details_start["Distance"]
    with time_machine.travel("2022-07-27T22:00:00Z", tick=False):
        assert field_devices.get_combined_events([feature], [event], False) == []


@pytest.mark.parametrize("failed_endpoint", ["device", "event"])
def test_gis_failure_preserves_last_output(
    overlapping_event_and_device, monkeypatch, tmp_path, failed_endpoint
):
    event, device = overlapping_event_and_device
    event_path = tmp_path / "events.json"
    event_path.write_text(json.dumps(event))
    camera = deepcopy(device)
    camera["properties"]["core_details"]["device_type"] = "camera"
    camera["properties"].update(
        image_url="ftp://example.org/image.png", image_timestamp="2022-07-27T21:00:00Z"
    )
    device_path = tmp_path / "devices.json"
    device_path.write_text(json.dumps({
        "feed_info": event["feed_info"], "features": [camera, device]
    }))
    output = tmp_path / "wzdx_experimental.geojson"
    output.write_text("previous results")
    monkeypatch.setattr(field_devices, "parse_rtdh_arguments",
                        lambda: (event_path, device_path, tmp_path, "false"))

    def lookup(lat, lon, **kwargs):
        if failed_endpoint == "event" and "tolerance" in kwargs:
            return {"Route": "159A", "Measure": 5, "Distance": 1}
        return None

    monkeypatch.setattr(field_devices.combination, "get_route_details", lookup)
    with time_machine.travel("2022-07-27T22:00:00Z", tick=False):
        with pytest.raises(RuntimeError, match="GIS lookup failed"):
            field_devices.main()
    assert output.read_text() == "previous results"
