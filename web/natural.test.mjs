import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {natural} from "./natural.mjs";
const cases=JSON.parse(readFileSync(new URL("../tests/natural_cases.json",import.meta.url),"utf8"));
for(const c of cases)test(c.spoken,()=>assert.equal(natural(c.spoken).text,c.expected));
test("return ambiguity remains visible",()=>assert.match(natural("x equals one return y equals two").warnings.join(" "),/return/i));
test("exact string contents remain inert",()=>assert.equal(natural("print quote x equals y quote").text,'print("x equals y")'));
test("input bounds",()=>assert.throws(()=>natural("x".repeat(50001))));
