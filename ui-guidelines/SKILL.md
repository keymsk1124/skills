---
name: ui-guidelines
license: MIT
description: Rules for designing, implementing, and reviewing product UI so that each screen fits its product and task instead of falling back on generic AI-generated template defaults. Use when creating or changing a screen, page, component, or mockup, when reviewing UI code or a generated UI, and when writing the design constraints handed to another agent. Covers layout and element reduction, copy and badges, interaction and loading / empty / error states, motion, color, typography, and accessibility. Triggers on "UI guidelines", "build this screen", "review this UI", "UIガイドライン", "画面を作って", "画面を実装して", "UIをレビューして", etc. Do not use for backend-only changes, chart design, or researching reference designs.
---

# UI Guidelines (Design, Implementation, and Review)

The main reason a screen looks like a generic template is the accumulation of default choices made without the product's context. The rules themselves live in `references/rules.md` and are cited by number (1-1 to 4-5). Read `references/rules.md` before starting design, implementation, or review.

## Precedence

Follow, in order: the user's explicit instructions, then the project's design system, brand, and workflow rules (`AGENTS.md`, etc.), then these rules. When a higher-precedence decision conflicts with a rule, follow the higher one and record the rule number and the conflicting content in the report. Outside the web, replace CSS values with that platform's equivalent that serves the same intent. When an installed skill specializes in measuring rendered images or in rewriting copy, use it for that part and merge its findings into this skill's report under the matching rule numbers.

## Design and implement

1. Read existing screens, components, design tokens, and project rules, and identify components to reuse before implementing (1-4).
2. Write in one sentence the task the user wants to accomplish on that screen (1-3).
3. Decide and lock the 4-1 values. Use existing tokens as they are, and choose only missing values based on the product's character. When another agent builds the UI, include the locked values, the prohibition list, and "do not add decoration beyond the specification" in the brief.
4. Build following `references/rules.md`, including the 3-4 states.
5. Critique the finished screen and remove the elements you added that do not directly contribute to the sentence from step 2 (1-3). For existing elements outside the request, propose the removal in the report. Keep navigation, legally required text, and the 3-4 states.
6. Apply the checklist to the rendered screen. Trigger each 3-4 state, scroll large lists to the last row, and watch column alignment when a scrollbar appears. Switch between related pages and tabs at the same viewport width (1-7). Compare container max width, horizontal insets, heading positions, row spacing, and time formats. Check that corresponding buttons match in position, size, and shape and that shared edges align within each screen. On shareable filterable web lists (3-6), apply a filter. Reload, open the link, and use back or forward, then check that the selected controls and results match the URL. Clear the filter and check that its condition leaves the URL. After a fix, re-check the affected items.
7. Report: the one-sentence task, the 4-1 values newly decided and why, any rules where a higher-precedence instruction was followed, removal proposals for elements outside the request, if any, and items that could not be verified.

## Review

First write the screen's task in one sentence (1-3). Compare the target screen or code against `references/rules.md`. A violation is a match with an "Avoid" item, or an applicable "Do instead", "Rule", or "Required" item that the screen does not meet. When the complete code lacks a 3-4 state that applies to the screen, report it as a violation; list a state or screen that could not be observed separately as "Unverified". Judge 4-1 only when tokens or a design brief are available.

Return violations in a table with columns Rule, Location (file and line, or screen element), Effect on users, and How to fix, ordered from largest impact to smallest. Use one row per problem and cite every rule it breaks. If there are no violations, say so. When asked only to review, return findings without changing files.

## Checklist

Yes means pass. Mark rows that do not apply to the screen as N/A.

| Category | Check | Rules |
| --- | --- | --- |
| Reduction & structure | Does the screen avoid decorative colored left borders on list items and cards? | 1-1 |
| Reduction & structure | Does the flow complete inside one modal without opening another modal on top of it? | 1-2 |
| Reduction & structure | Are unrequested greetings, KPI cards, and verbose explanations removed? | 1-3 |
| Reduction & structure | Are parallel features or benefits shown as an unnumbered list, with step numbers used only for genuinely ordered procedures? | 1-3 |
| Reduction & structure | Does the screen lead with the task or actual count, such as "Today's repairs (5)", instead of a greeting? | 1-3 |
| Reduction & structure | Is content placed along established patterns from real apps? | 1-4 |
| Reduction & structure | Do controls with the same meaning and behavior reuse the same existing component? | 1-4 |
| Reduction & structure | Are per-item actions placed next to the value or row they change instead of a distant "Quick actions" panel, while genuine bulk actions stay separate? | 1-4 |
| Reduction & structure | Are nested cards and redundant outlines around sections, rows, and values avoided, with spacing, alignment, type, lists, or tables doing the grouping and dividers only where needed? | 1-5 |
| Reduction & structure | Is each label closest to its field, with more space between fields and the most space between groups? | 1-5 |
| Reduction & structure | Does each active task or view have at most one visually primary action, with no forced primary button when no main action exists? | 1-6 |
| Reduction & structure | Do related pages and tabs use the same responsive container max width and horizontal insets at the same viewport? | 1-7 |
| Reduction & structure | Do related screens share heading positions, row spacing, and time formats? Do corresponding buttons match in position, size, and shape? | 1-7 |
| Reduction & structure | Within a screen, do related headings, labels, inputs, columns, and actions align their shared edges to shared guides in the rendered result? | 1-7 |
| Reduction & structure | Are listing attributes such as floor plan, area, floor, and rent separated by spacing or column alignment instead of decorative vertical bars or middle dots, with meaningful symbols and units kept? | 1-7 |
| Reduction & structure | On a single-subject screen such as an event or product detail, does one content-specific photo or heading guide the eye, with focus decided separately from primary actions and no forced large decorative images in lists? | 1-8 |
| Copy & signals | Is self-evident explanatory text removed from titles and controls? | 2-1 |
| Copy & signals | Are decorative or repetitive eyebrow labels above headings removed while needed context is kept? | 2-1 |
| Copy & signals | Is the copy plain and functional, with affected phrasing, decorative symbols, and punctuation removed? | 2-2 |
| Copy & signals | Is empty AI-sounding filler rewritten into a specific action or outcome? | 2-2 |
| Copy & signals | Do action buttons state the action and, when needed, its object? | 2-2 |
| Copy & signals | Are internal terms, codes, and ambiguous time displays rewritten in the user's words for states, actions, and units, such as "5 min left" and "Return to dock"? | 2-2 |
| Copy & signals | Are normal-state badges removed so only exception states remain? | 2-3 |
| Copy & signals | Are live indicators such as green dots and Live labels shown only for confirmed in-progress items and paired with a cue beyond color? | 2-3 |
| Copy & signals | Are emoji and sparkle icons kept out of actions and icon roles, with clear verbs and one consistent icon set or text alone? | 2-4 |
| Copy & signals | Do ordinary action buttons omit decorative trailing arrows while meaningful cues such as external-link ↗ and row chevrons remain? | 2-4 |
| Copy & signals | Where a logo-only control is used because the common action is obvious and users recognize the partner by its logo, is the logo selectable with an accessible name stating the action and target and full keyboard operation? | 2-4 |
| Copy & signals | Are unsupported numbers and fake social proof excluded in favor of real data, explicit placeholders, concrete features, or usage examples labeled as samples? | 2-5 |
| Copy & signals | Are real photographs used where users expect the real item, with a missing-photo placeholder or omission when absent and no fake photos? | 2-6 |
| Behavior & states | Does the layout stay stable before and after content loads or scrollbars appear (no CLS)? | 3-1 |
| Behavior & states | Where a row has a destination or details, does one link or button cover the whole row and open with the keyboard? | 3-2 |
| Behavior & states | Does the whole row highlight on hover where supported and show visible keyboard focus? | 3-2 |
| Behavior & states | Do other row actions stay outside the primary link or button, and do static rows avoid clickable cues? | 3-2 |
| Behavior & states | Does loading use only one kind of display, either a structure-matching skeleton or a restrained indicator, with no empty-state flash? | 3-3 |
| Behavior & states | Do the Empty, Error, Disabled, Focus, Hover, long-text, and large-data states work without breaking? | 3-4 |
| Behavior & states | On narrow screens, when choices are long, are labels and descriptions readable, all choices available, and text sizes and touch targets preserved? | 3-4 |
| Behavior & states | Does each error explain the failure and any known cause next to the affected item, with a remedy such as "Change card" for an expired card and "Retry" only when it can help? | 3-4 |
| Behavior & states | Does an immediately visible change such as a toggle use its new state as success feedback without a duplicate success toast, while notifications for unseen results, undo, and failures remain? | 3-4 |
| Behavior & states | Is the scrollbar unobtrusive yet discoverable and operable, with the last row reachable and content and actions uncovered? | 3-4 |
| Behavior & states | Is motion limited to conveying state changes, mainly with transform and opacity over about 120–250 ms, with prefers-reduced-motion supported? | 3-5 |
| Behavior & states | Are headings and rows immediately readable on load and on scroll, without waiting for a sequence of fades? | 3-5 |
| Behavior & states | On shareable web lists, do reload, opening a link, and back or forward navigation keep the selected controls and results matched to the URL? Does clearing a condition remove it from the URL, with no confidential information included? | 3-6 |
| Visuals & A11y | Are concrete values (fonts, role-based colors, spacing, radius and elevation caps) and a prohibition list locked before work? | 4-1 |
| Visuals & A11y | Are the typeface and icon stroke weights and shapes chosen together to fit the product, respecting any existing design system and the Mint defaults when unspecified? | 4-1 |
| Visuals & A11y | Does every color have a role, with decorative gradients and glows replaced by solid role colors and lightness contrast? | 4-2 |
| Visuals & A11y | Are colors such as beige backgrounds and terracotta buttons chosen to fit the product's brand and purpose instead of applied by default? | 4-2 |
| Visuals & A11y | Are decorative grid backgrounds omitted for plain surfaces, with functional grids kept only for purposes such as alignment? | 4-2 |
| Visuals & A11y | For status distinctions, are equivalent rows, icons, and labels neutral? | 4-2 |
| Visuals & A11y | Is color paired with a non-color cue for meaningful exceptions? | 4-2 |
| Visuals & A11y | Is the type hierarchy clear and built from a small shared size scale? | 4-3 |
| Visuals & A11y | Do comparable dates, numbers, and monetary values share one locale-appropriate format for separators, precision, unit or currency placement, and abbreviation? | 4-3 |
| Visuals & A11y | Are line lengths readable and numeric data set with `tabular-nums`? | 4-3 |
| Visuals & A11y | Do comparable values in each numeric column, including totals, share a right edge and precision, with decimal points and digits aligned using `tabular-nums`? | 4-3 |
| Visuals & A11y | Are shadows and blur limited to elements that float or have content scrolling underneath? | 4-4 |
| Visuals & A11y | Where an image or control follows a rounded frame, do its corners follow the same curve with a smaller radius (about the outer radius minus the inset, at least 0)? | 4-4 |
| Visuals & A11y | Do contrast (WCAG AA), native or equivalent controls, visible keyboard focus, and touch/click target sizes meet the minimums? | 4-5 |
