# T-Boot Catalog

Firmware catalog for T-Boot, a launcher for the LilyGO T-Deck. T-Boot reads
`catalog.json` from this repository and installs the listed images into one of its slots.

- `catalog.json`: list of firmwares (name, version, download URL, size, sha256).
- The images themselves are attached to the [releases](../../releases) of this repository,
  one release per firmware version, or are loaded straight from the upstream project.

The workflow `update.yml` looks for new upstream versions once a day. `sources.json` says where to look and which
file to take. A new version is only taken if its image is intact, built for the ESP32-S3 and fits into a slot; it is
not tested on a device. When adding a firmware, add a rule to `sources.json` too and test it with
`scripts/update_catalog.py --verify`.

T-Boot checks every download against the `sha256` in the catalog and discards it on mismatch.

## Licenses

The catalog itself (`catalog.json`, this README) is MIT licensed, see `LICENSE`. This does not cover the
firmware images: they are unmodified builds of third-party projects and keep their original licenses.
Each release names the project, its license and where its source code is.

| Firmware | License | Hosted | Source |
|---|---|---|---|
| Meshtastic (MUI, text UI) | GPL-3.0 | here | https://github.com/meshtastic/firmware |
| RNode | GPL-3.0 | here | https://github.com/markqvist/RNode_Firmware |
| MeshCore Companion, Repeater | MIT | upstream | https://github.com/meshcore-dev/MeshCore |
| Saitama | GPL-3.0 | upstream | https://github.com/868meshbot/Saitama |
| Bruce | AGPL-3.0 | upstream | https://github.com/pr3y/Bruce |
| Tactility | GPL-3.0 | here (app part of the upstream image) | https://github.com/TactilityProject/Tactility |
| Pisces Moon OS | AGPL-3.0 | upstream | https://github.com/FluidFortune/pisces-moon-os |
| GhostESP | GPL-3.0 | here (app image from the upstream ZIP) | https://github.com/GhostESP-Revival/GhostESP |
| Lilyshark | GPL-3.0 | upstream | https://github.com/maxmoneycash/lilyshark |
| MeshCom | MIT | upstream | https://github.com/icssw-org/MeshCom-Firmware |
| CAIRN | none published (binary-only) | upstream | https://github.com/cvhviz/CAIRN |

"Upstream" entries point straight at the release assets of the original project.
