# RITA STUDIO · Implementation handoff

## Load order

Apply to `web/index.html` and all 12 `web/pages/*.html` documents, including Layers. Replace the existing Inter and icon links. Use the Latin and Cyrillic subsets Google Fonts serves for these families. Keep the existing early theme restore script and default to `<html lang="en" data-theme="dark">` alongside the current mode and shell attributes.

```html
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600;700&amp;family=JetBrains+Mono:wght@400;500;600&amp;family=Unbounded:wght@500;600;700;800&amp;display=swap"/>
<link rel="icon" type="image/svg+xml" href="/assets/rita-favicon.svg"/>
<link rel="stylesheet" href="/rita-theme.css"/>
```

Place the final link **after all existing styles**. Move body style blocks and the Marketing stylesheet into the head before that link, preserving their order. Keep `app.css` or `base.css`, `shell.css` and page CSS. Layers has embedded styles only. Use one `main` per page, removing the duplicate opening tag after the subpage topbar. Use `RITA STUDIO` for the document title with the localized tool name as a suffix.

## Shared shell

Replace the existing rail. Keep its sibling `#ohMenu`, the theme and settings entries, the studios panel, overlays and all three model menus. Keep Layers full screen with `#lyBack` and its existing canvas geometry. It has no shared rail, topbar or chrome script.

```html
<aside id="sb">
  <a class="rail-logo" href="/studio" aria-label="RITA STUDIO" data-tip="RITA STUDIO">
    <img src="/assets/rita-logo.svg" width="36" height="36" alt=""/>
  </a>
  <a class="rail-btn" href="/studio/assets" id="ohAssets" aria-label="Assets" data-tip="Assets">
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>
    <span>Assets</span>
  </a>
  <div class="rail-spacer"></div>
  <button type="button" class="rail-avatar" id="ohMenuBtn" onclick="ohToggleMenu(event)" aria-label="Menu" data-tip="Menu" aria-haspopup="true" aria-controls="ohMenu" aria-expanded="false">
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>
  </button>
</aside>
```

Replace the complete topbar including `.gh-link`. Retain the current Docs destination until RITA has its own documentation. Preserve the seven navigation items in this order for the compact grid.

```html
<header class="topbar">
  <a class="vn-brand" href="/studio" data-no-i18n>RITA STUDIO</a>
  <nav class="vnav" id="vnav" aria-label="Studio tools">
    <a class="vn-item" data-kind="image" href="/studio?kind=image" onclick="ohGo(event,'image')">Image</a>
    <a class="vn-item" data-kind="video" href="/studio?kind=video" onclick="ohGo(event,'video')">Video</a>
    <a class="vn-item" data-kind="audio" href="/studio?kind=audio" onclick="ohGo(event,'audio')">Audio</a>
    <a class="vn-item" data-page="agent" href="/studio/agent">AI Agent</a>
    <button type="button" class="vn-item" id="nav-studios" aria-haspopup="true" aria-controls="studiosPanel" aria-expanded="false" onclick="llmrToggleStudios(event)">Studios</button>
    <a class="vn-item" id="nav-cli" href="/studio/mcp-cli">CLI &amp; MCP</a>
    <a class="vn-item" id="nav-docs" href="https://videorouter.sh/open-higgsfield/docs" target="_blank" rel="noopener">Docs</a>
  </nav>
  <div class="rita-topbar-actions">
    <a class="rita-site-link" href="https://rita.studio/" target="_blank" rel="noopener" aria-label="rita.studio" data-no-i18n>
      <span>rita.studio</span>
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 19 19 5M6 5h13v13"/></svg>
    </a>
    <div id="ritaLangSwitch" class="rita-lang-switch" role="group" aria-label="Language" data-no-i18n>
      <button type="button" data-lang="en" lang="en" aria-label="English" aria-pressed="true" onclick="ohSetLang('en')">EN</button>
      <button type="button" data-lang="ru" lang="ru" aria-label="Русский" aria-pressed="false" onclick="ohSetLang('ru')">RU</button>
    </div>
    <button id="ritaThemeBtn" type="button" class="rita-theme-btn" aria-label="Toggle theme" title="Toggle theme" onclick="ohToggleTheme()">
      <svg class="rita-sun" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>
      <svg class="rita-moon" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M20.8 14.3A9 9 0 0 1 9.7 3.2a9 9 0 1 0 11.1 11.1Z"/></svg>
    </button>
  </div>
</header>
```

- In `web/js/i18n.js`, keep the translation pass, `oh_lang`, `window.ohLang` and `ohSetLang`. Set `document.documentElement.lang` and each segment’s `aria-pressed` from the resolved locale on load. Use `button.dataset.lang === window.ohLang`. Skip redundant reloads when pressing the active segment. Replace the globe with a translated “Language” label if retaining the full locale list in the menu. Keep EN and RU visible in the header.
- In `web/chrome.js`, keep `ohToggleTheme()` and `llmr-theme` shared by both theme buttons. CSS shows the icon for the destination theme. Mirror `#ohMenu.open` on `#ohMenuBtn[aria-expanded]` including outside click and Escape. Preserve `.active`, `.open`, `.km-open`, `.in-card`, `[hidden]`, view filters and inline visibility changes.
- Keep the wordmark dot in CSS. At 980px and below the rail actions move beside the navigation. At 720px and below the nav uses two rows. Use `--tb-h` for offsets. Short labels matter, especially Russian **Справка**. Use line icons for the panel heading, style and seed controls. Remove the emoji placeholders in Shorts’ `pUse()` and leave the two decorative `.pic` elements empty for the photo backgrounds.

## Image studio and copy

Use existing photo assets. Keep the hero under `#stGenView` before the composer. With no images the brief sits below the contact sheet. Desktop history retains the floating composer. Small screens use document flow for the image form. Keep mobile video’s compact composer and settings sheet.

```html
<div class="st-hero" id="stHero">
  <div class="st-hero-cards" aria-hidden="true">
    <span style="--img:url(/assets/studios/mkt-2.jpg)"></span>
    <span style="--img:url(/assets/studios/ads-2.jpg)"></span>
    <span style="--img:url(/assets/studios/mkt-1.jpg)"></span>
    <span style="--img:url(/assets/studios/faceless-1.jpg)"></span>
  </div>
  <h2>We cook content.<br><em>We create worlds.</em></h2>
  <p>Describe the shot or add a reference to start.</p>
</div>
```

Translate both headline text nodes separately in the RU dictionary. Include `data-tip`, `data-label` and `data-placeholder` alongside the existing translated attributes. Keep button text, title and accessible name in sync. Video reads the Generate label from `title`.

| English | Русский |
|---|---|
| We cook content. | Готовим контент. |
| We create worlds. | Создаём миры. |
| Describe the shot or add a reference to start. | Опишите кадр или добавьте референс. |
| Studio tools · Image · Video · Audio | Инструменты студии · Изображение · Видео · Аудио |
| AI Agent · Studios · CLI & MCP · Docs | ИИ-агент · Студии · CLI и MCP · Справка |
| Assets · Menu · Settings | Файлы · Меню · Настройки |
| Language · Toggle theme | Язык · Сменить тему |
| Describe the subject, light and framing… | Опишите объект, свет и композицию… |
| Prompt · Reference · First frame · Last frame | Описание · Референс · Первый кадр · Последний кадр |
| Model · Change · Aspect · Length · Resolution | Модель · Сменить · Формат · Длительность · Разрешение |
| Generate · Generating… · Try again | Создать · Создаём… · Повторить |
| Your work · History · How it works | Ваши работы · История · Как это работает |
| Filter · View · Refresh | Фильтр · Вид · Обновить |
| No work yet | Пока нет работ |
| Your first image or video will appear here. | Здесь появится ваше первое изображение или видео. |
| What are we shooting? | Что снимаем? |
| Add an API key · Save and continue · Get a key | Добавьте API-ключ · Сохранить и продолжить · Получить ключ |

## API key dialog and QA

Section 06 of `web/rita-theme.css` contains the complete dialog CSS, including the fixed `.oh-key` scrim, scrollable `.oh-key-card`, icon, input, submit, disabled, alert and provider link. Remove only the legacy `var CSS` string and `#ohKeyStyle` injection in `web/chrome.js` once the stylesheet loads everywhere. Keep the existing markup, `#ohKeyTitle`, `#ohKeyInput`, dialog semantics, provider URL, password handling and retry flow. Focus the input on open, trap focus inside, return it to the trigger on close. Use “Enter your {0} API key.” / “Введите API-ключ {0}.” with the provider name as a parameter.

Check both locales and themes at 320, 390, 768, 1024 and 1440px. Exercise keyboard focus, menu dismissal, uploads, the model flyout, long model names, video sheet, gallery filters and all three grid sizes. Verify Layers selection and zoom on a real image. Keep media and mask geometry independent of theme.
