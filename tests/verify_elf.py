"""Run from the repository root. Requires Chromium, Playwright and OpenSSL."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
ELF = ROOT / "dist/ps5-ai-agent-linux-amd64.elf"
URL = "http://127.0.0.1:3010"
PROVIDERS = {"Claude": "api.anthropic.com", "DeepSeek": "api.deepseek.com",
             "OpenAI / Codex": "api.openai.com", "Grok": "api.x.ai",
             "豆包 / Ark": "ark.cn-beijing.volces.com", "OpenRouter": "openrouter.ai",
             "Qwen / DashScope": "dashscope.aliyuncs.com", "Kimi": "api.moonshot.ai",
             "Zhipu GLM": "open.bigmodel.cn"}
results = []
calls = []
KEY = "local-test-fixture"

def check(case, expected, actual):
    status = "通过" if expected == actual else "失败"
    results.append((case, str(expected), str(actual), status))

def api(path, payload=None, method="POST", **headers):
    conn = http.client.HTTPConnection("127.0.0.1", 3010, timeout=5)
    try:
        conn.request(method, path, json.dumps(payload or {}), {
            "Origin": URL, "Content-Type": "application/json", **headers})
        res = conn.getresponse()
        return res.status, res.read().decode()
    finally:
        conn.close()

class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

class Provider(QuietHandler):
    def respond(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b'{}')
        host = self.headers.get("Host")
        claude = host == PROVIDERS["Claude"]
        auth = self.headers.get("x-api-key" if claude else "Authorization")
        status = 200 if auth == (KEY if claude else "Bearer " + KEY) else 401
        calls.append((host, self.command, self.path, data))
        reason = data.get("model")
        if reason == "busy":
            status = 429
        reply = {"data": [{"id": "fixture-model"}]}
        if self.command == "POST":
            text = 'title=开始 {player}'
            if claude:
                reply = {"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]}
            else:
                reply = {"choices": [{"finish_reason": "length" if reason == "short" else "stop",
                                      "message": {"content": text}}]}
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())
    do_GET = do_POST = respond

class FixtureProxy(QuietHandler):
    def do_CONNECT(self):
        if self.path not in {host + ":443" for host in PROVIDERS.values()}:
            self.send_error(403)
            return
        self.send_response(200)
        self.end_headers()
        with self.server.tls.wrap_socket(self.connection, server_side=True) as tls:
            Provider(tls, self.client_address, self.server)

def exercise(tmp):
    pem, key = tmp / "fixture.pem", tmp / "fixture.key"
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                    "-subj","/CN=ELF test fixture","-addext","subjectAltName="+
                    ",".join("DNS:"+h for h in PROVIDERS.values()),"-keyout",key,"-out",pem],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    proxy = ThreadingHTTPServer(("127.0.0.1",0),FixtureProxy)
    proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    proxy.tls.load_cert_chain(pem,key)
    threading.Thread(target=proxy.serve_forever,daemon=True).start()
    env = dict(os.environ, HTTPS_PROXY="http://127.0.0.1:"+str(proxy.server_port),
               NO_PROXY="localhost,127.0.0.1", SSL_CERT_FILE=str(pem),
               PS5_AI_AGENT_DATA_DIR=str(tmp/"data"))
    def start():
        proc = subprocess.Popen([ELF],env=env)
        for _ in range(100):
            time.sleep(.025)
            if proc.poll() is not None:
                raise RuntimeError("ELF startup failed. Check port 3010.")
            try:
                if api("/",method="GET")[0]==200:
                    return proc
            except ConnectionError:
                pass
        proc.terminate()
        proc.wait()
        raise RuntimeError("ELF readiness timeout")
    proc = start()
    try:
        for file in ("index.html","app.js","style.css"):
            status,body = api("/" if file=="index.html" else "/"+file,method="GET")
            check("内嵌资源 "+file,(200,True),(status,body==(ROOT/"web"/file).read_text()))
        conn=http.client.HTTPConnection("127.0.0.1",3010)
        conn.request("GET","/index.html")
        redirect=conn.getresponse()
        check("index.html 规范地址跳转",(301,"./"),(redirect.status,redirect.getheader("Location")))
        conn.close()
        check("不存在的静态资源",404,api("/absent.txt",method="GET")[0])
        base={"provider":"DeepSeek","model":"fixture-model","instruction":"translate","content":"title=Start {player}"}
        for case,path,data,expected,opts in [
            ("错误请求方法","models",base,403,{"method":"GET"}),
            ("来源不匹配","models",base,403,{"Origin":"https://example.org"}),
            ("Host 不匹配","models",base,403,{"Host":"localhost:3010"}),
            ("非 JSON 请求","models",base,403,{"Content-Type":"text/plain"}),
            ("未知供应商","models",{"provider":"unknown"},400,{}),
            ("缺少密钥","models",base,400,{}),
            ("空白密钥","profile/save",dict(base,key=" "),400,{}),
            ("密钥超长","profile/save",dict(base,key="a"*8193),400,{}),
            ("模型名超长","profile/save",dict(base,key=KEY,model="a"*257),400,{}),
            ("缺少修改要求","edit",dict(base,key=KEY,instruction=""),400,{}),
            ("未知技能","edit",dict(base,key=KEY,skill="unknown"),400,{}),
            ("服务端文件超过 1 MiB","edit",dict(base,key=KEY,content="a"*(1048577)),400,{}),
        ]:
            check(case,expected,api("/api/"+path,data,**opts)[0])
        for name,host in PROVIDERS.items():
            data=dict(base,provider=name)
            status,body=api("/api/profile/save",dict(data,key=KEY))
            check(name+" 保存且返回脱敏状态",(200,{"configured":True,"model":"fixture-model"}),(status,json.loads(body)))
            status,body=api("/api/models",data)
            check(name+" 已存 Key 刷新目录",(200,["fixture-model"],host,"GET"),(status,json.loads(body),*calls[-1][:2]))
            status,body=api("/api/edit",data)
            check(name+" 经 HTTPS 获取草稿",(200,"title=开始 {player}",host,"POST"),(status,json.loads(body).get("text"),*calls[-1][:2]))
        for m,k,expected in [("busy",KEY,"Provider HTTP 429"),("short",KEY,"Incomplete model output"),("fixture-model","invalid","Provider HTTP 401")]:
            status,body=api("/api/edit",dict(base,model=m,key=k))
            check("供应商异常 "+expected,(502,expected),(status,body.strip()))
        for skill in ["ps5-app-localization","ps5-storage-inventory"]:
            status,_=api("/api/edit",dict(base,skill=skill,instruction=""))
            check("技能注入 "+skill,(200,True),(status,skill in str(calls[-1][3]["messages"][0])))
        directory=tmp/"data/providers"
        check("目录权限","0o700",oct(directory.stat().st_mode & 0o777))
        check("供应商配置权限",["0o600"]*len(PROVIDERS),[oct(f.stat().st_mode & 0o777) for f in directory.iterdir()])
        proc.terminate();proc.wait();proc=start()
        check("重启后读取已保存密钥",200,api("/api/models",base)[0])
        browser_checks()
        profile=directory/"deepseek.json"
        profile.chmod(0o644)
        check("拒读权限过宽的配置",500,api("/api/profile/status",base)[0])
        profile.chmod(0o600)
        profile.write_text("invalid json")
        check("损坏的配置报告错误",500,api("/api/profile/status",base)[0])
        check("重新保存可修复损坏配置",200,api("/api/profile/save",dict(base,key=KEY))[0])
        check("替换密钥后旧值不再用于请求",502,
              (api("/api/profile/save",dict(base,key="rotated")),api("/api/models",base))[1][0])
        for _ in range(2):
            check("删除配置" if _==0 else "重复删除",200,api("/api/profile/remove",base)[0])
        check("删除后调用模型目录",400,api("/api/models",base)[0])
    finally:
        proc.terminate();proc.wait()
        proxy.shutdown();proxy.server_close()

def browser_checks():
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"))
        page=b.new_page(locale="en-US")
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(URL)
        el=lambda id:page.locator("#"+id)
        nav=lambda text:page.get_by_role("button",name=text,exact=True).click()
        expect(el("device")).to_contain_text("Desktop Go")
        check("在线状态包含实际版本",True,(ROOT/"VERSION").read_text().strip() in el("device").inner_text())
        page.route("**/api/status",lambda r:r.abort())
        page.reload()
        expect(el("device")).to_have_text("Service offline")
        check("状态接口断开显示离线","Service offline",el("device").inner_text())
        page.unroute("**/api/status");page.reload()
        expect(el("device")).to_contain_text("Connected")
        nav("Models")
        el("provider").select_option("DeepSeek")
        el("key").fill(KEY)
        el("model").select_option("fixture-model")
        el("saveProfile").click()
        expect(el("key")).to_have_value("")
        check("网页保存并清空输入框","Key saved on server",el("profileStatus").inner_text())
        el("sync").click();expect(el("model")).to_be_visible()
        el("model").select_option("fixture-model")
        check("目录选择模型","fixture-model",el("model").input_value())
        nav("Assistant")
        def upload(data):
            el("file").set_input_files(dict(name="strings.txt",mimeType="text/plain",buffer=data))
        for label,data in [("非法 UTF-8",b'\xff'),("包含 NUL",b'x\0y'),("超过上限",b'x'*1048577)]:
            upload(data);expect(el("notice")).to_contain_text("UTF-8")
            check("文件导入 "+label,True,el("editor").is_hidden())
        upload(b'x'*1048576);expect(el("editor")).to_be_visible()
        check("正好 1 MiB",1048576,len(el("proposal").input_value()))
        upload(b'title=Start {player}');expect(el("proposal")).to_have_value("title=Start {player}")
        el("review").click()
        check("无修改时提示","No changes to review.",el("notice").inner_text())
        el("skill").select_option("ps5-app-localization")
        hits=len(calls)
        el("generate").click();expect(el("approval")).to_be_visible()
        check("网页→ELF→供应商→审批卡",(1,"title=Start {player}","title=开始 {player}"),
              (len(calls)-hits,el("before").inner_text(),el("after").inner_text()))
        el("deny").click();check("拒绝草稿",True,el("approval").is_hidden())
        el("review").click();el("proposal").fill("手动修改")
        check("编辑使旧审批失效",True,el("approval").is_hidden())
        el("review").click()
        with page.expect_download() as downloaded:el("allow").click()
        d=downloaded.value
        check("批准并核对副本",("edited-strings.txt","手动修改"),(d.suggested_filename,d.path().read_text()))
        nav("Updates")
        route="https://api.github.com/repos/farquer/ps5-ai-agent/releases/latest"
        for status,expected in [(200,"v-fixture"),(404,"No stable release found."),(500,"Update request failed.")]:
            page.route(route,lambda r:r.fulfill(status=status,json={"tag_name":"v-fixture"}))
            el("check").click();expect(el("updateNotice")).to_contain_text(expected)
            check("发行版模拟响应 "+str(status),True,expected in el("updateNotice").inner_text())
            page.unroute(route)
        nav("Settings");el("revoke").click();nav("Assistant")
        check("清除文件",True,el("editor").is_hidden())
        nav("Settings");el("lang").select_option("zh");el("theme").select_option("light");page.reload()
        check("刷新保留语言与主题",("zh-CN","light"),(page.locator("html").get_attribute("lang"),page.locator("html").get_attribute("data-mode")))
        check("浏览器未捕获异常",[],errors)
        b.close()

if __name__=="__main__":
    if not ELF.is_file():
        raise SystemExit("Build the Linux ELF first with make linux, or run make test-linux.")
    with tempfile.TemporaryDirectory() as work:
        exercise(Path(work))
    report=ELF.parent/"linux-test-results.md"
    with report.open("w") as f:
        f.write("# 现有 ELF 验证报告\n\nSHA-256：`"+hashlib.sha256(ELF.read_bytes()).hexdigest()+"`。启动本地构建的 Linux x86-64 ELF。配置写入隔离的临时目录。九家供应商由本地 HTTPS 测试服务响应，使用临时证书和测试密钥。GitHub 响应在浏览器中模拟。\n\n")
        f.write("| # | 场景 | 预期 | 实际 | 结果 |\n|---:|---|---|---|---|\n")
        for i,row in enumerate(results,1):f.write("| "+str(i)+" | "+" | ".join(row)+" |\n")
        f.write("\n未执行：真实账号鉴权和计费、真实模型输出质量、远端发行版发布、PS5 真机启动和文件访问。\n\n复现：在仓库根目录执行 `make test-linux`，需要 Python 3、Playwright、Chromium、OpenSSL 和空闲的 3010 端口。\n")
    failed=[r for r in results if r[-1]=="失败"]
    print(len(results),"cases;",len(failed),"failed",failed)
    raise SystemExit(bool(failed))
