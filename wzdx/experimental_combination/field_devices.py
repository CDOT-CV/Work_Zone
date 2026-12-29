import argparse
import json
import logging
import stat
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from wzdx.models.field_device_feed.device_feed import DeviceFeed
from wzdx.models.field_device_feed.field_device_feature import FieldDeviceFeature
from wzdx.models.field_device_feed.field_device_status import FieldDeviceStatus
from wzdx.models.field_device_feed.properties.arrow_board import (
    ArrowBoard,
    ArrowBoardPattern,
)
from wzdx.models.field_device_feed.properties.flashing_beacon import (
    FlashingBeacon,
    FlashingBeaconFunction,
)
from wzdx.models.field_device_feed.properties.location_marker import (
    LocationMarker,
    MarkedLocationType,
)
from wzdx.models.geometry.geojson_geometry import GeoJsonGeometry

from ..tools import combination, wzdx_translator, geospatial_tools, date_tools

PROGRAM_NAME = "ExperimentalCombinationFieldDevices"
PROGRAM_VERSION = "1.0"

FIELD_DEVICE_ROUTE_TOLERANCE_METERS = 100
ROAD_EVENT_ROUTE_TOLERANCE_METERS = 100


def main(outputPath="./tests/data/output/wzdx_field_devices_combined.json"):
    wzdxFile, fieldDevicesFile, output_dir, updateDates = parse_rtdh_arguments()
    with open(wzdxFile, encoding="utf-8") as event_file:
        road_event_feed = json.load(event_file)
    if isinstance(road_event_feed, dict):
        road_event_feed = [road_event_feed]
    wzdx = []
    for collection in road_event_feed:
        # The matching helpers operate on one event per message.
        feed_metadata = {
            key: value for key, value in collection.items() if key != "features"
        }
        if len(collection["features"]) != 1:
            feed_metadata.pop("bbox", None)
        for feature in collection["features"]:
            wzdx.append({**deepcopy(feed_metadata), "features": [feature]})
    with open(fieldDevicesFile, encoding="utf-8") as device_file:
        field_device_collection = DeviceFeed.model_validate_json(device_file.read())
    output_path = Path(output_dir) / "wzdx_experimental.geojson"
    if updateDates == "true":
        now = datetime.now(timezone.utc)
        for feature in field_device_collection.features:
            feature.properties.core_details.update_date = now
        start_date = date_tools.get_iso_string_from_datetime(now - timedelta(days=3))
        end_date = date_tools.get_iso_string_from_datetime(now - timedelta(days=1))
        for message in wzdx:
            properties = message["features"][0]["properties"]
            properties["start_date"] = start_date
            properties["end_date"] = end_date

    combined_events = get_combined_events(field_device_collection.features, wzdx)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output_path.parent, delete=False
    ) as output:
        temporary_path = Path(output.name)
        try:
            json.dump(combined_events, output, indent=2)
            output.close()
            if output_path.exists():
                temporary_path.chmod(stat.S_IMODE(output_path.stat().st_mode))
            temporary_path.replace(output_path)
        finally:
            output.close()
            temporary_path.unlink(missing_ok=True)

    if not combined_events:
        print("No overlapping events found between WZDx road events and field devices.")
    print(f"Successfully wrote combined WZDx file to: {output_path}")


# parse script command line arguments
def parse_rtdh_arguments() -> tuple[str, str, str, str]:
    """Parse command line arguments for WZDx field device combination script

    Returns:
        str: WZDx event file path
        str: WZDx field device file path
        str: output directory path
        str: updateDates flag (true/false)
    """
    parser = argparse.ArgumentParser(
        description="Combine WZDx event and WZDx field device data"
    )
    parser.add_argument(
        "--version", action="version", version=f"{PROGRAM_NAME} {PROGRAM_VERSION}"
    )
    parser.add_argument("wzdxFile", help="Incoming WZDx event file path (JSON)")
    parser.add_argument("fieldDevicesFile", help="WZDx field device file path (JSON)")
    parser.add_argument(
        "--outputDir", required=False, default="./", help="output directory"
    )
    parser.add_argument(
        "--updateDates",
        required=False,
        default="false",
        help="Boolean (true/false), Update dates to the current date to pass time filter",
    )

    args = parser.parse_args()
    return args.wzdxFile, args.fieldDevicesFile, args.outputDir, args.updateDates


def parse_field_device_feature(raw: str) -> FieldDeviceFeature:
    """Parse raw JSON string into WZDx field device feature

    Args:
        raw (str): Raw JSON string

    Returns:
        FieldDeviceFeature: WZDx field device feature
    """
    return FieldDeviceFeature.model_validate_json(raw)


def pre_process_field_device_feature(
    field_device_feature: FieldDeviceFeature,
) -> FieldDeviceFeature:
    """Pre-process field device feature for combination

    Args:
        field_device_feature (FieldDeviceFeature): WZDx field device feature
    Returns:
        FieldDeviceFeature: Pre-processed WZDx field device feature
    """
    route_details_start, route_details_end = get_route_details_for_feature(
        field_device_feature.geometry
    )
    field_device_feature.route_details_start = route_details_start
    field_device_feature.route_details_end = route_details_end
    return field_device_feature


def get_direction_from_route_details(route_details: dict) -> str:
    """Get direction from GIS route details

    Args:
        route_details (dict): GIS route details

    Returns:
        str: direction | "unknown"
    """
    return route_details.get("Direction")


def get_direction(
    street: str, coords: list[list[float]], route_details: dict = None
) -> str:
    """Get road direction from street name, coordinates, or route details

    Args:
        street (str): Street name, like "I-25 NB"
        coords (list[list[float]]): List of coordinates, to pull direction from
        route_details (dict, optional): GIS route details, defaults to None

    Returns:
        Literal['unknown', 'eastbound', 'westbound', 'northbound', 'southbound']: Road direction
    """
    direction = wzdx_translator.parse_direction_from_street_name(street)
    if not direction and route_details:
        direction = get_direction_from_route_details(route_details)
    if not direction:
        direction = geospatial_tools.get_road_direction_from_coordinates(coords)
    return direction


def get_combined_events(
    field_device_features: list[FieldDeviceFeature],
    wzdx_msgs: list[dict],
    generate_missing_route_details: bool = True,
) -> list[dict]:
    """Combine overlapping field-device features with WZDx road events.

    Args:
        field_device_features (list[FieldDeviceFeature]): WZDx field device features
        wzdx_msgs (list[dict]): WZDx messages

    Returns:
        list[dict]: Combined WZDx messages
    """
    combined_events: list[dict] = []
    filtered_wzdx_msgs = wzdx_translator.filter_wzdx_by_event_status(
        [
            message
            for message in wzdx_msgs
            if message["features"][0]["properties"].get("event_status")
            not in ("cancelled", "canceled")
        ],
        ["pending", "completed_recently"],
    )

    for device, wzdx_msg in identify_overlapping_features(
        field_device_features,
        filtered_wzdx_msgs,
        generate_missing_route_details=generate_missing_route_details,
    ):
        event_status = wzdx_translator.get_event_status(wzdx_msg["features"][0])
        wzdx = combine_field_device_with_wzdx(device, wzdx_msg, event_status)
        if wzdx:
            combined_events.append(wzdx)
    return combined_events


def combine_field_device_with_wzdx(
    field_device_feature: FieldDeviceFeature,
    wzdx_wzdx: dict,
    event_status: Literal["active", "pending", "planned", "completed", "completed_recently"],
) -> dict | None:
    """Adjust a pending or recently completed road event using field-device data."""
    if event_status not in ("pending", "completed_recently"):
        return None

    properties = wzdx_wzdx["features"][0]["properties"]
    if properties.get("event_status") in ("cancelled", "canceled"):
        return None

    now = datetime.now(timezone.utc)
    update_date = date_tools.get_iso_string_from_datetime(now)
    core_details = properties["core_details"]
    if event_status == "pending":
        properties["start_date"] = update_date
        date_boundary = "start"
    else:
        end = date_tools.parse_datetime_from_iso_string(properties["end_date"])
        if not end or end.utcoffset() is None or field_device_feature.properties.core_details.update_date <= end:
            return None
        properties["end_date"] = date_tools.get_iso_string_from_datetime(
            now + timedelta(hours=2)
        )
        date_boundary = "end"
        device_description = field_device_feature.properties.core_details.description
        if device_description:
            event_description = core_details.get("description")
            core_details["description"] = (
                f"{event_description} {device_description}"
                if event_description
                else device_description
            )

    if "event_status" in properties:
        properties["event_status"] = "active"
    verified_key = f"is_{date_boundary}_date_verified"
    if verified_key in properties:
        properties[verified_key] = False
    accuracy_key = f"{date_boundary}_date_accuracy"
    if accuracy_key in properties:
        properties[accuracy_key] = "estimated"

    core_details["update_date"] = update_date
    feed_info = wzdx_wzdx.get("feed_info", wzdx_wzdx.get("road_event_feed_info"))
    if feed_info is not None:
        feed_info["update_date"] = update_date
        source_id = core_details.get("data_source_id")
        if source_id is not None:
            for source in feed_info.get("data_sources", []):
                if source.get("data_source_id") == source_id:
                    source["update_date"] = update_date
                    break

    properties["experimental_source_type"] = "field-device"
    properties["experimental_source_id"] = field_device_feature.id
    properties["field_device_message"] = field_device_feature.model_dump(
        by_alias=True, exclude_none=True, mode="json"
    )

    for key in ("route_details_start", "route_details_end"):
        wzdx_wzdx.pop(key, None)
    return wzdx_wzdx


def get_route_details_for_feature(geometry: GeoJsonGeometry) -> tuple[dict | None, dict | None]:
    """Get route details for field-device geometry

    Args:
        geometry (GeoJsonGeometry): Geometry object

    Returns:
        tuple[dict, dict]: Route details for start and end coordinates
    """

    match geometry.type:
        case "Point":
            coordinates = [geometry.coordinates]
        case "MultiPoint":
            coordinates = geometry.coordinates
        case "LineString":
            coordinates = [geometry.coordinates[0], geometry.coordinates[-1]]
        case "Polygon":
            coordinates = [geometry.coordinates[0][0], geometry.coordinates[-1][-1]]

    route_details_start = combination.get_route_details(
        coordinates[0][1],
        coordinates[0][0],
        tolerance=FIELD_DEVICE_ROUTE_TOLERANCE_METERS,
    )

    if route_details_start is None:
        raise RuntimeError("GIS lookup failed for field device start")
    if len(coordinates) == 1 or (
        len(coordinates) == 2 and coordinates[0] == coordinates[1]
    ):
        route_details_end = None
    else:
        route_details_end = combination.get_route_details(
            coordinates[-1][1],
            coordinates[-1][0],
            tolerance=FIELD_DEVICE_ROUTE_TOLERANCE_METERS,
        )

        if route_details_end is None:
            raise RuntimeError("GIS lookup failed for field device end")
        if not route_details_end:
            return {}, None

    return route_details_start, route_details_end


def validate_directionality_wzdx_field_device(
    field_device: FieldDeviceFeature, wzdx: dict
) -> bool:
    """Validate directionality between field device and WZDx messages

    Args:
        field_device (FieldDeviceFeature): Field device feature
        wzdx (dict): WZDx message

    Returns:
        bool: Directionality match
    """
    direction_1 = field_device.properties.core_details.road_direction
    direction_2 = wzdx["features"][0]["properties"]["core_details"]["direction"]

    return direction_1 in [None, "unknown", "undefined"] or direction_1 == direction_2


def verify_recent(field_device: FieldDeviceFeature) -> bool:
    """Validate that the field device information is recent (within 2 hours)

    Args:
        field_device (FieldDeviceFeature): Field device feature

    Returns:
        bool: Is recent information
    """
    now = datetime.now(timezone.utc)
    update_date = field_device.properties.core_details.update_date
    return (
        update_date.utcoffset() is not None
        and now - timedelta(hours=2) < update_date <= now
    )


def can_adjust_event_dates(field_device: FieldDeviceFeature) -> bool:
    """Require a recent report with a device state that indicates active work."""
    properties = field_device.properties
    if not verify_recent(field_device) or properties.core_details.device_status not in (
        FieldDeviceStatus.OK,
        FieldDeviceStatus.WARNING,
    ):
        return False
    if isinstance(properties, ArrowBoard):
        return not properties.is_in_transport_position and properties.pattern not in (
            ArrowBoardPattern.BLANK,
            ArrowBoardPattern.UNKNOWN,
        )
    if isinstance(properties, FlashingBeacon):
        return (
            properties.is_flashing is True
            and properties.function == FlashingBeaconFunction.WORKERS_PRESENT
        )
    if isinstance(properties, LocationMarker):
        return any(
            location.type == MarkedLocationType.WORK_TRUCK_WITH_LIGHTS_FLASHING
            for location in properties.marked_locations
        )
    return False


def within_route_limit(details: dict, limit: float) -> bool:
    distance = details.get("Distance")
    return type(distance) in (int, float) and 0 <= distance <= limit


def applies_to_event(device: FieldDeviceFeature, feature: dict) -> bool:
    properties = device.properties
    event_id = feature.get("id")
    event_ids = properties.core_details.road_event_ids
    if event_ids is not None and event_id not in event_ids:
        return False
    if isinstance(properties, LocationMarker):
        return any(
            location.type == MarkedLocationType.WORK_TRUCK_WITH_LIGHTS_FLASHING
            and location.road_event_id in (None, event_id)
            for location in properties.marked_locations
        )
    return True


def identify_overlapping_features(
    field_device_features: list[FieldDeviceFeature],
    wzdx_msgs: list[dict],
    generate_missing_route_details: bool = True,
) -> list[tuple[FieldDeviceFeature, dict]]:
    """Identify overlapping WZDx events and field devices

    Args:
        field_device_features (list[FieldDeviceFeature]): Field device features
        wzdx_msgs (list[dict]): WZDx messages

    Returns:
        list[tuple[FieldDeviceFeature, dict]]: Overlapping field device and WZDx messages
    """
    field_device_routes: dict[str, list[FieldDeviceFeature]] = {}
    wzdx_event_routes: dict[str, list[dict]] = {}
    matching_routes: list[tuple[FieldDeviceFeature, dict]] = []

    if not field_device_features or not wzdx_msgs:
        return matching_routes

    eligible_field_devices = [
        device for device in field_device_features if can_adjust_event_dates(device)
    ]

    # Step 1: Add route info to field device features
    for field_device_feature in eligible_field_devices:
        if not field_device_feature.route_details_start and generate_missing_route_details:
            pre_process_field_device_feature(field_device_feature)
        if not field_device_feature.route_details_start:
            logging.debug(
                f"Invalid route details for field device: {field_device_feature.id}"
            )
            continue

        if any(
            details is not None
            and not within_route_limit(details, FIELD_DEVICE_ROUTE_TOLERANCE_METERS)
            for details in (
                field_device_feature.route_details_start,
                field_device_feature.route_details_end,
            )
        ):
            continue

        if (
            field_device_feature.route_details_end
            and field_device_feature.route_details_start["Route"]
            != field_device_feature.route_details_end["Route"]
        ):
            logging.debug(
                f"Mismatched routes for field device feature {field_device_feature.id}"
            )
            continue

        if field_device_feature.route_details_start["Route"] in field_device_routes:
            field_device_routes[
                field_device_feature.route_details_start["Route"]
            ].append(field_device_feature)
        else:
            field_device_routes[field_device_feature.route_details_start["Route"]] = [
                field_device_feature
            ]

    if not field_device_routes:
        return []

    # Step 2: Add route info to WZDx messages
    for wzdx in wzdx_msgs:
        combination.load_stored_routes(wzdx)
        if (
            wzdx.get("route_details_start")
            and not wzdx.get("route_details_end")
            or not wzdx.get("route_details_start")
            and wzdx.get("route_details_end")
        ):
            logging.debug(
                f"Missing route_details for WZDx object: {wzdx['features'][0]['id']}"
            )
            continue
        if not wzdx.get("route_details_start") and not wzdx.get("route_details_end"):
            if not generate_missing_route_details:
                logging.debug(
                    f"Missing route_details for WZDx object: {wzdx['features'][0]['id']}"
                )
                continue

            route_details_start, route_details_end = (
                combination.get_route_details_for_wzdx(wzdx["features"][0])
            )

            if route_details_start is None or route_details_end is None:
                raise RuntimeError("GIS lookup failed for road event")
            if not route_details_start or not route_details_end:
                logging.debug(f"Missing WZDx route details {wzdx['features'][0]['id']}")
                continue
            wzdx["route_details_start"] = route_details_start
            wzdx["route_details_end"] = route_details_end
        else:
            route_details_start = wzdx["route_details_start"]
            route_details_end = wzdx["route_details_end"]

        if not all(
            within_route_limit(details, ROAD_EVENT_ROUTE_TOLERANCE_METERS)
            for details in (route_details_start, route_details_end)
        ):
            continue
        if route_details_start["Route"] != route_details_end["Route"]:
            logging.debug(f"Mismatched routes for feature {wzdx['features'][0]['id']}")
            continue

        logging.debug(
            "Route details: " + str(route_details_start) + str(route_details_end)
        )

        if route_details_start["Route"] in wzdx_event_routes:
            wzdx_event_routes[route_details_start["Route"]].append(wzdx)
        else:
            wzdx_event_routes[route_details_start["Route"]] = [wzdx]

    if not wzdx_event_routes:
        logging.debug("No routes found for wzdx")
        return []

    # Step 3: Identify overlapping events
    for wzdx_route_id, wzdx_matched_msgs in wzdx_event_routes.items():
        matching_field_device_routes = field_device_routes.get(wzdx_route_id, [])

        for match_field_device in matching_field_device_routes:
            for match_wzdx in wzdx_matched_msgs:
                if not applies_to_event(match_field_device, match_wzdx["features"][0]):
                    continue
                if combination.does_route_overlap(
                    match_field_device.model_dump(), match_wzdx
                ) and validate_directionality_wzdx_field_device(
                    match_field_device, match_wzdx
                ):

                    matching_routes.append((match_field_device, match_wzdx))

    return matching_routes


if __name__ == "__main__":
    main()
