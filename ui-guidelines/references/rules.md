# UI Guidelines Rules

Rules for designing, implementing, and reviewing product UI so each screen fits its product and task. [SKILL.md](../SKILL.md) describes how to apply them.

## Contents

- [1. Layout, information architecture, and element reduction](#1-layout-information-architecture-and-element-reduction)
- [2. Copywriting and visual signals](#2-copywriting-and-visual-signals)
- [3. Interaction, state design, and performance](#3-interaction-state-design-and-performance)
- [4. Visuals, typography, color, and accessibility](#4-visuals-typography-color-and-accessibility)

## 1. Layout, information architecture, and element reduction

### 1-1. No decorative colored left borders

**Avoid:** Adding decorative colored vertical lines (blue, yellow, green, purple, red, and so on) to the left edge of list items or cards.

**Do instead:** Organize items with white or neutral backgrounds, restrained divider lines, and typographic hierarchy and spacing alone.

### 1-2. Do not nest modals

**Avoid:** Stacking one modal on top of another (for example, schedule creation → guest addition → group creation → discard confirmation).

**Do instead:** Keep the flow inside one modal with an inline multi-select, autocomplete, or step transitions. For complex flows, move to a dedicated page or side panel.

### 1-3. Critique after generation and remove more elements

**Avoid:** Leaving unrequested decorative elements or excess helper UI in place (for example, greetings such as "Welcome back, Sam...", unnecessary groups of KPI summary cards, unused filter tabs, or redundant meta information on each row such as "Booked 3 days ago on the website"), or numbering parallel features or benefits as if they were steps.

**Do instead:** Define in one sentence the task the user wants to accomplish on that screen, and remove elements that do not directly contribute to it. Present parallel features or benefits as an unnumbered list, and use step numbers only for procedures with a real order. Lead with the task or actual count, such as "Today's repairs (5)", instead of a greeting.

### 1-4. Follow established patterns from real, well-designed apps

**Avoid:** Arranging information by improvisation or visual preference (for example, isolating the checkout total "Total $64.00" at the very top, far from the payment button), using different controls for operations with the same meaning and behavior, or hiding per-item actions in a distant "Quick actions" panel instead of placing them with the item.

**Do instead:** Match the mental models and visual flow of established real apps (for example, place the total directly above the "Place order" button so confirmation flows naturally into execution). Place per-item actions next to the value or row they change, such as a Change action next to the payment method. Keep actions that truly apply to many items together in a bulk action area. Reuse the same existing component for controls with the same meaning and behavior (for example, use the same switch for notification settings that apply immediately instead of mixing switches, checkboxes, and choices), without forcing controls that behave differently into one pattern.

### 1-5. Avoid nested cards and turning everything into cards

**Avoid:** Nesting a bordered card inside another bordered card. Laying out every information block as equal three-column cards with icons. Adding redundant outlines around individual sections, rows, and values even outside nested cards.

**Do instead:** Start with whitespace, alignment, and type. Keep each label closest to its field. Leave more space between fields and the most space between groups. Add 1px divider lines only when needed. Do not use cards for information that fits a list, table, or a single concrete example. Keep needed outlines on controls and visible focus rings.

### 1-6. Keep one primary action per active task or view

**Avoid:** Giving several actions equal primary visual weight in one active task or view. Forcing a primary button onto a view when no main action exists, or removing available actions just because the data is read-only.

**Do instead:** Give at most one visually primary action per active task or view. For example, mark Send invoice as primary and keep Edit, Download, and Duplicate secondary. A view can have no primary button when there is no main action, and a read-only view can still offer actions such as Download.

### 1-7. Align container width across screens and shared edges within a screen

**Avoid:** Switching between related pages or tabs at the same viewport and seeing the container max width or horizontal insets change, or fixing the width in pixels so it breaks at other viewports. Varying heading positions, row spacing, button styling or placement, or time formats between equivalent views. Misaligning shared edges of related headings, labels, inputs, columns, or actions within a screen. Joining listing attributes such as floor plan, area, floor, and rent with decorative vertical bars or middle dots.

**Do instead:** Use a responsive container with the same maximum width and side insets across related pages and tabs at the same viewport. Keep heading positions, row spacing, and time formats consistent. Match the position, size, and shape of corresponding buttons. Within a screen, align shared edges of related headings, labels, inputs, columns, and actions to shared guides. Separate listing attributes such as floor plan, area, floor, and rent with spacing or column alignment, and keep meaningful symbols and units. Check the rendered result across related screens at the same width and within each screen.

### 1-8. Give the main subject one clear focal point

**Avoid:** Giving no clear starting point to a single-subject screen, or forcing large decorative images into lists.

**Do instead:** On a single-subject screen such as an event or a product detail, guide the eye to one element tied directly to the content, such as a relevant photo or heading. For a stargazing event, use a photo of the Moon and keep the date, time, and booking action easy to find. Decide this focus separately from the number of primary actions (1-6), and do not force large decorative images in lists.

## 2. Copywriting and visual signals

### 2-1. Remove self-evident explanatory text

**Avoid:** Redundant description directly under a screen title, per-field helper text that restates what the field shows (for example, "Choose the account you would like to export transactions from." or "Clicking this button will start your export..."), or a short eyebrow label above a heading that only decorates or repeats the heading.

**Do instead:** Design labels and controls to be self-explanatory, omit eyebrow labels that only decorate or repeat the heading, and keep short context above a heading only when it is needed to identify the screen or section. Add a short note only when a constraint or side effect is genuinely needed for a decision.

### 2-2. Write plain, functional copy

**Avoid:** Marketing-style, poetic, or emotional UI copy (for example, "Your files, finally free", "Let's go!", "Room to breathe", "Sleep well tonight", "Goodbye, clutter!"), empty AI-sounding marketing filler such as "seamlessly", "unlock", or "supercharge", action labels such as "Submit", "OK", or "Confirm" that leave the outcome unclear in context, internal terms, codes, or ambiguous time displays that users cannot act on, and decorative ¶ or § symbols, unnecessary symbols, or affected punctuation in headings.

**Do instead:** Use plain labels that state the function directly (for example, "Files", "Upload files", "Storage", "Backups", "Deleted files"). Rewrite empty AI-sounding filler into a specific action or outcome while keeping the useful context (for example, rewrite "Seamlessly manage your files" as "Upload and organize files"). Replace internal terms, codes, and ambiguous time displays with the user's words for states, actions, and units (for example, "5 min left" and "Return to dock" on a robot vacuum). Keep words such as "Unlock" when they name the action, as in "Unlock account". For action buttons, make the action explicit and name the object when needed so the result is clear from the label (for example, "Send invitation", "Create term", "Archive class"). A label such as "Save" is clear when context already establishes the action and object. Keep symbols and notation that are natural to the language or carry meaning.

### 2-3. Use badges only for exceptions

**Avoid:** Placing status badges on every row of a list (for example, lining up "On time" and "Delivered" when most rows are normal), or showing a live-status indicator such as a green dot or "Live" label on items that are scheduled, ended, or unconfirmed.

**Do instead:** Remove badges for normal, healthy states and show badges only for exceptions that need attention or action (for example, Delayed / Error / Overdue). Use a live-status indicator such as a green dot or "Live" only for items confirmed as in progress, and remove it when the item is scheduled, ended, or unknown (for example, show the Join button and dot only on an ongoing call). Pair the indicator with wording or another cue beyond color. The visual contrast becomes clear and anomalies stand out at a glance.

### 2-4. Do not use emoji or sparkle icons in UI controls

**Avoid:** Using emoji or sparkle icons as functional icons or action labels, including vector sparkle icons beside AI actions, overusing ✨ as decoration, or adding decorative trailing arrows to ordinary action buttons. Showing a logo alone when users cannot tell the partner or the action.

**Do instead:** Use one consistent icon set, or omit icons and express the meaning with clear text alone. For actions, use clear verbs such as Summarize or Shorten instead of sparkle icons. Keep meaningful directional cues such as ↗ on external links and the 3-2 row chevron, and omit decorative trailing arrows from ordinary action buttons. When the common action is obvious and the intended users recognize the partner by its logo, the logo itself can serve as the selectable button, with no visible service name or repeated action button. When the logo alone does not make the partner or action clear, keep visible text. Always keep an accessible name that states the action and target, such as "Connect Calendar", and keep keyboard operation.

### 2-5. Do not add unsupported numbers or fake social proof

**Avoid:** Embedding fabricated figures such as "10,000 companies adopted" or "99.8% satisfaction", unsupported customer counts, uptime rates, or speed multipliers, or generic catchphrases that still work with any competitor's name swapped in.

**Do instead:** Use real data, treat unconfirmed places as explicit placeholders, and write facts and specifications specific to the product. Where no figure is available, show concrete features or usage examples clearly presented as samples (for example, an inventory list that shows the remaining quantity and whether to reorder).

### 2-6. Use real photographs where users expect the real item

**Avoid:** Faking a photo with CSS, SVG, or a drawing where users expect to see the actual item.

**Do instead:** Use a relevant, actual photograph where users expect to see the real item, such as a listing. When no photo exists, show an explicit missing-photo placeholder or omit the photo area. Keep intentional illustrations outside this rule.

## 3. Interaction, state design, and performance

### 3-1. Prevent layout shift

**Avoid:** Images or asynchronous data loading and then pushing the title, form, or CTA button below them downward (causing CLS), or a scrollbar appearing when content grows and shifting right-aligned amounts, column headings, or buttons sideways (for example, in an order list).

**Do instead:** Give image and media boxes a preset `aspect-ratio` or fixed size so the layout does not move at all before and after loading. Reserve space for asynchronous content with a structure-matching skeleton or `min-height`. Reserve space for scrollbars where scrolling can appear (for example, `scrollbar-gutter: stable`) so columns and buttons stay aligned before and after overflow.

### 3-2. Make entire list rows clickable

**Avoid:** Making only a small "View" link at the right edge of a row clickable. Showing hover highlights, chevrons, or pointer cues on static rows that do not navigate.

**Do instead:** Apply this to rows that have a destination or details. Put one link or button on the row's main text and extend its hit area over the whole row (for example, with an absolutely positioned `::after`), so the row works with both pointer and keyboard. Highlight the whole interactive row on hover where supported and show a clearly visible keyboard focus indicator. Show that it is navigable with a restrained right-edge chevron (`>`) where appropriate. Place other actions in the row (such as delete or menu) as sibling controls above that area, never nested inside the link or button.

### 3-3. Use only one kind of skeleton, matching the actual structure

**Avoid:** Switching through multiple states during loading, such as "grid skeleton → 'No messages yet' (brief empty-state flash) → bar skeleton → real data".

**Do instead:** Use only one kind of skeleton whose structure matches the final display (for example, round avatar + two lines of text + right-edge timestamp), and do not show an empty state before loading completes. When using a restrained indicator instead (3-4), show it alone, without a skeleton.

### 3-4. Always design every state beyond the happy path

**Avoid:** Building only the ideal data volume and normal case and stopping there.

**Do instead:** Always verify and implement the following states:
- Loading: a structure-matching skeleton or a restrained indicator, using only one kind for a single load
- Empty: guidance that shows what to do next when there are zero items
- Error: explain what failed and any known cause next to the affected item. Offer an action that addresses the problem, such as "Change card" for an expired card. Offer "Retry" only when another attempt can succeed.
- Feedback: where a change is immediately visible, such as a toggle, let the new state serve as success feedback and omit a duplicate success toast. Keep notifications for unseen results, undo, and failures.
- Disabled / Focus / Hover: states that make availability and current position clear
- Long text and large data volumes: wrapping and truncation that hold up with long titles or extreme numbers. On long lists, actually scroll to the last row and check that the scrollbar leaves content and actions uncovered. Keep the scrollbar visible, discoverable, and operable at a usable width without letting it overpower the content.
- Narrow screens: when horizontal choices are long, keep labels and descriptions readable, all choices available, and text sizes and touch targets preserved. A compact menu or vertical stack is one way to relieve a squeezed layout.

### 3-5. Limit motion to conveying state changes

**Avoid:** Uniform fade-up on every element, sequentially fading in headings or rows after load or on scroll, `transition: all`, animating width, height, or spacing, and delayed animation on operations that demand immediacy such as search, filtering, or keyboard interaction.

**Do instead:** Make headings and rows immediately readable as content loads or scrolls into view. Animate only where it conveys "what happened", mainly with `transform` and `opacity` over roughly 120–250 ms, and support `prefers-reduced-motion`.

### 3-6. Restore list filters from the URL

**Avoid:** Keeping applied filters only in page state on shareable web lists, so reloading, opening a link, or using back and forward loses the selected controls or results. Putting confidential information in the URL.

**Do instead:** On shareable web lists, put only publicly shareable applied conditions in the URL. For example, `?dogs=yes&max=10km` applies the dog-friendly filter and a 10km maximum distance. On reload, when opening a link, and with back or forward navigation, match the selected controls and results to the URL. When a filter is cleared, remove its condition from the URL. Keep confidential information out of the URL.

## 4. Visuals, typography, color, and accessibility

### 4-1. Provide concrete tokens and prohibitions up front instead of vague adjectives

**Rule**

Lock the font stack, icon stroke weights and shapes, type sizes and weights, spacing scale, corner radii, and elevation limits before building. Specify 4–6 core colors per mode in HEX by role, with separate control and status tokens. Pass the values and the list of excluded decorations to anyone implementing the design.

In design step 3, match the product's character by keeping existing tokens and deriving only missing values from its established brand. Match the typeface with icon stroke weights and shapes that fit the product. Respect any existing design system, and use the shared Mint defaults below when neither the user nor the project specifies a visual identity. An explicit request for Mint takes precedence within the requested scope.

#### Shared product defaults — Mint

Define these roles once in the product's token system. Use the same roles across screens and switch values with the active theme.

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | `#FFFFFF` | `#101012` |
| Primary text | `#151518` | `#F7F7F9` |
| Secondary text | `#656569` | `#ADADB5` |
| Decorative divider | `#E7E7EB` | `#303034` |
| Control outline | `#85858A` | `#929298` |
| Selected surface | `#F1F1F4` | `#242427` |
| Mint action fill and focus ring | `#007F64` | `#32D5AA` |
| Text and icons on mint | `#FFFFFF` | `#101012` |

- **Actions and selection.** Reserve mint for the main action, such as Add or Record, and keyboard focus. Separate the 3px focus ring from the control with a 3px gap. A read-only view can stay neutral. For tabs and filters, pair the selected surface with stronger text or a checkmark. Keep backgrounds, dividers, and data marks neutral.
- **Status and data.** Give status its own tokens and a text or shape cue. Where green signals a price decline, use primary text color for the chart marker and focus outline, and pair gains and losses with `+` and `−`.
- **Type.** Use the same system font stack across products. On the web use `-apple-system, BlinkMacSystemFont, "Helvetica Neue", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic UI", "Yu Gothic", system-ui, sans-serif`. Set secondary text at 13–14px, body at 15–16px (400–500), and headings at 20–28px (600–700). Use 26px for featured comparison values and up to 56px for a single key figure. Align digits as in 4-3.
- **Spacing and shape.** Use a 4px base, 8–12px gaps, and 16–24px page insets. Give primary buttons a 12px radius and at least 44px height. Use circles for standalone add buttons and completion checkboxes. Keep resting surfaces flat, with 1px dividers where needed.
- **Checks.** In each supported mode, measure contrast for the rendered action label against its fill and for the focus ring against adjacent surfaces (4-5). Check that selection and status remain distinguishable without hue.

### 4-2. Avoid default flashy palettes and assign colors by role

**Avoid:** Decorative gradients and glows on surfaces such as pricing panels or primary buttons, regardless of color combination (including purple-to-blue gradients and neon glow on dark backgrounds), decorative grid backgrounds, pale gray text on colored backgrounds, meaningless color distinctions on equivalent rows, icons, or labels, and applying a beige background with terracotta buttons to every product by default.

**Do instead:** Assign a clear role to every color, such as base, surface, body text, secondary text, primary action, and warning/error, and express hierarchy with solid role colors and differences in lightness. Choose colors that fit the product's brand and purpose. Use beige backgrounds and terracotta buttons when they suit the product. Use plain surfaces without decorative grid backgrounds, and keep a grid only where it serves a function such as alignment. For status distinctions, keep equivalent rows, icons, and labels neutral and use color for a meaningful exception, such as an item due today, paired with a non-color cue such as text or an icon. Preserve required focus indicators and stay compatible with higher-precedence design systems.

### 4-3. Establish typographic hierarchy and readable numbers

**Avoid:** A long tail of one-off type sizes across a screen, flat hierarchy with little size difference between headings and body, extremely small UI text, hard-to-read long strings in all caps, and unconscious reliance on one default font.

**Do instead:**
- Use a small shared scale of sizes across the screen, reuse the same size for roles with similar purpose, and convey hierarchy with weight and spacing as well as size. Choose the number of sizes to fit the screen.
- Give clear differences in size and weight to headings, body text, labels, and captions.
- Keep body line height around `1.5` and line length in a readable range (about 65–75 characters for Western text; at most 40 for full-width text such as Japanese, the CJK limit in WCAG 1.4.8).
- Use one locale-appropriate format for comparable dates, numbers, and monetary values on a screen, including separators, precision, unit and currency placement, and abbreviation. For example, use `Sep 8, 2025` and `$1,250.00` consistently in English, or `2025/09/08` and `¥1,250` in Japanese.
- Apply `font-variant-numeric: tabular-nums` to amounts, counts, dates, and numbers in tables so digits align. Right-align all comparable values in each numeric column, including the total. Use consistent precision so decimal points line up.

### 4-4. Restrain shadows, blur, and corner radius

**Avoid:** Applying the same corner radius, same shadow, and same frosted-glass effect (Glassmorphism) to every panel on the page, or giving every nested element the same radius instead of concentric corners.

**Do instead:** Limit shadows to elements that genuinely float, such as modals and dropdowns, and use blur only where content behind scrolls underneath. Where an image or control follows a rounded frame, give the inner and outer corners a common center. For an even inset, use `max(0, outer radius − inset)` as a guide for the inner radius.

### 4-5. Meet accessibility minimums mechanically

**Required:**
- Contrast ratio meets WCAG AA or higher: normal text at least 4.5:1. Large text (24px or larger, or bold at 18.66px or larger) at least 3:1. Headings that do not reach this size still require 4.5:1. Visual information needed to identify a control or its state (including focus rings) and meaningful icons require at least 3:1 (WCAG 1.4.11). Disabled controls and pure decoration are exempt from these contrast minimums.
- Build every control with a native element (`<a href>`, `<button>`, `<input>`, and so on) or with an equivalent role, accessible name, and keyboard behavior (WCAG 2.1.1, 4.1.2).
- Do not remove the focus ring during keyboard operation; make it clearly visible.
- Ensure touch targets and click areas are large enough: at least 24×24 CSS px (WCAG 2.2 AA, 2.5.8), with iOS 44×44 pt and Android 48×48 dp as guidelines for touch. Links within a sentence, and smaller targets whose centered 24px-diameter circles do not overlap another target or its circle, are exempt from the 24px minimum.
