from unittest.mock import MagicMock, call

import pytest
import requests

from wzdx.tools import cdot_geospatial_api


def test_get_routes_list():
    assert cdot_geospatial_api.GeospatialApi().get_routes_list()


def test_get_route_details():
    expected = {"Route": "070A", "MMin": 0, "MMax": 449.589}
    assert cdot_geospatial_api.GeospatialApi().get_route_details("070A") == expected


def test_get_route_and_measure():
    expected = {
        "Route": "159A",
        "MMin": 0.0,
        "MMax": 33.84,
        "Measure": 17.597,
        "Distance": 0.89,
    }
    pos = (37.1957245, -105.428146)
    assert cdot_geospatial_api.GeospatialApi().get_route_and_measure(pos) == expected


def test_get_route_and_measure_heading():
    expected = {
        "Route": "159A",
        "MMin": 0.0,
        "MMax": 33.84,
        "Measure": 17.597,
        "Distance": 0.89,
        "Direction": "-",
    }
    pos = (37.1957245, -105.428146)
    assert (
        cdot_geospatial_api.GeospatialApi().get_route_and_measure(pos, 225) == expected
    )


def test_get_point_at_measure():
    expected = (37.06983954800006, -105.52087752399996)
    actual = cdot_geospatial_api.GeospatialApi().get_point_at_measure("159A", 5)
    assert (
        abs(actual[0] - expected[0]) < 0.0001 and abs(actual[1] - expected[1]) < 0.0001
    )


def test_get_route_geometry_ahead():
    print(cdot_geospatial_api.GeospatialApi().get_routes_list())
    actual = cdot_geospatial_api.GeospatialApi().get_route_geometry_ahead(
        "159A", 5, 225, 5
    )
    assert len(actual["coordinates"]) == 20


def test_get_route_geometry_ahead_mMax():
    actual = cdot_geospatial_api.GeospatialApi().get_route_geometry_ahead(
        "159A", 5, 45, 5, mMin=5, mMax=7
    )
    assert len(actual["coordinates"]) == 7


def test_get_route_geometry_ahead_mMin():
    actual = cdot_geospatial_api.GeospatialApi().get_route_geometry_ahead(
        "159A", 5, 45, 5, mMin=8, mMax=10
    )
    assert len(actual["coordinates"]) == 6


# --------------------------------------------------------------------------------unit test for parse_datetime_from_unix function--------------------------------------------------------------------------------
def test_get_route_between_measures():
    routeId = "070A"
    startMeasure = 50
    endMeasure = 60
    actual = cdot_geospatial_api.GeospatialApi().get_route_between_measures(
        routeId, startMeasure, endMeasure, compressed=False
    )
    assert len(actual) == 221


def test_get_route_between_measures_compressed():
    routeId = "070A"
    startMeasure = 50
    endMeasure = 60
    actual = cdot_geospatial_api.GeospatialApi().get_route_between_measures(
        routeId, startMeasure, endMeasure, compressed=True, adjustRoute=False
    )
    assert len(actual) == 108


def test_get_route_between_measures_compressed_allow_reversal():
    routeId = "070A"
    startMeasure = 60
    endMeasure = 50
    actual = cdot_geospatial_api.GeospatialApi().get_route_between_measures(
        routeId, startMeasure, endMeasure, compressed=True
    )
    assert len(actual) == 81


def test_make_cached_web_request_retries_with_backup_url_and_format():
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded",
        BASE_URL_FORMAT="json",
        BACKUP_BASE_URL="https://backup.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded",
        BACKUP_BASE_URL_FORMAT="pjson",
    )
    api._make_web_request = MagicMock(
        side_effect=[RuntimeError("boom"), '{"status": "ok"}']
    )

    actual = api._make_cached_web_request(
        "https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded/Route?routeId=070A&f=json",
        timeout=5,
    )

    assert actual == {"status": "ok"}
    assert api._make_web_request.call_count == 2
    assert api._make_web_request.call_args_list[0].args[0].endswith("f=json")
    assert api._make_web_request.call_args_list[1].args[0].startswith(
        "https://backup.example"
    )
    assert "f=pjson" in api._make_web_request.call_args_list[1].args[0]


def test_make_cached_web_request_keeps_format_when_backup_format_matches():
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded",
        BASE_URL_FORMAT="json",
        BACKUP_BASE_URL="https://backup.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded",
        BACKUP_BASE_URL_FORMAT="json",
    )
    api._make_web_request = MagicMock(
        side_effect=[RuntimeError("boom"), '{"status": "ok"}']
    )

    api._make_cached_web_request(
        "https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded/Route?routeId=070A&f=json",
        timeout=5,
    )

    assert api._make_web_request.call_count == 2
    assert api._make_web_request.call_args_list[1].args[0].startswith(
        "https://backup.example"
    )
    assert api._make_web_request.call_args_list[1].args[0].endswith("f=json")


def test_make_cached_web_request_no_retries_without_backup_url():
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded",
        BASE_URL_FORMAT="json",
    )
    api._make_web_request = MagicMock(
        side_effect=[RuntimeError("boom"), '{"status": "ok"}']
    )

    actual = api._make_cached_web_request(
        "https://primary.example/arcgis/rest/services/LRS/Routes/MapServer/exts/LrsServerRounded/Route?routeId=070A&f=json",
        timeout=5,
    )

    assert actual == None
    assert api._make_web_request.call_count == 1
    assert api._make_web_request.call_args_list[0].args[0].endswith("f=json")


@pytest.mark.parametrize(
    "error, retry_on_timeout, expected_timeouts",
    [
        (requests.exceptions.ConnectTimeout, False, [5]),
        (requests.exceptions.ReadTimeout, True, [5, 10]),
        (requests.exceptions.ConnectionError, True, [5]),
    ],
)
def test_transport_failure_uses_backup(error, retry_on_timeout, expected_timeouts):
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example",
        BASE_URL_FORMAT="json",
        BACKUP_BASE_URL="https://backup.example",
        BACKUP_BASE_URL_FORMAT="pjson",
    )
    api._make_web_request = MagicMock(
        side_effect=[error("offline") for _ in expected_timeouts] + ['{"routes": []}']
    )

    result = api._make_cached_web_request(
        "https://primary.example/Routes?f=json",
        timeout=5,
        retryOnTimeout=retry_on_timeout,
    )

    assert result == {"routes": []}
    expected_calls = [
        call("https://primary.example/Routes?f=json", timeout=timeout)
        for timeout in expected_timeouts
    ]
    expected_calls.append(
        call("https://backup.example/Routes?f=pjson", timeout=expected_timeouts[-1])
    )
    assert api._make_web_request.call_args_list == expected_calls


@pytest.mark.parametrize("invalid_response", ['<html>', '{"error":{"code":503}}', "null"])
def test_invalid_gis_response_falls_back_without_poisoning_cache(invalid_response):
    cache = {}
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example",
        BACKUP_BASE_URL="https://backup.example",
        getCachedRequest=cache.get,
        setCachedRequest=cache.__setitem__,
    )
    api._make_web_request = MagicMock(
        side_effect=[invalid_response, '{"routes": []}', '{"routes": [{"routeID": "159A"}]}']
    )
    primary = "https://primary.example/Routes?f=pjson"
    backup = "https://backup.example/Routes?f=pjson"

    assert api._make_cached_web_request(primary) == {"routes": []}
    assert cache == {backup: '{"routes": []}'}
    assert api._make_cached_web_request(primary) == {"routes": [{"routeID": "159A"}]}
    assert api._make_web_request.call_args_list == [
        call(primary, timeout=15),
        call(backup, timeout=15),
        call(primary, timeout=15),
    ]


def test_invalid_cached_response_is_replaced_when_primary_recovers():
    primary = "https://primary.example/Routes?f=pjson"
    cache = {primary: "<html>"}
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example",
        getCachedRequest=cache.get,
        setCachedRequest=cache.__setitem__,
    )
    api._make_web_request = MagicMock(return_value='{"routes": []}')

    assert api._make_cached_web_request(primary) == {"routes": []}
    assert cache[primary] == '{"routes": []}'
    api._make_web_request.assert_called_once_with(primary, timeout=15)


def test_gis_no_nearby_route_remains_an_empty_match():
    api = cdot_geospatial_api.GeospatialApi(
        BASE_URL="https://primary.example",
        BACKUP_BASE_URL="https://backup.example",
    )
    api._make_web_request = MagicMock(return_value='{"error":"0 features found."}')

    assert api.get_route_and_measure((37.15, -84.11)) == {}
    assert api._make_web_request.call_count == 1


@pytest.mark.parametrize("operation", ["getCachedRequest", "setCachedRequest"])
def test_cache_failure_preserves_primary_result(operation):
    api = cdot_geospatial_api.GeospatialApi(
        **{operation: MagicMock(side_effect=OSError("offline"))},
        BACKUP_BASE_URL="https://backup.example",
    )
    api._make_web_request = MagicMock(return_value='{"routes": ["159A"]}')
    assert api.get_routes_list() == ["159A"]
    assert api._make_web_request.call_count == 1


@pytest.mark.parametrize("heading", [0, 359])
def test_northbound_heading_crosses_zero(heading):
    api = cdot_geospatial_api.GeospatialApi()
    attributes = dict(Route="159A", Measure=5, Distance=1, MMin=0, MMax=10)
    api._make_cached_web_request = MagicMock(
        return_value={"features": [{"attributes": attributes}]}
    )
    api.get_route_between_measures = MagicMock(return_value=[[-105, 37], [-105, 38]])
    assert api.get_route_and_measure((37, -105), heading)["Direction"] == "+"
