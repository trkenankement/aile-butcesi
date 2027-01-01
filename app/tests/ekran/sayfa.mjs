// Uygulamanın gerçek sayfasını gerçek sunucuyla, tarayıcı açmadan çalıştırır (jsdom).
// Çizim yapılmaz: görünürlük "hidden", kapalı pencere ve seçili olmayan sayfaya göre anlaşılır.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { JSDOM, VirtualConsole } from "jsdom";

export async function startServer(kind) {
  const child = spawn(process.env.PYTHON || "python3", ["-B", fileURLToPath(new URL("sunucu.py", import.meta.url)), kind], { stdio: ["pipe", "pipe", "pipe"] });
  let log = "";
  child.stderr.on("data", (text) => { log += text; });
  const first = await new Promise((resolve, reject) => {
    createInterface({ input: child.stdout }).once("line", resolve);
    child.once("exit", () => reject(new Error(`Sunucu açılmadı:\n${log}`)));
  });
  return { ...JSON.parse(first), stop: () => new Promise((resolve) => { child.once("exit", resolve); child.stdin.end(); }) };
}

// Ekranda görünmemesi gereken yazılar: hesaplanamayan ya da doldurulmayan değer.
const BROKEN = /\b(undefined|NaN|null|Infinity|Invalid Date)\b|\[object|\$\{|\{\d\}/;
const pause = (time) => new Promise((resolve) => { setTimeout(resolve, time); });

export class Page {
  constructor(server, language) {
    Object.assign(this, { port: server.port, language, cookie: "", stored: {}, problems: [], place: "açılış", waiting: 0, failed: [] });
    this.onRejection = (error) => this.problem(error?.stack || error);
    process.on("unhandledRejection", this.onRejection);
  }

  problem(text) { this.problems.push(`${this.place}: ${String(text).slice(0, 400)}`); }

  close() {
    process.off("unhandledRejection", this.onRejection);
    this.dom?.window.close();
  }

  async api(path) {
    return (await fetch(`http://127.0.0.1:${this.port}${path}`, { headers: { Cookie: this.cookie } })).json();
  }

  async send(window, address, options = {}) {
    this.waiting += 1;
    try {
      const url = new URL(address, window.location.href);
      const headers = { ...options.headers, Origin: url.origin, ...(this.cookie && { Cookie: this.cookie }) };
      const response = await fetch(url, { method: options.method, headers, body: options.body });
      const issued = response.headers.get("set-cookie");
      if (issued) this.cookie = issued.split(";")[0];
      const text = await response.text();
      // Kur ve fiyat kaynakları denemede kapalıdır; öteki her hata kayda geçer.
      if (response.status >= 400 && !/^\/api\/(fx|prices|inflation)/.test(url.pathname)) this.failed.push(`${options.method || "GET"} ${url.pathname} ${response.status} ${text}`);
      const answer = () => ({ ok: response.ok, status: response.status, headers: response.headers, clone: answer,
        json: async () => window.JSON.parse(text), text: async () => text });
      return answer();
    } finally {
      this.waiting -= 1;
    }
  }

  async open(hash = "") {
    this.dom?.window.close();
    this.reloading = false;
    const virtualConsole = new VirtualConsole();
    virtualConsole.on("jsdomError", (error) => {
      if (/navigation/i.test(error.message)) this.reloading = true;  // location.reload(): sayfayı yeniden açmak denemeye kalır
      else this.problem(error.cause?.stack || error.message);
    });
    virtualConsole.on("error", (...parts) => this.problem(parts.map((part) => part?.stack || part).join(" ")));
    this.dom = await JSDOM.fromURL(`http://127.0.0.1:${this.port}/${hash}`, { runScripts: "dangerously", resources: "usable", pretendToBeVisual: true, virtualConsole,
      beforeParse: (window) => {
        Object.defineProperty(window.navigator, "language", { value: this.language });
        Object.entries(this.stored).forEach(([key, value]) => window.localStorage.setItem(key, value));
        window.fetch = (address, options) => this.send(window, address, options);
        window.confirm = (question) => { this.question = question; return true; };
        window.alert = (message) => { this.message = message; };
        window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
        this.prepare?.(window);  // denemeye özel hazırlık
        window.ResizeObserver = class { observe() {} disconnect() {} };
        window.scrollTo = window.Element.prototype.scrollIntoView = () => {};
        for (const size of ["clientWidth", "offsetWidth"]) Object.defineProperty(window.HTMLElement.prototype, size, { get: () => 900 });
        const dialog = window.HTMLDialogElement.prototype;
        dialog.showModal = function showModal() { this.setAttribute("open", ""); };
        dialog.close = function close(value) {
          if (!this.open) return;
          if (value !== undefined) this.returnValue = value;
          this.removeAttribute("open");
          this.dispatchEvent(new window.Event("close"));
        };
      } });
    this.document = this.dom.window.document;
    if (this.document.readyState !== "complete") await new Promise((resolve) => { this.dom.window.addEventListener("load", resolve); });
    await this.settle();
  }

  // Süren istekler ve ardından gelen çizimler bitene kadar bekler.
  async settle() {
    for (let quiet = 0, turn = 0; quiet < 3; turn += 1) {
      assert(turn < 5000, "sayfa bir türlü durulmadı");
      await pause(3);
      const confirmation = this.get("confirm-dialog");
      if (confirmation?.open) {
        this.question = this.get("confirm-question").textContent;
        // Preserve an explicit cancel override used by existing screen regression tests.
        const accepted = this.dom.window.confirm(this.question);
        this.get(accepted ? "confirm-accept" : "confirm-cancel").click();
        quiet = 0;
        continue;
      }
      quiet = this.waiting ? 0 : quiet + 1;
    }
    const store = this.dom.window.localStorage;
    this.stored = Object.fromEntries(Array.from({ length: store.length }, (_, index) => [store.key(index), store.getItem(store.key(index))]));
  }

  async reloaded() {
    for (let turn = 0; !this.reloading && turn < 200; turn += 1) await pause(5);
    assert(this.reloading, `sayfa yenilenmedi: ${this.text().slice(0, 12).join(" | ")}`);
    await this.open();
  }

  async login(name, secret) {
    if (this.document?.getElementById("login").hidden !== false) await this.open();
    await this.press(new RegExp(`^.?${name}`), "#login-members");
    this.fill("login-pin", secret);
    await this.submit("login-form");
    await this.reloaded();
  }

  get(id) { return this.document.getElementById(id); }

  visible(element) {
    for (let node = element; node?.nodeType === 1; node = node.parentElement) {
      if (node.hidden || (node.localName === "dialog" && !node.open) || (node.classList.contains("page") && !node.classList.contains("active"))) return false;
      if (node.localName === "details" && !node.open && !element.closest("summary")) return false;
    }
    return true;
  }

  all(selector) { return [...this.document.querySelectorAll(selector)].filter((element) => this.visible(element)); }

  text(root = "body") {
    const walker = this.document.createTreeWalker(this.document.querySelector(root), 4);
    const found = [];
    while (walker.nextNode()) {
      const { parentElement: parent, nodeValue } = walker.currentNode;
      if (nodeValue.trim() && !/^(script|style|option)$/.test(parent.localName) && this.visible(parent)) found.push(nodeValue.trim());
    }
    return found;
  }

  fill(target, value) {
    const field = typeof target === "string" ? this.get(target) : target;
    assert(field && this.visible(field), `${this.place}: ${field?.id || target} görünmüyor`);
    field.value = value;
    if (field.localName === "select") assert.equal(field.value, String(value), `${this.place}: ${field.id} listesinde ${value} yok`);
    ["input", "change"].forEach((type) => field.dispatchEvent(new this.dom.window.Event(type, { bubbles: true })));
  }

  async press(target, root = "body") {
    const button = typeof target === "string" ? this.get(target) : target instanceof RegExp
      ? this.all(`${root} button, ${root} summary`).find((item) => target.test(item.getAttribute("aria-label") || item.textContent.trim())) : target;
    assert(button && this.visible(button) && !button.disabled, `${this.place}: ${target.id || target} düğmesi yok ya da kapalı`);
    button.click();
    await this.settle();
  }

  async submit(id) {
    this.get(id).requestSubmit();
    await this.settle();
  }

  async show(name) {
    await this.press(this.document.querySelector(`.nav-link[data-page="${name}"]`));
    this.check();
  }

  // Görünen yazılarda, etiketlerde ve çizimlerde hesaplanamamış değer aranır.
  check() {
    this.text().filter((text) => BROKEN.test(text)).forEach((text) => this.problem(`bozuk yazı: ${text}`));
    this.all("[title], [aria-label], [placeholder], svg *").forEach((element) => [...element.attributes]
      .filter(({ value }) => BROKEN.test(value)).forEach(({ name, value }) => this.problem(`bozuk özellik: ${name}="${value}"`)));
  }

  done() {
    this.check();
    this.close();
    assert.deepEqual([...this.problems, ...this.failed], []);
  }
}
