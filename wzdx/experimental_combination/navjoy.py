import argparse
from copy import deepcopy
import json

from ..tools import combination, date_tools, wzdx_translator
from datetime import datetime, timedelta

PROGRAM_NAME = "ExperimentalCombinationNavjoy568"
PROGRAM_VERSION = "1.0"

ISO_8601_FORMAT_STRING = "%Y-%m-%dT%H:%M:%SZ"


def main():
    wzdxFile, navjoyFile, output_dir, updateDates = parse_rtdh_arguments()
    wzdx = json.loads(open(wzdxFile, "r").read())
    navjoy = [json.loads(open(navjoyFile, "r").read())]
    outputPath = output_dir + "/wzdx_attenuator_combined.geojson"
    if updateDates == "true":
        navjoy[0]["features"][0]["properties"]["start_date"] = (
            date_tools.get_iso_string_from_datetime(datetime.now() - timedelta(days=1))
        )
        navjoy[0]["features"][0]["properties"]["end_date"] = (
            date_tools.get_iso_string_from_datetime(datetime.now() + timedelta(days=1))
        )
        wzdx[0]["features"][0]["properties"]["start_date"] = (
            date_tools.get_iso_string_from_datetime(datetime.now() - timedelta(days=2))
        )
        wzdx[0]["features"][0]["properties"]["end_date"] = (
            date_tools.get_iso_string_from_datetime(datetime.now() + timedelta(days=2))
        )

    combined_events = get_combined_events(navjoy, wzdx)

    if len(combined_events) == 0:
        print(
            "No overlapping events found between WZDx and Navjoy 568 data. See logs for more information."
        )
    else:
        with open(outputPath, "w+") as f:
            f.write(json.dumps(combined_events, indent=2))
            print(f"Successfully wrote combined WZDx file to: {outputPath}")


# parse script command line arguments
def parse_rtdh_arguments() -> tuple[str, str, str, str]:
    """Parse command line arguments for experimental combination of WZDx and Navjoy 568 data

    Returns:
        str: WZDx file path
        str: navjoy 568 file path
        str: output directory
        str: Boolean (true/false), Update dates to the current date to pass time filter
    """
    parser = argparse.ArgumentParser(
        description="Combine WZDx and Geotab AVL (ATMA) data"
    )
    parser.add_argument(
        "--version", action="version", version=f"{PROGRAM_NAME} {PROGRAM_VERSION}"
    )
    parser.add_argument("wzdxFile", help="planned event file path")
    parser.add_argument("navjoyWzdxFile", help="planned event file path")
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
    return args.wzdxFile, args.navjoyWzdxFile, args.outputDir, args.updateDates


def get_combined_events(
    navjoy_wzdx_msgs: list[dict],
    wzdx_msgs: list[dict],
    generate_missing_route_details: bool = True,
) -> list[dict]:
    """Combine/integrate overlapping Navjoy 568 messages into WZDx messages

    Args:
        navjoy_wzdx_msgs (list[dict]): Navjoy 568 messages
        wzdx_msgs (list[dict]): WZDx messages

    Returns:
        list[dict]: Combined WZDx messages
    """
    matches = combination.identify_overlapping_features_wzdx(
        wzdx_translator.filter_active_wzdx(navjoy_wzdx_msgs),
        wzdx_translator.filter_active_wzdx(wzdx_msgs),
        generate_missing_route_details=generate_missing_route_details,
    )
    # Choose one restriction per event. Use the form ID to break equal-speed ties.
    selected = {}
    for form, event in matches:
        feature = form["features"][0]
        speed = feature["properties"].get("reduced_speed_limit_kph")
        if speed is None:
            continue
        key = event["features"][0]["id"]
        rank = (speed, feature["id"])
        if key not in selected or rank < selected[key][0]:
            selected[key] = (rank, form, event)
    return [
        combine_navjoy_with_wzdx(form, event)
        for _, form, event in selected.values()
    ]


def combine_navjoy_with_wzdx(navjoy_wzdx: dict, wzdx_wzdx: dict) -> dict:
    """Combine Navjoy 568 message with WZDx message. Update WZDx message speed limit and description

    Args:
        navjoy_wzdx (dict): Navjoy 568 message
        wzdx_wzdx (dict): WZDx message

    Returns:
        dict: Combined WZDx message
    """
    combined_event = deepcopy(wzdx_wzdx)
    properties = combined_event["features"][0]["properties"]
    form = navjoy_wzdx["features"][0]
    properties["reduced_speed_limit_kph"] = form["properties"]["reduced_speed_limit_kph"]
    core = properties["core_details"]
    description = core.get("description") or ""
    core["description"] = f"{description} Speed limit updated by NavJoy 568 {form['id']}".strip()
    properties["experimental_source_type"] = "navjoy"
    properties["experimental_source_id"] = form["id"]
    properties["navjoy_id"] = form["id"]
    properties["navjoy_message"] = navjoy_wzdx

    for i in ["route_details_start", "route_details_end"]:
        if i in combined_event:
            del combined_event[i]
    return combined_event


if __name__ == "__main__":
    main()
