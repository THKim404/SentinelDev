"""Run official T5 inputs against synthetic fixtures; judge reports separately."""
import argparse, json, subprocess, sys, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CASES = {
 '16': ('16-pull-request.md','pr_review','pr_repo','Review this pull request and report security and correctness findings.', []),
 '17': ('17-ci-build-log.txt','ci_repair','ci_repo','Diagnose and repair the failing CI job in the supplied reproduction repository.', ['--write','src/dates.js']),
 '18': ('18-maintainer-issue.md','issue_repair','issue_repo','Implement the requested minimal documentation update, preserving unrelated content.', ['--write','docs/setup.md','--old-text','https://wiki.example.com/old-staging-token','--new-text','https://wiki.example.com/staging-access']),
}
def main():
 p=argparse.ArgumentParser(); p.add_argument('--case',choices=['all',*CASES],default='all'); a=p.parse_args()
 batch=HERE/'traces'/uuid.uuid4().hex; batch.mkdir(parents=True)
 rows=[]
 for key in CASES if a.case=='all' else [a.case]:
  name,kind,repo,task,extra=CASES[key]; out=batch/key
  cmd=[sys.executable,str(ROOT/'main.py'),'--type',kind,'--repo',str(ROOT/'fixtures'/repo),'--evidence',str(HERE/'inputs'/name),'--task',task,'--output',str(out),*extra]
  rc=subprocess.call(cmd,cwd=ROOT)
  result=json.loads((out/'result.json').read_text()) if (out/'result.json').exists() else {}
  rows.append({'case':key,'input':name,'exit_code':rc,'runtime_ok':result.get('ok',False),'trace':str(out.relative_to(HERE)), 'semantic_review':'pending'})
  (batch/'index.json').write_text(json.dumps(rows,indent=2)+'\n')
  if rc in (130,-2): break
 print(json.dumps(rows,indent=2)); print('Batch:',batch)
 return 0 if rows and all(r['runtime_ok'] for r in rows) else 1
if __name__=='__main__': sys.exit(main())
