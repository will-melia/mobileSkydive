# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==2.4.1", "pillow>=12", "pytest>=8"]
# ///
"""Offline tests, no phone needed: uv run tests/test_phone.py"""
import asyncio
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import phone as P

XML = """<?xml version='1.0'?><hierarchy rotation="0">
<node class="android.widget.FrameLayout" package="com.chat" bounds="[0,0][1080,2400]">
 <node class="android.widget.LinearLayout" clickable="true" bounds="[0,0][1080,200]">
  <node class="android.widget.TextView" text="Mum" bounds="[0,0][500,100]"/></node>
 <node class="android.widget.EditText" text="Send a message" clickable="true" focused="true" bounds="[0,2200][900,2400]"/>
 <node class="android.widget.ImageButton" resource-id="com.chat:id/btnSend" clickable="true" bounds="[900,2200][1080,2400]"/>
 <node class="android.widget.EditText" text="hunter2" password="true" bounds="[0,300][900,400]"/>
</node></hierarchy>UI hierchary dumped to: /dev/tty"""


def el(label, res_id="", flags=("clickable",)):
    return P.Element(label, (0, 0, 10, 10), res_id, list(flags))


def test_parse():
    els, packages = P.parse_elements(XML)
    assert [e.label for e in els] == ["Mum", "Send a message", "btnSend", "(password field)"]
    assert packages == {"com.chat"}
    assert "hunter2" not in " ".join(map(str, els))
    assert P.parse_elements("ERROR: could not get idle state.") == ([], set())


@pytest.mark.parametrize("e,want", [
    (el("Send"), True), (el("Pay £12.00"), True), (el("Delete"), True), (el("Place order"), True),
    (el("Pay £1,200.00 to John Smith Ltd today, arriving by 5pm"), True), (el("btnSend", "btnSend"), True),
    (el("Send a message", flags=("clickable", "input")), False), (el("Settings"), False), (el("Calls"), False),
    (el("Mum / I will send you the photos from the weekend later on"), False), (el("Display & touch"), False)])
def test_sensitive(e, want):
    assert P.is_sensitive(e) is want


def test_generic_yes_depends_on_dialog():
    assert P.is_sensitive(el("OK"), [el("Delete this chat?")])
    assert not P.is_sensitive(el("OK"), [el("Welcome")])


def test_blocked():
    for p in ("com.starlingbank.android", "uk.co.hsbc.hsbcukmobilebanking", "com.avuscapital.trading212",
              "com.google.android.apps.authenticator2", "com.google.android.apps.walletnfcrel"):
        assert P.blocked(p)
    for p in ("com.whatsapp", "com.android.settings", "com.google.android.gm"):
        assert not P.blocked(p)


def test_state_and_field():
    assert P.parse_state("mWakefulness=Awake\n mCurrentFocus=Window{5b u0 com.a.b/com.a.b.Main}\n"
                         "isKeyguardShowing=false") == (False, False, "com.a.b")
    assert P.parse_state("mWakefulness=Dozing\nisKeyguardShowing=true")[:2] == (True, True)
    assert P.parse_field("inputType=0x300001 imeOptions=0x10000003") == (3, False)
    assert P.parse_field("inputType=0x81 imeOptions=0x6") == (6, True)


def test_shrink():
    jpeg, scale = P.shrink(struct.pack("<IIII", 1080, 2400, 1, 1) + b"\xff" * (1080 * 2400 * 4))
    assert jpeg[:2] == b"\xff\xd8" and scale == 1.875


def test_lock(tmp_path):
    a, b = P.Lock(tmp_path / "l"), P.Lock(tmp_path / "l")
    assert a.acquire() and not a.acquire()
    b.path.joinpath("owner").write_text(f"{os.getppid()} other agent\n")  # someone else, alive
    with pytest.raises(P.PhoneError, match="other agent"):
        b.acquire(wait=0)
    a.release()                                                            # not ours any more: left alone
    assert a.path.exists()
    dead = subprocess.Popen(["true"]); dead.wait()
    b.path.joinpath("owner").write_text(f"{dead.pid} gone\n")
    assert b.acquire(wait=0)                                               # dead owner is taken over
    b.release()
    assert not b.path.exists()


@pytest.fixture
def ph(monkeypatch):
    sent = []
    monkeypatch.setattr(P, "shell", lambda cmd, **k: sent.append(cmd) or "")
    p = P.Phone()

    def look(screenshot=False, xml=XML):
        els, _ = P.parse_elements(xml)
        for e in els:
            e.id, p.next_id = p.next_id, p.next_id + 1
        p.screen = P.Screen("com.chat", els, (1080, 2400), time.monotonic(), jpeg=b"x", scale=1.875)
        return p.screen
    monkeypatch.setattr(p, "look", look)
    p.sent = sent
    look()
    return p


def test_tap_rules(ph):
    assert ph.tap(id=1) == "Tapped Mum" and ph.sent == ["input tap 540 100"]
    for kw in ({"id": 3}, {"x": 530, "y": 1230}):          # the send button, by id and by point
        with pytest.raises(P.PhoneError, match="tap_sensitive with id=3"):
            ph.tap(**kw)
    ph.look()
    with pytest.raises(P.PhoneError, match="not on the current screen"):
        ph.tap(id=1)                                       # id from an old screen
    assert len(ph.sent) == 1


def test_stale_screen_is_rechecked(ph, monkeypatch):
    ph._expire()
    assert ph.tap(id=1) == "Tapped Mum"                    # same element still there
    look = ph.look
    monkeypatch.setattr(ph, "look", lambda screenshot=False: look(xml=XML.replace("Mum", "Dad")))
    id = ph.screen.elements[0].id
    ph._expire()
    with pytest.raises(P.PhoneError, match="screen changed"):
        ph.tap(id=id)
    assert len(ph.sent) == 1


def test_tap_sensitive_checks_label(ph):
    with pytest.raises(P.PhoneError, match="labelled 'btnSend'"):
        ph.tap_sensitive(3, "Cancel")
    assert ph.tap_sensitive(ph.screen.elements[2].id, "btnSend") == "Tapped btnSend"


def test_typing(ph, monkeypatch):
    fld = [(3, False)]
    monkeypatch.setattr(ph, "_field", lambda: fld[0])
    ph.type_text("it's 5%s; rm", enter=True)
    assert ph.sent == ["input text 'it'\"'\"'s%s5%'", "input text 's;%srm'", "input keyevent 66"]
    fld[0] = (4, False)                                    # "send" action
    assert "Enter was not pressed" in ph.type_text("hi", enter=True)
    with pytest.raises(P.PhoneError, match="ASCII"):
        ph.type_text("héllo")
    fld[0] = (6, True)
    with pytest.raises(P.PhoneError, match="password"):
        ph.type_text("x")


def test_blocked_screen_shows_nothing(ph):
    ph.screen = P.Screen("com.starlingbank.android", [], (1, 1), time.monotonic(), blocked=True)
    assert "not shown" in ph.screen.text()
    with pytest.raises(P.PhoneError, match="blocked list"):
        ph.type_text("x")
    assert ph.press("home") == "Pressed home"


def test_server(monkeypatch):
    import phone_mcp
    from mcp import Client

    async def go():
        async with Client(phone_mcp.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            monkeypatch.setattr(P, "adb", lambda *a, **k: b"List of devices attached\n\n")
            return tools, await c.call_tool("look", {})
    tools, r = asyncio.run(go())
    assert set(tools) == {"look", "tap", "tap_sensitive", "type_text", "scroll", "press", "open_app", "wait_for",
                          "release"}
    assert tools["tap_sensitive"].meta == {"anthropic/requiresUserInteraction": True}
    assert r.is_error and "No phone is connected" in r.content[0].text


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
