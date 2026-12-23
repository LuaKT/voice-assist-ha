# Echo Assistant for Home Assistant

Lets an Echo Dot (5th generation) that runs our own voice software control
your home. The Dot does the listening and works out which device you meant.
This integration tells it what is there and runs the action.

It needs that software on the Dot, which isn't published. It does nothing
for a Dot running Amazon's.

## Install

1. Install it from the Marketplace. Or copy
   `custom_components/echo_assistant` into the `custom_components` folder next
   to `configuration.yaml`.

   [![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LuaKT&repository=voice-assist-ha&category=integration)
2. Restart Home Assistant if it asks you to, or if you copied the folder.
3. On the Dot's settings page, choose **Connect Home Assistant**. It shows a
   code.
4. Choose **Open Home Assistant** there, or the button below. The form finds
   the Dot and asks for the code. If it doesn't find it, type the address of
   the Dot's settings page.

   [![Start adding Echo Assistant to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=echo_assistant)

With this installed, Home Assistant also notices a Dot whose software announces
itself. It then appears under **Discovered** by itself, and only asks for the
code. With several Dots, each has its own card, named by room and address, and
its own code.

It needs Home Assistant 2026.12.3 or later, the version it was tested with.

## The Dot in Home Assistant

From version 0.4.0 the Dot is a device with entities of its own. Its software has to
support this. With older software the Dot works as before and has no entities.

| Entity | Shows or does |
| --- | --- |
| Media player | The volume. If the Dot can play music, also the song, play, pause, stop, next and previous |
| Next timer, its name and length | The timer that ends first |
| Next alarm and its name | The alarm that rings first |
| Ringing | On while a timer, an alarm or a reminder rings. The attribute `kind` says which |
| Stop ringing | Silences it |
| Activity | Idle, listening, thinking or speaking |
| Microphone | On, or off once the button on the Dot has cut the microphones off. It can only be changed there |
| Wake word | An event when the Dot hears its name, and whether it or another Dot answered |
| Button | An event for each press of the action button or a volume button |
| Identify | Lights the ring and beeps, so that you can tell which Dot it is |

The device page links to the Dot's settings page. A new Dot is put into the area with the
name of its room, if you have one.

## What it shares

- The Dot sees and controls what is exposed to **Assist** under **Settings ›
  Voice assistants › Expose**, and nothing else. That includes locks and
  garage doors if you expose them.
- For the weather, expose a weather service such as **Forecast Home** there. The
  Dot then reads its forecast when you ask about the weather.
- Names, aliases, rooms and states go to the Dot over your own network, and
  changes follow as they happen. The Dot's software gives the names to the
  speech service it uses, so that it can recognise them.
- Home Assistant connects to the Dot, never the other way round. Pairing
  creates a key and notes the Dot's certificate, so another device at the
  same address is turned away.
- A Dot announces its room, address and certificate fingerprint on your own
  network (multicast DNS). The integration only listens for that.
- To find a Dot, the form tries port 28937 at the addresses next to Home
  Assistant's own, up to 254 of them. It does this only when you open it, or
  when a paired Dot stops answering.
- The Dot sends its volume, what it is doing, the times and names of its next timer and
  alarm, and what it plays. Home Assistant keeps these in its history like any other
  states. It never sends what was said.
- A Dot can't see or control its own entities this way, even if you expose them.
- Every action is checked again here. It has to be for an exposed device and
  belong to that kind of device.

To stop, choose **Disconnect** on the Dot's settings page and delete the
entry in Home Assistant.
