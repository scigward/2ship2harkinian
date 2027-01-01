[comment]: <> (Todo: Make Light Mode Image)
[comment]: <> (Todo: Make Dark Mode Image)

# 2 Ship 2 Harkinian with Majora's Mask 3D graphics

This is a fork of [2 Ship 2 Harkinian](https://github.com/HarbourMasters/2Ship2Harkinian) for players who want to experience the original N64 game with the graphics of Majora's Mask 3D. The gameplay is still the N64 one. The models, textures, animations, places, lighting, menus and text come from the 3DS version.

Press Tab to go back to the look of the original 2 Ship 2 Harkinian, and press it again to return. The place around Link reloads for this, so during cutscenes, boss fights and minigames it changes afterwards. The option "Texture Pack" switches the texture pack of the 3DS graphics. The option "Use Alternate Assets" switches other texture mods, and works only in the original look.

## Screenshots

| | |
| - | - |
| ![South Clock Town](docs/screenshots/south.webp) | ![Romani Ranch](docs/screenshots/ranch.webp) |
| ![Southern Swamp](docs/screenshots/swamp.webp) | ![Woods of Mystery](docs/screenshots/woods.webp) |
| ![Zora Cape](docs/screenshots/cape.webp) | ![Goron Village](docs/screenshots/goron.webp) |

The screenshots use an optional texture pack for Majora's Mask 3D, which is not included.

## Discord

Official Discord of 2 Ship 2 Harkinian: https://discord.com/invite/shipofharkinian

The people there make the original project, not this fork. If you're having trouble with the 3DS graphics, please don't ask for help there. Please keep in mind that we do not condone piracy.

# Quick Start

2Ship does not include any copyrighted assets.  You are required to provide a supported copy of the game. For the 3DS graphics, you also need your own copy of Majora's Mask 3D.

### 1. Verify your ROM dump
You can verify you have dumped a supported copy of the game by using the compatibility checker at https://2ship.equipment/. If you'd prefer to manually validate your ROM dump, you can cross-reference its `sha1` hash with the hashes [here](docs/supportedHashes.json).

### 2. Download the latest build
* [Windows](https://nightly.link/scigward/2ship2harkinian/workflows/main/mm3d/2ship-windows.zip)
* [Linux](https://nightly.link/scigward/2ship2harkinian/workflows/main/mm3d/2ship-linux.zip)
* [macOS](https://nightly.link/scigward/2ship2harkinian/workflows/main/mm3d/2ship-mac.zip) (macOS 14 or newer on Apple Silicon)

### 3. Launch the Game!
#### Windows
* Extract the zip
* Launch `2ship.exe`

#### Linux
* Extract the zip
* Execute `2ship.appimage`. You may have to `chmod +x` the appimage via terminal.

#### macOS
* Extract the zip, open `2Ship.dmg` and drag the app into the Applications folder
* Open the app. If macOS blocks it, allow it in `System Settings` > `Privacy & Security`.

When prompted, select your supported copy of the game.

### 4. Majora's Mask 3D graphics
* When the game asks, select your own decrypted copy of Majora's Mask 3D (USA, revision 1). The game makes the 3DS graphics from it, which takes a few minutes.
* If you have a texture pack for Majora's Mask 3D, select its folder in the next question. Any size works.

### 5. Play!

The options already fit the 3DS graphics, so you don't need to change anything. If you want to, press F1 to open the menu.

Congratulations, you are now sailing with 2 Ship 2 Harkinian! Have fun!

# Configuration

### Default keyboard configuration
| N64 | A | B | Z | Start | Analog stick | C buttons | D-Pad |
| - | - | - | - | - | - | - | - |
| Keyboard | X | C | Z | Space | WASD | Arrow keys | TFGH |

### Other shortcuts
| Keys | Action |
| - | - |
| F1 | Toggle menubar |
| F11 | Fullscreen |
| Tab | Toggle the 3DS graphics |
| Ctrl+R | Reset |

### Graphics Backends
Currently, there are two rendering APIs supported: DirectX 11 (Windows) and OpenGL (all platforms). You can change which API to use in the `Settings` menu of the menubar, which requires a restart.

If you're having an issue with crashing, you can also change the API manually in the `2ship2harkinian.json` file by finding the `"Backend": {` section and updating the backend ID and name. Be sure to use one of the valid values:

- `1` = DirectX 11 (default on Windows)
- `2` = OpenGL (default on Linux and macOS)

# Custom Assets

Custom assets are packed in `.o2r` or `.otr` files. To use custom assets, place them in the `mods` folder.

If you're interested in creating and/or packing your own custom asset `.o2r`/`.otr` files, check out the following tools:
* [**retro - OTR and O2R generator**](https://github.com/HarbourMasters64/retro)
* [**fast64 - Blender plugin (Note that MM is not fully supported at this time)**](https://github.com/HarbourMasters/fast64)

# Development

If you want to manually compile 2S2H, please consult the [building instructions](docs/BUILDING.md).

<a href="https://github.com/Kenix3/libultraship/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/poweredbylus.darkmode.png">
    <img alt="Powered by libultraship" src="./docs/poweredbylus.lightmode.png">
  </picture>
</a>

