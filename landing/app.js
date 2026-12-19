/**
 * Analitik Importa public landing.
 * Single registration path: modal → POST /api/register → HttpOnly cookie → cabinet.
 * Login: modal → POST /api/login → cookie. Reset: /api/password-reset/*.
 */
(function () {
  "use strict";

  var legal = window.AnalitikLegal;
  if (!legal) {
    console.error("AnalitikLegal missing — load legal-content.js first");
    return;
  }

  var STORAGE_KEY = "analitik_landing_lead_v1";
  var configReady = null;
  var submitBusy = false;

  var menuOpen = document.getElementById("menuOpen");
  var navFlyout = document.getElementById("navFlyout");
  var backdrop = document.getElementById("backdrop");
  var regModal = document.getElementById("regModal");
  var regClose = document.getElementById("regClose");
  var loginModal = document.getElementById("loginModal");
  var loginClose = document.getElementById("loginClose");
  var resetModal = document.getElementById("resetModal");
  var resetClose = document.getElementById("resetClose");
  var resetRequestForm = document.getElementById("resetRequestForm");
  var resetConfirmForm = document.getElementById("resetConfirmForm");
  var resetEmail = document.getElementById("resetEmail");
  var resetToken = document.getElementById("resetToken");
  var resetPassword = document.getElementById("resetPassword");
  var resetPassword2 = document.getElementById("resetPassword2");
  var resetLead = document.getElementById("resetLead");
  var resetRequestError = document.getElementById("resetRequestError");
  var resetRequestOk = document.getElementById("resetRequestOk");
  var resetConfirmError = document.getElementById("resetConfirmError");
  var resetConfirmOk = document.getElementById("resetConfirmOk");
  var resetRequestSubmit = document.getElementById("resetRequestSubmit");
  var resetConfirmSubmit = document.getElementById("resetConfirmSubmit");
  var docModal = document.getElementById("docModal");
  var docClose = document.getElementById("docClose");
  var docTitle = document.getElementById("docTitle");
  var docBody = document.getElementById("docBody");
  var heroForm = document.getElementById("heroTrialForm");
  var heroPhone = document.getElementById("heroPhone");
  var heroPhoneError = document.getElementById("heroPhoneError");
  var heroMarketing = document.getElementById("heroMarketing");
  var regForm = document.getElementById("regForm");
  var regEmail = document.getElementById("regEmail");
  var regPassword = document.getElementById("regPassword");
  var regPassword2 = document.getElementById("regPassword2");
  var regPhone = document.getElementById("regPhone");
  var regSubmit = document.getElementById("regSubmit");
  var regError = document.getElementById("regError");
  var regSuccess = document.getElementById("regSuccess");
  var regPd = document.getElementById("regPd");
  var regAgreement = document.getElementById("regAgreement");
  var regCross = document.getElementById("regCross");
  var regMarketing = document.getElementById("regMarketing");
  var loginForm = document.getElementById("loginForm");
  var loginEmail = document.getElementById("loginEmail");
  var loginPassword = document.getElementById("loginPassword");
  var loginError = document.getElementById("loginError");
  var loginSubmit = document.getElementById("loginSubmit");
  var sberIdLink = document.getElementById("sberIdLink");
  var sberBizLink = document.getElementById("sberBizLink");
  var sberNote = document.getElementById("sberNote");

  /** @type {HTMLElement | null} */
  var lastFocus = null;
  /** @type {"reg" | "login" | "reset" | "doc" | null} */
  var activeLayer = null;

  function digitsOnly(value) {
    return String(value || "").replace(/\D/g, "");
  }

  function formatPhone(raw) {
    var d = digitsOnly(raw);
    if (d.charAt(0) === "8") d = "7" + d.slice(1);
    if (d.charAt(0) !== "7") d = "7" + d;
    d = d.slice(0, 11);
    var out = "+7";
    if (d.length > 1) out += "(" + d.slice(1, 4);
    if (d.length >= 4) out += ")";
    if (d.length > 4) out += "-" + d.slice(4, 7);
    if (d.length > 7) out += "-" + d.slice(7, 9);
    if (d.length > 9) out += "-" + d.slice(9, 11);
    return out;
  }

  function isValidRuPhone(value) {
    var d = digitsOnly(value);
    if (d.charAt(0) === "8") d = "7" + d.slice(1);
    return d.length === 11 && d.charAt(0) === "7";
  }

  function phoneOkOrEmpty(value) {
    var d = digitsOnly(value);
    if (!d || d === "7") return true;
    return isValidRuPhone(value);
  }

  function isValidEmail(value) {
    var s = String(value || "").trim();
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s);
  }

  function apiUrl(path) {
    var base = (legal.API_BASE || "").replace(/\/$/, "");
    return base + path;
  }

  function applySupportEmail(email) {
    var value = String(email || "").trim();
    if (!value || value.indexOf("@") < 0) return;
    var links = document.querySelectorAll('a[href^="mailto:"]');
    for (var i = 0; i < links.length; i += 1) {
      links[i].setAttribute("href", "mailto:" + value);
      if ((links[i].textContent || "").indexOf("@") >= 0) {
        links[i].textContent = value;
      }
    }
  }

  function ensureConfig() {
    if (configReady) return configReady;
    configReady = fetch(apiUrl("/api/config"), { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("config " + r.status);
        return r.json();
      })
      .then(function (cfg) {
        legal.applyConfig(cfg || {});
        applySupportEmail(cfg && cfg.support_email);
        smtpReady = !!(cfg && cfg.smtp_ready);
        if (resetLead && resetRequestForm && !resetRequestForm.hidden) {
          resetLead.textContent = resetRequestLead();
        }
        syncSberLinks(cfg || {});
        bindCookieBanner(cfg || {});
        return cfg;
      })
      .catch(function () {
        // Fallback when opened without landing_server (file:// or plain static).
        if (!legal.DASHBOARD_URL) {
          legal.applyConfig({
            dashboard_url: "http://127.0.0.1:8502",
            account_url: "http://127.0.0.1:8502/account",
          });
        }
        syncSberLinks({ sber_id_ready: false, sber_biz_ready: false });
        return null;
      });
    return configReady;
  }

  function syncSberLinks(cfg) {
    var account = legal.ACCOUNT_URL || (legal.DASHBOARD_URL || "") + "/account";
    if (sberIdLink) {
      sberIdLink.href = account + "?from=landing&sber=id";
    }
    if (sberBizLink) {
      sberBizLink.href = account + "?from=landing&sber=biz";
    }
    if (sberNote) {
      if (cfg && (cfg.sber_id_ready || cfg.sber_biz_ready)) {
        sberNote.textContent =
          "Переход в кабинет: при настроенных ключах Сбера откроется OAuth, иначе — вход по email.";
      } else {
        sberNote.textContent =
          "Сбер ID не настроен в окружении — откроется страница входа кабинета с пояснением. Используйте email и пароль.";
      }
    }
  }

  function bindPhoneMask(input) {
    if (!input) return;
    input.addEventListener("input", function () {
      var start = input.selectionStart;
      var before = input.value;
      input.value = formatPhone(input.value);
      if (document.activeElement === input && start != null) {
        var delta = input.value.length - before.length;
        var pos = Math.max(0, start + delta);
        try {
          input.setSelectionRange(pos, pos);
        } catch (_) { /* ignore */ }
      }
      syncRegSubmit();
    });
    input.addEventListener("focus", function () {
      if (!digitsOnly(input.value)) input.value = "+7(";
    });
  }

  function setBackdrop(on) {
    backdrop.hidden = !on;
  }

  function setBodyLock(on) {
    document.body.classList.toggle("modal-open", on);
  }

  function anyModalOpen() {
    return (
      (regModal && !regModal.hidden) ||
      (loginModal && !loginModal.hidden) ||
      (resetModal && !resetModal.hidden) ||
      (docModal && !docModal.hidden)
    );
  }

  function focusables(root) {
    return Array.prototype.slice
      .call(
        root.querySelectorAll(
          'a[href], button:not([disabled]), textarea, input:not([disabled]), select, [tabindex]:not([tabindex="-1"])'
        )
      )
      .filter(function (el) {
        return el.offsetParent !== null || el === document.activeElement;
      });
  }

  function syncMenuAria() {
    if (!menuOpen || !navFlyout) return;
    var open =
      navFlyout.matches(":hover") ||
      navFlyout.contains(document.activeElement);
    menuOpen.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function openReg(prefillPhone) {
    trackEvent("register_open");
    if (loginModal && !loginModal.hidden) closeLogin(true);
    if (resetModal && !resetModal.hidden) closeReset(true);
    lastFocus = document.activeElement;
    activeLayer = "reg";
    if (regError) {
      regError.hidden = true;
      regError.textContent = "";
    }
    if (regSuccess) {
      regSuccess.hidden = true;
      regSuccess.textContent = "";
    }
    if (prefillPhone) regPhone.value = formatPhone(prefillPhone);
    else if (heroPhone && heroPhone.value) regPhone.value = formatPhone(heroPhone.value);
    if (heroMarketing && heroMarketing.checked) regMarketing.checked = true;
    regModal.hidden = false;
    setBackdrop(true);
    setBodyLock(true);
    syncRegSubmit();
    window.setTimeout(function () {
      (regEmail || regPhone).focus();
    }, 10);
  }

  function closeReg(skipFocus) {
    regModal.hidden = true;
    if (activeLayer === "reg") activeLayer = null;
    if (!anyModalOpen()) {
      setBackdrop(false);
      setBodyLock(false);
    }
    if (!skipFocus && lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
  }

  function closeReset(skipFocus) {
    if (!resetModal) return;
    resetModal.hidden = true;
    if (activeLayer === "reset") activeLayer = null;
    if (!anyModalOpen()) {
      setBackdrop(false);
      setBodyLock(false);
    }
    if (!skipFocus && lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
  }

  var smtpReady = false;

  function resetRequestLead() {
    if (smtpReady) {
      return "Укажите email — если аккаунт есть, отправим ссылку на 60 минут.";
    }
    return "Укажите email. Сейчас SMTP не настроен: письмо не уйдёт, даже если аккаунт есть.";
  }

  function openReset(token) {
    if (regModal && !regModal.hidden) closeReg(true);
    if (loginModal && !loginModal.hidden) closeLogin(true);
    lastFocus = document.activeElement;
    activeLayer = "reset";
    var hasToken = Boolean(String(token || "").trim());
    if (resetRequestForm) resetRequestForm.hidden = hasToken;
    if (resetConfirmForm) resetConfirmForm.hidden = !hasToken;
    if (resetLead) {
      resetLead.textContent = hasToken
        ? "Задайте новый пароль не короче 10 символов."
        : resetRequestLead();
    }
    if (resetToken) resetToken.value = hasToken ? String(token).trim() : "";
    if (resetRequestError) {
      resetRequestError.hidden = true;
      resetRequestError.textContent = "";
    }
    if (resetRequestOk) {
      resetRequestOk.hidden = true;
      resetRequestOk.textContent = "";
    }
    if (resetConfirmError) {
      resetConfirmError.hidden = true;
      resetConfirmError.textContent = "";
    }
    if (resetConfirmOk) {
      resetConfirmOk.hidden = true;
      resetConfirmOk.textContent = "";
    }
    resetModal.hidden = false;
    setBackdrop(true);
    setBodyLock(true);
    window.setTimeout(function () {
      if (hasToken && resetPassword) resetPassword.focus();
      else if (resetEmail) resetEmail.focus();
    }, 10);
  }

  function openLogin() {
    trackEvent("login_open");
    if (regModal && !regModal.hidden) closeReg(true);
    if (resetModal && !resetModal.hidden) closeReset(true);
    lastFocus = document.activeElement;
    activeLayer = "login";
    loginError.hidden = true;
    loginModal.hidden = false;
    setBackdrop(true);
    setBodyLock(true);
    window.setTimeout(function () {
      loginEmail.focus();
    }, 10);
  }

  function closeLogin(skipFocus) {
    loginModal.hidden = true;
    if (activeLayer === "login") activeLayer = null;
    if (!anyModalOpen()) {
      setBackdrop(false);
      setBodyLock(false);
    }
    if (!skipFocus && lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
  }

  function escapeHtml(text) {
    return String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderDocBody(raw) {
    var blocks = String(raw || "").replace(/\r\n/g, "\n").trim().split(/\n{2,}/);
    var html = [];
    blocks.forEach(function (block) {
      var lines = block.split("\n").map(function (l) {
        return l.trim();
      });
      if (!lines[0]) return;
      if (lines[0].indexOf("## ") === 0 && lines.length === 1) {
        html.push("<h3>" + escapeHtml(lines[0].slice(3)) + "</h3>");
        return;
      }
      if (lines.every(function (l) {
        return l.indexOf("- ") === 0;
      })) {
        html.push(
          "<ul>" +
            lines
              .map(function (l) {
                return "<li>" + escapeHtml(l.slice(2)) + "</li>";
              })
              .join("") +
            "</ul>"
        );
        return;
      }
      if (lines[0].indexOf("## ") === 0) {
        html.push("<h3>" + escapeHtml(lines[0].slice(3)) + "</h3>");
        lines = lines.slice(1);
      }
      html.push("<p>" + escapeHtml(lines.join(" ")) + "</p>");
    });
    return html.join("");
  }

  function openDoc(key) {
    var doc = legal.DOCUMENTS[key];
    if (!doc) return;
    lastFocus = document.activeElement;
    activeLayer = "doc";
    docTitle.textContent = doc.title;
    docBody.innerHTML = renderDocBody(doc.body);
    docModal.hidden = false;
    setBackdrop(true);
    setBodyLock(true);
    docClose.focus();
  }

  function goToSection(hash) {
    var id = String(hash || "").replace(/^#/, "");
    if (!id) return;
    var el = document.getElementById(id);
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    el.classList.add("section-flash");
    window.setTimeout(function () {
      el.classList.remove("section-flash");
    }, 1200);
    if (menuOpen) menuOpen.blur();
    if (document.activeElement && document.activeElement.blur) {
      try {
        document.activeElement.blur();
      } catch (_) { /* ignore */ }
    }
  }

  function closeDoc() {
    docModal.hidden = true;
    if (activeLayer === "doc") {
      activeLayer =
        loginModal && !loginModal.hidden
          ? "login"
          : regModal && !regModal.hidden
            ? "reg"
            : null;
    }
    if (!anyModalOpen()) {
      setBackdrop(false);
      setBodyLock(false);
      if (lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
    } else if (loginModal && !loginModal.hidden) {
      loginEmail.focus();
    } else if (regModal && !regModal.hidden) {
      (regEmail || regPhone).focus();
    }
  }

  function closeTopLayer() {
    if (docModal && !docModal.hidden) {
      closeDoc();
      return;
    }
    if (loginModal && !loginModal.hidden) {
      closeLogin();
      return;
    }
    if (resetModal && !resetModal.hidden) {
      closeReset();
      return;
    }
    if (regModal && !regModal.hidden) closeReg();
  }

  function syncRegSubmit() {
    if (!regSubmit) return;
    var ok =
      isValidEmail(regEmail && regEmail.value) &&
      String(regPassword && regPassword.value || "").length >= 10 &&
      String(regPassword2 && regPassword2.value || "") === String(regPassword && regPassword.value || "") &&
      phoneOkOrEmpty(regPhone.value) &&
      regPd.checked &&
      regAgreement.checked &&
      regCross.checked &&
      !submitBusy;
    regSubmit.disabled = !ok;
  }

  function showRegError(msg) {
    if (regSuccess) {
      regSuccess.hidden = true;
      regSuccess.textContent = "";
    }
    regError.textContent = msg;
    regError.hidden = false;
  }

  function showRegSuccess(msg) {
    regError.hidden = true;
    regError.textContent = "";
    if (regSuccess) {
      regSuccess.textContent = msg;
      regSuccess.hidden = false;
    }
  }

  function saveLead(payload) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch (_) { /* private mode */ }
  }

  function goToCabinetUrl(url) {
    window.location.href = url;
  }

  var csrfToken = "";

  function ensureCsrf() {
    return fetch(apiUrl("/api/csrf"), { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("csrf " + r.status);
        return r.json();
      })
      .then(function (data) {
        csrfToken = String((data && data.token) || "");
        if (!csrfToken) throw new Error("CSRF token missing");
        return csrfToken;
      });
  }

  function postJson(path, body) {
    return ensureCsrf().then(function () {
      return fetch(apiUrl(path), {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
        credentials: "same-origin",
        body: JSON.stringify(body),
      }).then(function (r) {
        return r.json().then(function (data) {
          return { status: r.status, data: data || {} };
        });
      });
    });
  }

  var UTM_KEY = "analitik_utm_first_touch_v1";
  var UTM_LAST_KEY = "analitik_utm_last_touch_v1";

  function readQueryUtm() {
    var params = new URLSearchParams(window.location.search);
    return {
      utm_source: String(params.get("utm_source") || "").trim().slice(0, 120),
      utm_medium: String(params.get("utm_medium") || "").trim().slice(0, 120),
      utm_campaign: String(params.get("utm_campaign") || "").trim().slice(0, 120),
      utm_content: String(params.get("utm_content") || "").trim().slice(0, 120),
    };
  }

  function utmHasValue(utm) {
    return !!(utm && (utm.utm_source || utm.utm_campaign || utm.utm_medium || utm.utm_content));
  }

  function emptyUtm() {
    return { utm_source: "", utm_medium: "", utm_campaign: "", utm_content: "" };
  }

  function firstTouchUtm() {
    var fromQuery = readQueryUtm();
    var hasQuery = utmHasValue(fromQuery);
    try {
      var stored = JSON.parse(localStorage.getItem(UTM_KEY) || "null");
      if (utmHasValue(stored)) {
        return stored;
      }
      if (hasQuery) {
        localStorage.setItem(UTM_KEY, JSON.stringify(fromQuery));
        return fromQuery;
      }
    } catch (_) { /* private mode */ }
    return hasQuery ? fromQuery : emptyUtm();
  }

  function lastTouchUtm() {
    var fromQuery = readQueryUtm();
    try {
      if (utmHasValue(fromQuery)) {
        localStorage.setItem(UTM_LAST_KEY, JSON.stringify(fromQuery));
        return fromQuery;
      }
      var stored = JSON.parse(localStorage.getItem(UTM_LAST_KEY) || "null");
      if (utmHasValue(stored)) return stored;
    } catch (_) { /* private mode */ }
    return firstTouchUtm();
  }

  function trackEvent(eventName) {
    var utm = firstTouchUtm();
    fetch(apiUrl("/api/event"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        event: eventName,
        path: window.location.pathname || "/",
        utm: utm,
      }),
    }).catch(function () { /* telemetry must not break the vitrine */ });
  }

  function marketingConsentGranted() {
    try {
      return localStorage.getItem("analitik_marketing_cookie") === "1";
    } catch (_) {
      return false;
    }
  }

  function loadMetrika(counterId) {
    var id = String(counterId || "").trim();
    if (!id || !marketingConsentGranted()) return;
    if (window.ym) {
      window.ym(Number(id), "init", { clickmap: true, trackLinks: true, accurateTrackBounce: true });
      return;
    }
    var s = document.createElement("script");
    s.src = "https://mc.yandex.ru/metrika/tag.js";
    s.async = true;
    s.onload = function () {
      if (window.ym) {
        window.ym(Number(id), "init", { clickmap: true, trackLinks: true, accurateTrackBounce: true });
      }
    };
    document.head.appendChild(s);
  }

  function bindCookieBanner(cfg) {
    var banner = document.getElementById("cookieBanner");
    if (!banner) return;
    var stored = null;
    try {
      stored = localStorage.getItem("analitik_marketing_cookie");
    } catch (_) { /* private mode */ }
    if (stored === null) banner.hidden = false;
    var accept = document.getElementById("cookieAccept");
    var decline = document.getElementById("cookieDecline");
    function save(flag) {
      try {
        localStorage.setItem("analitik_marketing_cookie", flag ? "1" : "0");
      } catch (_) { /* ignore */ }
      banner.hidden = true;
      if (flag) loadMetrika(cfg && cfg.metrika_id);
    }
    if (accept) accept.addEventListener("click", function () { save(true); });
    if (decline) decline.addEventListener("click", function () { save(false); });
    if (stored === "1") loadMetrika(cfg && cfg.metrika_id);
  }

  // —— Events (bound once)
  if (navFlyout) {
    navFlyout.addEventListener("mouseenter", syncMenuAria);
    navFlyout.addEventListener("mouseleave", syncMenuAria);
    navFlyout.addEventListener("focusin", syncMenuAria);
    navFlyout.addEventListener("focusout", function () {
      window.setTimeout(syncMenuAria, 0);
    });
    navFlyout.querySelectorAll(".nav-menu a[href^='#']").forEach(function (a) {
      a.addEventListener("click", function (ev) {
        ev.preventDefault();
        goToSection(a.getAttribute("href"));
      });
    });
  }

  backdrop.addEventListener("click", closeTopLayer);
  regClose.addEventListener("click", function () {
    closeReg();
  });
  loginClose.addEventListener("click", function () {
    closeLogin();
  });
  if (resetClose) {
    resetClose.addEventListener("click", function () {
      closeReset();
    });
  }
  docClose.addEventListener("click", closeDoc);

  document.querySelectorAll("[data-open-reg]").forEach(function (el) {
    el.addEventListener("click", function () {
      if (el.hasAttribute("data-close-login")) closeLogin(true);
      trackEvent("cta_register");
      openReg();
    });
  });

  document.querySelectorAll("[data-open-login]").forEach(function (el) {
    el.addEventListener("click", function (ev) {
      ev.preventDefault();
      trackEvent("cta_login");
      if (el.hasAttribute("data-close-reset")) closeReset(true);
      openLogin();
    });
  });

  document.querySelectorAll("[data-open-reset]").forEach(function (el) {
    el.addEventListener("click", function (ev) {
      ev.preventDefault();
      openReset("");
    });
  });

  document.querySelectorAll("[data-doc]").forEach(function (el) {
    el.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      openDoc(el.getAttribute("data-doc"));
    });
  });

  document.querySelectorAll('a[href*="/privacy"], a[href*="/agreement"]').forEach(function (a) {
    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      var href = a.getAttribute("href") || "";
      openDoc(href.indexOf("agreement") >= 0 ? "user_agreement" : "privacy_policy");
    });
  });

  function onSberClick(ev, kind) {
    ev.preventDefault();
    ensureConfig().then(function () {
      var account = legal.ACCOUNT_URL || (legal.DASHBOARD_URL || "") + "/account";
      goToCabinetUrl(account + "?from=landing&sber=" + encodeURIComponent(kind));
    });
  }
  if (sberIdLink) {
    sberIdLink.addEventListener("click", function (ev) {
      onSberClick(ev, "id");
    });
  }
  if (sberBizLink) {
    sberBizLink.addEventListener("click", function (ev) {
      onSberClick(ev, "biz");
    });
  }

  bindPhoneMask(heroPhone);
  bindPhoneMask(regPhone);

  [regEmail, regPassword, regPassword2, regPd, regAgreement, regCross, regMarketing, regPhone].forEach(
    function (el) {
      if (!el) return;
      el.addEventListener("change", syncRegSubmit);
      el.addEventListener("input", syncRegSubmit);
    }
  );

  if (heroForm) {
    heroForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (!phoneOkOrEmpty(heroPhone.value)) {
        heroPhoneError.hidden = false;
        heroPhone.focus();
        return;
      }
      heroPhoneError.hidden = true;
      openReg(
        digitsOnly(heroPhone.value) && digitsOnly(heroPhone.value) !== "7"
          ? heroPhone.value
          : ""
      );
    });
  }

  // —— Single registration path (no silent redirect without API)
  if (regForm) {
    regForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      if (submitBusy) return;

      var email = String(regEmail && regEmail.value || "").trim();
      var password = String(regPassword && regPassword.value || "");
      var password2 = String(regPassword2 && regPassword2.value || "");

      if (!isValidEmail(email)) {
        showRegError("Укажите корректный email.");
        if (regEmail) regEmail.focus();
        return;
      }
      if (password.length < 10) {
        showRegError("Пароль не короче 10 символов.");
        if (regPassword) regPassword.focus();
        return;
      }
      if (password !== password2) {
        showRegError("Пароли не совпадают.");
        if (regPassword2) regPassword2.focus();
        return;
      }
      if (!phoneOkOrEmpty(regPhone.value)) {
        showRegError("Укажите корректный номер телефона РФ или очистите поле.");
        regPhone.focus();
        return;
      }
      if (!regPd.checked || !regAgreement.checked || !regCross.checked) {
        showRegError("Отметьте все обязательные согласия (*).");
        return;
      }

      var phoneDigits = digitsOnly(regPhone.value);
      if (phoneDigits === "7") phoneDigits = "";
      var payload = {
        email: email,
        password: password,
        password2: password2,
        phone: phoneDigits.length === 11 ? phoneDigits : "",
        consents: {
          pd_processing: true,
          pd_storage: true,
          user_agreement: true,
          privacy_policy: true,
          cross_border: true,
          marketing: !!regMarketing.checked,
        },
        document_version: legal.DOCUMENT_VERSION,
        created_at: new Date().toISOString(),
        utm: firstTouchUtm(),
        last_utm: lastTouchUtm(),
      };

      submitBusy = true;
      syncRegSubmit();
      regSubmit.textContent = "Создаём…";
      regError.hidden = true;
      regError.textContent = "";
      if (regSuccess) {
        regSuccess.hidden = true;
        regSuccess.textContent = "";
      }

      ensureConfig()
        .then(function () {
          return postJson("/api/register", payload);
        })
        .then(function (res) {
          if (!res.data.ok || !res.data.cabinet_url) {
            throw new Error((res.data && res.data.error) || "Не удалось создать аккаунт.");
          }
          saveLead({
            email: email,
            phone: payload.phone,
            marketing: payload.consents.marketing,
            document_version: payload.document_version,
            created_at: payload.created_at,
          });
          showRegSuccess("Аккаунт создан. Открываем кабинет…");
          window.setTimeout(function () {
            goToCabinetUrl(res.data.cabinet_url);
          }, 400);
        })
        .catch(function (err) {
          submitBusy = false;
          regSubmit.textContent = "Создать кабинет";
          syncRegSubmit();
          var msg =
            err && err.message
              ? err.message
              : "Сервер регистрации недоступен. Запустите python scripts/landing_server.py";
          if (/Failed to fetch|NetworkError|config /i.test(String(msg))) {
            msg =
              "API регистрации недоступен. Откройте витрину через python scripts/landing_server.py (порт 8501).";
          }
          showRegError(msg);
        });
    });
  }

  if (loginForm) {
    loginForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      if (submitBusy) return;

      var email = String(loginEmail.value || "").trim();
      var password = String(loginPassword.value || "");
      if (!isValidEmail(email)) {
        loginError.textContent = "Укажите корректный email.";
        loginError.hidden = false;
        loginEmail.focus();
        return;
      }
      if (!password) {
        loginError.textContent = "Введите пароль.";
        loginError.hidden = false;
        loginPassword.focus();
        return;
      }

      submitBusy = true;
      if (loginSubmit) loginSubmit.disabled = true;
      loginError.hidden = true;

      ensureConfig()
        .then(function () {
          return postJson("/api/login", { email: email, password: password, last_utm: lastTouchUtm() });
        })
        .then(function (res) {
          if (!res.data.ok || !res.data.cabinet_url) {
            throw new Error((res.data && res.data.error) || "Не удалось войти.");
          }
          goToCabinetUrl(res.data.cabinet_url);
        })
        .catch(function (err) {
          submitBusy = false;
          if (loginSubmit) loginSubmit.disabled = false;
          var msg =
            err && err.message
              ? err.message
              : "Сервер входа недоступен. Запустите python scripts/landing_server.py";
          if (/Failed to fetch|NetworkError/i.test(String(msg))) {
            msg =
              "API входа недоступен. Откройте витрину через python scripts/landing_server.py (порт 8501).";
          }
          loginError.textContent = msg;
          loginError.hidden = false;
        });
    });
  }

  if (resetRequestForm) {
    resetRequestForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (submitBusy) return;
      var email = String(resetEmail && resetEmail.value || "").trim();
      if (!isValidEmail(email)) {
        resetRequestError.textContent = "Укажите корректный email.";
        resetRequestError.hidden = false;
        return;
      }
      submitBusy = true;
      if (resetRequestSubmit) resetRequestSubmit.disabled = true;
      resetRequestError.hidden = true;
      ensureConfig()
        .then(function () {
          return postJson("/api/password-reset/request", { email: email });
        })
        .then(function (res) {
          submitBusy = false;
          if (resetRequestSubmit) resetRequestSubmit.disabled = false;
          if (!res.data.ok) {
            throw new Error((res.data && res.data.error) || "Не удалось отправить запрос.");
          }
          resetRequestOk.textContent =
            res.data.message ||
            "Если аккаунт с таким email существует, запрос на сброс принят.";
          resetRequestOk.hidden = false;
        })
        .catch(function (err) {
          submitBusy = false;
          if (resetRequestSubmit) resetRequestSubmit.disabled = false;
          resetRequestError.textContent =
            (err && err.message) || "Сервер сброса пароля недоступен.";
          resetRequestError.hidden = false;
        });
    });
  }

  if (resetConfirmForm) {
    resetConfirmForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (submitBusy) return;
      var token = String(resetToken && resetToken.value || "").trim();
      var password = String(resetPassword && resetPassword.value || "");
      var password2 = String(resetPassword2 && resetPassword2.value || "");
      if (password.length < 10) {
        resetConfirmError.textContent = "Пароль не короче 10 символов.";
        resetConfirmError.hidden = false;
        return;
      }
      if (password !== password2) {
        resetConfirmError.textContent = "Пароли не совпадают.";
        resetConfirmError.hidden = false;
        return;
      }
      submitBusy = true;
      if (resetConfirmSubmit) resetConfirmSubmit.disabled = true;
      resetConfirmError.hidden = true;
      postJson("/api/password-reset/confirm", {
        token: token,
        password: password,
        password2: password2,
      })
        .then(function (res) {
          submitBusy = false;
          if (resetConfirmSubmit) resetConfirmSubmit.disabled = false;
          if (!res.data.ok) {
            throw new Error((res.data && res.data.error) || "Не удалось обновить пароль.");
          }
          resetConfirmOk.textContent = res.data.message || "Пароль обновлён. Войдите с новым паролем.";
          resetConfirmOk.hidden = false;
          try {
            var url = new URL(window.location.href);
            url.searchParams.delete("reset");
            window.history.replaceState({}, "", url.pathname + url.search);
          } catch (_) { /* ignore */ }
        })
        .catch(function (err) {
          submitBusy = false;
          if (resetConfirmSubmit) resetConfirmSubmit.disabled = false;
          resetConfirmError.textContent =
            (err && err.message) || "Сервер сброса пароля недоступен.";
          resetConfirmError.hidden = false;
        });
    });
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      closeTopLayer();
      return;
    }
    if (ev.key !== "Tab" || !anyModalOpen()) return;
    var root = !docModal.hidden
      ? docModal
      : loginModal && !loginModal.hidden
        ? loginModal
        : resetModal && !resetModal.hidden
          ? resetModal
          : regModal;
    var nodes = focusables(root);
    if (!nodes.length) return;
    var first = nodes[0];
    var last = nodes[nodes.length - 1];
    if (ev.shiftKey && document.activeElement === first) {
      ev.preventDefault();
      last.focus();
    } else if (!ev.shiftKey && document.activeElement === last) {
      ev.preventDefault();
      first.focus();
    }
  });

  syncRegSubmit();
  syncMenuAria();
  ensureConfig();
  firstTouchUtm();
  lastTouchUtm();
  trackEvent("pageview");
  if ((window.location.hash || "") === "#pricing") trackEvent("pricing_view");
  document.querySelectorAll('a[href="#pricing"]').forEach(function (el) {
    el.addEventListener("click", function () {
      trackEvent("pricing_view");
    });
  });
  try {
    var resetFromUrl = new URLSearchParams(window.location.search).get("reset");
    if (resetFromUrl) openReset(resetFromUrl);
  } catch (_) { /* ignore */ }
})();
