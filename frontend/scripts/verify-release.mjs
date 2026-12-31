/** The local production release command and CI run the same current E2E suite. */
import {existsSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const frontend=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const deploy=process.argv.includes('--deploy');
const root=path.dirname(frontend);
const python=path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
const backendTests=['tests/backend/test_rulesets.py','tests/backend/test_action_restrictions.py','tests/engine/test_game_rules.py',
 'tests/engine/test_hong_kong.py','tests/backend/test_takeover.py','tests/backend/test_result_confirm.py'];
const backend=existsSync(python)
 ? [python,['-m','pytest','--no-cov',...backendTests],{},root]
 : ['uv',['run','--no-sync','python','-m','pytest','--no-cov',...backendTests],{},root];
const steps=[
 backend,
 ['npm',['run','lint']],
 ['npm',['run','typecheck']],
 ['npm',['run','build'],{NEXT_DIST_DIR:'.next-prod'}],
 ['npm',['run','e2e','--','--workers=1'],{NODE_PATH:path.join(frontend,'node_modules')}],
];
for(const [command,args,env,cwd] of steps){
 const result=spawnSync(command,args,{cwd:cwd??frontend,stdio:'inherit',env:{...process.env,...env}});
 if(result.error){console.error(result.error.message);process.exit(1);}
 if(result.status!==0)process.exit(result.status??1);
}
if(deploy){
 const result=spawnSync('vercel',['deploy','--prod','--yes'],{cwd:frontend,stdio:'inherit'});
 if(result.error){console.error(result.error.message);process.exit(1);}
 process.exit(result.status??1);
}
