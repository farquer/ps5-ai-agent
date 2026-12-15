"""Exercise saved file versions, audit records and local policies across restarts."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PORT = 3010
HOST = "127.0.0.1"
ORIGIN = f"http://{HOST}:{PORT}"


@contextmanager
def running(data, mounts):
    proc = subprocess.Popen([ROOT/"dist/ps5-ai-agent-host"], env=dict(
        os.environ, PS5_AI_AGENT_DATA_DIR=str(data), PS5_AI_AGENT_TEST_MOUNTS=str(mounts)))
    try:
        for _ in range(100):
            assert proc.poll() is None
            conn = http.client.HTTPConnection(HOST, PORT, timeout=2)
            try:
                conn.request("GET","/api/status")
                if conn.getresponse().status == 200:
                    break
            except OSError:
                time.sleep(.05)
            finally:
                conn.close()
        else:
            raise RuntimeError("test service failed to start")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def post(op, fields=None, expect=200):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=12)
    try:
        conn.request("POST", "/api/console/"+op, json.dumps(fields or {}, ensure_ascii=False).encode(),
                     {"Origin": ORIGIN, "Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
        if expect is None:
            return response.status
        assert response.status == expect, (op, response.status, expect, body[:120])
        if expect == 200:
            return json.loads(body)
    finally:
        conn.close()


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def setup_policy(**overrides):
    settings = dict(approved=True,scope="all",directory="",allowAI=True,readOnly=False,access="once",
                    revision=post("policy/get")["revision"])
    return post("policy/set", settings | overrides)


def grant_once():
    policy = post("policy/get")
    assert not policy["writable"]
    assert post("policy/grant",dict(approved=True,revision=policy["revision"]))["writable"]


def change(target, text):
    rev = post("read",target)["revision"]
    return post("write",dict(target,text=text,revision=rev,approved=True))


def pick(target, offset):
    listing = post("versions",target)
    return dict(target,revision=listing["revision"],backupRevision=listing["versions"][offset]["revision"])


def disk_faults(tmp, data, request):
    """Compile an isolated file-service driver to fail the last rename or change the source during staging."""
    stub = tmp/"disk_error.c"
    stub.write_text(r"""
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static int inject(int src, const char *name, int dst, const char *target) {
  if(!strcmp(target,"recover.ini")) { errno=EIO; return -1; }
  return renameat(src,name,dst,target);
}
static const char *concurrent_path;
static int inject_sync(int fd) {
  static int syncs;
  if(concurrent_path && ++syncs == 2) {
    FILE *file=fopen(concurrent_path,"w");
    if(!file || fputs("external",file)<0 || fclose(file)) return -1;
  }
  return fsync(fd);
}
#define fsync inject_sync
#define renameat inject
#include "console.c"
void console_telemetry(cJSON *out) { (void)out; }
int main(int argc, char **argv) {
  if(argc==3) concurrent_path=argv[2];
  else if(argc!=2) return 1;
  cJSON *out=NULL, *in=agent_parse_object(argv[1],strlen(argv[1]));
  int result=console_request("write",in,argv[1],strlen(argv[1]),&out);
  cJSON_Delete(in);
  cJSON_Delete(out);
  return result==(concurrent_path ? 409 : 500) ? 0 : 1;
}
""")
    binary = tmp/"disk_error"
    subprocess.run([os.getenv("HOST_CC","cc"),"-D_GNU_SOURCE","-std=gnu11","-Isrc",
                    "-I.deps/src/cJSON","-I.deps/host/include",str(stub),"src/history.c",
                    "src/policies.c","src/profile.c",".deps/src/cJSON/cJSON.c",
                    "-L.deps/host/lib","-lmbedcrypto","-lpthread","-lm","-o",str(binary)],
                   cwd=ROOT,check=True)
    env = dict(os.environ,PS5_AI_AGENT_DATA_DIR=str(data))
    subprocess.run([binary,json.dumps(request)],check=True,env=env)
    before = {f.name:f.read_bytes() for f in (data/"history").glob("*.bak")}
    subprocess.run([binary,json.dumps(request),data/"workspace"/"recover.ini"],check=True,env=env)
    assert before == {f.name:f.read_bytes() for f in (data/"history").glob("*.bak")}


def exercise(tmp):
    data, mounts = tmp/"agent", tmp/"mounts"
    root = data/"workspace"
    folder = root/"demo"
    folder.mkdir(parents=True)
    (data/"lan").mkdir()
    (data/"lan/disabled").touch()
    file = folder/"配置.ini"
    unrelated = root/"outside.ini"
    file.write_bytes(b"0")
    unrelated.write_text("separate")
    target = dict(scope="workspace",path="demo/配置.ini")
    other = dict(scope="workspace",path="outside.ini")
    sequence = ["0","first","second","", "x"*1048576, "language=中文\r\n", "sensitive-value","now"]
    audit = data/"history"/"audit.json"
    archive = data/"history"/(sha("workspace:"+target["path"])+".bak")
    with running(data,mounts):
        assert not post("audit")["entries"]
        assert not post("versions",target)["versions"]
        for text in sequence[1:]:
            change(target,text)
        versions = post("versions",target)
        rows = versions["versions"]
        assert len(rows)==5 and versions["revision"]==sha("now")
        assert [r["revision"] for r in rows]==[sha(x) for x in sequence[-2:-7:-1]]
        assert [r["bytes"] for r in rows]==[len(x.encode()) for x in sequence[-2:-7:-1]]
        assert all(r["timestamp"]>0 and "text" not in r for r in rows)
        assert stat.S_IMODE(archive.parent.stat().st_mode)==0o700
        assert all(stat.S_IMODE(f.stat().st_mode)==0o600 for f in (archive,audit))
        assert archive.stat().st_size <= 4*1048576+512
        assert not any(p["path"].startswith("history/") for p in post("inventory")["files"])
        print("PASS five newest versions, byte lengths, private files and metadata-only listings")

        for offset, value in enumerate(sequence[-2:-7:-1]):
            item = post("version",pick(target,offset))
            assert item["text"] == value and item["revision"]==sha(value)
        selected = pick(target,1)
        post("restore",selected,403)
        post("version",dict(selected,revision="stale"),409)
        post("restore",dict(selected,approved=True,text="client override"),400)
        post("restore",dict(selected,approved=True,backupRevision=sha("first")),409)
        post("version",dict(other,revision=sha("separate"),backupRevision=selected["backupRevision"]),409)
        assert file.read_bytes()==b"now"
        print("PASS version preview at 1 MiB and zero bytes, stale source, pruned and cross-file restore rejection")

    with running(data,mounts):
        assert len(post("versions",target)["versions"])==5
        old = post("restore",dict(selected,approved=True))
        assert old["backup"]["text"]=="now" and file.read_bytes()=="language=中文\r\n".encode()
        post("restore",dict(selected,approved=True),409)
        assert len({r["revision"] for r in post("versions",target)["versions"]})==5
        assert post("restore",dict(pick(target,0),approved=True))["text"]=="now"
        assert file.read_bytes()==b"now"
        print("PASS selected-version restore after restart, immediate undo and stale approval rejection")

        before = archive.read_bytes()
        archive.write_bytes(before[:-2]+b"!\n")
        post("versions",target,503)
        post("restore",dict(selected,approved=True),503)
        post("write",dict(target,text="oops",revision=sha("now"),approved=True),503)
        assert file.read_bytes()==b"now"
        archive.unlink()
        archive.symlink_to(unrelated)
        post("versions",target,503)
        archive.unlink()
        archive.write_bytes(before)
        archive.chmod(0o644)
        post("versions",target,503)
        archive.chmod(0o600)
        assert post("versions",target)["versions"]
        print("PASS corrupt, linked and over-permissive archive rejected before mutation")

        grant = data/"console-files.txt"
        grant.write_text("demo/other.ini\n")
        grant.chmod(0o600)
        app = mounts/"data/homebrew/demo/other.ini"
        app.parent.mkdir(parents=True)
        app.write_text("original")
        ref = dict(scope="app",path="demo/other.ini")
        change(ref,"v2")
        change(ref,"v3")
        preview = pick(ref,1)
        assert post("version",preview)["text"]=="original"
        grant.write_text("")
        post("version",preview,404)
        post("restore",dict(preview,approved=True),404)
        assert app.read_text()=="v3"
        assert all(item["scope"]!="app" for item in post("audit")["entries"])
        print("PASS revoked app grants hide history and audit paths and block restores")

        fan = mounts/"mnt/usb0/fan_control.ini"
        fan.parent.mkdir(parents=True)
        fan.write_text("show_status=0")
        ref = dict(scope="fan",path="/mnt/usb0/fan_control.ini")
        change(ref,"show_status=1")
        change(ref,"show_status=1\ninterval=5")
        selected_fan = pick(ref,1)
        fan.unlink()
        post("restore",dict(selected_fan,approved=True),409)
        assert not fan.exists()
        print("PASS unplugging the active USB invalidates an older fan restore")

        change(other,"unrelated")
        setup_policy(scope="workspace",directory="demo",readOnly=True)
        assert [r["path"] for r in post("inventory")["files"]]==[target["path"]]
        assert all(item["path"]==target["path"] for item in post("audit")["entries"])
        assert post("read",target)["text"]=="now"
        assert post("versions",target)["versions"]
        post("sample",{"approved":True},404)
        for op in ("read","versions","version","write","restore"):
            post(op,other,403)
        post("restore",dict(pick(target,0),approved=True),403)
        post("write",dict(target,text="blocked",approved=True,revision=sha("now")),403)
        assert post("audit")["entries"][0]["result"]==403
        print("PASS scope, directory and read-only policy enforcement on inventory, versions, approvals and audit")

        other_dir = root/"other"
        other_dir.mkdir()
        for i in range(40):
            (folder/f"item-{i}.ini").touch()
            (other_dir/f"item-{i}.ini").touch()

        def toggle_scope():
            for directory in ["other","demo"]*8:
                setup_policy(scope="workspace",directory=directory,readOnly=True)

        with ThreadPoolExecutor(1) as workers:
            switching = workers.submit(toggle_scope)
            for _ in range(16):
                files = [entry["path"] for entry in post("inventory")["files"]]
                assert len(files) in (40,41) and len({path.split("/")[0] for path in files})==1
            switching.result(timeout=10)
        print("PASS switching local policies during inventory never mixes scopes")
        grant_once()
        post("sample",{"approved":True},404)
        post("restore",dict(pick(target,0),approved=True,revision="stale"),409)
        assert post("policy/get")["writable"]
        post("restore",dict(pick(target,0),approved=True))
        assert not post("policy/get")["writable"]
        grant_once()
        approved = dict(target,revision=post("read",target)["revision"],approved=True)
        with ThreadPoolExecutor(2) as workers:
            replies = list(workers.map(lambda value:post("write",dict(approved,text=value),None), ["A","B"]))
        assert sorted(replies)==[200,403]
        assert file.read_text() in ("A","B") and not post("policy/get")["writable"]
        setup_policy(readOnly=True)
        grant_once()
        post("sample",{"approved":True},404)
        assert post("policy/get")["writable"]
        post("write",dict(target,revision=post("read",target)["revision"],text="done",approved=True))
        assert not post("policy/get")["writable"]
        setup_policy()
        print("PASS single-use approval survives failed writes, applies once across concurrent clients, restore and ordinary edits")
        log = post("audit")["entries"]
        assert all(set(row)=={"operation","scope","path","timestamp","result"} for row in log)
        assert any(row["operation"]=="restore" and row["result"]==200 for row in log)
        post("read",dict(target,key="not-stored",instruction="private-prompt"))
        post("read",dict(target,path="invalid/nothing/token-data.ini"),404)
        assert all(secret not in audit.read_text() for secret in
                   ("sensitive-value","not-stored","private-prompt","token-data"))
        for _ in range(102):
            post("read",other)
        log = post("audit")["entries"]
        assert len(log)==100 and all(row["path"]==other["path"] for row in log)
        assert len(json.loads(audit.read_text()))==100 and audit.stat().st_size<=262144
        print("PASS bounded audit records omit content, untrusted paths, credentials and prompts")

    with running(data,mounts):
        assert len(post("audit")["entries"])==100
        recovery = dict(scope="workspace",path="recover.ini")
        recovered = root/"recover.ini"
        recovered.write_text("before")
        change(recovery,"live")
    # Simulate leftover files of unknown ownership. They must never be swept.
    leftovers = [base/".agent-0123456789abcdef" for base in (root,data/"backups",data/"history")]
    for f in leftovers:
        f.write_text("keep")
    disk_faults(tmp,data,dict(recovery,revision=sha("live"),text="failed",approved=True))
    with running(data,mounts):
        assert recovered.read_text()=="external"
        assert post("read",recovery)["backup"]["text"]=="live"
        old = pick(recovery,1)
        assert post("version",old)["text"]=="before"
        assert post("restore",dict(old,approved=True))["text"]=="before"
        assert all(f.read_text()=="keep" for f in leftovers)
        assert all(not item["path"].startswith(".agent-") for item in post("inventory")["files"])
        print("PASS failed final rename retains prior backup, stale edit preserves history and orphan files are ignored")
        audit.unlink()
        audit.symlink_to(unrelated)
        post("audit",expect=503)
        assert post("read",other)["auditUnavailable"]
        assert unrelated.read_text()=="unrelated"
        print("PASS persistent audit survives restart and cannot write through a symlink")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
