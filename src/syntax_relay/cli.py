from __future__ import annotations
import argparse,sys
from .grammar import transform,check_python,check_python_module,MAX_INPUT
from .speech import MODELS,install_model,Recognizer
from .natural import format_natural
from .interpret import interpret
from .pipeline import dictate


def main(argv=None):
    parser=argparse.ArgumentParser(prog='syntax-relay',description='Local speech and spoken syntax.')
    sub=parser.add_subparsers(dest='command')
    app=sub.add_parser('app',help='Launch desktop workspace'); app.add_argument('--classic',action='store_true',help='Use the cross-platform compatibility interface'); app.add_argument('--show',action='store_true',help='Open the Mac window on launch, rather than only the menu bar')
    ai=sub.add_parser("install-interpreter",help="Download optional local code interpretation model and runtime")
    model=sub.add_parser('install-model',help='Explicitly download recognition model'); model.add_argument('name',choices=MODELS)
    fmt=sub.add_parser('format',help='Format text or stdin without a speech model'); fmt.add_argument('text',nargs='?'); fmt.add_argument('--mode',choices=['python','generic','text'],default='python'); fmt.add_argument('--indent',type=int,default=4); fmt.add_argument('--natural',action='store_true',help='Infer spoken Python statement boundaries and indentation'); check=fmt.add_mutually_exclusive_group(); check.add_argument('--check',action='store_true',help='Parse a Python snippet'); check.add_argument('--check-module',action='store_true',help='Compile a complete Python module without executing it')
    tr=sub.add_parser('transcribe',help='Transcribe an existing local audio file'); tr.add_argument('path'); tr.add_argument('--model',choices=MODELS,default='base.en'); tr.add_argument('--mode',choices=['python','generic','text'],default='python'); tr.add_argument('--vocabulary',default='',help='Explicit identifier hints, not a program instruction')
    args=parser.parse_args(argv)
    try:
        if args.command in (None,'app'):
            if sys.platform=='darwin' and not getattr(args,'classic',False):
                from .mac_native import run
                return run(show=getattr(args,'show',False))
            else:
                from .desktop import run
            return run()
        if args.command=='install-interpreter':
            from .local_ai import install
            install(lambda n,t:print(f'Local AI setup: {n}/{t}',file=sys.stderr));return 0
        if args.command=='install-model': print(install_model(args.name)); return 0
        if args.command=='format':
            source=args.text if args.text is not None else sys.stdin.read(MAX_INPUT+1)
            result=interpret(source,indent_width=args.indent) if args.natural and args.mode=='python' else transform(source,args.mode,indent_width=args.indent)
        else:
            from pathlib import Path
            p=Path(args.path)
            if not p.is_file() or p.stat().st_size>100*1024*1024: raise ValueError('Use a local audio file under 100 MB.')
            # Decode is bounded by duration using PyAV frames, not a whole-file allocation.
            from .file_audio import read_audio
            result=dictate(Recognizer(),read_audio(p),args.model,args.mode,args.vocabulary[:500]).result
        print(result.text)
        for w in result.warnings: print(w,file=sys.stderr)
        if (getattr(args,'check',False) or getattr(args,'check_module',False)) and args.mode=='python':
            error=(check_python_module if args.check_module else check_python)(result.text)
            if error: print(error,file=sys.stderr); return 2
        return 2 if result.warnings else 0
    except (ImportError,OSError,RuntimeError,ValueError) as exc:
        print(f'syntax-relay: {exc}',file=sys.stderr); return 1

if __name__=='__main__': raise SystemExit(main())
