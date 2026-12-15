"""WebKitGTK smoke tests for the native host and a private LAN viewport.

After make host, on Debian with python3-gi, gir1.2-webkit2-4.1, libxtst6,
xauth and xvfb, run in an isolated X display:
  xvfb-run -a -s '-screen 0 1920x1080x24' /usr/bin/python3 tests/verify_webkit.py

This uses WebKitGTK and X11 keyboard events, not the PS5 browser or controller.
"""
import ctypes
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

import gi
gi.require_version("WebKit2", "4.1")
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, WebKit2


ROOT = Path(__file__).resolve().parents[1]
HOST = Path(os.getenv("PS5_AI_TEST_HOST", ROOT / "dist/ps5-ai-agent-host"))
PORT = int(os.getenv("PS5_AI_TEST_PORT", "3010"))
LOCAL = f"http://127.0.0.1:{PORT}"
FILE = "本地化/简体中文.ini"
PAGES = ["assistant", "memory", "models", "skills", "updates", "diagnostics", "settings"]


def lan_url(proc):
    for _ in range(100):
        assert proc.poll() is None, "Host exited before startup"
        client = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
        try:
            client.request("GET", "/api/status")
            status = json.loads(client.getresponse().read())
            if status["lan"] == "ready":
                assert status["lanMode"] == "direct"
                ip = ipaddress.IPv4Address(urlsplit(status["lanUrl"]).hostname)
                assert any(ip in ipaddress.ip_network(block) for block in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
                assert status["lanUrl"] == f"http://{ip}:{PORT}"
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.bind((str(ip), 0))
                return status["lanUrl"]
        except ConnectionRefusedError:
            pass
        finally:
            client.close()
        time.sleep(.05)
    raise AssertionError("Direct LAN not ready")


def wait(test, description, timeout=10):
    deadline = time.monotonic() + timeout
    while not test():
        if time.monotonic() > deadline:
            raise AssertionError("Timed out waiting for " + description)
        GLib.MainContext.default().iteration(False)
        time.sleep(.002)


class Browser:
    def __init__(self, origin, width, height, language, dark, playstation_ua=False):
        self.errors = []
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", dark)
        context = WebKit2.WebContext.new_ephemeral()
        context.set_preferred_languages([language])
        context.get_website_data_manager().set_network_proxy_settings(WebKit2.NetworkProxyMode.NO_PROXY, None)
        self.view = WebKit2.WebView(web_context=context)
        self.view.get_settings().set_enable_html5_local_storage(False)
        if playstation_ua:
            # Exercise the UA-dependent layout on desktop WebKitGTK only.
            self.view.get_settings().set_user_agent("Mozilla/5.0 (PlayStation 5) AppleWebKit/605.1.15")
        script = """
          window.uiErrors = [];
          addEventListener('error', e => uiErrors.push(e.message));
          addEventListener('unhandledrejection', e => uiErrors.push(String(e.reason)));
        """
        self.view.get_user_content_manager().add_script(WebKit2.UserScript.new(
            script, WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START, None, None))
        self.view.connect("web-process-terminated", lambda _, why: self.errors.append(str(why)))
        self.view.connect("resource-load-started", lambda _, resource, req:
                          None if req.get_uri().startswith((origin + "/", "data:image/")) else self.errors.append(req.get_uri()))
        self.window = Gtk.Window()
        self.window.set_default_size(width, height)
        self.window.add(self.view)
        self.window.show_all()
        self.window.present()
        self.view.grab_focus()
        self.view.load_uri(origin + "/")
        wait(lambda: not self.view.is_loading(), "homepage")
        self.until("document.getElementById('consoleTools') && !document.getElementById('consoleTools').hidden")
        self.until("window.AgentPolicy && AgentPolicy.canRead('workspace','test.ini')")
        assert self.js("document.documentElement.classList.contains('ps5-browser')") == playstation_ua
        assert self.js("!document.querySelector('#browserImport:not([hidden])')")
        assert self.js("[innerWidth,innerHeight]") == [width,height]
        assert self.js("navigator.language").lower() == language.lower()
        assert self.js("matchMedia('(prefers-color-scheme: dark)').matches") == dark
        assert self.js("document.documentElement.dataset.mode") == ("dark" if dark else "light")
        assert self.js("document.documentElement.lang") == ("zh-CN" if language == "zh-CN" else "en")
        assert self.js("(() => {try {return !window.localStorage;} catch(e) {return true;}})()")
        assert self.js("Array.from(document.querySelectorAll('nav button'), b => b.dataset.page)") == PAGES

    def js(self, expression):
        result = []

        def done(view, response):
            try:
                result.append(json.loads(view.evaluate_javascript_finish(response).to_string()))
            except Exception as exc:
                result.append(exc)

        self.view.evaluate_javascript("JSON.stringify([" + expression + "])", -1, None, None, None, done)
        wait(lambda: result or self.errors, expression)
        assert not self.errors, self.errors
        if isinstance(result[0], Exception):
            raise result[0]
        return result[0][0]

    def until(self, expression):
        wait(lambda: self.js(expression), expression)

    def key(self, symbol, *others):
        # XTest sends real keyboard events to the focused WebKit widget in Xvfb.
        assert self.window.is_active() and self.view.has_focus()
        x = ctypes.CDLL("libX11.so.6")
        xt = ctypes.CDLL("libXtst.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        display = ctypes.c_void_p(x.XOpenDisplay(None))
        assert display
        try:
            codes = [x.XKeysymToKeycode(display, key) for key in (symbol, *others)]
            assert all(codes)
            for code in codes:
                assert xt.XTestFakeKeyEvent(display, code, 1, 0)
            for code in reversed(codes):
                assert xt.XTestFakeKeyEvent(display, code, 0, 0)
            x.XFlush(display)
        finally:
            x.XCloseDisplay(display)

    def enter(self, control):
        self.js(f"document.getElementById('{control}').focus()")
        self.until(f"document.activeElement.id === '{control}'")
        self.key(Gdk.KEY_Return)

    def navigate(self, keyboard, step=Gdk.KEY_Tab):
        if keyboard:
            self.js("document.querySelector('nav button').focus()")
        for index, page in enumerate(PAGES):
            selector = f"nav button[data-page={page}]"
            if keyboard:
                if index:
                    self.key(step)
                self.until(f"document.activeElement.matches('{selector}')")
                self.key(Gdk.KEY_Return)
            else:
                self.js(f"document.querySelector('{selector}').click()")
            self.until(f"document.querySelector('{selector}').getAttribute('aria-current')==='page'")
            self.until(f"document.getElementById('{page}').getBoundingClientRect().height > 0")
            assert self.js("document.documentElement.scrollWidth <= innerWidth"), page
            assert not self.js("uiErrors"), self.js("uiErrors")

    def close(self):
        errors = self.js("uiErrors")
        self.window.destroy()
        assert not errors and not self.errors, errors + self.errors


def desktop(filename):
    view = Browser(LOCAL, 1920, 1080, "zh-CN", True)
    view.navigate(keyboard=True)
    print("PASS WebKitGTK 1080p, zh-CN, dark system theme, storage disabled, Tab and Enter across seven pages")
    view.js("document.querySelector('nav button[data-page=settings]').click()")
    view.until("!document.getElementById('quickSave').disabled")
    view.js("document.getElementById('quickTest').focus()")
    view.key(Gdk.KEY_Control_L, Gdk.KEY_Shift_L, Gdk.KEY_space)
    view.until("document.activeElement.id==='chatMessage' && document.getElementById('memory').getAttribute('role')==='dialog'")
    view.until("!document.getElementById('chatFiles').disabled")
    view.enter("chatFiles")
    view.until("document.activeElement.matches('.chat-file-row')")
    view.key(Gdk.KEY_Escape)
    view.until("document.getElementById('fileTray').hidden && document.activeElement.id==='chatMessage'")
    assert view.js("!document.getElementById('quickShade').hidden")
    print("PASS WebKitGTK file picker in quick chat, Escape only dismisses the picker")
    view.key(Gdk.KEY_Escape)
    view.until("document.activeElement.id==='quickTest' && document.getElementById('quickShade').hidden")
    print("PASS WebKitGTK PS5 user agent, X11 shortcut, chat focus and Escape restore settings with storage disabled")
    for key, value, prop, target in (("lang","en","lang","en"), ("theme","light","dataset.mode","light"),
                                     ("lang","system","lang","zh-CN"), ("theme","system","dataset.mode","dark")):
        view.js(f"(() => {{const el=document.getElementById('{key}'); el.value='{value}'; el.dispatchEvent(new Event('change'));}})()")
        view.until(f"document.documentElement.{prop} === '{target}'")
    view.js("document.querySelector('nav button[data-page=assistant]').click()")
    # The initial scan disables refresh until both requests have finished.
    view.until("!document.getElementById('snapshot').hidden && !document.getElementById('refreshTools').disabled")
    def request(action, **body):
        conn=http.client.HTTPConnection("127.0.0.1",PORT,timeout=5)
        try:
            conn.request("POST","/api/console/agent/"+action,
                         json.dumps(dict(scope="workspace",path=FILE,policyRevision=0,**body)),
                         {"Content-Type":"application/json","Origin":LOCAL})
            response=conn.getresponse()
            assert response.status==200
            return json.loads(response.read())
        finally:
            conn.close()
    request("write",revision=request("read")["revision"],text="语言=中文\r\n",approved=True)
    view.js("document.querySelector('nav button[data-page=memory]').click()")
    view.until("!$('chatHistory').disabled")
    for approve in [False,True]:
        view.enter("chatHistory")
        view.until("document.activeElement.matches('.chat-file-row')")
        view.key(Gdk.KEY_Return)
        view.until("document.querySelector('.chat-file-version')!==null")
        view.js("document.querySelector('.chat-file-version').click()")
        view.until("$('chatFileRestore')!==null")
        view.enter("chatFileRestore")
        view.until("document.activeElement.id === 'chatDecline'")
        view.key(Gdk.KEY_Control_L,Gdk.KEY_Shift_L,Gdk.KEY_space)
        assert view.js("$('quickShade').hidden && document.activeElement.id==='chatDecline'")
        if approve:
            view.key(Gdk.KEY_Tab)
            view.until("document.activeElement.id === 'chatApprove'")
        view.key(Gdk.KEY_Return)
        view.until("$('chatApproval').hidden && !$('chatHistory').disabled")
        assert filename.read_bytes()==("语言=简体中文\r\n" if approve else "语言=中文\r\n").encode()
    view.enter("chatHistory")
    view.until("document.activeElement.matches('.chat-file-row')")
    view.enter("chatActivity")
    view.until("$('chatLog') && $('chatLog').textContent.includes('恢复')")
    view.key(Gdk.KEY_Escape)
    view.until("document.activeElement.id==='chatMessage'")
    view.close()
    print("PASS theme/language switches, Chinese filename, default rejection, verified CRLF update and restore")


def playstation_layout(filename):
    view = Browser(LOCAL, 1920, 1080, "zh-CN", True, playstation_ua=True)
    view.until("document.activeElement.matches('nav button[data-page=assistant]')")
    assert view.js("getComputedStyle(document.activeElement).outlineWidth === '3px'")
    view.navigate(keyboard=True, step=Gdk.KEY_Down)
    # Moving the focus alone must never open a page or trigger any action.
    for symbol, page in [(Gdk.KEY_Up, "diagnostics"), (Gdk.KEY_Left, "updates"), (Gdk.KEY_Right, "diagnostics")]:
        view.key(symbol)
        view.until(f"document.activeElement.matches('nav button[data-page={page}]')")
        assert view.js("!document.getElementById('settings').hidden")
    view.key(Gdk.KEY_Return)
    view.until("!document.getElementById('diagnostics').hidden && !document.getElementById('diagExport').disabled")
    view.enter("diagExport")
    view.until("document.activeElement.id === 'diagJSON' && document.activeElement.parentNode.open")
    print("PASS desktop WebKitGTK with synthetic PlayStation UA, X11 arrows and Enter across seven pages, in-page diagnostics")
    view.js("document.querySelector('nav button[data-page=memory]').click()")
    view.until("!document.getElementById('chatFiles').disabled")
    view.enter("chatFiles")
    view.until("document.activeElement.matches('.chat-file-row')")
    view.key(Gdk.KEY_Up)
    view.until("document.activeElement.id==='chatChanges'")
    view.key(Gdk.KEY_Up)
    view.until("document.activeElement.id==='chatFileSearch'")
    view.key(Gdk.KEY_Down)
    view.until("document.activeElement.id==='chatChanges'")
    view.key(Gdk.KEY_Down)
    view.until("document.activeElement.matches('.chat-file-row')")
    view.key(Gdk.KEY_Return)
    view.until("document.activeElement.id==='chatMessage' && !document.getElementById('chatAttachments').hidden")
    assert view.js("document.getElementById('chatAttachments').textContent.includes('简体中文.ini')")
    view.js("document.querySelector('#chatAttachments button').click()")
    view.until("document.getElementById('chatAttachments').hidden")
    print("PASS PS5 UA file picker arrow navigation, Enter to attach and remove a Chinese filename")
    view.js("document.querySelector('nav button[data-page=assistant]').click()")
    # The initial scan disables refresh until both requests have finished.
    view.until("!document.getElementById('snapshot').hidden && !document.getElementById('refreshTools').disabled")
    view.js("document.querySelector('nav button[data-page=memory]').click()")
    view.enter("chatFiles")
    view.until("document.activeElement.matches('.chat-file-row')")
    view.js("(()=>{const el=$('chatFileSearch'); el.value='语言=中文'; el.focus(); el.setSelectionRange(2,2)})()")
    view.key(Gdk.KEY_Left)
    view.until("document.activeElement.id==='chatFileSearch' && document.activeElement.selectionStart===1")
    view.key(Gdk.KEY_Escape)
    view.until("$('fileTray').hidden && document.activeElement.id==='chatMessage'")
    assert filename.read_bytes() == "语言=简体中文\r\n".encode()
    view.close()
    print("PASS synthetic PlayStation UA with X11 Left in a Chinese text field, Escape closes the picker without changing disk")


def phone(origin):
    view = Browser(origin, 390, 844, "en-US", False)
    view.navigate(keyboard=False)
    view.js("document.querySelector('nav button[data-page=memory]').click()")
    view.until("!document.getElementById('chatFiles').disabled")
    view.js("document.getElementById('chatMessage').value='Find config files'")
    view.enter("chatSend")
    view.until("document.activeElement.matches('.chat-file-row')")
    assert view.js("document.documentElement.scrollWidth <= innerWidth")
    view.enter("chatChanges")
    view.until("document.activeElement.matches('.chat-file-row')")
    view.key(Gdk.KEY_Return)
    view.until("document.querySelector('.chat-file-version')!==null")
    view.js("document.querySelector('.chat-file-version').click()")
    view.until("document.getElementById('chatFileRestore')!==null")
    assert view.js("document.documentElement.scrollWidth <= innerWidth")
    view.enter("fileTrayClose")
    print("PASS 390px WebKitGTK chat search and backup comparison on LAN without a model")
    view.js("document.querySelector('nav button[data-page=settings]').click()")
    view.until(f"document.getElementById('lanState').textContent === '{origin}'")
    view.close()
    print("PASS WebKitGTK 390x844, direct local RFC1918 HTTP, English and light system defaults, seven pages")


if __name__ == "__main__":
    print(f"WebKitGTK {WebKit2.get_major_version()}.{WebKit2.get_minor_version()}.{WebKit2.get_micro_version()}")
    with tempfile.TemporaryDirectory() as temp:
        data = Path(temp) / "data"
        filename = data / "workspace" / FILE
        filename.parent.mkdir(parents=True)
        filename.write_bytes("语言=简体中文\r\n".encode())
        proc = subprocess.Popen([HOST], env=dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data),
                                                PS5_AI_AGENT_TEST_MOUNTS=temp))
        try:
            origin = lan_url(proc)
            desktop(filename)
            phone(origin)
            playstation_layout(filename)
        finally:
            proc.terminate()
            proc.wait(timeout=5)
