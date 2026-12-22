const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

test("saves the prompt and confirms reruns and deletion from the page", async () => {
  const nodes = new Map();
  const createNode = () => ({
    value: "", classList: { toggle() {} },
    addEventListener() {}, setAttribute() {}, append() {}, focus() {}, removeAttribute() {},
    replaceChildren(...children) { this.children = children; },
  });
  const document = {
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, createNode());
      return nodes.get(id);
    },
    createElement: createNode,
    querySelectorAll: () => nodes.values(),
  };
  const item = { name: "Test Artist", positive: "positive", negative: "negative" };
  const state = { groups: [item], default: { name: "", positive: "", negative: "" },
    revision: "before", active: item.name, previews: [], sample_prompt: "default scene" };
  const posts = [];
  const window = { addEventListener() {}, AstrBotPluginPage: {
    ready: async () => {},
    apiGet: async endpoint => endpoint === "artist-groups/render-status"
      ? { job: { state: "done", message: "示例图任务结束" }, previews: [] } : state,
    apiPost: async (endpoint, payload) => {
      posts.push([endpoint, payload]);
      if (endpoint === "artist-groups/render") return { state: "running" };
      if (payload.action === "sample_prompt")
        return { ...state, revision: "scene-saved", sample_prompt: payload.sample_prompt };
      return { ...state, groups: [], revision: "after", active: "" };
    },
  } };
  const app = path.join(__dirname, "../pages/wardrobe_artists/app.js");
  vm.runInNewContext(fs.readFileSync(app, "utf8"), { window, document, clearTimeout, setTimeout });
  await new Promise(setImmediate);
  nodes.get("edit-sample").onclick();
  assert.equal(nodes.get("sample-editor").hidden, false);
  assert.equal(nodes.get("sample-prompt").value, "default scene");
  nodes.get("sample-prompt").value = "new scene";
  nodes.get("sample-prompt").oninput();
  nodes.get("sample-editor").onsubmit({ preventDefault() {} });
  await new Promise(setImmediate);
  assert.equal(posts.length, 1);
  assert.equal(posts[0][1].action, "sample_prompt");
  assert.equal(posts[0][1].sample_prompt, "new scene");
  assert.equal(nodes.get("sample-editor").hidden, false);
  nodes.get("cancel-sample").onclick();
  posts.length = 0;
  nodes.get("groups").children[1].onclick();
  nodes.get("rerun-current").onclick();
  assert.match(nodes.get("rerun-description").textContent, /Test Artist/);
  assert.equal(posts.length, 0);
  await nodes.get("confirm-rerun").onclick();
  nodes.get("rerun-all").onclick();
  await nodes.get("confirm-rerun").onclick();
  assert.deepEqual(posts.map(([endpoint, payload]) => [endpoint, payload.name]), [
    ["artist-groups/render", item.name], ["artist-groups/render", null],
  ]);
  posts.length = 0;
  nodes.get("delete").onclick();
  assert.equal(nodes.get("delete-confirmation").hidden, false);
  assert.match(nodes.get("delete-description").textContent, /Test Artist/);
  nodes.get("cancel-delete").onclick();
  assert.equal(nodes.get("delete-confirmation").hidden, true);
  nodes.get("confirm-delete").onclick();
  assert.equal(posts.length, 0);
  nodes.get("delete").onclick();
  nodes.get("confirm-delete").onclick();
  await new Promise(setImmediate);
  assert.equal(posts.length, 1);
  assert.equal(posts[0][0], "artist-groups/save");
  assert.equal(posts[0][1].action, "delete");
  assert.equal(posts[0][1].name, item.name);
  assert.equal(posts[0][1].revision, "scene-saved");
  assert.equal(nodes.get("groups").children.length, 1);
});

test("panel preserves insertion order when loading, creating, and deleting groups", async () => {
  const nodes = new Map();
  const createNode = () => ({
    value: "", textContent: "", classList: { toggle() {} },
    addEventListener() {}, setAttribute() {}, append() {}, focus() {}, removeAttribute() {},
    replaceChildren(...children) { this.children = children; },
  });
  const document = {
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, createNode());
      return nodes.get(id);
    },
    createElement: createNode,
    querySelectorAll: () => nodes.values(),
  };
  let currentState = {
    groups: [
      { name: "Zeta", positive: "artist:z", negative: "" },
      { name: "Alpha", positive: "artist:a", negative: "" },
    ],
    default: { name: "", positive: "", negative: "" },
    revision: "r1",
    active: "Zeta",
    previews: [],
    sample_prompt: "scene",
  };
  const window = { addEventListener() {}, AstrBotPluginPage: {
    ready: async () => {},
    apiGet: async endpoint => endpoint === "artist-groups/render-status"
      ? { job: { state: "idle", message: "" }, previews: [] } : currentState,
    apiPost: async (endpoint, payload) => {
      if (payload.action === "create") {
        currentState = {
          ...currentState,
          groups: [...currentState.groups, { name: payload.name, positive: payload.positive, negative: payload.negative }],
          revision: "r2",
        };
      } else if (payload.action === "delete") {
        currentState = {
          ...currentState,
          groups: currentState.groups.filter(g => g.name !== payload.name),
          revision: "r3",
        };
      }
      return currentState;
    },
  } };
  const app = path.join(__dirname, "../pages/wardrobe_artists/app.js");
  vm.runInNewContext(fs.readFileSync(app, "utf8"), { window, document, clearTimeout, setTimeout });
  await new Promise(setImmediate);

  const renderedNames = () => nodes.get("groups").children.map(btn => btn.textContent);
  assert.deepEqual(renderedNames(), ["默认画师 / 全局负面词", "Zeta", "Alpha"]);

  nodes.get("new").onclick();
  nodes.get("name").value = "00_New";
  nodes.get("positive").value = "artist:new";
  nodes.get("editor").onsubmit({ preventDefault() {} });
  await new Promise(setImmediate);
  assert.deepEqual(renderedNames(), ["默认画师 / 全局负面词", "Zeta", "Alpha", "00_New"]);

  nodes.get("groups").children[1].onclick(); // select Zeta
  nodes.get("delete").onclick();
  nodes.get("confirm-delete").onclick();
  await new Promise(setImmediate);
  assert.deepEqual(renderedNames(), ["默认画师 / 全局负面词", "Alpha", "00_New"]);
});


test("CFG zero is editable and one-click uniform sends the selected value", async () => {
  const nodes = new Map();
  const make = () => ({ value: "", classList: { toggle() {} }, reportValidity: () => true,
    addEventListener() {}, setAttribute() {}, append() {}, focus() {}, removeAttribute() {},
    replaceChildren(...children) { this.children = children; } });
  const document = { getElementById(id) { if (!nodes.has(id)) nodes.set(id, make()); return nodes.get(id); },
    createElement: make, querySelectorAll: () => nodes.values() };
  const state = { groups: [{ name: "A", positive: "artist:a", negative: "", cfg: 0 }],
    default: { name: "", positive: "artist:d", negative: "" }, cfg: 5,
    active: "A", revision: "r1", previews: [], sample_prompt: "scene" };
  const posts = [];
  const window = { addEventListener() {}, AstrBotPluginPage: { ready: async () => {},
    apiGet: async endpoint => endpoint.endsWith('render-status') ? { job: { state: 'done' }, previews: [] } : state,
    apiPost: async (endpoint, payload) => { posts.push(payload); return state; } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../pages/wardrobe_artists/app.js'), 'utf8'),
    { window, document, clearTimeout, setTimeout });
  await new Promise(setImmediate);
  nodes.get('groups').children[1].onclick();
  assert.equal(nodes.get('cfg').value, 0);
  nodes.get('cfg').value = '0';
  await nodes.get('cfg-all').onclick();
  assert.equal(posts[0].action, 'cfg_all');
  assert.equal(posts[0].cfg, '0');
  assert.equal(posts[0].revision, 'r1');
  nodes.get('sampler').value = 'k_euler_ancestral';
  nodes.get('scheduler').value = 'karras';
  await nodes.get('sampling-all').onclick();
  assert.equal(posts[1].action, 'sampling_all');
  assert.equal(posts[1].sampler, 'k_euler_ancestral');
  assert.equal(posts[1].scheduler, 'karras');
});
