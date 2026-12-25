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

**Avoid:** Leaving unrequested decorative elements or excess helper UI in place (for example, greetings such as "Welcome back, Sam...", unnecessary groups of KPI summary cards, unused filter tabs, or redundant meta information on each row such as "Booked 3 days ago on the website").

**Do instead:** Define in one sentence the task the user wants to accomplish on that screen, and remove elements that do not directly contribute to it.

### 1-4. Follow established patterns from real, well-designed apps

**Avoid:** Arranging information by improvisation or visual preference (for example, isolating the checkout total "Total $64.00" at the very top, far from the payment button).

**Do instead:** Match the mental models and visual flow of established real apps (for example, place the total directly above the "Place order" button so confirmation flows naturally into execution).

### 1-5. Avoid nested cards and turning everything into cards

**Avoid:** Nesting a bordered card inside another bordered card. Laying out every information block as equal three-column cards with icons.

**Do instead:** First group with spacing, alignment, and 1px divider lines. Do not use cards for information that fits a list, table, or a single concrete example.

## 2. Copywriting and visual signals

### 2-1. Remove self-evident explanatory text

**Avoid:** Redundant description directly under a screen title, or per-field helper text that restates what the field shows (for example, "Choose the account you would like to export transactions from." or "Clicking this button will start your export...").

**Do instead:** Design labels and controls to be self-explanatory, and add a short note only when a constraint or side effect is genuinely needed for a decision.

### 2-2. Write plain, functional copy

**Avoid:** Marketing-style, poetic, or emotional UI copy (for example, "Your files, finally free", "Let's go!", "Room to breathe", "Sleep well tonight", "Goodbye, clutter!").

**Do instead:** Use plain labels that state the function directly (for example, "Files", "Upload files", "Storage", "Backups", "Deleted files").

### 2-3. Use badges only for exceptions

**Avoid:** Placing status badges on every row of a list (for example, lining up "On time" and "Delivered" when most rows are normal).

**Do instead:** Remove badges for normal, healthy states and show badges only for exceptions that need attention or action (for example, Delayed / Error / Overdue). The visual contrast becomes clear and anomalies stand out at a glance.

### 2-4. Do not use emoji or sparkle decorations as UI icons

**Avoid:** Replacing functional icons with emoji or overusing ✨.

**Do instead:** Use one consistent icon set, or omit icons and express the meaning with clear text alone.

### 2-5. Do not add unsupported numbers or fake social proof

**Avoid:** Embedding fabricated figures such as "10,000 companies adopted" or "99.8% satisfaction", or generic catchphrases that still work with any competitor's name swapped in.

**Do instead:** Use real data, or treat unconfirmed places as explicit placeholders, and write facts and specifications specific to the product.

## 3. Interaction, state design, and performance

### 3-1. Prevent layout shift

**Avoid:** Images or asynchronous data loading and then pushing the title, form, or CTA button below them downward (causing CLS).

**Do instead:** Give image and media boxes a preset `aspect-ratio` or fixed size so the layout does not move at all before and after loading. Reserve space for asynchronous content with a structure-matching skeleton or `min-height`.

### 3-2. Make entire list rows clickable

**Avoid:** Making only a small "View" link at the right edge of a row clickable.

**Do instead:** Apply this to rows that have a destination or details. Put one link or button on the row's main text and extend its hit area over the whole row (for example, with an absolutely positioned `::after`), so the row works with both pointer and keyboard. Show that it is navigable with hover feedback and a restrained right-edge chevron (`>`). Place other actions in the row (such as delete or menu) as sibling controls above that area, never nested inside the link or button.

### 3-3. Use only one kind of skeleton, matching the actual structure

**Avoid:** Switching through multiple states during loading, such as "grid skeleton → 'No messages yet' (brief empty-state flash) → bar skeleton → real data".

**Do instead:** Use only one kind of skeleton whose structure matches the final display (for example, round avatar + two lines of text + right-edge timestamp), and do not show an empty state before loading completes. When using a restrained indicator instead (3-4), show it alone, without a skeleton.

### 3-4. Always design every state beyond the happy path

**Avoid:** Building only the ideal data volume and normal case and stopping there.

**Do instead:** Always verify and implement the following states:
- Loading: a structure-matching skeleton or a restrained indicator, using only one kind for a single load
- Empty: guidance that shows what to do next when there are zero items
- Error: the cause and a recovery action (such as retry)
- Disabled / Focus / Hover: states that make availability and current position clear
- Long text and large data volumes: wrapping and truncation that hold up with long titles or extreme numbers

### 3-5. Limit motion to conveying state changes

**Avoid:** Uniform fade-up on every element, `transition: all`, animating width, height, or spacing, and delayed animation on operations that demand immediacy such as search, filtering, or keyboard interaction.

**Do instead:** Animate only where it conveys "what happened", mainly with `transform` and `opacity` over roughly 120–250 ms, and support `prefers-reduced-motion`.

## 4. Visuals, typography, color, and accessibility

### 4-1. Provide concrete tokens and prohibitions up front instead of vague adjectives

**Rule:** Ambiguous instructions such as "make it modern and clean" invite a return to generic SaaS templates. Before work, lock the following as concrete values and state "do not add decoration beyond the specification":
- Specific font names, size scale, and weights
- A role-assigned color palette (4–6 colors as HEX values)
- Spacing basis (for example, a 4px base) and caps on corner radius and elevation
- An explicit prohibition list (for example, no gradient backgrounds, no drop shadows)

### 4-2. Avoid default flashy palettes and assign colors by role

**Avoid:** Purple-to-blue gradients, dark backgrounds with neon glow, pale gray text on colored backgrounds, and meaningless use of multiple colors.

**Do instead:** Assign a clear role to every color, such as base, surface, body text, secondary text, primary action, and warning/error.

### 4-3. Establish typographic hierarchy and readable numbers

**Avoid:** Flat hierarchy with little size difference between headings and body, extremely small UI text, hard-to-read long strings in all caps, and unconscious reliance on one default font.

**Do instead:**
- Give clear differences in size and weight to headings, body text, labels, and captions.
- Keep body line height around `1.5` and line length in a readable range (about 65–75 characters for Western text; at most 40 for full-width text such as Japanese, the CJK limit in WCAG 1.4.8).
- Apply `font-variant-numeric: tabular-nums` to amounts, counts, dates, and numbers in tables so digits align.

### 4-4. Restrain shadows, blur, and corner radius

**Avoid:** Applying the same corner radius, same shadow, and same frosted-glass effect (Glassmorphism) to every panel on the page.

**Do instead:** Limit shadows to elements that genuinely float, such as modals and dropdowns, and use blur only where content behind scrolls underneath.

### 4-5. Meet accessibility minimums mechanically

**Required:**
- Contrast ratio meets WCAG AA or higher: normal text at least 4.5:1. Large text (24px or larger, or bold at 18.66px or larger) at least 3:1. Headings that do not reach this size still require 4.5:1. Visual information needed to identify a control or its state (including focus rings) and meaningful icons require at least 3:1 (WCAG 1.4.11). Disabled controls and pure decoration are exempt from these contrast minimums.
- Build every control with a native element (`<a href>`, `<button>`, `<input>`, and so on) or with an equivalent role, accessible name, and keyboard behavior (WCAG 2.1.1, 4.1.2).
- Do not remove the focus ring during keyboard operation; make it clearly visible.
- Ensure touch targets and click areas are large enough: at least 24×24 CSS px (WCAG 2.2 AA, 2.5.8), with iOS 44×44 pt and Android 48×48 dp as guidelines for touch. Links within a sentence, and smaller targets whose centered 24px-diameter circles do not overlap another target or its circle, are exempt from the 24px minimum.
