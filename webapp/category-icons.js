(() => {
  const iconPaths = {
    grid: '<rect x="4" y="4" width="6" height="6" rx="1.5"/><rect x="14" y="4" width="6" height="6" rx="1.5"/><rect x="4" y="14" width="6" height="6" rx="1.5"/><rect x="14" y="14" width="6" height="6" rx="1.5"/>',
    drop: '<path d="M12 3.5s6 6.5 6 10.5a6 6 0 0 1-12 0c0-4 6-10.5 6-10.5Z"/><path d="M9 15a3 3 0 0 0 3 3"/>',
    sparkles: '<path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Z"/><path d="m19 14 .8 2.2L22 17l-2.2.8L19 20l-.8-2.2L16 17l2.2-.8L19 14Z"/>',
    pill: '<path d="M7.5 4a5 5 0 0 0-3.5 8.5l7.5 7.5a5 5 0 0 0 7.1-7.1L11 5.5A5 5 0 0 0 7.5 4Z"/><path d="m7 13 6-6"/>',
    sun: '<circle cx="12" cy="12" r="3.5"/><path d="M12 2.5v2m0 15v2m6.7-15.2-1.4 1.4M6.7 17.3l-1.4 1.4M21.5 12h-2m-15 0h-2m15.9 6.7-1.4-1.4M6.4 6.4 5 5"/>',
    jar: '<path d="M8 4h8v3H8z"/><path d="M6.5 7h11l1 13h-13l1-13Z"/><path d="M9 11h6"/>',
    leaf: '<path d="M20 4c-8 0-13 3.5-13 9a6 6 0 0 0 9.5 4.5C19 15 20 9 20 4Z"/><path d="M5 20c2-4 5-7 10-10"/>',
    mask: '<path d="m4 8 8-3 8 3v6l-8 5-8-5V8Z"/><path d="m5 9 7 4 7-4M8 7l8 4"/>',
    foam: '<circle cx="8" cy="8" r="2.5"/><circle cx="16.5" cy="9" r="1.8"/><circle cx="12" cy="15" r="3"/><path d="M5 20h14"/>',
    lipstick: '<path d="m9 8 6-5 3 3-5 6"/><path d="m8 9 7 7-4 4-7-7 4-4Z"/><path d="m11 12-4 4M5 20h12"/>',
    hair: '<path d="M6 20c-2-3-2-7 0-10 2-3 2-5 0-7m6 17c-2-3-2-7 0-10 2-3 2-5 0-7m6 17c-2-3-2-7 0-10 2-3 2-5 0-7"/>',
    body: '<circle cx="12" cy="6" r="3"/><path d="M5 21c.5-5 3-8 7-8s6.5 3 7 8M8 14l-3 3m11-3 3 3"/>',
  };
  const iconColors = {
    grid: ["#ffe2eb", "#cf456d"],
    drop: ["#d8f4fa", "#1684a0"],
    sparkles: ["#efe2ff", "#8a4fc0"],
    pill: ["#e1edff", "#4979b8"],
    sun: ["#fff0b8", "#c28000"],
    jar: ["#ffe4d9", "#cf6545"],
    leaf: ["#e3f5dc", "#4b8c45"],
    mask: ["#eee2ff", "#7851b8"],
    foam: ["#d8f3f4", "#208c91"],
    lipstick: ["#ffdee7", "#cc4568"],
    hair: ["#dff4e9", "#348564"],
    body: ["#ffebd3", "#b86822"],
  };
  const rules = [
    [["barchasi", "hammasi", "all", "все", "товары"], "grid"],
    [["dori", "dorixona", "medicine", "medication", "pharmacy", "tablet", "таблет", "лекарств", "аптек", "капсул"], "pill"],
    [["spf", "quyosh", "sun", "sunscreen", "solnech", "солнц", "защит"], "sun"],
    [["toner", "tonik", "тонер", "тоник"], "drop"],
    [["serum", "эссен", "essence", "ampoule", "ампул"], "sparkles"],
    [["oil", "moy", "масло", "yog'"], "drop"],
    [["clean", "wash", "yuv", "foam", "penka", "ko'pik", "ko‘pik", "koʻpik", "очищ", "пен"], "foam"],
    [["mask", "niqob", "маск"], "mask"],
    [["lip", "lab", "pomada", "губ", "lipstick"], "lipstick"],
    [["hair", "soch", "волос", "shampun", "шампун"], "hair"],
    [["krem", "cream", "moistur", "emulsion", "эмульс", "крем"], "jar"],
    [["aloe", "aloy", "leaf", "centella", "сентел", "барьер"], "leaf"],
    [["body", "tana", "тело"], "body"],
  ];

  window.categoryIconForName = (name) => {
    const normalized = String(name || "").trim().toLocaleLowerCase();
    const match = rules.find(([keywords]) =>
      keywords.some((keyword) => normalized.includes(keyword))
    );
    return match?.[1] || "sparkles";
  };

  window.categoryIconHtml = (name) => {
    const path = Object.prototype.hasOwnProperty.call(iconPaths, name)
      ? iconPaths[name]
      : iconPaths.sparkles;
    const [background, color] = iconColors[name] || iconColors.sparkles;
    return `<span class="category-icon-wrap" style="--icon-bg:${background};--icon-color:${color}" aria-hidden="true"><svg class="category-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">${path}</svg></span>`;
  };
})();
