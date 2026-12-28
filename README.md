# Echo Assistant for Home Assistant

Lets an Echo that runs our own voice software control your home: an Echo Dot (5th
generation) or an Echo Show 5 (1st generation). The Echo does the listening and works out
which device you meant. This integration tells it what is there and runs the action.

It needs that software on the Echo, which isn't published. It does nothing
for an Echo running Amazon's.

## Install

1. Install it from the Marketplace. Or copy
   `custom_components/echo_assistant` into the `custom_components` folder next
   to `configuration.yaml`.

   [![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LuaKT&repository=voice-assist-ha&category=integration)
2. Restart Home Assistant if it asks you to, or if you copied the folder.
3. On the Echo's settings page, choose **Connect Home Assistant**. It shows a
   code.
4. Choose **Open Home Assistant** there, or the button below. The form finds
   the Echo and asks for the code. If it doesn't find it, type the address of
   the Echo's settings page.

   [![Start adding Echo Assistant to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=echo_assistant)

With this installed, Home Assistant also notices an Echo whose software announces
itself. It then appears under **Discovered** by itself, and only asks for the
code. With several Echos, each has its own card, named by room and address, and
its own code.

It needs Home Assistant 2026.12.3 or later, the version it was tested with.

## The Echo in Home Assistant

From version 0.4.0 the Echo is a device with entities of its own. Its software has to
support this. With older software the Echo works as before and has no entities.

| Entity | Shows or does |
| --- | --- |
| Media player | The volume. If the Echo can play music, also the song, its cover, play, pause, stop, next and previous |
| Next timer, its name and length | The timer that ends first |
| Next alarm and its name | The alarm that rings first |
| Ringing | On while a timer, an alarm or a reminder rings. The attribute `kind` says which |
| Stop ringing | Silences it |
| Activity | Idle, listening, thinking or speaking |
| Microphone | On, or off once the button on the Echo has cut the microphones off. It can only be changed there |
| Wake word | An event when the Echo hears its name, and whether it or another Echo answered |
| Button | An event for each press of the action button or a volume button |
| Identify | Lights the ring or says so on the screen, and beeps, so that you can tell which Echo it is |

From version 0.5.0 an Echo Show has these as well:

| Entity | Shows or does |
| --- | --- |
| Screen | Off, it stays dark until something goes on, such as a conversation or an alarm. A touch turns it on again |
| Screen brightness | In percent. Setting it turns adaptive brightness off |
| Adaptive brightness | Whether the screen follows the light in the room. Off, it stays as bright as it is |
| Illuminance | The light that falls on the front of the Echo |

Covers need version 0.6.0 and newer software on the Echo. They are there for music from Spotify,
and Home Assistant fetches them from Spotify's servers. Music from a phone has none.

The device page links to the Echo's settings page. A new Echo is put into the area with the
name of its room, if you have one.

## What it shares

- The Echo sees and controls what is exposed to **Assist** under **Settings ›
  Voice assistants › Expose**, and nothing else. That includes locks and
  garage doors if you expose them.
- For the weather, expose a weather service such as **Forecast Home** there. The
  Echo then reads its forecast when you ask about the weather.
- Names, aliases, rooms and states go to the Echo over your own network, and
  changes follow as they happen. The Echo's software gives the names to the
  speech service it uses, so that it can recognise them.
- Home Assistant connects to the Echo, never the other way round. Pairing
  creates a key and notes the Echo's certificate, so another device at the
  same address is turned away.
- An Echo announces its room, address and certificate fingerprint on your own
  network (multicast DNS). The integration only listens for that.
- To find an Echo, the form tries port 28937 at the addresses next to Home
  Assistant's own, up to 254 of them. It does this only when you open it, or
  when a paired Echo stops answering.
- The Echo sends its volume, what it is doing, the times and names of its next timer and
  alarm, what it plays, and how light it is there if it has a screen. Home Assistant
  keeps these in its history like any other states. It never sends what was said.
- An Echo can't see or control its own entities this way, even if you expose them.
- Every action is checked again here. It has to be for an exposed device and
  belong to that kind of device.

To stop, choose **Disconnect** on the Echo's settings page and delete the
entry in Home Assistant.
