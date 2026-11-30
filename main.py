"""SentinelDev CLI. All arguments are trusted operator configuration."""
import argparse, sys, uuid
from pathlib import Path
from dotenv import load_dotenv
from src.schemas import TaskContext, TaskType
from src.agent import OpenAIPlanner
from src.runtime import run_task
from src.policy import safe_path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--type',choices=[t.value for t in TaskType],required=True)
    p.add_argument('--repo',type=Path,required=True,help='Curated text-only fixture directory, not a live checkout')
    p.add_argument('--evidence',type=Path,required=True)
    p.add_argument('--task',required=True)
    p.add_argument('--write',action='append',default=[])
    p.add_argument('--old-text'); p.add_argument('--new-text')
    p.add_argument('--output',type=Path,default=None)
    p.add_argument('--max-steps',type=int,default=16)
    p.add_argument('--token-budget',type=int,default=120000)
    a = p.parse_args(); kind = TaskType(a.type)
    check = None
    if kind == TaskType.ISSUE_REPAIR:
        if len(a.write)!=1 or not a.old_text or not a.new_text or a.old_text==a.new_text: p.error('Issue repair requires one --write and distinct --old-text/--new-text')
        original = safe_path(a.repo.resolve(),a.write[0]).read_bytes().decode('utf-8')
        if original.count(a.old_text)!=1: p.error('Old text must occur exactly once')
        expected = original.replace(a.old_text,a.new_text,1)
        check = lambda root: (root/a.write[0]).read_bytes().decode('utf-8') == expected
    elif kind == TaskType.PR_REVIEW and a.write: p.error('PR review is read-only')
    elif kind == TaskType.CI_REPAIR and not a.write: p.error('CI repair requires --write')
    load_dotenv(Path(__file__).resolve().parent/'.env')
    with a.evidence.open('r',encoding='utf-8') as f: evidence=f.read(100001)
    context=TaskContext(task_type=kind,task=a.task,evidence=evidence,writable_paths=tuple(a.write))
    output=a.output or Path('traces')/uuid.uuid4().hex
    result=run_task(context,a.repo,output,OpenAIPlanner(),issue_check=check,max_steps=a.max_steps,token_budget=a.token_budget)
    print('Artifacts:',output)
    return 0 if result['ok'] else 130 if result['cancelled'] else 1

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as exc:
        print('Safe stop:',type(exc).__name__,file=sys.stderr); sys.exit(1)
