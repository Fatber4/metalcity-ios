"""Read display metadata from a loose Xbox Series AppX manifest."""

import re
import xml.etree.ElementTree as ET


MAX_MANIFEST_BYTES = 1024 * 1024
PLATFORM = "Xbox Series X|S"


class ManifestTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("AppXManifest.xml must not contain a DOCTYPE")


def read_game_metadata(folder, *, include_identity=False):
    matches = [path for path in folder.iterdir() if path.name.casefold() == "appxmanifest.xml"]
    if len(matches) != 1 or not matches[0].is_file():
        raise ValueError("Expected one AppXManifest.xml file at the game folder root")
    with matches[0].open("rb") as stream:
        data = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(data) > MAX_MANIFEST_BYTES:
        raise ValueError("AppXManifest.xml exceeds the 1 MiB size limit")
    try:
        root = ET.fromstring(data, parser=ET.XMLParser(target=ManifestTreeBuilder()))
    except ET.ParseError as error:
        raise ValueError(f"Invalid AppXManifest.xml: {error}") from error
    if root.tag.rsplit("}", 1)[-1] != "Package":
        raise ValueError("AppXManifest.xml must have a Package root")

    identity = root.find("{*}Identity")
    version = identity.get("Version", "").strip() if identity is not None else ""
    if not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){3}", version) or any(
        int(component) > 65535 for component in version.split(".")
    ):
        raise ValueError("AppXManifest.xml requires a valid four-part Identity Version")

    names = [root.findtext("{*}Properties/{*}DisplayName", default="")]
    names.extend(element.get("DisplayName", "") for element in
                 root.findall("{*}Applications/{*}Application/{*}VisualElements"))
    for candidate in names:
        name = " ".join(candidate.split())
        if name and not name.lower().startswith("ms-resource:") and len(name) <= 256:
            result = {"name": name, "version": version, "platform": PLATFORM}
            if include_identity:
                result["id"] = identity.get("Name", "")
            return result
    raise ValueError("AppXManifest.xml has no usable literal DisplayName")
