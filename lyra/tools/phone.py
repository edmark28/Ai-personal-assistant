"""Phone calls and SMS through Twilio, with quiet hours and a cooldown."""
import time
from datetime import datetime
from xml.sax.saxutils import escape

from .. import config, store


def configured() -> bool:
    return all([config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN,
                config.TWILIO_FROM_NUMBER, config.MY_PHONE_NUMBER])


def _client():
    from twilio.rest import Client
    return Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)


def in_quiet_hours(now: datetime | None = None) -> bool:
    try:
        start, end = (int(x) for x in config.QUIET_HOURS.split("-"))
    except ValueError:
        return False
    h = (now or datetime.now()).hour
    return (start <= h or h < end) if start > end else (start <= h < end)


def call_me(message: str, urgent: bool = False) -> str:
    """Ring the user's phone and read `message` aloud in Lyra's voice."""
    if not configured():
        return "Phone calls aren't set up (add Twilio settings to .env)."
    if in_quiet_hours() and not urgent:
        return "It's quiet hours, so I didn't call. I'll mention it next time we talk."
    state = store.load("phone_state", {})
    if not urgent and time.time() - state.get("last_call", 0) < config.CALL_COOLDOWN_MIN * 60:
        return "I called recently, so I held off to avoid spamming you."
    hello = f"Hi{(' ' + config.USER_NAME) if config.USER_NAME else ''}, it's {config.ASSISTANT_NAME}."
    say = escape(f"{hello} {message}")
    twiml = (f'<Response><Say voice="{config.CALL_VOICE}">{say}</Say><Pause length="1"/>'
             f'<Say voice="{config.CALL_VOICE}">Again: {escape(message)} Bye for now.</Say></Response>')
    call = _client().calls.create(to=config.MY_PHONE_NUMBER, from_=config.TWILIO_FROM_NUMBER, twiml=twiml)
    state["last_call"] = time.time()
    store.save("phone_state", state)
    return f"Calling you now (call id {call.sid})."


def text_me(message: str) -> str:
    if not configured():
        return "SMS isn't set up (add Twilio settings to .env)."
    msg = _client().messages.create(to=config.MY_PHONE_NUMBER, from_=config.TWILIO_FROM_NUMBER,
                                    body=f"{config.ASSISTANT_NAME}: {message}"[:1500])
    return f"Texted you (id {msg.sid})."
