const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

test("studio preserves native paragraphs when editing, exporting and importing character prompts", () => {
  const nodes = new Map();
  const createElement = tag => ({
    tag, value: "", children: [], style: {}, classList: { toggle() {} },
    addEventListener() {}, setAttribute() {}, querySelectorAll() { return []; },
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
  });
  const document = {
    createElement,
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, createElement(id));
      return nodes.get(id);
    },
  };
  const app = path.join(__dirname, "../pages/wardrobe_studio/app.js");
  const context = vm.createContext({ window: {}, document });
  const run = code => vm.runInContext(code, context);
  run(fs.readFileSync(app, "utf8").replace(/init\(\);\s*$/, ""));
  document.getElementById("manual").checked = true;
  document.getElementById("customW").value = "832";
  document.getElementById("customH").value = "1216";
  document.getElementById("prompt").value = "comic Text: chapter one\n\nchapter two";
  run("renderDetailsPanel(snapshot())");
  const fields = nodes.get("details").children.map(label => label.children[1]);
  const details = ["Text: hello", "speech bubble Text: A  B\nnext line\n\n-r\n\n1024x1024\n\nC#"];
  fields.forEach((field, i) => {
    assert.equal(field.tag, "textarea");
    field.value = details[i];
    field.oninput();
  });
  const submitted = run("buildPayloadActors(snapshot())");
  assert.deepEqual(Array.from(submitted, a => a.detail), details);
  const imported = run("parseCommandToState($('command').value)");
  assert.equal(imported.prompt, nodes.get("prompt").value);
  assert.equal(imported.manual, true);
  assert.equal(imported.parsedSize.w, 832);
  assert.deepEqual(Array.from(imported.actors, a => a.detail), details);
});
