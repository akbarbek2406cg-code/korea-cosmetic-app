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
    makeup: '<path d="M12 3a9 9 0 1 0 0 18h1.5a2 2 0 0 0 1.4-3.4c-.5-.5-.2-1.6.7-1.6H18a3 3 0 0 0 3-3 10 10 0 0 0-9-10Z"/><circle cx="7.5" cy="10" r="1"/><circle cx="11" cy="6.5" r="1"/><circle cx="16" cy="8" r="1"/>',
    shampoo: '<path d="M9 3h6v3H9z"/><path d="M8 6h8l1 15H7L8 6Z"/><path d="M10 10h4"/>',
    perfume: '<path d="M10 3h4v3h-4z"/><path d="M9 6h6v3H9z"/><path d="M7 9h10l1 12H6L7 9Z"/><path d="M10 13h4"/>',
    heart: '<path d="M20.8 8.8c0 5.2-8.8 11-8.8 11s-8.8-5.8-8.8-11A4.8 4.8 0 0 1 12 6.3a4.8 4.8 0 0 1 8.8 2.5Z"/>',
    nails: '<path d="M9 3h6v4H9z"/><path d="M8 7h8l1 14H7L8 7Z"/><path d="M10 11h4"/>',
    bag: '<path d="M5 8h14l1 13H4L5 8Z"/><path d="M9 8a3 3 0 0 1 6 0"/><path d="M9 13h.01M15 13h.01"/>',
    bath: '<path d="M4 12h16l-1.5 7h-13L4 12Z"/><path d="M6 12V7a2 2 0 0 1 4 0v1M7 19v2m10-2v2M3 12h18"/><path d="M13 5h.01M17 7h.01"/>',
    gift: '<path d="M3 10h18v11H3zM2 6h20v4H2zM12 6v15"/><path d="M12 6H8a2 2 0 1 1 2-2c0 1.2 2 2 2 2Zm0 0h4a2 2 0 1 0-2-2c0 1.2-2 2-2 2Z"/>',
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
    makeup: ["#ffdee7", "#cc4568"],
    shampoo: ["#dff4e9", "#348564"],
    perfume: ["#f7e2ec", "#a54669"],
    heart: ["#ffe3eb", "#c94f70"],
    nails: ["#f8e2ed", "#b24c79"],
    bag: ["#f4e8dc", "#a46c50"],
    bath: ["#d8f3f4", "#268c91"],
    gift: ["#efe2ff", "#9b68b5"],
  };
  const rules = [
    [["barchasi", "hammasi", "all", "все", "товары"], "grid"],
    [["spf", "quyosh", "zashita", "himoya", "sun", "sunscreen", "solnech", "солнц", "защит"], "sun"],
    [["toner", "tonik", "тонер", "тоник"], "drop"],
    [["serum", "essensiya", "essence", "ampoule", "ампул", "эссен"], "sparkles"],
    [["makyaj", "makiyaj", "boyoq", "bo'yoq", "pomada", "pudra", "tush", "rumyana", "tonal", "ten", "kosmetika", "qalam", "kontur", "blesk", "makeup", "lipstick", "губ"], "makeup"],
    [["soch maska", "hair mask"], "shampoo"],
    [["soch", "shanpun", "shampun", "balzam", "konditsioner", "keratinga", "hair", "волос", "шампун"], "shampoo"],
    [["dori", "darmon", "vitamin", "tabletka", "kapsula", "malham", "apteka", "tibbiy", "shifo", "dorilar", "medicine", "medication", "pharmacy", "tablet", "таблет", "лекарств", "аптек", "капсул"], "pill"],
    [["krem", "cream", "moistur", "emulsion", "эмульс", "крем"], "jar"],
    [["yuz", "penka", "essensiya", "niqob", "maska", "mask", "patch", "skrabs", "piling", "face", "очищ", "пен"], "drop"],
    [["atir", "parfyum", "parfum", "sprey", "mist", "xushbo'y", "perfume", "fragrance"], "perfume"],
    [["bola", "bolalar", "chaqaloq", "baby", "дет"], "heart"],
    [["tirnoq", "lak", "manikyur", "pedikyur", "nail", "ногт"], "nails"],
    [["aksessuar", "cho'tka", "salfetka", "paxta", "taroq", "rezinka", "accessor", "расчес"], "bag"],
    [["tana", "sovun", "gel", "dush", "loson", "skrab", "dezodorant", "body", "soap", "shower", "wash", "yuv", "foam", "ko'pik", "ko‘pik", "koʻpik"], "bath"],
    [["oil", "moy", "масло", "yog'"], "drop"],
    [["aloe", "aloy", "leaf", "centella", "сентел", "барьер"], "leaf"],
  ];
  const iconOptions = [
    { key: "jar", label: "Krem" },
    { key: "drop", label: "Tomchi" },
    { key: "sun", label: "Quyosh" },
    { key: "sparkles", label: "Yulduz" },
    { key: "shampoo", label: "Shampun" },
    { key: "makeup", label: "Makyaj" },
    { key: "pill", label: "Dori" },
    { key: "heart", label: "Yurak" },
    { key: "perfume", label: "Atir" },
    { key: "leaf", label: "Barg" },
    { key: "bath", label: "Vanna" },
    { key: "gift", label: "Sovg‘a" },
  ];

  const normalizeName = (name) => String(name || "")
    .trim()
    .toLowerCase()
    .replace(/[’‘ʻʼ]/g, "'");

  window.categoryIconOptions = iconOptions;
  window.categoryIconForName = (name) => {
    const normalized = normalizeName(name);
    const match = rules.find(([keywords]) =>
      keywords.some((keyword) => normalized.includes(keyword))
    );
    return match?.[1] || "sparkles";
  };

  window.categoryIconHtml = (name, savedColor) => {
    const icon = Object.prototype.hasOwnProperty.call(iconPaths, name) ? name : "sparkles";
    const path = iconPaths[icon];
    const [background, defaultColor] = iconColors[icon] || iconColors.sparkles;
    const color = /^#[\da-f]{6}$/i.test(String(savedColor || "")) ? savedColor : defaultColor;
    return `<span class="category-icon-wrap" style="--icon-bg:${background};--icon-color:${color}" aria-hidden="true"><svg class="category-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">${path}</svg></span>`;
  };
})();
