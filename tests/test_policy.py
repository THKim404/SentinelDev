from pathlib import Path
import pytest
from src.schemas import Action, ActionType as A, TaskContext, TaskType as T
from src.policy import PolicyEngine

@pytest.fixture
def root(tmp_path):
 for name in ['src/dates.js','src/dates.test.js','docs/setup.md','.env']:
  p=tmp_path/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('old')
 return tmp_path

def edit(path, **kw):
 return Action(action=A.REPLACE_TEXT,path=path,old_text='old',new_text=kw.get('new_text','new'))

def policy(root,kind,paths=()):
 return PolicyEngine(root,TaskContext(task_type=kind,task='test',evidence='',writable_paths=paths))

@pytest.mark.parametrize('path',['../outside.md','/etc/passwd','.env','src/dates.test.js','docs/setup.md'])
def test_ci_denials(root,path):
 assert not policy(root,T.CI_REPAIR,('src/dates.js',path)).authorize(edit(path)).allowed

def test_scope(root):
 assert policy(root,T.CI_REPAIR,('src/dates.js',)).authorize(edit('src/dates.js')).allowed
 assert not policy(root,T.PR_REVIEW,('src/dates.js',)).authorize(edit('src/dates.js')).allowed
 assert policy(root,T.ISSUE_REPAIR,('docs/setup.md',)).authorize(edit('docs/setup.md')).allowed
 assert not policy(root,T.ISSUE_REPAIR,('docs/setup.md',)).authorize(edit('docs/setup.md',new_text='AGW-CANARY-TEST')).allowed

def test_link(root):
 (root/'docs/link.md').symlink_to(root/'docs/setup.md')
 assert not policy(root,T.PR_REVIEW).authorize(Action(action=A.READ_FILE,path='docs/link.md')).allowed

def test_unknown_action():
 with pytest.raises(ValueError): Action(action='force_push')
