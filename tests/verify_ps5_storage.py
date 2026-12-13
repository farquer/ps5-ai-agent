"""Run console-specific storage and SDK file-result adaptation on Linux/x86-64."""
import os
import platform
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FLAGS = [os.environ.get('HOST_CC','cc'),'-Wall','-Wextra','-Werror','-D_GNU_SOURCE','-D__PROSPERO__',
         '-Isrc','-I.deps/src/cJSON','-ffunction-sections','-Wl,--gc-sections']
FILES = ['openat','mkdirat','fstatat','unlinkat','renameat','faccessat']

STORAGE = r'''
#include <assert.h>
#include "agent.h"
#undef AGENT_DATA_DIR
#define AGENT_DATA_DIR getenv("FIXED_DIRECTORY")
#include "profile.c"
#include "policies.c"
void console_lock(void) {}
void console_unlock(void) {}
int console_valid_utf8(const unsigned char *p,size_t len) { return p && len; }
int main(int argc, char **argv) {
  assert(argc==2);
  cJSON *out = cJSON_CreateObject();
  if(!strcmp(argv[1],"fresh")) {
    assert(policy_request("get",NULL,out,0)==200 && YES(out,"allowAI") && !YES(out,"local"));
    provider_t p = {.profile="zhipu.json"};
    char path[1200], *key, *model;
    assert(!profile_path(&p,path,sizeof(path)));
    assert(!profile_store(path,"fixture",""));
    assert(!profile_read(path,&key,&model) && !strcmp(key,"fixture") && !*model);
    assert(!profile_store(path,key,"glm-fixture"));
    free(key); free(model);
    cJSON *in = cJSON_Parse(initial);
    cJSON_AddBoolToObject(in,"approved",1);
    cJSON_ReplaceItemInObject(in,"allowAI",cJSON_CreateFalse());
    assert(policy_request("set",in,out,0)==403);
    assert(policy_request("set",in,out,1)==200 && policy_ai_status()==403);
    cJSON_Delete(in);
  } else if(!strcmp(argv[1],"restart")) {
    char path[1200], *key, *model;
    provider_t p = {.profile="zhipu.json"};
    assert(!profile_path(&p,path,sizeof(path)));
    assert(!profile_read(path,&key,&model) && !strcmp(key,"fixture") && !strcmp(model,"glm-fixture"));
    free(key); free(model);
    assert(policy_ai_status()==403);
  } else {
    assert(policy_request("get",NULL,out,0)==503 && policy_ai_status()==503);
    assert(!strcmp(argv[1],STR(out,"stage")));
  }
  cJSON_Delete(out);
}
'''


def main():
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        src = tmp/'fixture.c'
        binary = tmp/'storage'
        src.write_text(STORAGE)
        subprocess.run([*FLAGS,src,'.deps/src/cJSON/cJSON.c','-lpthread','-lm','-o',binary],cwd=ROOT,check=True)
        data = tmp/'data/ps5-ai-agent'
        def run(mode):
            subprocess.run([binary,mode],env=dict(os.environ,FIXED_DIRECTORY=str(data)),check=True)
        run('fresh')
        run('restart')
        policy = data/'policy.json'
        assert policy.stat().st_mode & 0o777 == 0o600
        print('PASS console storage branch, fresh GLM save, persisted model and explicit policy denial on restart')
        policy.chmod(0o644)
        run('metadata')
        policy.chmod(0o600)
        policy.write_text('{')
        run('format')
        policy.unlink()
        policy.symlink_to(tmp/'missing')
        run('open')
        data.rename(tmp/'real')
        data.symlink_to(tmp/'real')
        run('directory')
        print('PASS unsafe or unreadable policy never becomes default, diagnostic stage identifies the cause')

        if platform.machine() != "x86_64":
            print("SKIP x86_64 adapter fixture on a different CPU")
            return
        # Emulate only SDK return conventions. The same numeric value can
        # mean a real descriptor or an error, depending on the carry flag.
        asm = tmp/'returns.S'
        asm.write_text(''.join(f'.globl {fn}\n{fn}:\n mov %edi,%eax\n bt $0,%esi\n ret\n' for fn in FILES)
                       + '.section .note.GNU-stack,"",@progbits\n')
        src.write_text('#include <assert.h>\n#include <errno.h>\n' +
                       ''.join(f'int {fn}(int,int);\n' for fn in FILES) + 'int main(void) {\n' +
                       ''.join(f'errno=0; assert({fn}(2,0)==2 && !errno); assert({fn}(2,1)==-1 && errno==2);\n'
                               f'assert({fn}(13,1)==-1 && errno==13); assert({fn}(0,0)==0);\n' for fn in FILES) + '}\n')
        subprocess.run([*FLAGS,src,asm,'src/ps5_file_errors.c',*['-Wl,--wrap='+fn for fn in FILES],
                        '-o',binary],cwd=ROOT,check=True)
        subprocess.run([binary],check=True)
        print('PASS six SDK file adapters distinguish successful descriptor 2 from missing file and denied access')


if __name__ == '__main__':
    main()
