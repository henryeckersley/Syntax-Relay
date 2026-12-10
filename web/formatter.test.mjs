import test from "node:test";
import assert from "node:assert/strict";
import {format} from "./formatter.mjs";
const cases=[
["define function square open parenthesis x close parenthesis colon new line indent return x times x","def square(x):\n    return x * x"],
["snake case user name end literal equals string literal Ada Lovelace end literal",'user_name = "Ada Lovelace"'],
["x equals minus five","x = -5"],
["number literal twenty three end literal","23"],
["number literal nine zero one end literal","901"],
["identifier foo end literal dot bar open parenthesis close parenthesis","foo.bar()"],
["string literal equals plus end literal",'"equals plus"'],
["constant case max count end literal equals ten","MAX_COUNT = 10"],
["camel case user name end literal","userName"],
["pascal case user name end literal","UserName"],
["identifier Return end literal","Return"],
["x double equals true","x == True"],
["x greater than or equal to zero","x >= 0"],
["return open bracket one comma two close bracket","return [1, 2]"],
["string literal <script>alert(1)</script> end literal",'"<script>alert(1)</script>"'],
["if x colon indent print open parenthesis x close parenthesis dedent return x","if x:\n    print(x)\nreturn x"]
];
for(const [input,expected] of cases)test(input,()=>assert.equal(format(input).text,expected));
test("generic keywords",()=>assert.equal(format("true logical and false","generic").text,"true && false"));
test("plain text stays plain",()=>assert.equal(format("  x equals one  ","text").text,"x equals one"));
test("literal and indentation warnings",()=>{assert.ok(format("string literal never closes").warnings.length);assert.ok(format("dedent x").warnings.length);assert.ok(format("identifier return end literal").warnings.length);assert.equal(format("identifier Return end literal").warnings.length,0);});
test("input limit",()=>assert.throws(()=>format("x".repeat(50001))));
test("prototype names stay ordinary",()=>assert.equal(format("constructor toString").text,"constructor toString"));
