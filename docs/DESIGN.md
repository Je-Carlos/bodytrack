# BodyTrack — Design system

Status: proposta v0.1, sujeita à validação visual. Este documento complementa AGENTS.md e não altera regras de produto, arquitetura ou ciência.

## 1. Direção de produto

BodyTrack é um aplicativo pessoal de acompanhamento corporal, privado, self-hosted e conectado a uma balança BLE. A experiência deve comunicar clareza, autonomia e continuidade, sem gamificar o peso ou julgar corpos.

Direção: **Vital Precision** — bem-estar editorial com precisão analítica. Inspirar-se na serenidade do Oura, na organização do Linear e na legibilidade do Apple Health. Não copiar marcas, telas ou ativos. A UI é o produto, não uma landing page.

Princípios: informação antes de ornamento; peso oficial como foco; evolução contextualizada; dados locais como benefício; ausência de dados explícita; navegação familiar no iPhone. Tom pt-BR direto, neutro e não moralizante.

## 2. Tokens

| Token | Claro | Escuro |
|---|---|---|
| `canvas` | `#F3F5F0` | `#101713` |
| `surface` | `#FFFFFF` | `#19231E` |
| `surface-muted` | `#E8EDE6` | `#223029` |
| `ink` | `#172B24` | `#F0F5ED` |
| `muted` | `#53665C` | `#A9B9AE` |
| `border` | `#D9E2DA` | `#34443A` |
| `primary` | `#17644D` | `#A9E5C0` |
| `on-primary` | `#FFFFFF` | `#102A1C` |
| `hero` | `#173D30` | `#173D30` |
| `hero-ink` | `#F2F8EE` | `#F2F8EE` |
| `accent` | `#C6EFA3` | `#C6EFA3` |
| `warning` | `#86540C` | `#F2C778` |
| `danger` | `#A42D39` | `#FFADB4` |
| `chart-weight` | `#17644D` | `#A9E5C0` |
| `chart-average` | `#78604C` | `#E6C3A2` |

Use CSS custom properties + Tailwind v4 `@theme inline`. Validate every actual foreground/background pairing (WCAG AA: 4.5:1 for normal text, 3:1 for large text and relevant non-text controls); do not assume the entire palette automatically passes. Accent lime only with dark foreground or on dark hero. Color alone never communicates state, classification or direction of weight change.

Typography: system stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`) first; optional locally hosted licensed Manrope for display after approval, no remote font calls. Weight values 52–64px desktop / 44–56px mobile, unit 18–24px; page titles 30–36px / 26–30px; section titles 18–20px; body 15–16px; metadata 12–14px. Tabular numerals, locale pt-BR, no gratuitous all caps.

Spacing: 4/8/12/16/24/32/48 px. Radius: 10px controls, 16px panels, 24px hero. Borders preferred to shadows; subtle shadow only for overlay/elevation. No glassmorphism, decorative gradients or repeated pill cards. One distinct primary action per context; 44px minimum touch targets. Inline SVG line icons with 1.75–2px stroke; decorative icons aria-hidden; icon-only actions named.

## 3. Layout and navigation

Mobile-first; support 320, 390, 768, 1024 and 1440px. Mobile: 16–20px horizontal padding, bottom navigation (Hoje, Evolução, Histórico, Ajustes), safe-area inset, content padding to prevent overlay. Desktop >= 1024px: sidebar ~224px, main max-width ~1200px, 32px gutters, 12-column flexible grid. Tablet adapts without squeezing fixed grids. Navigation should remain operable by keyboard; aria-current for active page; use real links with hash or URL state if feasible without new dependencies. Preserve existing navigation behavior and auth. Include skip link and semantic headings. Theme preference local only; no health data in storage.

## 4. Screens

### Hoje (Today.tsx)

Header 'Visão geral' with actual date from relevant profile timezone if available. Dominant dark-green panel: latest official weight, exact date, provenance, impedance when available, and a clear link to Evolução. If not today, explicitly label last official measurement rather than implying it occurred today. Show variation since previous official and trailing 7-day mean in neutral, non-judgmental typography with denominator. Desktop: weight hero 7 cols, summary 5 cols; estimates and collector below. Mobile: weight, variation/average, estimates, collector. Avoid duplicate panels. Do not introduce charts using invented data; if adding a sparkline later, use existing trends API with explicit missing-day gaps and handle its own failure.

Estimates: IMC, resting energy expenditure; distinguish measured from estimated; unavailable reason visible. Experimental Wu only if returned, label experimental; never rename fat-free mass to muscle. No health scores, target weight, arbitrary progress rings, body judgments or unvalidated recommendations. Empty state directs to manual measurement/history or profile configuration.

Collector: 'Coletor ativo' only for confirmed scanning, not 'Balança conectada'; distinguish retrying, stopped, unconfigured, stale/unavailable status. Last capture time and error where present; explain BLE capture during measurement. Keep current polling; do not reset stale timestamps.

### Evolução (Evolution.tsx)

Heading, period control (7/30/90 dias/Tudo), chart as centerpiece, 3 compact summary metrics with responsive wrapping. Existing Recharts: solid weight, dashed average; clearly labeled axes and units, accessible legend, tooltip with full date and values, text alternative or data view. Preserve calendar gaps (`connectNulls={false}`); no fabricated points, zero-fill, interpolation across gaps or unlabelled smoothing. Prefer linear segments. Use actual period and count of days with data. Filter loading, empty, failure states. Avoid horizontal overflow on 320px.

### Histórico (History.tsx)

Desktop: structured table/list with date, weight, origin, classification and expand action. Mobile: vertically stacked row with weight as leading value, date and source, secondary details on expansion. Preserve current filters, pagination, manual add/edit, official reclassification, deletion confirmations, immutable BLE data and provenance. Details retain models, versions, inputs and reasons. Put destructive actions behind existing confirmation; no accidental tap. No fake successful states.

### Ajustes (Settings.tsx)

Separate Perfil, Balança, Segurança, Dados e backup into clear sections. Distinguish local config from measured data. Inline labels, field help, errors, save feedback and pending restart instruction. Keep existing exports, backup, logout, password and configuration behavior. No external services, no health data cached by PWA. Login/setup carry logo, clear purpose and accessible password form, no extra onboarding steps.

## 5. Interaction / accessibility

Motion is supporting, never decorative: 120–200ms opacity/transform feedback, no loops, no count-up on health values, no staggered loading of critical data. Honor `prefers-reduced-motion` incl. Recharts. Visible focus indicators, logical tab order, no fixed chrome over focused controls. Native buttons for actions, links for navigation, named controls, `aria-live` for asynchronous feedback, skeletons marked decorative plus meaningful loading text. Inputs with labels, names, correct inputmode/autocomplete; 16px mobile input font to avoid iOS autozoom. Do not disable browser zoom. Handle long text, missing values, network failures. Do not change backend formulas, timezone rules or security contracts. Never turn +/- weight into universal success/failure colors.

## 6. Implementation work order

- [ ] Read AGENTS.md, TODO.md, relevant docs/DECISIONS.md and PRODUCT_SPEC.md. Inspect current UI and capture baseline screenshots using synthetic fixtures only.
- [ ] Implement theme tokens, shared typography, surfaces, focus, buttons, fields, empty/loading/error states in index.css and ui.tsx. Keep current formatting helpers and API contracts.
- [ ] Redesign App.tsx shell, navigation, authentication screens, responsive layout, safe areas. If adding URL state, verify back/forward and login behavior. Do not add dependencies without reason and project approval where structural.
- [ ] Redesign Today.tsx without changing weight/estimation logic. Preserve polling and states.
- [ ] Redesign Evolution.tsx and chart, preserving data and gaps, lazy loading and all ranges.
- [ ] Redesign History.tsx preserving all CRUD/classification flows and confirmations.
- [ ] Redesign Settings.tsx preserving profile/device/security/export/backup functionality. Update PWA icons/manifest/theme-color only with approved brand; no change to caching policy.
- [ ] Audit all changed files using Web Interface Guidelines; apply relevant Taste Skill principles, not marketing-specific requirements. Test keyboard, reduced motion, contrast, touch and layout.
- [ ] Run `cd frontend && npm ci && npm run build`. Run relevant backend regression suite if any contracts changed; ideally `cd backend && .venv/bin/python -m pytest -q` with isolated test DB. Record exact results, no claims of execution without evidence.
- [ ] Verify 320/390/768/1024/1440px, light/dark if shipped, actual iPhone Safari/PWA when available; screenshot synthetic fixtures with normal, empty, stale/error and unavailable metrics. Update README screenshots and TODO only for completed work. No commit/push/deploy without explicit request per AGENTS.md.

## 7. Sources

- https://github.com/Je-Carlos/bodytrack — existing frontend and product contracts.
- https://github.com/VoltAgent/awesome-design-md — design system documentation model; Oura, Linear and Apple as inspiration.
- https://agenticskills.io/skills/web-design-guidelines — review checklist; use bundled pinned rules.
- https://github.com/Leonxlnx/taste-skill/tree/main/skills/taste-skill — consistent system, spacing, real UI, restrained motion and browser finish gate, adapted to an authenticated health dashboard.
