#!/usr/bin/env python
import os
import argparse
import tempfile
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory

from yaml import load as load_yaml, Loader
from markdown import markdown


def req_as_test(requirement: dict, *, id: str, name: str):
    optional = "true" if requirement["level"] != "REQUIRED" else "false"
    interact_id = id.replace(":", '_') + '_interact'
    rich_description = markdown(requirement.get("documentation") or "")

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<testcase
  xmlns="http://www.gitb.com/tdl/v1/" xmlns:gitb="http://www.gitb.com/core/v1/"
  id="{id}"
  optional="{optional}"
>
  <metadata>
    <gitb:name>{requirement["statement"][:254]}</gitb:name>
    <gitb:documentation><![CDATA[{rich_description}]]></gitb:documentation>
    <gitb:version>1.0</gitb:version>
  </metadata>
  <imports>
    <artifact name="richDescription">resources/{id}.html</artifact>
  </imports>
  <actors>
    <gitb:actor id="Provider" role="SUT"/>
  </actors>
  <steps>
    <interact id="{interact_id}" inputTitle="{requirement["statement"]}">
      <instruct forceDisplay="true" showControls="false" mimeType="text/html">$richDescription</instruct>
      <request
        name="fulfillment"
        inputType="RADIO_BUTTON"
        options="true,false"
        optionLabels="Fulfilled,Not Fulfilled"
        required="true"
        desc="Select your fulfillment status"
      />
      <request
        name="comment"
        required="false"
        desc="Comments"
      />
    </interact>
    <verify handler="ExpressionValidator" desc="Validate test result">
      <input name="expression">${interact_id}{{fulfillment}} = "true"</input>
      <input name="successMessage">"Test fulfilled"</input>
      <input name="failureMessage">"Not fulfilled"</input>
    </verify>
  </steps>
</testcase>
"""


def make_suite(*, id, name, description, ids):
    test_cases = "\n".join(map(lambda id: f'<testcase id="{id}"/>', ids))

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<testsuite id="{id}" xmlns="http://www.gitb.com/tdl/v1/" xmlns:gitb="http://www.gitb.com/core/v1/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <metadata>
    <gitb:name>{name}</gitb:name>
    <gitb:description>{description}</gitb:description>
    <gitb:version>1.0</gitb:version>
  </metadata>

  <actors>
    <gitb:actor id="Provider">
      <gitb:name>Provider</gitb:name>
      <gitb:desc>The software provider under test</gitb:desc>
    </gitb:actor>
  </actors>

  {test_cases}
</testsuite>
"""


def zip_functionality(path, *, core_or_ext, func_id, bb_id, name=None, description=None, output=None):
    """takes the path to a functionality yaml and creates the corresponding test
    suite """
    # will keep the yaml contents
    with tempfile.TemporaryFile(mode='w+') as tmp:
        with open(path) as mdfile:
            for i, line in enumerate(mdfile):
                if line == '---\n' and i > 0:
                    break
                tmp.write(line)

        tmp.seek(0)

        data = load_yaml(tmp, Loader=Loader)

    with TemporaryDirectory(delete=False) as tmpdir:
        path = Path(tmpdir)

        ids = []

        # test cases
        for i, requirement in enumerate(data["requirements"]):
            index = i + 1
            case_id = f"{bb_id}:{core_or_ext.replace("/", "-")}:{func_id}:{index:02d}"
            ids.append(case_id)
            test_case_data = req_as_test(
                requirement,
                id=case_id,
                name=case_id,
            )

            with open(path / (case_id + ".xml"), "w") as casefile:
                casefile.write(test_case_data)

            with open(path / (case_id + ".html"), "w") as docfile:
                docfile.write(markdown(requirement.get("content", "")))

        # test suite file
        suite_data = make_suite(
            id=f"{bb_id}:{core_or_ext.replace("/", "-")}:{func_id}",
            name=data["title"],
            description=data["description"],
            ids=ids,
        )
        with open(path / "testSuite.xml", "w") as suitefile:
            suitefile.write(suite_data)

        os.makedirs(output / core_or_ext, exist_ok=True)

        with ZipFile(output / core_or_ext / f"{func_id}.zip", "w") as zipfile:
            zipfile.write(path / "testSuite.xml", arcname="testSuite.xml")
            zipfile.mkdir("testCases")

            for id in ids:
                zipfile.write(path / (id + ".xml"), arcname=f"testCases/{id}.xml")
                zipfile.write(path / (id + ".html"), arcname=f"resources/{id}.html")


def main(args):
    metadata_path = args.path / "metadata.yml"
    print(f"reading {metadata_path}")

    with open(metadata_path) as metadatafile:
        metadata = load_yaml(metadatafile, Loader=Loader)

    # Core and extensions in one go
    specs = [
        f"extensions/{d}"
        for d in os.listdir(args.path / "modules/extensions")
    ] + ["core"]

    for spec in specs:
        functionalities = filter(
            lambda dir: dir.endswith(".md"),
            os.listdir(args.path / "modules" / spec / "functionalities")
        )

        for file in functionalities:
            zip_functionality(
                args.path / "modules" / spec / "functionalities" / file,
                bb_id=metadata["urn"],
                func_id=file.split('.')[0],
                core_or_ext=spec,
                name=metadata["name"],
                description=metadata["abstract"],
                output=args.output,
            )
            print(f"\tProcessed {file}")


def cli():
    parser = argparse.ArgumentParser(
        prog="itbload",
        description="Bundles test descriptions and uploads them to a target "
            "ITB instance."
    )

    parser.add_argument(
        "path", type=Path,
        help="Path to the folder containing the metadata.yaml of the building block",
    )
    parser.add_argument(
        "-o", "--output", type=Path, required=True,
        help="Path to a directory where all the archives will be put",
    )

    args = parser.parse_args()

    main(args)


if __name__ == '__main__':
    cli()
