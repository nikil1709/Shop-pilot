# ShopPilot AI design system

Software workspace for independent grocery-shop operators. The primary action is to create and review a budget-constrained restock scenario.

Reference: [Ramp’s design analysis](https://getdesign.md/ramp/design-md) in VoltAgent’s Awesome Design MD catalogue. ShopPilot applies its quiet surfaces, single-action emphasis, compact data hierarchy, and visible table rules to a distinct visual identity.

## Foundations

- Shell #f5f6f2, surface #ffffff, ink #18251d, secondary ink #526156, and rule #e0e5dc.
- Forest #183d29 anchors the workspace. Green #216442 communicates positive outcomes. Light lime #d9f78c makes the primary action legible on the dark Decision Lab panel. Warn with amber text plus a label.
- Manrope sets headings and KPI values. Inter sets labels, forms, and data. Tabular numerals align financial values.
- Use a 4 px spacing grid, 12 px panel radius, 8 px controls, 16–28 px panel padding, and 44 px minimum touch targets. Keep one desktop sidebar, a fixed-width reading grid, and equal gutters. Stack panels at tablet and phone widths.
- Use one primary button per task, visible keyboard focus, persistent form labels, and direct status language. Preserve semantic tables on small screens in individually scrollable, keyboard-accessible regions.

## Workspace

The overview puts sales, gross profit, operating expenses, and low-stock counts first. Its revenue line uses the returned transactions only. A contrasting Decision Lab panel provides the one decorative GPU effect, a Canvas UI WebGL cloud shader behind a static isometric composition. The effect runs briefly and respects reduced-motion preferences, visibility, and WebGL support. No page data depends on animation.

Inventory, sales, finance, and the Decision Lab reuse the same shell, panel headers, status chips, field layouts, and button hierarchy. Empty states explain the next action. Live and fictional data modes are always identified. Simulations and plan execution have separate actions and consequences.
