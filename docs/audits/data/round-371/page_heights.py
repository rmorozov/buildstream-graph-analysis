"""Round 371: heights, rows and the longest card of an exported page, at 1,200 and 390 px. `PYTHONPATH=. python3 <this> page.html ...`."""

import json
import sys
from pathlib import Path

from tests.browser import Browser, find_chrome

READ = """(async () => {
  const settle = () => new Promise((done) => setTimeout(done, 400));
  const px = () => document.documentElement.scrollHeight;
  const style = new CSSStyleSheet(); style.replaceSync("section:not([hidden]) { content-visibility: visible !important; }");
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, style];
  await settle();
  const landed = px(), shut = [...document.querySelectorAll('section.chapter[data-open="false"]')];
  const foot = Math.round(shut.reduce((sum, box) => sum + box.getBoundingClientRect().height, 0));
  for (const box of shut) box.querySelector("[data-chapter-open]").click();
  await settle();
  const rows = [...document.querySelectorAll("section.chapter > section")].filter((n) => !n.dataset.element && n.checkVisibility()).length;
  const every_chapter_open = px();
  const dt = (n) => [...n.querySelectorAll("dt")], cards = [...document.querySelectorAll("section.chapter section[data-element]")];
  const card = cards.sort((a, b) => dt(b).length - dt(a).length)[0];
  location.hash = `#${card.id}`;
  await settle();
  return { landed, foot, every_chapter_open, rows, card_figures: dt(card).length, card_figures_seen: dt(card).filter((n) => n.checkVisibility()).length };
})()"""
with Browser(find_chrome()) as browser:
    for page in sys.argv[1:]:
        for width in (1200, 390):
            print(Path(page).name, width, json.dumps(browser.measure(Path(page).resolve().as_uri(), READ, width, 900)))
