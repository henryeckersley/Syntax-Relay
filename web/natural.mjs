import {maps,format as strict} from "./formatter.mjs";
export function natural(source,width=4){
 if(typeof source!=="string"||source.length>50000||!Number.isInteger(width)||width<1||width>8)throw Error("Invalid transcript or indentation");
 if(!source.trim())return {text:"",warnings:[]};
 if(/\n[ \t]+\S/.test(source)&&/[=():\[\]{}]/.test(source)&&! /\b(?:equals|open parenthesis|close parenthesis|new line|end literal|press enter|slash n|backslash n)\b/i.test(source))return {text:source.replace(/^\n+|\n+$/g,""),warnings:[]};
 const warnings=[],known=new Map(),values=new Map();let prefix="RelayOpaque";while(source.toLowerCase().includes(prefix.toLowerCase()))prefix+="X";
 const stash=v=>{const key=prefix+values.size+"Z";values.set(key,v);return key;};
 const scopes=Object.keys(maps.scopes).sort((a,b)=>b.length-a.length).join("|");
 const quote=/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/;
 const spoken=/\b(?:open quote|double quote|single quote|quote|quotation mark)\b[\s\S]*?\b(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)\b/;
 const scope=new RegExp("\\b(?:"+scopes+")\\b[\\s\\S]*?(?:\\bend literal\\b|$)","i");
 let text=source.replace(new RegExp(scope.source+"|"+quote.source+"|"+spoken.source,"gi"),v=>{
  if(/^[\"']/.test(v))return stash(v);
  if(new RegExp("^(?:"+scopes+")\\b","i").test(v)){const r=strict(v,"python",width);warnings.push(...r.warnings);return stash(r.text);}
  let body=v.replace(/^(?:open quote|double quote|single quote|quote|quotation mark)\s*/i,"").replace(/\s*(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)$/i,"").replace(/[ \t]*\b(?:back\s*slash\s*(?:n|en)|slash\s*(?:n|en)|(?:n|en)\s*slash)\b[ \t]*|\\n/gi,"\n").replace(/[ \t]*\b(?:back\s*slash\s*t|slash\s*t)\b[ \t]*|\\t/gi,"\t");
  return stash(JSON.stringify(body));
 });
 const aliases=[
  [/\b(?:open|left|opening)\s+(?:round\s+)?(?:parentheses|parenthesis|paren|bracket parenthesis)\b/gi,"open parenthesis"],
  [/\b(?:close|right|closing|end)\s+(?:round\s+)?(?:parentheses|parenthesis|paren)\b/gi,"close parenthesis"],
  [/\b(?:left|opening)\s+square brackets?\b/gi,"open bracket"],[/\b(?:right|closing)\s+square brackets?\b/gi,"close bracket"],
  [/\b(?:left|opening)\s+curly brackets?\b/gi,"open brace"],[/\b(?:right|closing)\s+curly brackets?\b/gi,"close brace"],
  [/\b(?:open|close)\s+brackets\b/gi,v=>v.toLowerCase().slice(0,-1)],
  [/\b(?:is not the same as|does not equal|isn't equal to)\b/gi,"not equals"],
  [/\b(?:at most|no more than)\b/gi,"less than or equal to"],[/\b(?:at least|no less than)\b/gi,"greater than or equal to"],
  [/\b(?:multiplied by|multiply by)\b/gi,"times"],[/\b(?:divide by|over)\b/gi,"divided by"],
  [/\b(?:to the power of|raised to the power of)\b/gi,"power"],[/\bsquared\b/gi,"power two"],[/\bcubed\b/gi,"power three"],
  [/\bplus plus\b/gi,"plus equals one"],[/\bminus minus\b/gi,"minus equals one"],[/\b(?:is not equal to|is not equal|not equal to)\b/gi,"not equals"],[/\b(?:is equal to|is exactly)\b/gi,"double equals"],[/(?<!or )(?<!not )\b(?:equals to|equal to|equal sign|equal)\b/gi,"equals"],
  [/\blogical and\b/gi,"and"],[/\blogical or\b/gi,"or"],[/\bfor each\b/gi,"for"],
  [/\b(?:define a function|define function|function named|function called)\b/gi,"def"],
  [/\b(?:otherwise|elsewise)\b/gi,"else"],[/\belse if\b/gi,"elif"],
  [/\b(?:new paragraph|blank line)\b/gi,"\nRELAYBLANK\n"],
  [/\b(?:new line|newline|line break|next line|press enter|hit enter|carriage return|enter|back\s*slash\s*(?:n|en)|slash\s*(?:n|en)|(?:n|en)\s*slash)\b|\\n/gi,"\n"],
  [/\b(?:reset indent|unindent all)\b/gi,"\nRELAYRESET\n"],
  [/\b(?:end (?:if|for|while|function|class|try|with)|unindent|outdent|dedent)\b/gi,"\nRELAYDEDENT\n"],
  [/\b(?:indent|tab in)\b/gi,"\nRELAYINDENT\n"]
 ];
 text=text.replace(/\b(open|close|left|right)\s*,\s*(?=(?:parenthesis|parentheses|bracket|brackets|brace)\b)/gi,"$1 ");
 for(const [p,v] of aliases)text=text.replace(p,v);
 text=text.replace(/\s*,\s*(?=(?:open (?:parenthesis|bracket|brace)|close (?:parenthesis|bracket|brace)|colon|comma|equals?)\b)/gi," ")
  .replace(/\b(open (?:parenthesis|bracket|brace)|close (?:parenthesis|bracket|brace)|colon|comma|equals?)\s*,\s*/gi,"$1 ")
  .replace(/\b(return|yield|raise|print|assert)\s*,\s*(?=\w)/gi,"$1 ");
 const signature=/^([ \t]*)(?:f|deaf|left|depth|deff)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*?)\s+(?:open parenthesis|\()\s*[^()\n]*?(?:close parenthesis|\))\s*(?:colon|:)/gim;
 if(/\b(?:return|yield)\b/i.test(text))text=text.replace(signature,(v,indent)=>{warnings.push("Interpreted an uncertain function-header word as def; review it.");return indent+"def "+v.slice(indent.length).replace(/^\S+\s+/,"");});
 text=text.replace(/\b[a-zA-Z](?:\s*[-–—]\s*[a-zA-Z]){3,}(?=\s+(?:index|subscript|at index)\b)/g,v=>{const letters=v.replace(/[^A-Za-z]/g,"");if(letters!==letters.toUpperCase())warnings.push("Interpreted spelled letters as an uppercase identifier; verify its case.");return letters.toUpperCase();});
 const header=/^(?:async\s+)?(?:def|class|if|elif|else|for|while|try|except|finally|with|match|case)\b/i;
 const keyword=new Set("if elif else for while def class try except finally with match case return yield print import from raise assert pass break continue set let increase decrease".split(" "));
 const opEnd=/(?:[=+\-*/%.,]|(?:\b(?:and|or|not|in|is|equals|plus|minus|times|by|to|dot|comma|open parenthesis|open bracket|open brace)))$/i;
 function depth(v){v=v.replace(/\b(?:open parenthesis|open bracket|open brace)\b/gi,"(").replace(/\b(?:close parenthesis|close bracket|close brace)\b/gi,")");let n=0;for(const c of v){if("([{".includes(c))n++;else if(")]}".includes(c))n--;}return n;}
 function complete(v){return !!v.trim()&&depth(v)<=0&&!opEnd.test(v.trimEnd());}
 function split(line){
  const parts=[];let start=0;
  for(const m of line.matchAll(/\b(?:async\s+def|def|class|return|print|if|elif|else|for|while|try|except|finally|with|raise|assert|pass|break|continue|import|from|yield|set|let|increase|decrease)\b/gi)){
   if(m.index===start)continue;
   let left=line.slice(start,m.index).trim();const word=m[0].toLowerCase();const right=line.slice(m.index);if(header.test(left))left=left.replace(/[,\.]$/,"").trimEnd().replace(/\s+then$/i,"");else if(left.endsWith("."))left=left.slice(0,-1).trimEnd();
   if(word==="print"&&left.endsWith(",")&&/(?:=|\bequals\b)/i.test(left)&&depth(left)===0&&!/^print\s*\(/i.test(right)){parts.push(left.slice(0,-1).trimEnd());start=m.index;continue;}
   if(word==="print"&&/(?:=|\bequals\b)/i.test(left)&&/\d\s*[-–—]\s*$/.test(left)&&!/^print\s*\(/i.test(right)){parts.push(left.replace(/\s*[-–—]\s*$/,""));start=m.index;warnings.push("Interpreted a dash before a bare print statement as a line boundary.");continue;}
   if(!left||depth(left)>0||!complete(left)||/^(?:return|yield|raise|assert|from|import|for|if|while|with|async)$/i.test(left))continue;
   if(word==="import"&&/^from\b/i.test(left)||word==="from"&&/^(?:raise|yield)\b/i.test(left))continue;
   if(["if","else","for"].includes(word)&&!/(?:colon|:)\s*$/i.test(left)&&!(word==="for"&&/^(?:async\s+)?(?:def|for|while)\b/i.test(left))){
    if(word==="if"&&/\b(?:equals|return|yield)\b|=/.test(left))continue;
    if(word==="else"&&/\bif\b/i.test(left)&&!header.test(left))continue;
    if(word==="for"&&/\b(?:equals|return)\b|=/.test(left))continue;
   }
   if((["return","print","pass","break","continue","raise","assert","yield"].includes(word)&&/\b(?:def|class|if|elif|else|for|while|try|except|finally|with)\b/i.test(left))||["def","class","elif","else","except","finally","return","print","set","let","increase","decrease"].includes(word)||/(?:colon|:)\s*$/i.test(left)||(word==="for"&&/^(?:async\s+)?(?:def|for|while)\b/i.test(left))){parts.push(left);start=m.index;}
  }
  if(line.slice(start).trim())parts.push(line.slice(start).trim());
  const result=[];
  for(const p of parts){
   if(header.test(p)||/^(?:return|yield|assert|raise|print)\b/i.test(p)){result.push(p);continue;}
   const marks=[...p.matchAll(/\b([A-Za-z_]\w*)\s*(?:(?:equals|equal sign|assign)\b|(?<![!<>=+*/-])=(?!=))/gi)];let offset=0;
   for(const mark of marks.slice(1)){if(["double","not","plus","minus","times","divide","is"].includes(mark[1].toLowerCase()))continue;const before=p.slice(offset,mark.index).trim().replace(/\.$/,"").trimEnd();if(depth(before)===0&&complete(before)){result.push(before);offset=mark.index;}}
   result.push(p.slice(offset).trim());
  }return result;
 }
 const nums=Object.fromEntries("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety".split(" ").map((x,i)=>[x,i<=20?String(i):String((i-18)*10)]));
 const esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
 function names(expr){for(const [label,name] of [...known].sort((a,b)=>b[0].length-a[0].length))if(label!==name)expr=expr.replace(new RegExp("\\b"+esc(label)+"\\b","gi"),()=>name);return expr;}
 function render(line){
  // Dictation engines often emit punctuation both literally and as spoken words.
  line=line.replace(/,\s*comma\s*,?/gi," comma ").replace(/\bcomma\s*,/gi,"comma ")
   .replace(/\b(open (?:parenthesis|bracket|brace))\s*,\s*/gi,"$1 ")
   .replace(/\b(close (?:parenthesis|bracket|brace))\s*,\s*(?=colon\b)/gi,"$1 ");
  line=line.replace(/^(for\s+.+?)\s+(?:and|inn)\s+(?=range\b)/i,"$1 in ")
   .replace(/\b[A-Z](?:\s*[-–—]\s*[A-Z]){2,}\b/g,v=>v.replace(/[^A-Z]/g,""))
   .replace(/\b[A-Z](?:\s+[A-Z]){2,}(?=\s+(?:index|subscript|at index)\b)/g,v=>v.replace(/\s+/g,""))
   .replace(/^((?:async\s+)?def)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)+)\s*(?=\(|open parenthesis\b)/i,(_,d,n)=>d+" "+n.toLowerCase().replace(/\s+/g,"_").replace(/_underscore_/g,"_").replace(/_+/g,"_")+" ")
   .replace(/\b(?:equals?\s+){2,}/gi,"double equals ")
   .replace(/\b(?:double equals\s+)+equals\b/gi,"double equals")
   .replace(/\b(?:at index|index|subscript)\s+([A-Za-z_]\w*|\d+)\b/gi,"open bracket $1 close bracket");
  if(/^return\b/i.test(line)&&/(?:comma|,)\s*(?:colon|:)[.!?]?$/.test(line)){line=line.replace(/\s*(?:colon|:)[.!?]?$/i,"");warnings.push("Return tuple may be incomplete: the transcript ends after a comma.");}
  const signature=line.match(/^((?:async\s+)?def)\s+(.+?)\s+(?:of|takes|with parameters)\s+(.+)$/i);
  if(signature&&/^[A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*$/.test(signature[2])){const name=signature[2].toLowerCase().split(/\s+/).join("_");line=signature[1]+" "+name+" open parenthesis "+signature[3].replace(/(?: colon|:)$/i,"")+" close parenthesis colon";warnings.push("Inferred function name "+name+".");}
  line=line.replace(/^(?:set|let)\s+(.+?)\s+(?:equals\s+to|equals|to)\s+/i,"$1 equals ").replace(/^(?:increase|increment)\s+(.+?)\s+by\s+/i,"$1 plus equals ").replace(/^(?:decrease|decrement)\s+(.+?)\s+by\s+/i,"$1 minus equals ").replace(/^function\s+/i,"def ");
  line=line.replace(/^(?:(?:return\s+)?(?:print|len|int|float|str|list|tuple|set|sum|max|min|abs|input|range)|(?:async\s+)?(?:def|class|if|elif|else|for|while|try|except|finally|with|match|case|return|yield|import|from|raise|assert|pass|break|continue))\b/i,v=>v.toLowerCase());
  line=line.replace(/^(if|elif|while|assert)(\s+.+?)\s+is\s+(?=\d|zero\b|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b)/i,"$1$2 double equals ");
  if(header.test(line))line=line.replace(/\s+then[,.]?$/i,"");
  const a=line.match(/^([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*){0,4})\s+(?:equals|assign|equal sign|=)\s*(.*)$/i);
  if(a&&!header.test(line)&&!keyword.has(a[1].toLowerCase().split(" ")[0])&&!["plus","minus","times","divide","double","not"].includes(a[1].toLowerCase().split(/\s+/).at(-1))){let name=a[1];if(name.includes(" ")){name=name.toLowerCase().replace(/\s+/g,"_");warnings.push("Inferred variable name "+name+".");}known.set(a[1].toLowerCase(),name);line=name+" equals "+names(a[2]);}else line=names(line);
  line=line.replace(/\b(?:is equal to|is exactly)\b/gi,"double equals");
  if(/^(?:if|elif|while|assert)\b/i.test(line))line=line.replace(/(?<!double )(?<!not )(?<!plus )(?<!minus )(?<!or )\b(?:equals|equal to)\b/gi,"double equals");
  const ops={"==":"double equals","!=":"not equals","<=":"less than or equal to",">=":"greater than or equal to","+=":"plus equals","-=":"minus equals","*=":"times equals","/=":"divide equals","//":"floor divide","**":"power",":=":"walrus","->":"arrow"};
  line=line.replace(/==|!=|<=|>=|\+=|-=|\*=|\/=|\/\/|\*\*|:=|->/g,v=>" "+ops[v]+" ");
  line=line.replace(/\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\s+(one|two|three|four|five|six|seven|eight|nine)\b/gi,(_,a,b)=>String(+nums[a.toLowerCase()]+ +nums[b.toLowerCase()])).replace(/\b(\d+|zero|one|two|three|four|five|six|seven|eight|nine)\s+point\s+(\d+|zero|one|two|three|four|five|six|seven|eight|nine)\b/gi,(_,a,b)=>(nums[a.toLowerCase()]||a)+"."+(nums[b.toLowerCase()]||b));
  // Compound number tokens must survive whitespace normalization.
  line=line.replace(/\b\d+\.\d+\b/g,v=>stash(v));
  const r=strict(line,"python",width);warnings.push(...r.warnings);let code=r.text.trim();
  const m=code.match(/^(async\s+)?def\s+(\w+)(.*)$/i);
  if(m){let rest=m[3].trim().replace(/:$/,"").trim();if(!rest.startsWith("(")){rest=rest.replace(/^(?:takes|with parameters|with|of|parameters)\s*/i,"").replace(/\s+and\s+/g,", ");if(rest&&!rest.includes(",")&&rest.split(/\s+/).length>1&&rest.split(/\s+/).every(x=>/^[A-Za-z_]\w*$/.test(x))){rest=rest.split(/\s+/).join(", ");warnings.push("Inferred function parameter boundaries.");}code=(m[1]||"")+"def "+m[2]+"("+rest+"):";}}
  code=code.replace(/\brange\s+(-?[\w.]+(?:,\s*-?[\w.]+){1,2})/g,"range($1)").replace(/\brange\s+from\s+([-\w.]+)\s+to\s+([-\w.]+)/g,"range($1, $2)").replace(/\brange\s+([-\w.]+)(?![\w.(])/g,"range($1)");
  const call=code.match(/^((?:return\s+)?(?:print|len|int|float|str|list|tuple|set|sum|max|min|abs|input))\s+(.+)$/);
  if(call&&!/^(?:\(|=|\+=|-=|\*=|\/=|:=)/.test(call[2])){let expr=call[2];if(/^[\p{L}]+(?:\s+[\p{L}]+)+$/u.test(expr)&&!/\b(?:and|or|is|not|in)\b/.test(expr)){expr=JSON.stringify(expr);warnings.push("Inferred a string argument; use quotes or a variable name to clarify.");}code=call[1]+"("+expr+")";}
  if(header.test(code)&&!code.endsWith(":"))code+=":";
  for(const [k,v] of values)code=code.split(k).join(v);
  return code;
 }
 const chunks=[];let pending="";
 for(let raw of text.split(/\r?\n/)){raw=raw.trim();if(!raw)continue;if(["RELAYINDENT","RELAYDEDENT","RELAYRESET","RELAYBLANK"].includes(raw)){if(pending){chunks.push(...split(pending));pending="";}chunks.push(raw);continue;}pending=pending?pending+" "+raw:raw;if(complete(pending)){chunks.push(...split(pending));pending="";}}
 if(pending)chunks.push(...split(pending));
 const lines=[];let stack=[],level=0,auto=false;
 for(let raw of chunks){
  if(!raw){if(lines.length&&lines.at(-1)!=="")lines.push("");continue;}
  if(raw==="RELAYBLANK"){if(lines.length&&lines.at(-1)!=="")lines.push("");continue;}
  if(raw==="RELAYRESET"){stack=[];level=0;auto=false;continue;}
  if(raw==="RELAYDEDENT"){stack.pop();level=Math.max(0,level-1);auto=false;continue;}
  if(raw==="RELAYINDENT"){if(!auto){level=Math.min(32,level+1);stack.push(["explicit",level-1]);}auto=false;continue;}
  auto=false;
  if(/^return[,.:]?\s+(?=[A-Za-z_]\w*\s+(?:equals|assign|equal sign)\b)/i.test(raw)&&lines.length){raw=raw.replace(/^return[,.:]?\s+/i,"");warnings.push("Interpreted return before a new assignment as a line break.");}
  if(/^return\s+(?:print|set|let|def|class|if|for|while)\b/i.test(raw)&&lines.length&&!stack.some(([k])=>k==="def")){raw=raw.replace(/^return[,.:]?\s+/i,"");warnings.push("Interpreted return between statements as a line break.");}
  if(/^return[.?!]?$/i.test(raw)&&!stack.some(([k])=>k==="def")&&lines.length){warnings.push("Interpreted standalone return as a line break; review if you meant the Python keyword.");continue;}
  const code=render(raw);if(!code)continue;
  const branch=code.match(/^(elif|else|except|finally)\b/);
  if(branch){const wanted={elif:["if","elif"],else:["if","elif","for","while","try","except"],except:["try","except"],finally:["try","except","else"]}[branch[1]];let found=false;for(let i=stack.length-1;i>=0;i--)if(wanted.includes(stack[i][0])){level=stack[i][1];stack=stack.slice(0,i);found=true;break;}if(!found)warnings.push("No matching block found for "+branch[1]+".");}
  lines.push(" ".repeat(level*width)+code);
  if(header.test(code)&&code.endsWith(":")){stack.push([code.match(/^(?:async\s+)?(\w+)/)[1],level]);level=Math.min(32,level+1);auto=true;}
 }
 const output=lines.join("\n").trimEnd();
 if(/(?:^|\n)\s*[^\n]*\b(?:open|close)\s+(?:parenthes|bracket)|\b(?:index|subscript)\s+\w+|,,|==\s+==/.test(output))warnings.push("Unresolved spoken syntax remains; review the transcript.");
 if(/^\s*return\b/m.test(output)&&!/^\s*(?:async\s+)?def\b/m.test(output))warnings.push("Return appears without a function header. Check whether the recording omitted earlier speech.");
 return {text:output,warnings:[...new Set(warnings)]};
}
