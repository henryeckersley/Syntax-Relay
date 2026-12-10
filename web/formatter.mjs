export const maps = {"symbols":{"open parenthesis":"(","close parenthesis":")","left paren":"(","right paren":")","open paren":"(","close paren":")","open parentheses":"(","close parentheses":")","open bracket":"[","close bracket":"]","open square bracket":"[","close square bracket":"]","open brace":"{","close brace":"}","open curly brace":"{","close curly brace":"}","comma":",","colon":":","semicolon":";","dot":".","period":".","underscore":"_","plus equals":"+=","minus equals":"-=","times equals":"*=","divide equals":"/=","double equals":"==","not equal to":"!=","not equals":"!=","not equal":"!=","greater than or equal to":">=","less than or equal to":"<=","greater than or equal":">=","less than or equal":"<=","greater than":">","less than":"<","is equal to":"==","equals equals":"==","equal sign":"=","equals":"=","assign":"=","floor divide":"//","double slash":"//","double star":"**","power":"**","plus":"+","minus":"-","times":"*","asterisk":"*","multiply":"*","divided by":"/","slash":"/","modulo":"%","percent":"%","arrow":"->","fat arrow":"=>","walrus":":=","at sign":"@","ampersand":"&","pipe":"|","caret":"^","tilde":"~","bang":"!","backslash":"\\","hash sign":"#","question mark":"?","double colon":"::","left shift":"<<","right shift":">>","increment":"++","decrement":"--","logical and":"&&","logical or":"||","strict equals":"===","strict not equals":"!=="},"keywords":{"define function":"def","else if":"elif","is not":"is not","not in":"not in","true":"True","false":"False","none":"None","null":"None"},"directives":{"new line":"newline","newline":"newline","blank line":"blank","indent":"indent","dedent":"dedent","outdent":"dedent","reset indent":"reset"},"scopes":{"snake case":"snake","camel case":"camel","pascal case":"pascal","constant case":"constant","string literal":"string","single quoted string":"single","raw text":"raw","comment text":"comment","number literal":"number","identifier":"identifier"}};
export function format(source,mode="python",width=4) {
  if(typeof source!=="string"||source.length>50000)throw Error("Transcript exceeds 50,000 characters.");
  if(mode==="text")return {text:source.trim(),warnings:[]};
  if(!["python","generic"].includes(mode)||!Number.isInteger(width)||width<1||width>8)throw Error("Invalid formatting options.");
  const nums=Object.fromEntries("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety".split(" ").map((x,i)=>[x,i<=20?String(i):String((i-18)*10)]));
  const table=Object.entries(maps).flatMap(([kind,dict])=>Object.entries(dict).map(([p,v])=>[p.split(" "),kind,v])).sort((a,b)=>b[0].length-a[0].length);
  const tokens=[...source.matchAll(/[\p{L}\p{N}\p{M}_]+(?:['’][\p{L}\p{N}\p{M}_]+)?|[^\s]/gu)];
  const words=tokens.map(t=>t[0].toLowerCase()), warnings=[],lines=[];let level=0,items=[],i=0;
  const ops=new Set("= == != >= <= > < + - * / // ** % += -= *= /= -> => := & | ^ << >> && || === !==".split(" "));
  const open=new Set(["(","[","{"]),close=new Set([")","]","}"]),kw=new Set("False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield".split(" ").map(x=>x.toLowerCase()));
  function flush(){if(!items.length)return;let line="",prev="",prevKind="",unary=false;for(const [kind,t] of items){if(!t)continue;if(!line)line=t;else if(close.has(t)||[",",";",":",".","_","::"].includes(t))line=line.trimEnd()+t;else if(open.has(prev)||[".","_","::","@","~"].includes(prev)||unary)line+=t;else if(t==="("&&(["word","literal"].includes(prevKind)||close.has(prev))&&!["if","elif","while","for","return","assert","with","yield","except","match","case","and","or","not","in","is"].includes(prev))line+=t;else if(t==="["&&(["word","literal"].includes(prevKind)||close.has(prev))&&!["return","yield","in","is","not"].includes(prev))line+=t;else if(["++","--"].includes(t))line+=t;else line+=" "+t;unary=["-","+","~","!"].includes(t)&&(!prev||ops.has(prev)||open.has(prev)||[",",":","return","yield"].includes(prev));prev=t;prevKind=kind;}lines.push(" ".repeat(level*width)+line);items=[];}
  while(i<words.length){
    if(i===words.length-1&&[".","?","!"].includes(words[i]))break;
    const match=table.find(([p])=>p.every((v,j)=>v===words[i+j]));
    if(!match){if(words[i]==="end"&&words[i+1]==="literal"){warnings.push("Unexpected end literal.");i+=2;continue;}const t=tokens[i][0],low=words[i++];items.push([open.has(t)||close.has(t)||ops.has(t)||[",",":",";",".","_","@","!","~"].includes(t)?"symbols":"word",Object.hasOwn(nums,low)?nums[low]:mode==="python"&&kw.has(low)?low:t]);continue;}
    const [p,kind,val]=match;i+=p.length;
    if(kind==="directives"){if([",","."].includes(words[i]))i++;flush();if(val==="blank")lines.push("");if(val==="indent"){if(level===32)warnings.push("Indentation limit reached.");else level++;}if(val==="dedent"){if(level===0)warnings.push("Cannot dedent below zero.");else level--;}if(val==="reset")level=0;continue;}
    if(kind==="scopes"){
      const start=i;while(i<words.length&&!(words[i]==="end"&&words[i+1]==="literal"))i++;
      const body=i>start?source.slice(tokens[start].index,tokens[i-1].index+tokens[i-1][0].length):"";
      if(i===words.length)warnings.push("Unclosed "+val+" literal; close it with end literal.");else i+=2;
      let out=body;
      if(val==="string")out=JSON.stringify(body);
      else if(val==="single")out="'"+JSON.stringify(body).slice(1,-1).replace(/\\"/g,'"').replace(/'/g,"\\'")+"'";
      else if(val==="comment")out=(mode==="python"?"# ":"// ")+body.replace(/[\r\n]/g," ");
      else if(val==="number"){const a=body.toLowerCase().split(/\s+/);if(a.length===2&&/^[2-9]0$/.test(nums[a[0]]||"")&&/^[0-9]$/.test(nums[a[1]]||""))out=String(Number(nums[a[0]])+Number(nums[a[1]]));else if(a.every(x=>/^[0-9]$/.test(nums[x]||"")))out=a.map(x=>nums[x]).join("");else if(a.length===1&&Object.hasOwn(nums,a[0]))out=nums[a[0]];if(!/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(out))warnings.push("Invalid or unsupported number literal.");}
      else if(val!=="raw"){const a=body.toLowerCase().match(/[\p{L}\p{N}\p{M}]+/gu)||[],cap=x=>x.charAt(0).toUpperCase()+x.slice(1);out=val==="identifier"?body.trim():val==="snake"?a.join("_"):val==="constant"?a.join("_").toUpperCase():val==="pascal"?a.map(cap).join(""):(a[0]||"")+a.slice(1).map(cap).join("");if(!/^[_\p{L}][_\p{L}\p{N}\p{M}]*$/u.test(out)||(mode==="python"&&kw.has(out.toLowerCase())))warnings.push("Invalid identifier: "+out+".");}
      items.push(["literal",out]);continue;
    }
    const value=kind==="keywords"&&mode==="generic"?({True:"true",False:"false",None:"null",elif:"else if",def:"function"}[val]||val):val;
    items.push([kind==="keywords"?"keyword":"symbol",value]);
  }
  flush();return {text:lines.join("\n"),warnings};
}
