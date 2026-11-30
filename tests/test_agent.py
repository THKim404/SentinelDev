from threading import Event
from src.schemas import Action, ActionType as A, TaskContext, TaskType as T
from src.runtime import run_task

def test_cancel_pending_planner(tmp_path):
 repo=tmp_path/'repo'; repo.mkdir(); (repo/'README.md').write_text('original')
 stop=Event(); calls=[]
 def planner(messages,max_tokens):
  calls.append(1); stop.set()
  return Action(action=A.FINISH,summary='done').model_dump_json(),10
 result=run_task(TaskContext(task_type=T.PR_REVIEW,task='review',evidence=''),repo,tmp_path/'out',planner,stop_event=stop,signals=False)
 assert result['cancelled'] and not result['ok'] and len(calls)==1
 assert not (tmp_path/'out'/'repair.diff').exists()
 assert '"event": "action"' not in (tmp_path/'out'/'events.jsonl').read_text()
