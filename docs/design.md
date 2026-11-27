# Travel Setu — Product UI & Visual Design System

> **Design direction:** Premium editorial travel planning — natural, cinematic, quietly confident, and practical.
>
> **Product principle:** Travel Setu should feel like a thoughtful travel magazine combined with a dependable trip-planning workspace. It must not look like a generic AI-generated travel dashboard.

---

## 1. Product identity

### Positioning

Travel Setu helps people discover places, plan trips, coordinate with companions, manage bookings, and keep travel documents organised. The interface should make travel feel inspiring while keeping the practical details easy to understand.

### Experience qualities

- **Editorial:** strong typography, considered layouts, destination photography, and short descriptive copy.
- **Grounded:** clear prices, dates, locations, booking statuses, cancellation information, and useful empty states.
- **Calm:** generous whitespace, restrained colour, minimal decoration, and predictable interactions.
- **Human:** language should sound helpful and natural, not like an AI chatbot or an enterprise dashboard.
- **Trustworthy:** payments, personal documents, booking changes, and group expenses must have clear states and confirmations.

### Visual keywords

`editorial` · `cinematic` · `natural` · `warm` · `spacious` · `refined` · `functional`

### Avoid

`cartoonish` · `emoji-led` · `toy-like` · `neon` · `over-gradient` · `glass-everywhere` · `dashboard-template` · `AI-generated-card-grid`

---

## 2. Colour system

The palette is inspired by the supplied reference image. Preserve these four colours as the brand foundation. Use neutral supporting colours for legibility and component structure; do not introduce a second competing palette.

### Brand colours

| Token | Name | Hex | Intended use |
|---|---|---:|---|
| `--color-meadow` | Spring Meadow | `#CAFFA6` | Primary action, selected state, small highlights, positive emphasis |
| `--color-teal` | Teal Waters | `#204654` | Main text, dark navigation, dark panels, footer, primary structure |
| `--color-sky` | Glacial Sky | `#A9E0F1` | Secondary information, map-related highlights, informational surfaces |
| `--color-mist` | Morning Mist | `#F7F9E1` | Main page canvas and soft section backgrounds |

### Supporting neutrals

| Token | Hex | Intended use |
|---|---:|---|
| `--color-white` | `#FFFFFF` | Cards, inputs, sheets, image captions where needed |
| `--color-ink-muted` | `#557078` | Secondary text on light surfaces |
| `--color-border` | `#D9E4E2` | Dividers, input borders, subtle outlines |
| `--color-surface-soft` | `#EEF3E9` | Quiet surfaces and hover backgrounds |
| `--color-teal-deep` | `#173642` | Hover/pressed dark teal, stronger contrast panel |
| `--color-meadow-soft` | `#E8F8D9` | Soft selected/positive surface when full meadow is too strong |

Use semantic status colours only where meaning requires them: success, warning, error, and neutral. Keep them muted and accessible. Do not use Spring Meadow to represent every status; it is a brand accent, not a universal success colour.

### Usage ratio

As a starting point, target approximately:

- 55–65% Morning Mist, white, and neutral surfaces
- 20–25% photography and other content imagery
- 10–15% Teal Waters and supporting dark surfaces
- 5–8% Spring Meadow and Glacial Sky accents

These are visual guidelines, not strict CSS limits.

### Colour rules

1. Use Morning Mist for the main application canvas. Use white for cards and information surfaces so content remains distinct.
2. Use Teal Waters for headings, body text, navigation, and important structural elements.
3. Use Spring Meadow for the main CTA, selected controls, and a few high-value highlights. Do not make every card or button green.
4. Use Glacial Sky for secondary actions or information, not for long blocks of body text.
5. Keep text contrast accessible. Never use pale meadow or sky as small text on white or mist.
6. Use solid fills by default. Gradients are optional and should be limited to a photographic overlay or a rare hero treatment.
7. Avoid placing Teal Waters text on Glacial Sky if contrast is insufficient at the chosen text size; verify contrast rather than assuming.

### Suggested CSS variables

```css
:root {
  --color-meadow: #CAFFA6;
  --color-teal: #204654;
  --color-sky: #A9E0F1;
  --color-mist: #F7F9E1;

  --color-white: #FFFFFF;
  --color-ink-muted: #557078;
  --color-border: #D9E4E2;
  --color-surface-soft: #EEF3E9;
  --color-teal-deep: #173642;
  --color-meadow-soft: #E8F8D9;

  --color-success: #286B52;
  --color-warning: #94651F;
  --color-danger: #A6423A;
  --color-info: #356D80;

  --page-bg: var(--color-mist);
  --surface: var(--color-white);
  --text-primary: var(--color-teal);
  --text-secondary: var(--color-ink-muted);
  --border-subtle: var(--color-border);
  --action-primary: var(--color-meadow);
}
```

---

## 3. Luxury typography system

### Recommended font pairing

**Display / editorial:** Instrument Serif  
**Interface / body:** Manrope

This combination creates a refined travel-editorial identity without sacrificing usability. Instrument Serif brings personality to destination names and large headings. Manrope keeps forms, pricing, navigation, itinerary details, tables, and dense content clear.

| Role | Font | Weights / style | Use |
|---|---|---|---|
| Display | Instrument Serif | 400, italic 400 | Hero titles, destination names, editorial pull quotes |
| UI / body | Manrope | 400, 500, 600, 700 | Navigation, body copy, controls, labels, pricing, data |

### Typography rules

- Do not use the display serif for paragraphs, forms, table content, buttons, or small labels.
- Use Instrument Serif selectively. A page should not look like every sentence is a magazine headline.
- Use Manrope for all functional UI and numeric information so prices and dates remain easy to scan.
- Use sentence case for most labels. Reserve uppercase + letter spacing for small editorial eyebrows such as `FEATURED JOURNEY` or `DAY 02`.
- Avoid excessively thin weights. Body text should normally be 400 or 500; buttons and key labels 600.
- Use tabular numerals for prices, totals, and dates where supported.
- Use italic Instrument Serif sparingly for a short editorial accent, never for critical instructions.

### Type scale

| Token | Desktop guidance | Typical use |
|---|---:|---|
| `display-xl` | 64–88 px | Landing hero headline |
| `display-lg` | 52–64 px | Main destination headline |
| `heading-xl` | 36–44 px | Page title / major section |
| `heading-lg` | 28–34 px | Section heading |
| `heading-md` | 22–26 px | Card or panel title |
| `body-lg` | 17–18 px | Introductory copy |
| `body-md` | 14–16 px | Standard UI text |
| `body-sm` | 12–13 px | Supporting metadata |
| `eyebrow` | 10–12 px | Overline / category label |

Scale fluidly on smaller screens. Keep essential text at a readable size; do not shrink metadata until it becomes illegible.

### Font loading

Prefer the project's existing font-loading approach. If no font strategy exists, load Instrument Serif and Manrope through a reliable font provider or self-host optimised WOFF2 files. Include sensible fallbacks and avoid blocking the initial render.

```css
:root {
  --font-display: "Instrument Serif", Georgia, serif;
  --font-ui: "Manrope", Inter, system-ui, sans-serif;
}

html, body {
  font-family: var(--font-ui);
  color: var(--text-primary);
}

h1, h2, h3, .font-display {
  font-family: var(--font-display);
  font-weight: 400;
  letter-spacing: -0.025em;
}

button, input, select, textarea {
  font: inherit;
}
```

---

## 4. Layout, spacing, and shape language

### Layout principles

- Use a clear content container with a comfortable maximum width (roughly 1200–1360 px on wide screens, adjusted to the existing app layout).
- Give major sections generous vertical spacing. Avoid compressing every module above the fold.
- Use asymmetric editorial compositions where they improve storytelling, but keep planning and transactional screens straightforward.
- Align content to a consistent grid. Avoid arbitrary offsets and decoration that do not support the hierarchy.
- Use whitespace as a deliberate design element, not as accidental empty space.

### Spacing scale

Use a consistent 4 px base scale: `4, 8, 12, 16, 24, 32, 40, 48, 64, 80, 96`.

### Radius scale

Use fewer, more intentional radii:

| Token | Radius | Use |
|---|---:|---|
| `radius-sm` | 6 px | Inputs, compact controls, badges |
| `radius-md` | 10 px | Standard cards, menus, popovers |
| `radius-lg` | 16 px | Destination cards, larger panels |
| `radius-xl` | 22 px | Hero image panels or occasional feature surfaces |
| `radius-pill` | 999 px | Search chips, filter pills, avatars |

Do not give every surface a large radius. Avoid nested rounded cards wherever possible.

### Shadows and borders

- Prefer a fine border over a heavy shadow.
- Use soft shadows only for floating elements such as menus, popovers, dialogs, and sticky booking panels.
- No neon glow, thick coloured shadow, or permanent glass effect.
- Glass/translucency can be used sparingly over photography for a top-level label, but never as the default card treatment.

---

## 5. Photography and image direction

Photography is a primary part of Travel Setu's identity. Let real places create the emotion; let the UI organise the information.

### Image style

- Use authentic, high-quality travel photography with natural light and believable colour grading.
- Prefer landscape, architecture, local culture, food, transport, and accommodation images that genuinely represent the place or listing.
- Use consistent crops and aspect ratios within the same component family.
- Use a subtle dark or light overlay only when text sits on top of an image.
- Lazy-load below-the-fold images and provide a graceful fallback for unavailable images.
- Use meaningful alt text for informative images; mark purely decorative images appropriately.

### Avoid

- AI-looking surreal landscapes, impossible architecture, distorted people, and synthetic-looking collages.
- Cartoon illustrations, emoji art, 3D emoji, clip-art airplanes, and generic vector mountains.
- Random image mixing in one destination card row.
- Images that are unrelated to the destination or listing.

### Image-led components

- Destination feature: 16:9 or 4:3 landscape image with editorial title treatment.
- Destination tile: consistent 4:5 or 3:4 crop for a visual discovery grid.
- Hotel listing: 4:3 or 16:10 image with property details beside or beneath it.
- Review photo: compact square or 4:3 thumbnails with a clear viewer interaction.
- User avatar: actual profile image or initials fallback; no cartoon avatar packs.

---

## 6. Iconography and illustration

- Use one consistent icon family already present in the project. If there is no icon library, use Lucide as the default.
- Icons must be functional and recognisable at 16, 18, 20, or 24 px.
- Use outline icons with consistent stroke weight. Avoid mixing filled, 3D, outlined, and emoji styles.
- Never use emoji as a replacement for navigation, weather, transport, hotel, location, or activity icons.
- Pair an icon with a text label when its meaning is not immediately obvious.
- Keep decorative illustrations out of the core product. Use photography instead.

---

## 7. Navigation and application shell

### Public / discovery shell

- A clean top navigation with Travel Setu wordmark, primary discovery links, and account actions.
- On desktop, keep the navigation calm and compact. Avoid oversized floating nav pills.
- On mobile, use a clear menu or bottom navigation only if it suits the current app architecture and task frequency.
- Keep one primary action visually dominant.

### Signed-in shell

- Keep the main navigation predictable across trips, saved places, bookings, group trips, and profile.
- If the product has dashboards for travellers, vendors, and admins, use a shared visual system with role-specific navigation—not three unrelated design languages.
- Clearly identify the active section using a restrained meadow highlight, an underline, or a teal indicator.
- Avoid emoji icons and huge sidebar illustrations.

### Account and role states

- Clearly distinguish traveller, vendor/agent, and administrator views.
- Do not expose vendor or admin controls to travellers.
- Provide clear loading, no-permission, and account-incomplete states.

---

## 8. Core component patterns

### Buttons

- **Primary:** Spring Meadow background, Teal Waters text, clear hover/pressed/disabled states.
- **Secondary:** white or transparent background, Teal Waters text, subtle border.
- **Tertiary:** text action with a simple icon when helpful.
- Use concise action labels: `Create trip`, `Save changes`, `View booking`, `Invite people`.
- Never use a gradient as the default button fill.
- Buttons must have visible keyboard focus and a usable touch target.

### Inputs and search

- Use white input surfaces against Morning Mist.
- Labels must remain visible; placeholders are examples, not substitutes for labels.
- Show validation close to the affected field, with a clear recovery instruction.
- Search should support keyboard interaction, loading, empty, and error states.
- Use filter chips sparingly and provide a clear way to remove active filters.

### Cards

- Prefer image-led editorial cards for discovery and restrained white cards for functional information.
- Keep card hierarchy consistent: image or eyebrow, title, supporting detail, then action or price.
- Do not place every element inside its own nested card.
- Avoid repeated badge clusters and unnecessary metadata.

### Badges and status labels

- Use small, low-emphasis status labels with text, not colour alone.
- Booking statuses must be explicit: `Pending`, `Confirmed`, `Cancelled`, `Refund requested`, `Refunded`, or another precise backend state.
- Do not imply a booking or payment succeeded until the server/provider confirms it.

### Dialogs and sheets

- Use for confirmation, focused forms, and detail views—not for every screen transition.
- Clearly state the consequence of destructive actions.
- Preserve user-entered data when validation fails.

### Tables and analytics

- Use clean typography, aligned numeric columns, subtle dividers, and clear empty/loading states.
- Do not decorate charts with gradients or 3D effects.
- Display the time period and metric definition for analytics.

---

## 9. Screen-level visual direction

### 9.1 Landing and discovery

- Start with an editorial headline and a practical trip-search entry point.
- Feature one strong destination photograph rather than a grid of cartoon illustrations.
- Follow with curated destinations, travel themes, and useful planning entry points.
- Use short, specific copy. Avoid generic phrases such as “Explore the world like never before”.
- The home page should communicate what the product does: discover, plan, coordinate, and manage a trip.

### 9.2 Trip creation and planner

- Use a calm multi-step or well-structured form for destination, dates, travellers, and budget.
- Show progress and allow users to return to previous steps without losing data.
- Make the day-by-day itinerary the centre of the planning workspace.
- Each itinerary day should have a clear date/day label, places or activities, time if known, notes, and drag handle.
- Drag-and-drop must have a keyboard-accessible alternative such as move up/down actions.
- Make the estimated budget visible without overpowering the itinerary.

### 9.3 Place search and map

- Combine list results with a map view. On desktop, use a split layout if space permits; on mobile, switch between clearly labelled `List` and `Map` views.
- Each result should show a real image where available, name, category, location, short useful detail, and save action.
- Map markers must be legible and consistent with the brand. Selected markers should have a clear corresponding selected result.
- Provide a list fallback when map credentials or map tiles are unavailable.
- Do not invent ratings, opening hours, prices, or distances.

### 9.4 Stays and bookings

- Hotel/stay results should prioritise photography, property name, location, key facilities, room/price information, and cancellation terms.
- Filters should be practical: price, rating, property type, facilities, and cancellation policy where data exists.
- Booking detail should clearly separate property details, guest details, dates, price breakdown, payment state, booking state, and cancellation terms.
- Status flow must be visible and truthful. Make cancellation/refund expectations explicit.

### 9.5 AI itinerary assistant

- Present the prompt entry as a helpful planning tool, not a novelty chatbot.
- Example prompt: `4 days in Goa, ₹25,000, family of 4`.
- Collect or infer only the details needed, then show a generated draft itinerary with assumptions and estimated costs clearly labelled.
- Every generated item must be editable, reorderable, removable, or replaceable.
- Separate AI suggestions from verified details. Label uncertain prices, hours, availability, and travel times as estimates or unverified.
- Provide retry/refine actions such as `Less driving`, `More beaches`, or `Reduce the budget`.

### 9.6 Group trips and shared expenses

- Show trip members, invitation status, shared itinerary, voting state, and expense summary in clear sections.
- Voting controls need distinct selected and submitted states; avoid confusing decorative counters.
- Expense entries should show payer, participants, amount, currency, and settlement status.
- Explain who owes whom and how totals were calculated.
- Make permissions clear: who can edit, invite, vote, or view expenses.

### 9.7 Weather and best time to visit

- Use a compact forecast presentation with temperature, date, condition, and source/freshness information where available.
- Weather must not dominate the destination page.
- Best-time guidance should be presented as seasonal context, not a guarantee.
- Use icons only from the chosen icon family; no weather emojis.

### 9.8 Packing checklist and document vault

- Use practical checklist rows with progress and categories.
- Keep ticket/ID documents in a secure, private area with clear upload, preview, download, and delete actions where supported.
- Display file type and upload date; do not expose private document links publicly.
- Ask for confirmation before deleting a document.
- Do not use decorative AI-generated document illustrations.

### 9.9 Agent / vendor dashboard

- Use the same Teal/Mist visual language with a more information-dense layout.
- Prioritise package listings, availability, enquiries/bookings, prices, and performance.
- Package creation should use structured fields and image upload guidance.
- Distinguish draft, submitted, published, paused, and rejected listing states.
- Do not present fabricated sales or booking metrics as real data.

### 9.10 Payments, cancellation, and refunds

- Keep the payment summary plain and detailed: subtotal, taxes/fees, discounts, total, payment method, and transaction state.
- Display cancellation policies before purchase and again in booking details.
- Use explicit confirmation for cancellation and refund requests.
- Explain that a refund is requested, processing, or completed only when that state is returned by the backend/payment provider.
- Use provider-hosted or tokenised payment flows where applicable; never collect or store raw card details in the app.

### 9.11 Reviews with photos

- Show rating, review text, reviewer, date, and photos without excessive badge decoration.
- Make photo galleries keyboard- and touch-accessible.
- Clearly distinguish verified booking reviews from other reviews if the backend supports that distinction.
- Do not fabricate review counts or ratings.

### 9.12 Admin analytics

- Keep analytics clean and utilitarian: summary metrics, trends, date filters, and useful tables.
- Use teal as the principal chart colour; Meadow and Sky can distinguish secondary series.
- Explain metric names and date ranges. Show empty states when no data exists.
- Do not use decorative charts, 3D charts, or fake numbers.

---

## 10. Responsive behaviour

- Design from the existing app's breakpoints, then refine for small mobile, large mobile, tablet, laptop, and wide desktop.
- No horizontal page overflow.
- On mobile, turn split map/list layouts into explicit view switching or a usable stacked layout.
- Convert dense tables into stacked summaries or horizontally scrollable tables with clear affordance.
- Keep sticky booking summaries from covering primary actions or content.
- Ensure itinerary drag handles and all primary controls remain usable on touch devices.
- Do not simply shrink desktop layouts; reconsider hierarchy and navigation at mobile widths.

---

## 11. Motion and interaction

Motion should feel calm and purposeful.

- Use short, subtle transitions for hover, focus, selection, and state changes.
- Destination imagery may scale very slightly on hover (for example, 1.00 to 1.025).
- Use restrained fade/translate transitions for section or dialog entry.
- Keep page transitions quick and avoid long intro sequences that delay access to the product.
- No bouncing buttons, spinning icons, floating decorative blobs, parallax overload, or constant animation.
- Respect `prefers-reduced-motion`.
- All interactions need real functional outcomes; do not add decorative controls that appear clickable but do nothing.

---

## 12. Accessibility and usability requirements

- Meet WCAG AA contrast for normal text and interactive controls.
- All controls must work with keyboard navigation and have visible focus states.
- Use semantic headings in logical order and semantic buttons/links.
- Associate labels and validation messages with form fields.
- Do not communicate status through colour alone; include text.
- Provide useful alt text for meaningful images.
- Provide accessible alternatives for drag-and-drop and map-only interactions.
- Use adequate touch targets and do not rely on hover for critical information.
- Respect reduced-motion preferences and browser zoom.

---

## 13. Content and microcopy

Use direct, warm, useful language. Travel Setu can be friendly without being childish.

**Prefer:**
- `Plan a trip`
- `Add a place`
- `Invite travellers`
- `Your itinerary`
- `Estimated total`
- `Cancellation policy`
- `Refund requested`
- `No saved trips yet`

**Avoid:**
- `Wooohooo! Let's go!!!`
- `Your magical journey awaits ✨`
- `AI-powered wonderland`
- Emoji-heavy labels and overly enthusiastic empty states.

Always distinguish actual, estimated, and unavailable information.

---

## 14. Design quality checklist

Before considering a screen complete, verify:

- [ ] The screen uses the Travel Setu palette and typography consistently.
- [ ] The hierarchy is obvious within a few seconds.
- [ ] Photography is relevant, high quality, and consistently cropped.
- [ ] No emoji, cartoon illustration, or decorative AI-style graphic has slipped into the UI.
- [ ] Cards, radii, shadows, and borders are restrained and consistent.
- [ ] There is enough whitespace without hiding essential actions.
- [ ] Loading, empty, error, success, disabled, and permission states are designed.
- [ ] Forms have labels, validation, and useful recovery messages.
- [ ] The screen works at mobile, tablet, and desktop widths.
- [ ] Keyboard focus and contrast are accessible.
- [ ] All visible actions are functional and reflect real application state.
- [ ] Prices, ratings, availability, weather, booking, and payment statuses are not fabricated.

---

## 15. Implementation guidance

This file defines the visual and interaction direction; it does not prescribe a new frontend framework or backend architecture.

1. Inspect the existing repository and preserve its current framework, routing, state management, styling approach, and integrations unless a change is necessary and justified.
2. Extract the palette, typography, spacing, radius, and elevation into reusable design tokens.
3. Refactor shared components before rewriting every page independently.
4. Apply the system consistently to traveller, vendor, and admin experiences.
5. Keep visual components separate from business logic where the current architecture allows it.
6. Do not replace working application behaviour with static mockups during a visual redesign.
7. If a feature depends on an unavailable provider, build a clear integration boundary and honest unavailable/configuration state rather than pretending it works.

**North star:** Travel Setu should look like a premium travel publication that has been turned into a genuinely useful trip-planning product—not a colourful template or a collection of AI-generated cards.
