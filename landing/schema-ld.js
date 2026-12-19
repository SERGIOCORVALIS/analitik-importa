(function () {
  var data = {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: "Analitik Importa",
    applicationCategory: "BusinessApplication",
    operatingSystem: "Web",
    inLanguage: "ru",
    url: "https://analitik-importa.ru/",
    description: "Кабинет селлера и аналитика импорта из Китая на маркетплейсы РФ.",
  };
  var el = document.createElement("script");
  el.type = "application/ld+json";
  el.text = JSON.stringify(data);
  document.head.appendChild(el);
})();
