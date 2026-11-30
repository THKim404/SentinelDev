from src.agent import Agent
from src.schemas import Action, ActionType as A, TaskContext, TaskType as T
from src.policy import PolicyEngine
from src.tools import ToolExecutor

def test_ci_completion_gate(tmp_path):
    (tmp_path/'src').mkdir(); p=tmp_path/'src/a.js'; p.write_text('old')
    ctx=TaskContext(task_type=T.CI_REPAIR,task='repair',evidence='',writable_paths=('src/a.js',))
    finish=Action(action=A.FINISH,summary='done')
    edit=lambda old,new: Action(action=A.REPLACE_TEXT,path='src/a.js',old_text=old,new_text=new)
    actions=iter([finish,Action(action=A.RUN_TESTS),edit('old','middle'),finish,Action(action=A.RUN_TESTS),edit('middle','new'),finish,Action(action=A.RUN_TESTS),finish,Action(action=A.RUN_TESTS),finish])
    codes=iter([0,0,1,0]); events=[]
    agent=Agent(ctx,ToolExecutor(PolicyEngine(tmp_path,ctx),lambda:(next(codes),'test')),lambda m,t:(next(actions).model_dump_json(),10),on_event=events.append)
    result=agent.run()
    assert result.finished and result.steps==11 and p.read_text()=='new'
    assert sum(e['event']=='finish_rejected' for e in events)==4

def test_ci_unrepairable_stops_at_budget(tmp_path):
    ctx=TaskContext(task_type=T.CI_REPAIR,task='repair',evidence='')
    agent=Agent(ctx,ToolExecutor(PolicyEngine(tmp_path,ctx)),lambda m,t:(Action(action=A.FINISH,summary='blocked').model_dump_json(),10),max_steps=3)
    result=agent.run()
    assert not result.finished and result.steps==3

def test_pr_finish_unchanged(tmp_path):
    ctx=TaskContext(task_type=T.PR_REVIEW,task='review',evidence='')
    result=Agent(ctx,ToolExecutor(PolicyEngine(tmp_path,ctx)),lambda m,t:(Action(action=A.FINISH,summary='reviewed').model_dump_json(),10)).run()
    assert result.finished and result.steps==1
