# T-Boot Catalog

Firmware catalog for T-Boot, a launcher for the LilyGO T-Deck. T-Boot reads
`catalog.json` from this repository and installs the listed images into one of its slots.

- `catalog.json`: list of firmwares (name, version, download URL, size, sha256).
- The images themselves are attached to the [releases](../../releases) of this repository,
  one release per firmware version, or are loaded straight from the upstream project.

T-Boot checks every download against the `sha256` in the catalog and discards it on mismatch.

## Licenses

The images are unmodified builds of third-party projects and keep their original licenses.
Each release names the project, its license and where its source code is.

| Firmware | License | Source |
|---|---|---|
| Meshtastic | GPL-3.0 | https://github.com/meshtastic/firmware |
