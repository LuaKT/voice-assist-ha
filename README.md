# Echo Assistant for Home Assistant

Lets an Echo Dot (5th generation) that runs our own voice software control
your home. The Dot does the listening and works out which device you meant.
This integration tells it what is there and runs the action.

It needs that software on the Dot, which isn't published. It does nothing
for a Dot running Amazon's.

## Install

1. In the Home Assistant Marketplace, add
   `https://github.com/LuaKT/voice-assist-ha` as an integration, then
   install it. Or copy `custom_components/echo_assistant` into the
   `custom_components` folder next to `configuration.yaml`.
2. Restart Home Assistant if it asks you to, or if you copied the folder.
3. On the Dot's settings page, under **Home Assistant**, choose **Get a
   pairing code**.
4. Under **Settings › Devices & services › Add integration**, choose **Echo
   Assistant** and enter the Dot's address and the code.

It needs Home Assistant 2026.12.3 or later, the version it was tested with.

## What it shares

- The Dot sees and controls what is exposed to **Assist** under **Settings ›
  Voice assistants › Expose**, and nothing else. That includes locks and
  garage doors if you expose them.
- Names, aliases, rooms and states go to the Dot over your own network, and
  changes follow as they happen. The Dot's software gives the names to the
  speech service it uses, so that it can recognise them.
- Home Assistant connects to the Dot, never the other way round. Pairing
  creates a key and notes the Dot's certificate, so another device at the
  same address is turned away.
- Every action is checked again here. It has to be for an exposed device and
  belong to that kind of device.

To stop, choose **Disconnect** on the Dot's settings page and delete the
entry in Home Assistant.
