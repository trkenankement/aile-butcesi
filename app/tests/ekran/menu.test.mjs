import assert from "node:assert/strict";
import { test } from "node:test";
import { Page, startServer } from "./sayfa.mjs";

// Deneme yarıda kalsa da sayfa ve sunucu kapanır; açık kalan sayfa denemenin bitmesini engellerdi.
async function using(kind, action) {
  const server = await startServer(kind);
  const pages = [];
  try {
    await action(server, (language) => {
      pages.push(new Page(server, language));
      return pages.at(-1);
    });
  } finally {
    pages.forEach((page) => page.close());
    await server.stop();
  }
}

test("menü gruplu, dil Benim Sayfam'da, demo daveti kurulu ailede yok", () => using("ornek", async (server, newPage) => {
  const admin = newPage("tr"), member = newPage("tr");
  await admin.login("Elif", "123456");
  const groups = (page) => page.all(".nav-group").filter((group) => page.all(".nav-link").some((link) => group.contains(link)))
    .map((group) => page.document.getElementById(group.getAttribute("aria-labelledby")).textContent);
  assert.deepEqual(groups(admin), ["Günlük", "Birikim", "Plan ve rapor", "Aile"]);
  assert.deepEqual([...admin.document.querySelectorAll(".nav-link")].map((link) => link.dataset.page), ["overview", "me", "transactions", "cards", "calendar",
    "kasa", "investments", "goals", "plan", "scenarios", "reports", "members", "settings"]);
  admin.dom.window.eval('openSetup("edit")');
  assert(admin.get("setup-dialog").open && !admin.visible(admin.get("setup-demo")));
  // Uzun açıklamanın devamı kapalı gelir, istenince açılır.
  const detail = [...admin.document.querySelectorAll(".more-info p")].find((item) => item.textContent.includes("kestirebilir"));
  admin.get("setup-dialog").close();
  await admin.show("me");
  assert(!admin.visible(detail));
  detail.closest("details").open = true;
  assert(admin.visible(detail));
  admin.done();

  await member.login("Deniz", "123456");
  assert(!member.visible(member.document.querySelector('.nav-link[data-page="settings"]')));
  await member.show("me");
  assert(member.visible(member.get("me-language")));
  member.fill("me-language", "en");
  await member.settle();
  await member.reloaded();
  assert.equal(member.document.documentElement.lang, "en");
  assert.deepEqual(groups(member).slice(0, 2), ["Everyday", "Savings"]);
  member.done();
}));
