from wzdx.experimental_combination import icone
import json
import time_machine
import datetime


def test_get_direction_from_route_details():
    route_details = {"Direction": "a"}
    expected = "a"

    actual = icone.get_direction_from_route_details(route_details)

    assert actual == expected


def test_get_direction():
    street = "I-25N"
    coords = [
        [-106.07316970825195, 39.190971392168045],
        [-106.07331991195677, 39.18659739731203],
    ]
    route_details = {"Direction": "northbound"}

    expected = "northbound"
    actual = icone.get_direction(street, [])
    assert actual == expected

    expected = "southbound"
    actual = icone.get_direction("", coords)
    assert actual == expected

    expected = "northbound"
    actual = icone.get_direction("", [], route_details)
    assert actual == expected

    expected = "northbound"
    actual = icone.get_direction(street, coords, route_details)
    assert actual == expected


def test_get_combined_events_valid():
    icone_msgs = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/icone_standard_hwy-159.json"
            ).read()
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/wzdx_combination_hwy-159.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 22, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = icone.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 1


def test_get_combined_events_invalid():
    icone_msgs = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/icone_standard_hwy-159.json"
            ).read()
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/wzdx_combination_nowhere.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = icone.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


def test_get_combined_events_invalid_different_routes():
    icone_msgs = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/icone_standard_hwy-159.json"
            ).read()
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/wzdx_combination_co-9.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = icone.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


def test_get_combined_events_invalid_no_routes():
    icone_msgs = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/icone_standard_nowhere.json"
            ).read()
        )
    ]
    wzdx = [
        json.loads(
            open(
                "./tests/data/experimental_combination/icone/wzdx_combination_nowhere_2.json"
            ).read()
        )
    ]

    with time_machine.travel(
        datetime.datetime(2022, 7, 27, 20, 0, 0, 0, tzinfo=datetime.timezone.utc)
    ):
        expected = icone.get_combined_events(icone_msgs, wzdx)
    assert len(expected) == 0


def test_legacy_time_units_and_cli(tmp_path, monkeypatch):
    import sys
    from copy import deepcopy
    from pathlib import Path

    fixtures = Path("tests/data/experimental_combination/icone")
    event_path = fixtures / "wzdx_combination_hwy-159.json"
    event = json.loads(event_path.read_text())
    device = json.loads((fixtures / "icone_standard_hwy-159.json").read_text())
    header = device["event"]["header"]
    for factor in (1, 1000):
        header["start_timestamp"] = 1658952000 * factor
        assert icone.validate_dates(device, event)
        result = icone.combine_icone_with_wzdx(device, deepcopy(event), "completed_recently")
        assert result["features"][0]["properties"]["end_date"] == "2022-07-27T21:00:00Z"
        header["start_timestamp"] = 1000000000 * factor
        header["end_timestamp"] = 1000003600 * factor
        assert not icone.validate_dates(device, event)
        header["end_timestamp"] = None

    directory = tmp_path / "devices"
    directory.mkdir()
    (directory / "device.json").write_text(json.dumps(device))
    monkeypatch.setattr(sys, "argv", [
        "icone", str(event_path), str(directory), "--outputDir", str(tmp_path),
        "--updateDates", "true",
    ])
    route = {"Route": "159A", "Measure": 5}
    monkeypatch.setattr(icone.combination, "get_route_details", lambda lat, lon: route)
    with time_machine.travel("2022-07-27T22:00:00Z", tick=False):
        icone.main()
    [result] = json.loads((tmp_path / "wzdx_experimental.geojson").read_text())
    assert result["features"][0]["properties"]["end_date"] == "2022-07-27T22:30:00Z"
