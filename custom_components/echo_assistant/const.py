"""Names and limits. The Dot's own program has the same ones."""

DOMAIN = "echo_assistant"
PORT = 28937
VERSION = 1
# One line of JSON. The Dot closes the link on a longer one.
LINE = 60_000
CONF_KEY = "key"
# SHA-256 of the Dot's own certificate, noted when pairing.
CONF_PIN = "pin"
# Home Assistant's name for what the Expose page calls Assist.
ASSISTANT = "conversation"
