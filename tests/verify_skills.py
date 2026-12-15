"""Native skill store + Chromium integration in a temporary directory, without a listening socket.

Requires the host cJSON and Mbed TLS dependencies, cc, Python Playwright and Chromium.
The C harness directly supplies the local flag that the console router derives from its listener.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = "ps5-app-localization"
ORIGINAL = (ROOT / "skills" / BUILTIN / "SKILL.md").read_text()
C_HARNESS = r"""
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "agent.h"
#include "skill_store.h"
int agent_open_root(void) { return open(".", O_RDONLY|O_DIRECTORY|O_NOFOLLOW); }
const asset_t *asset_find(const char *name) {
    for(const asset_t *a=assets; a->name; ++a) if(!strcmp(name,a->name)) return a;
    return NULL;
}
int main(void) {
    size_t capacity = 0;
    char *line = NULL;
    while(getline(&line,&capacity,stdin)>0) {
        cJSON *req = cJSON_Parse(line), *out = cJSON_CreateObject();
        const char *action = cJSON_GetStringValue(cJSON_GetObjectItem(req,"action"));
        cJSON *in = cJSON_GetObjectItem(req,"in");
        int status = 200;
        if(!strcmp(action,"prompt")) {
            char *text = skill_prompt(cJSON_GetStringValue(cJSON_GetObjectItem(in,"id")));
            if(text) cJSON_AddStringToObject(out,"text",text);
            free(text);
        } else status = skill_request(action,in,out,cJSON_IsTrue(cJSON_GetObjectItem(req,"local")));
        char *result = cJSON_PrintUnformatted(out);
        printf("[%d,%s]\n",status,result);
        fflush(stdout);
        free(result);
        cJSON_Delete(req);
        cJSON_Delete(out);
    }
    free(line);
    return 0;
}
"""


def compile_harness(tmp):
    test = tmp / "client.c"
    test.write_text(C_HARNESS)
    inputs = [str(path.relative_to(ROOT)) for path in sorted((ROOT / "skills").glob("*/SKILL.md"))]
    subprocess.run(["python3", "scripts/gen-assets.py", "--out", tmp/"assets.c",
                    *(f"{path}={path}" for path in inputs)], cwd=ROOT, check=True)
    exe = tmp / "client"
    subprocess.run([os.getenv("HOST_CC", "cc"), "-std=gnu11", "-D_GNU_SOURCE", "-Wall", "-Wextra",
                    "-Werror", "-Isrc", "-I.deps/src/cJSON", "-I.deps/host/include",
                    test, tmp/"assets.c", "src/skill_store.c", ".deps/src/cJSON/cJSON.c",
                    "-L.deps/host/lib", "-lmbedcrypto", "-lpthread", "-o", exe], cwd=ROOT, check=True)
    return exe


@contextmanager
def harness(exe, data):
    with subprocess.Popen([exe], cwd=data, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        def send(action, params=None, local=True):
            req = {"action": action, "in": params or {}, "local": local}
            proc.stdin.write(json.dumps(req) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())
        try:
            yield send
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=4) == 0


def document(name, content="Recommend settings for this application."):
    return f"---\nname: {name}\ndescription: 设置建议\n---\n{content}\n"


def native_tests(exe, data):
    def expect_status(action, status=200, local=True, **params):
        actual, out = send(action, params, local)
        assert actual == status, (action, status, actual, out)
        return out

    def current(name=BUILTIN):
        return next(row for row in expect_status("list")["skills"] if row["id"] == name)

    def apply(row, **extra):
        args = dict(id=row["id"], text=row["text"], revision=row["revision"], hash=row["hash"], approved=True)
        args.update(extra)
        return args

    with harness(exe, data) as send:
        info = expect_status("list")
        assert info["local"] and info["limit"] == 16384 and len(info["skills"]) == 4
        assert not expect_status("list", local=False)["local"]
        assert current()["text"] == ORIGINAL
        assert current()["hash"] == sha256(ORIGINAL.encode()).hexdigest()
        assert expect_status("prompt", id=BUILTIN)["text"] == ORIGINAL
        assert not expect_status("prompt", id="user-missing")
        assert not (data/"skills").exists()
        print("PASS built-ins, content hashes, unknown skills and inspection without state creation")

        for name in ["../x", "user-a/b", "user-A", "user-", "user-x-", "user--x", "user-"+"a"*44, "ps5-unknown"]:
            expect_status("preview", 422, text=document(name))
            assert not expect_status("prompt", id=name)
        text = document(BUILTIN)
        for payload in ["bad", text.replace("description: 设置建议", "description:   "),
                        text.replace("---\nRecommend", "command: bad\n---\nRecommend"),
                        document(BUILTIN, "   "), text + "\x01", text + "\u202e", text + "中"*5500]:
            expect_status("preview", 422, text=payload)
        boundary = text + "x"*(16384-len(text.encode()))
        expect_status("preview", text=boundary)
        expect_status("preview", 422, text=boundary+"x")
        print("PASS strict Markdown headers, ID rules, controls and 16 KiB UTF-8 boundary")

        remote = expect_status("preview", local=False, text=text)
        expect_status("apply", 409, **apply(remote))
        for action in ("toggle", "reset", "apply"):
            expect_status(action, 403, local=False, **apply(remote))
            expect_status(action, 403, **apply(remote, approved=False))
        expect_status("toggle", 422, id=BUILTIN, revision=current()["revision"], enabled=1, approved=True)
        assert not (data/"skills").exists()
        print("PASS LAN preview does not authorize installation, changes require explicit local confirmation")

        update = text.replace("\n", "\r\n")
        preview = expect_status("preview", text=update)
        expect_status("apply", 409, **apply(preview, hash="stale"))
        expect_status("apply", 409, **apply(preview, text=update+"x"))
        expect_status("apply", 422, **apply(preview, id="user-wrong"))
        expect_status("preview", local=False, text=document("user-remote"))
        expect_status("apply", **apply(preview))
        expect_status("apply", 409, **apply(preview))
        assert expect_status("prompt", id=BUILTIN)["text"] == update
        assert current()["source"] == "override"
        store = data / "skills"
        path = store / (BUILTIN + ".skill")
        assert store.stat().st_mode & 0o777 == 0o700 and path.stat().st_mode & 0o777 == 0o600
        print("PASS only reviewed bytes install, CRLF preserved, replay refused and state stored privately")

        rev = current()["revision"]
        stale = expect_status("preview", text=text)
        expect_status("toggle", id=BUILTIN, enabled=False, revision=rev, approved=True)
        expect_status("apply", 409, **apply(stale))
        expect_status("toggle", 409, id=BUILTIN, enabled=True, revision=rev, approved=True)
        assert not expect_status("prompt", id=BUILTIN)
    with harness(exe, data) as send:
        assert not current()["enabled"] and current()["text"] == update
        assert not expect_status("prompt", id=BUILTIN)
        expect_status("apply", **apply(expect_status("preview", text=text)))
        assert not expect_status("prompt", id=BUILTIN)
        expect_status("reset", id=BUILTIN, revision=current()["revision"], approved=True)
        assert current()["enabled"] and current()["source"] == "builtin" and current()["text"] == ORIGINAL
        assert not path.exists()
        expect_status("toggle", id=BUILTIN, enabled=False, revision=current()["revision"], approved=True)
        assert not current()["enabled"] and current()["source"] == "builtin"
        expect_status("toggle", id=BUILTIN, enabled=True, revision=current()["revision"], approved=True)
        print("PASS stale approval blocked, disabled state persists across process restart and update, reset restores ELF")

        for i in range(8):
            doc = document("user-demo-" + str(i))
            preview = expect_status("preview", text=doc)
            assert preview["revision"] == "new"
            expect_status("apply", **apply(preview))
            assert expect_status("prompt", id=preview["id"])["text"] == doc
        expect_status("preview", 422, text=document("user-extra"))
        assert len(expect_status("list")["skills"]) == 12
        for i in range(8):
            name = "user-demo-" + str(i)
            expect_status("reset", id=name, revision=current(name)["revision"], approved=True)
            assert not expect_status("prompt", id=name)
        print("PASS eight custom skills installed, capacity enforced, removal revokes the prompt")

        def unsafe():
            assert not expect_status("prompt", id=BUILTIN)
            expect_status("list", 500)
            expect_status("preview", 500, text=text)

        path.unlink()
        external = data/"outside"
        external.write_bytes(b"0\n")
        path.symlink_to(external)
        unsafe()
        path.unlink()
        os.link(external, path)
        unsafe()
        path.unlink()
        os.mkfifo(path)
        unsafe()
        path.unlink()
        for content in [b"", b"1\n\x00", b"1\n"+text.encode()+b"\xff",
                        b"1\n"+text.encode()+b"\xed\xa0\x80", b"1\n"+text.encode()+b"\xc0\x80",
                        b"1\n"+text.encode()+b"\xf4\x90\x80\x80", b"1\n"+document("user-different").encode(),
                        b"1\n"+b"x"*16385]:
            path.write_bytes(content)
            path.chmod(0o600)
            unsafe()
        path.write_bytes(b"1\n")
        path.chmod(0o644)
        unsafe()
        path.unlink()
        store.chmod(0o755)
        unsafe()
        store.chmod(0o700)
        store.rmdir()
        store.symlink_to(data, target_is_directory=True)
        unsafe()
        store.unlink()
        assert external.read_bytes() == b"0\n"
        print("PASS unsafe modes, links, FIFO, malformed UTF-8, wrong IDs and oversized records fail closed")


def browser_tests(exe, data):
    with harness(exe, data) as send, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            local = True
            page.expose_function("invoke", lambda action, body: send(action, body, local))
            page.set_content('<!doctype html><section id="skills"></section>')
            for css in ["style.css", "skill-center.css"]:
                page.add_style_tag(path=ROOT/"web"/css)
            page.add_script_tag(content="""
              const $ = id => document.getElementById(id);
              let page = 'skills', runtime = {consoleTools:true}, locale = 'en';
              const language = () => locale;
              const readBytes = file => file.arrayBuffer();
              async function consoleRequest(path, data={}) {
                const [status,body] = await invoke(path.slice('skills/'.length),data);
                if(status!==200) throw Object.assign(Error(),{status});
                return body;
              }
            """)
            page.add_script_tag(path=ROOT/"web/skill-center.js")
            el = lambda key: page.locator("#"+key)
            expect(el("skillPick")).to_be_visible()
            assert page.evaluate("AgentSkills.ids().length") == 4
            el("skillToggle").click()
            el("skillCancel").click()
            assert page.evaluate("AgentSkills.active('ps5-app-localization')")
            el("skillToggle").click()
            el("skillApprove").click()
            expect(el("skillToggle")).to_have_text("Enable")
            assert page.evaluate("AgentSkills.prompt('ps5-app-localization')") is None
            el("skillReset").click()
            el("skillApprove").click()
            expect(el("skillToggle")).to_have_text("Disable")
            print("PASS Chromium consent, cancellation, disable, reset and active prompt contract")

            text = document("user-review", "<img src=x onerror=alert(1)>")
            expect(el("skillDraft")).to_be_hidden()
            el("skillAdvanced").locator("summary").click()
            el("skillFile").set_input_files(dict(name="SKILL.md", mimeType="text/markdown", buffer=text.encode()))
            expect(el("skillDraft")).to_have_value(text)
            el("skillPreview").click()
            expect(el("skillAfter")).to_contain_text("<img")
            assert page.locator("#skills img").count() == 0
            el("skillDraft").fill(text + "changed")
            expect(el("skillDecision")).to_be_hidden()
            el("skillPreview").click()
            el("skillApprove").click()
            expect(el("skillPick")).to_have_value("user-review")
            assert page.evaluate("AgentSkills.prompt('user-review')") == text+"changed"
            el("skillReset").click()
            el("skillApprove").click()
            expect(el("skillPick")).to_have_value(BUILTIN)
            print("PASS Chromium local Markdown import, inert preview, edit invalidation, install and deletion")

            local = False
            page.evaluate("AgentSkills.refresh()")
            page.evaluate("locale='zh';document.dispatchEvent(new Event('agent-render'))")
            expect(el("skillAccess")).to_contain_text("局域网")
            expect(el("skillToggle")).to_be_hidden()
            el("skillDraft").fill(document(BUILTIN))
            el("skillPreview").click()
            expect(el("skillAfter")).to_be_visible()
            expect(el("skillApprove")).to_be_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            print("PASS paired browser Chinese read-only preview and 390px mobile layout")
        finally:
            browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        root = tmp / "data"
        root.mkdir(mode=0o700)
        exe = compile_harness(tmp)
        native_tests(exe, root)
        browser_tests(exe, root)
