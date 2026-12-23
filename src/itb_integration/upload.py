import os
import sys
import argparse
from pathlib import Path
from pprint import pprint

import requests


def main(args):
    group_key = os.getenv("ITB_GROUP_KEY")
    org_key = os.getenv("ITB_ORG_KEY")
    domain_key = os.getenv("ITB_DOMAIN_KEY")

    if not group_key or not org_key or not domain_key:
        print("Please set all of ITB_ORG_KEY, ITB_GROUP_KEY and ITB_DOMAIN_KEY env vars")
        sys.exit(1)

    # These are all the extensions + core
    specs = [
        f"extensions/{d}"
        for d in os.listdir(args.path / "extensions")
    ] + ["core"]

    # List specs of the group, they map to either "core" or one extension. Will
    # be used later to check for existence
    res = requests.get(f"{args.url}/group/{group_key}/specifications", headers={
        "ITB-API-KEY": org_key,
    })

    res.raise_for_status()

    core_or_ext = dict()

    for spec in res.json():
        core_or_ext[spec["shortName"]] = spec["apiKey"]

    # Iterate core and extensions and create accordingly
    for spec in specs:
        spec_fqn = spec.replace("/", "-")

        if spec_fqn in core_or_ext:
            # This archive was already created in ITB, replace it
            spec_key = core_or_ext[spec_fqn]
            print(f"Reusing spec {spec_fqn}")
        else:
            print(f"Creating spec {spec_fqn}")
            # Create the specification in ITB
            res = requests.put(f"{args.url}/specification", headers={
                "ITB-API-KEY": org_key,
            }, json={
                "shortName": spec_fqn,
                "fullName": spec_fqn,
                "group": group_key,
                "domain": domain_key,
            })
            res.raise_for_status()
            spec_key = res.json()["apiKey"]
            core_or_ext[spec_fqn] = spec_key

    # Now upload the functionalities to every spec
    for spec in specs:
        spec_fqn = spec.replace("/", "-")
        archives = filter(lambda x: x.endswith(".zip"), os.listdir(args.path / spec))
        print(f"\nFilling spec {spec}")

        for archive in archives:
            print(f"Uploading {archive}")
            archive_short = archive.split(".")[0]

            # Then upload the file
            res = requests.post(f"{args.url}/testsuite/deploy", headers={
                "ITB-API-KEY": org_key,
            }, data={
                "specification": core_or_ext[spec_fqn],
                "updateSpecification": True,
            }, files={
                "testSuite": open(args.path / spec / archive, "rb"),
            })
            try:
                res.raise_for_status()
            except Exception as e:
                pprint(res.json())
                raise e


def cli():
    parser = argparse.ArgumentParser(
        prog="itbupload",
        description="Uploads test cases into a ITB instance."
    )

    parser.add_argument(
        "path", type=Path,
        help="Path to the folder containing the archives to upload",
    )
    parser.add_argument(
        "-u", "--url", required=True,
        help="The url of the root API endpoint",
    )

    args = parser.parse_args()

    main(args)


if __name__ == '__main__':
    cli()
