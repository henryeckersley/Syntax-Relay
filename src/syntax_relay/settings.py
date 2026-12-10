"""Small validated preferences file; no audio, transcripts, or credentials."""
from __future__ import annotations
import json, os, tempfile
from dataclasses import dataclass, asdict
from pathlib import Path
from .speech import MODELS
from .hotkey import SHORTCUTS

@dataclass
class Settings:
    mode: str='python'
    model: str='small.en'
    vocabulary: str=''
    indent: int=4
    global_hotkey: bool=False
    auto_paste: bool=False
    copy_after: bool=False
    hotkey_behavior: str='hold'
    shortcut: str='ctrl-alt-space'
    mac_island_v2: bool=False
    insert_after: bool=False

    @classmethod
    def load(cls,path):
        try:
            if path.stat().st_size>16384: return cls()
            data=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(data,dict): return cls()
        except (OSError,ValueError): return cls()
        return cls(mode=data.get('mode') if data.get('mode') in ('python','python-strict','generic','text') else 'python',
                   model=data.get('model') if isinstance(data.get('model'),str) and data['model'] in MODELS else 'small.en',
                   vocabulary=data.get('vocabulary','')[:500] if isinstance(data.get('vocabulary'),str) else '',
                   indent=data.get('indent') if type(data.get('indent')) is int and 1<=data['indent']<=8 else 4,
                   global_hotkey=data.get('global_hotkey') is True, auto_paste=False,
                   copy_after=data.get('copy_after') is True,
                   hotkey_behavior=data.get('hotkey_behavior') if data.get('hotkey_behavior') in ('hold','toggle') else 'hold',
                   shortcut=data.get('shortcut') if data.get('shortcut') in SHORTCUTS else 'ctrl-alt-space',
                   mac_island_v2=data.get('mac_island_v2') is True,
                   insert_after=data.get('insert_after') is True)

    def save(self,path):
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.settings-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as stream: json.dump(asdict(self),stream,indent=2)
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)


def settings_path(): return Path.home()/'.syntax-relay'/'settings.json'
